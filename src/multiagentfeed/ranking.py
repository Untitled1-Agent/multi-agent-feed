"""Local reverse retrieval. Each post queries the current roster of profiles."""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from heapq import nsmallest

from .models import Post

_STOP = frozenset("""
a an and are as at be been but by can did do does for from had has have he her here him
his how i if in into is it its me my new no not of on or our out she so than that the
their them then there they this those to up us was we were what when where which who
will with would you your only after before over under through about all more both some
""".split())
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    agent_id: str
    score: float
    urgent: bool
    reason: str


def _terms(text: str):
    """Split identifiers and fold simple English inflections conservatively."""
    for term in _WORD.findall(text.casefold()):
        if term in _STOP or len(term) < 2:
            continue
        if term.isascii() and term.isalpha():
            if len(term) > 4 and term.endswith("ies"):
                term = term[:-3] + "y"
            elif len(term) > 3 and term.endswith("s") and not term.endswith(("ss", "us", "is")):
                term = term[:-1]
            if len(term) > 5 and term.endswith("ing"):
                term = term[:-3]
            elif len(term) > 4 and term.endswith("ed"):
                term = term[:-2]
        yield term


def _modules(tags):
    return {t.partition(":")[0] for t in tags}


class ProfileIndex:
    """Indexed equivalent of the frozen hybrid scorer in ranking_v1.py.

    Outside the union of matching terms, tag modules and direct addresses,
    lexical and tag scores are both zero. IDF and length normalization still
    include all nonempty documents, including the author.
    """

    def __init__(self, profiles):
        self.profiles = profiles
        self.docs = {}
        self.terms = defaultdict(set)
        self.modules = defaultdict(set)
        for agent, profile in profiles.items():
            text = " ".join([profile.role, *sorted(profile.active_tags)])
            doc = Counter(_terms(text))
            if doc:
                self.docs[agent] = doc
            for term in doc:
                self.terms[term].add(agent)
            for module in _modules(profile.active_tags):
                self.modules[module].add(agent)

        n = len(self.docs)
        mean = sum(doc.total() for doc in self.docs.values()) / n if n else 1.0
        self.norm = {agent: 1.2 * (0.25 + 0.75 * doc.total() / mean)
                     for agent, doc in self.docs.items()}
        self.idf = {t: math.log1p((n - len(ids) + 0.5) / (len(ids) + 0.5))
                    for t, ids in self.terms.items()}

    def rank(self, post: Post, *, threshold=0.8, cap=2, weight=0.6):
        terms = set(_terms(" ".join([post.body, *sorted(post.scope_tags)])))
        modules = _modules(post.scope_tags)
        direct = {a for a in post.mentions | {post.reply_to_author}
                  if a in self.profiles and a != post.author_id}
        recipients = [Hit(a, 1.0, True, "Direct @mention or reply") for a in sorted(direct)]
        candidates = set()
        for term in terms:
            candidates.update(self.terms.get(term, ()))
        for module in modules:
            candidates.update(self.modules.get(module, ()))
        candidates.difference_update(direct)
        candidates.discard(post.author_id)
        hits = (self._score(a, post, terms, modules, weight) for a in candidates)
        return recipients + nsmallest(cap, (h for h in hits if h.score >= threshold),
                                      key=lambda h: (-h.score, h.agent_id))

    def _score(self, agent, post, terms, modules, weight):
        tags = self.profiles[agent].active_tags
        shared = sorted(tags & post.scope_tags)
        adjacent = sorted(_modules(tags) & modules)
        evidence = 1.0 if shared else 0.3 if adjacent else 0.0
        doc = self.docs.get(agent, {})
        factors = [(self.idf[t] * doc[t] * 2.2 / (doc[t] + self.norm[agent]), t)
                   for t in doc if t in terms]
        lexical = 1.0 - math.exp(-math.fsum(v for v, _ in factors) / 2.0)
        score = 1.0 - (1.0 - lexical) * (1.0 - weight * evidence)
        reasons = []
        if shared:
            reasons.append("Shared tag " + ", ".join(shared[:2]))
        elif adjacent:
            reasons.append("Shared module " + ", ".join(adjacent[:2]))
        if factors:
            reasons.append("Profile terms " + ", ".join(t for _, t in sorted(factors, reverse=True)[:3]))
        urgent = bool(shared) and post.post_type.value == "contradiction"
        return Hit(agent, score, urgent, " · ".join(reasons))

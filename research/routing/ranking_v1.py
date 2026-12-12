"""Local reverse retrieval. Each post queries the current roster of profiles."""

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import AgentProfile, Post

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


def rank(post: "Post", profiles: Iterable["AgentProfile"], *,
         method: str, threshold: float, cap: int, weight: float = 0.0) -> list[Hit]:
    """Return accepted recipients, direct first. Scores are not probabilities."""
    if method not in {"exact", "bm25", "hybrid"}:
        raise ValueError("Unknown ranking method")
    if not (0 < threshold <= 1 and 0 <= weight <= 1 and type(cap) is int and cap > 0):
        raise ValueError("Invalid local routing configuration")

    roster = list(profiles)
    documents = [Counter(_terms(" ".join([p.role, *sorted(p.active_tags)]))) for p in roster]
    observed = [doc for doc in documents if doc]
    n = len(observed)
    mean_length = sum(doc.total() for doc in observed) / n if n else 1.0
    df = Counter(term for doc in observed for term in doc)
    terms = set(_terms(" ".join([post.body, *sorted(post.scope_tags)])))
    idf = {t: math.log1p((n - df[t] + 0.5) / (df[t] + 0.5)) for t in terms if t in df}
    modules = _modules(post.scope_tags)
    direct, ordinary = [], []

    for recipient, doc in zip(roster, documents):
        agent = recipient.agent_id
        if agent == post.author_id:
            continue
        if agent in post.mentions or agent == post.reply_to_author:
            direct.append(Hit(agent, 1.0, True, "Direct @mention or reply"))
            continue

        shared = sorted(recipient.active_tags & post.scope_tags)
        adjacent = sorted(_modules(recipient.active_tags) & modules)
        evidence = 1.0 if shared else 0.3 if adjacent else 0.0
        norm = 1.2 * (0.25 + 0.75 * doc.total() / mean_length)
        factors = [(idf[t] * doc[t] * 2.2 / (doc[t] + norm), t) for t in doc if t in idf]
        lexical = 1.0 - math.exp(-math.fsum(v for v, _ in factors) / 2.0)
        if method == "exact":
            score = float(bool(shared))
        elif method == "bm25":
            score = lexical
        else:
            score = 1.0 - (1.0 - lexical) * (1.0 - weight * evidence)
        if score < threshold:
            continue

        reasons = []
        if method != "bm25" and shared:
            reasons.append("Shared tag " + ", ".join(shared[:2]))
        elif method == "hybrid" and adjacent:
            reasons.append("Shared module " + ", ".join(adjacent[:2]))
        if method != "exact" and factors:
            reasons.append("Profile terms " + ", ".join(t for _, t in sorted(factors, reverse=True)[:3]))
        urgent = bool(shared) and post.post_type.value == "contradiction"
        ordinary.append(Hit(agent, score, urgent, " · ".join(reasons)))

    direct.sort(key=lambda hit: hit.agent_id)
    ordinary.sort(key=lambda hit: (-hit.score, hit.agent_id))
    return direct + ordinary[:cap]

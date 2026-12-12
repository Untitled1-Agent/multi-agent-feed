"""Role-based retrieval with optional explicit local examples."""
import numpy as np
from multiagentfeed.ranking import Hit, ProfileIndex

if __package__:
    from .encoder import Encoder, normalize
    from .settings import DENSE_WEIGHT, CUTOFF, EXAMPLE_CUTOFF
else:
    from encoder import Encoder, normalize
    from settings import DENSE_WEIGHT, CUTOFF, EXAMPLE_CUTOFF


class SemanticIndex:
    def __init__(self, profiles, encoder, examples=None):
        self.encoder = encoder
        self.profiles = profiles
        self.sparse = ProfileIndex(profiles)
        self.examples = set()
        texts, ranges = [], {}
        for agent, profile in sorted(profiles.items()):
            supplied = (examples or {}).get(agent)
            if supplied is not None:
                if (not isinstance(supplied, (tuple, list)) or not 1 <= len(supplied) <= 5
                        or any(not isinstance(s, str) or not s.strip() for s in supplied)):
                    raise ValueError("Supply one to five nonempty example strings per role")
                group = [s.strip() for s in supplied]
                self.examples.add(agent)
            else:
                role = " ".join([profile.role, *sorted(profile.active_tags)]).strip()
                if not role:
                    continue
                group = [role]
            ranges[agent] = (len(texts), len(texts) + len(group))
            texts.extend(group)
        self.ids = tuple(ranges)
        self.columns = {k: i for i, k in enumerate(self.ids)}
        self.matrix = np.empty((len(ranges), 384), dtype=np.float32)
        if texts:
            features = encoder.encode(texts)
            for i, (start, end) in enumerate(ranges.values()):
                self.matrix[i] = (features[start] if end == start + 1
                                  else normalize(features[start:end].mean(0, keepdims=True))[0])
        self.example_columns = [self.columns[k] for k in sorted(self.examples)]

    def rank(self, post, *, weight=None, threshold=None, cap=2):
        """Return every direct hit plus at most cap ordinary profile hits."""
        weight = DENSE_WEIGHT if weight is None else weight
        direct = {a for a in post.mentions | {post.reply_to_author}
                  if a in self.profiles and a != post.author_id}
        hits = [Hit(a, 1.0, True, "Direct @mention or reply") for a in sorted(direct)]
        if cap <= 0 or not self.ids:
            return hits
        text = " ".join([post.body, *sorted(post.scope_tags)]).strip()
        cos = self.matrix @ self.encoder.encode([text])[0]
        scores = cos.astype(np.float64) * weight
        if weight != 1.0:
            for hit in self.sparse.rank(post, threshold=0, cap=len(self.ids)):
                i = self.columns.get(hit.agent_id)
                if i is not None:
                    scores[i] += (1.0 - weight) * hit.score
        scores[self.example_columns] = cos[self.example_columns]
        if threshold is None:
            scores[scores < CUTOFF] = -np.inf
            eligible = cos[self.example_columns].astype(np.float64)
            eligible[eligible < EXAMPLE_CUTOFF] = -np.inf
            scores[self.example_columns] = eligible
        else:
            scores[scores < threshold] = -np.inf
        for agent in direct | {post.author_id}:
            if agent in self.columns:
                scores[self.columns[agent]] = -np.inf
        # Argmax gives the first (ascending ID) occurrence of a tied maximum.
        for _ in range(min(cap, len(self.ids))):
            i = int(scores.argmax())
            if not np.isfinite(scores[i]):
                break
            a = self.ids[i]
            overlap = self.profiles[a].active_tags & post.scope_tags
            urgent = bool(overlap) and post.post_type.value == "contradiction"
            reason = "Local example similarity" if a in self.examples else "Local role similarity"
            hits.append(Hit(a, float(scores[i]), urgent, reason))
            scores[i] = -np.inf
        return hits

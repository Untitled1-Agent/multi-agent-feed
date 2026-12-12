"""Read-only, local recipient advice. No dependency on delivery policies."""

import json
from pathlib import Path

from .evidence import CachedVectors

MAX_PROFILES = 10_000


def _unique_pairs(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError
    return dict(pairs)


def _examples(path, ids):
    """Validate the entire private bank without echoing any user-supplied values."""
    try:
        maximum = 16 * 1024 * 1024
        with Path(path).open("rb") as source:
            data = source.read(maximum + 1)
        if not ids or len(data) > maximum:
            raise ValueError
        bank = json.loads(data.decode(), object_pairs_hook=_unique_pairs)
        if not isinstance(bank, dict) or set(bank) != set(ids):
            raise ValueError
        for group in bank.values():
            if not isinstance(group, list) or len(group) != 5:
                raise ValueError
            for text in group:
                if not isinstance(text, str) or not text.strip() or len(text) > 2000 or "\0" in text:
                    raise ValueError
                text.encode()
        return [s.strip() for agent in ids for s in bank[agent]]
    except (OSError, ValueError, RecursionError):
        raise ValueError("Invalid example file. Supply five texts per registered nonempty profile.") from None


class RecipientPreview:
    def __init__(self, encoder):
        self.encoder = encoder
        self.roles = CachedVectors(encoder, capacity=MAX_PROFILES)
        self.revision = None
        self.mode = "roles"

    def prepare(self, revision, profiles, examples=None):
        """The caller supplies a consistent snapshot in ascending ID order."""
        if len(profiles) > MAX_PROFILES:
            raise ValueError("Recipient previews support up to 10000 nonempty profiles")
        ids = tuple(p.agent_id for p in profiles)
        texts = _examples(examples, ids) if examples is not None else None
        matrix = None
        try:
            if texts is not None:
                from .encoder import normalize
                features = self.encoder.encode(texts)
                matrix = normalize(features.reshape(len(ids), 5, -1).mean(axis=1))
            elif ids:
                matrix = self.roles.encode(" ".join([p.role, *sorted(p.active_tags)]).strip()
                                           for p in profiles)
        except Exception:
            raise ValueError("Cannot encode recipient profiles") from None
        self.ids, self.matrix = ids, matrix
        self.mode = "examples" if texts is not None else "roles"
        self.revision = revision

    def rank(self, author, body):
        if not self.ids:
            return []
        query = self.encoder.encode([body])[0]
        scores = dict(zip(self.ids, map(float, self.matrix @ query), strict=True))
        scores.pop(author, None)
        ordered = sorted(scores, key=lambda a: (-scores[a], a))[:3]
        return [{"rank": rank, "id": agent, "score": scores[agent]}
                for rank, agent in enumerate(ordered, start=1)]

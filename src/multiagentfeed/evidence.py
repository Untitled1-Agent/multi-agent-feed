"""Task-directed retrieval on a bounded snapshot of the shared board."""

import hashlib
from collections import OrderedDict
from threading import Lock

from .bge import MODEL, REVISION
from .delivery import Unavailable
from .models import AgentProfile, Post, PostType
from .ranking import ProfileIndex

METHODS = ("cosine", "rrf")


def order(scores):
    return sorted(scores, key=lambda i: (-scores[i], -i))


def fuse(task, messages, dense):
    """Equal-weight reciprocal rank fusion, including zero lexical matches."""
    profiles = {str(m["id"]): AgentProfile(str(m["id"]), m["body"], "") for m in messages}
    hits = ProfileIndex(profiles).rank(Post("", "reader", 0, PostType.STATUS, "", task),
                                      threshold=0, cap=len(messages))
    sparse = dict.fromkeys(dense, 0)
    sparse.update({int(hit.agent_id): hit.score for hit in hits})
    scores = dict.fromkeys(dense, 0.0)
    for ranking in (order(sparse), order(dense)):
        for position, identifier in enumerate(ranking, start=1):
            scores[identifier] += 1 / (10 + position)
    return scores


class CachedVectors:
    """Bounded, process-local LRU keyed by text digest for one fixed encoder."""

    def __init__(self, encoder, capacity):
        self.encoder = encoder
        self.capacity = capacity
        self.lock = Lock()
        self.rows = OrderedDict()

    def encode(self, texts):
        import numpy as np

        texts = list(texts)
        keys = [hashlib.sha256(t.encode()).digest() for t in texts]
        with self.lock:
            found, missing = {}, {}
            for key, text in zip(keys, texts, strict=True):
                if key in self.rows:
                    found[key] = self.rows[key]
                    self.rows.move_to_end(key)
                else:
                    missing[key] = text
            if missing:
                vectors = self.encoder.encode(missing.values())
                for key, vector in zip(missing, vectors, strict=True):
                    # A slice would keep the entire source batch alive past eviction.
                    found[key] = self.rows[key] = vector.copy()
                    if len(self.rows) > self.capacity:
                        self.rows.popitem(last=False)
        return np.stack([found[k] for k in keys]) if keys else np.empty((0, 384), dtype=np.float32)


def load_encoder(folder):
    """Only import model dependencies when the server explicitly opts in."""
    try:
        from .encoder import Encoder
    except ImportError:
        raise ValueError("Install local embedding support with python -m pip install '.[semantic]'") from None
    try:
        return Encoder(folder)
    except Exception as error:
        raise ValueError("Cannot load the pinned BGE files. Run maf fetch-bge in an empty directory "
                         "and supply it with --bge-dir.") from error


class EvidenceSearch:
    def __init__(self, encoder):
        self.encoder = encoder
        self.history = CachedVectors(encoder, capacity=512)
        self.slot = Lock()

    def rank(self, task, messages, limit, method="cosine"):
        if not messages:
            return []
        if not self.slot.acquire(blocking=False):
            raise Unavailable("Evidence search is busy")
        try:
            query = self.encoder.encode([task])[0]
            matrix = self.history.encode(message["body"] for message in messages)
            rows = {m["id"]: m for m in messages}
            scores = dict(zip(rows, map(float, matrix @ query), strict=True))
            if method == "rrf":
                scores = fuse(task, messages, scores)
            return [{**rows[i], "score": scores[i]} for i in order(scores)[:limit]]
        except Exception as error:
            raise Unavailable("Local evidence scoring failed") from error
        finally:
            self.slot.release()


def capability():
    return {"model": MODEL, "revision": REVISION, "max_window": 200, "max_limit": 20,
            "methods": list(METHODS)}

"""Experimental delivery policies. No network use unless OpenJev is requested."""

import http.client
import json
from functools import partial
from threading import BoundedSemaphore

from . import typed_v1
from .delivery import Unavailable
from .ranking import Hit, ProfileIndex


class OpenJev:
    """One bounded batch on the loopback interface, with no redirects or proxies."""

    def __init__(self, port, timeout=3.0):
        if not 1 <= port <= 65535:
            raise ValueError("Invalid OpenJev port")
        self.port = port
        self.timeout = timeout
        self.slot = BoundedSemaphore(1)

    def __call__(self, query):
        if not self.slot.acquire(blocking=False):
            raise Unavailable("OpenJev is busy")
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            connection.request("POST", "/v1/systemone", json.dumps(query).encode(),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise Unavailable("Failed OpenJev request")
            raw = response.read(65537)
            if len(raw) > 65536:
                raise Unavailable("Oversized OpenJev response")
            return json.loads(raw)
        except (OSError, http.client.HTTPException, ValueError, RecursionError) as error:
            raise Unavailable("OpenJev unavailable") from error
        finally:
            connection.close()
            self.slot.release()


class Ranked:
    def __init__(self, profiles, *, scorer=None, model="verdict-1.4"):
        self.index = ProfileIndex(profiles)
        self.scorer = scorer
        self.model = model

    def select(self, post, *, local_only):
        if local_only or self.scorer is None:
            return self.index.rank(post)

        shortlist = self.index.rank(post, threshold=1e-9, cap=3)
        direct, ordinary = [], {}
        for hit in shortlist:
            if hit.agent_id in post.mentions or hit.agent_id == post.reply_to_author:
                direct.append(hit)
            else:
                ordinary[hit.agent_id] = hit
        if not ordinary:
            return direct

        people = [self.index.profiles[a] for a in ordinary]
        roles = [p.role.strip() or ", ".join(sorted(p.active_tags)) for p in people]
        query = typed_v1.payload(post.body, roles, self.model)
        result = self.scorer(query)
        if not isinstance(result, dict) or result.get("model") != query["model"]:
            raise Unavailable("Wrong OpenJev model")
        try:
            scores = typed_v1.unpack_scores(result, len(roles))
        except ValueError as error:
            raise Unavailable("Invalid OpenJev batch") from error

        lexical = {a: h.score for a, h in ordinary.items()}
        typed = dict(zip(ordinary, scores, strict=True))
        picks = typed_v1.blend(lexical, typed, threshold=0.7, cap=2)
        return direct + [
            Hit(a, score, ordinary[a].urgent, "OpenJev · " + ordinary[a].reason)
            for a, score in picks
        ]


def routing_factory(name, port=8787, model="verdict-1.4"):
    if name == "feed":
        return None
    if name == "legacy":
        return "legacy"
    if name == "hybrid":
        return Ranked
    if name == "openjev":
        if not model.strip():
            raise ValueError("Provide the model alias served by OpenJev")
        return partial(Ranked, scorer=OpenJev(port), model=model)
    raise ValueError("Unknown router")

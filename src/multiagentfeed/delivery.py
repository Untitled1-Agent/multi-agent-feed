"""Opt-in policy boundary for workspace delivery.

A factory builds one thread-safe policy per roster version. The policy may index
profiles once. Its local path must be deterministic and perform no model I/O.
"""

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol

from .models import AgentProfile, Post


class Recommendation(Protocol):
    agent_id: str
    urgent: bool
    reason: str


class Policy(Protocol):
    def select(self, post: Post, *, local_only: bool) -> Iterable[Recommendation]: ...


Factory = Callable[[Mapping[str, AgentProfile]], Policy]


class Unavailable(Exception):
    """The optional scorer failed. Retry once using the local policy."""


@dataclass(frozen=True)
class Snapshot:
    revision: int
    agents: Mapping[str, AgentProfile]
    policy: Policy

    @classmethod
    def build(cls, revision, agents, factory: Factory):
        profiles = MappingProxyType({p.agent_id: p for p in agents})
        return cls(revision, profiles, factory(profiles))

    def deliveries(self, post, *, local_only=False):
        reason = ""
        try:
            hits = list(self.policy.select(post, local_only=local_only))
        except Unavailable:
            if local_only:
                raise
            hits = self.policy.select(post, local_only=True)
            reason = "Local fallback · "
            logging.getLogger(__name__).warning("Optional scorer unavailable. Used local routing.")

        routes = {
            hit.agent_id: ("urgent" if hit.urgent else "routine", reason + hit.reason)
            for hit in hits if hit.agent_id in self.agents
        }
        # A classifier can neither suppress nor downgrade an explicit address.
        for agent in post.mentions | {post.reply_to_author}:
            if agent in self.agents:
                routes[agent] = ("urgent", "Direct @mention or reply")
        routes.pop(post.author_id, None)
        return routes

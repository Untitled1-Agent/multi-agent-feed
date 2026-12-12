"""Core domain schemas for the shared board, routers, agent profiles, and pricing."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class PostType(str, Enum):
    DISCOVERY = "discovery"
    CONTRADICTION = "contradiction"
    DECISION = "decision"
    BLOCKER = "blocker"
    STATUS = "status"


class Urgency(str, Enum):
    ROUTINE = "routine"  # Queued silently; delivered via turn-boundary nudge
    URGENT = "urgent"    # Interrupts immediately (@mentions, replies, critical conflicts)


@dataclass
class Post:
    post_id: str
    author_id: str
    step: int
    post_type: PostType
    summary: str
    body: str
    scope_tags: set[str] = field(default_factory=set)
    mentions: set[str] = field(default_factory=set)
    reply_to_author: str | None = None
    contradiction_id: str | None = None  # Ground-truth trap ID (if applicable)
    version: int = 1
    token_estimate: int = 180


@dataclass
class AgentProfile:
    agent_id: str
    role: str
    current_objective: str
    active_tags: set[str] = field(default_factory=set)
    spawned_at_step: int = 0


@dataclass
class InboxItem:
    post: Post
    relevance_score: float
    urgency: Urgency
    rationale: str
    delivered_at_step: int
    read: bool = False
    acted_upon: bool = False


@dataclass
class RoutingDecision:
    post_id: str
    recipient_id: str
    delivered: bool
    relevance_score: float
    urgency: Urgency
    rationale: str
    router_input_tokens: int = 0
    router_output_tokens: int = 0


@dataclass(frozen=True)
class TokenPricing:
    """USD per 1M tokens for iso-dollar accounting (edit to match live models)."""

    worker_uncached_in_per_m: float = 3.00
    worker_cached_in_per_m: float = 0.30
    worker_out_per_m: float = 15.00
    router_in_per_m: float = 0.25
    router_out_per_m: float = 1.25

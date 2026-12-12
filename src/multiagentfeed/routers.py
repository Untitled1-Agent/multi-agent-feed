"""Message-routing strategies: Arm A (pull), Arm B (broadcast), Arm C (recommendation feed)."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol

from .models import AgentProfile, InboxItem, Post, PostType, RoutingDecision, Urgency


@dataclass
class ScoreResult:
    score: float
    urgent: bool
    rationale: str
    router_input_tokens: int
    router_output_tokens: int


class RelevanceScorer(Protocol):
    """Pluggable classifier interface (swap HeuristicRelevanceScorer for a fast LLM)."""

    def score(self, post: Post, profile: AgentProfile) -> ScoreResult:
        ...


class HeuristicRelevanceScorer:
    """Zero-API baseline scorer approximating a Jev-style fast classifier on tag/type overlap."""

    TYPE_PRIOR: dict[PostType, float] = {
        PostType.CONTRADICTION: 0.28,
        PostType.BLOCKER: 0.22,
        PostType.DECISION: 0.18,
        PostType.DISCOVERY: 0.12,
        PostType.STATUS: 0.00,
    }

    def score(self, post: Post, profile: AgentProfile) -> ScoreResult:
        overlap = post.scope_tags & profile.active_tags
        union = post.scope_tags | profile.active_tags
        jaccard = (len(overlap) / len(union)) if union else 0.0

        # Weak-tie semantic overlap (same module prefix before ":")
        post_modules = {t.split(":")[0] for t in post.scope_tags}
        agent_modules = {t.split(":")[0] for t in profile.active_tags}
        module_hit = 0.22 if (post_modules & agent_modules) and not overlap else 0.0

        raw_score = min(1.0, 0.72 * jaccard + module_hit + self.TYPE_PRIOR[post.post_type])
        is_direct = (profile.agent_id in post.mentions) or (post.reply_to_author == profile.agent_id)
        is_critical_conflict = bool(overlap) and post.post_type == PostType.CONTRADICTION

        urgent = is_direct or is_critical_conflict
        if is_direct:
            raw_score = 1.0
            rationale = "Direct @mention or reply"
        elif overlap:
            rationale = f"Shared scope tags: {sorted(overlap)}"
        elif module_hit > 0:
            rationale = f"Adjacent module overlap: {sorted(post_modules & agent_modules)}"
        else:
            rationale = "No relevant overlap"

        # Approximate token footprint of a compact Jev-style classifier call
        return ScoreResult(
            score=raw_score,
            urgent=urgent,
            rationale=rationale,
            router_input_tokens=160 + min(post.token_estimate, 220),
            router_output_tokens=28,
        )


class SelfTuningThreshold:
    """Adapts feed strictness automatically with swarm size N and rolling arrival rate.

    Targets the empirical pattern reported by @IshaanGoyal05: permissive at small N
    (~15% dropped around N=15) and progressively stricter as N scales toward 100+
    (>60% dropped), preventing personal inboxes from recreating the broadcast wall.
    """

    def __init__(
        self,
        base_threshold: float = 0.16,
        ref_agents: int = 15,
        log_slope: float = 0.14,
        target_inbox_per_step: float = 1.8,
        min_threshold: float = 0.12,
        max_threshold: float = 0.78,
    ) -> None:
        self.base_threshold = base_threshold
        self.ref_agents = ref_agents
        self.log_slope = log_slope
        self.target_inbox_per_step = target_inbox_per_step
        self.min_threshold = min_threshold
        self.max_threshold = max_threshold
        self._rate_offset: float = 0.0

    def threshold_for(self, num_agents: int, *, post_type: PostType = PostType.DISCOVERY) -> float:
        scale_term = self.log_slope * math.log(max(num_agents, 1) / self.ref_agents)
        # Slightly higher recall for high-leverage contradictions/blockers
        type_relax = -0.06 if post_type in (PostType.CONTRADICTION, PostType.BLOCKER) else 0.0
        raw = self.base_threshold + scale_term + self._rate_offset + type_relax
        return max(self.min_threshold, min(self.max_threshold, raw))

    def observe_step(self, avg_deliveries_per_agent: float, engagement_rate: float) -> None:
        """Closed-loop PI-style nudge keeping inbox arrival rate & precision healthy."""
        rate_error = avg_deliveries_per_agent - self.target_inbox_per_step
        self._rate_offset += 0.025 * rate_error
        if engagement_rate < 0.65:
            self._rate_offset += 0.02
        self._rate_offset = max(-0.15, min(0.25, self._rate_offset))


class BaseRouter(ABC):
    name: str

    def __init__(self) -> None:
        self.profiles: dict[str, AgentProfile] = {}
        self.inboxes: dict[str, list[InboxItem]] = {}
        self.decisions: list[RoutingDecision] = []

    def register_agent(self, profile: AgentProfile, existing_posts: list[Post] | None = None) -> None:
        self.profiles[profile.agent_id] = profile
        self.inboxes.setdefault(profile.agent_id, [])
        if existing_posts:
            self.on_agent_spawn(profile, existing_posts)

    def on_agent_spawn(self, profile: AgentProfile, existing_posts: list[Post]) -> None:
        """Optional cold-start catch-up for newly spawned agents (overridden by Arm C)."""
        return None

    @abstractmethod
    def route(self, post: Post) -> list[RoutingDecision]:
        ...


class PullOnlyRouter(BaseRouter):
    """Arm A: No notifications pushed; agents must manually poll the global board."""

    name = "pull_only"

    def route(self, post: Post) -> list[RoutingDecision]:
        decisions = [
            RoutingDecision(
                post_id=post.post_id,
                recipient_id=aid,
                delivered=False,
                relevance_score=0.0,
                urgency=Urgency.ROUTINE,
                rationale="pull_only: no push routing",
            )
            for aid in self.profiles
            if aid != post.author_id
        ]
        self.decisions.extend(decisions)
        return decisions


class BroadcastPushRouter(BaseRouter):
    """Arm B: Push every post/edit immediately to every other agent (O(N^2) volume)."""

    name = "broadcast_push"

    def route(self, post: Post) -> list[RoutingDecision]:
        decisions: list[RoutingDecision] = []
        for aid in self.profiles:
            if aid == post.author_id:
                continue
            item = InboxItem(
                post=post,
                relevance_score=1.0,
                urgency=Urgency.URGENT,  # Broadcast interrupts active context
                rationale="broadcast_push: all-hands delivery",
                delivered_at_step=post.step,
            )
            self.inboxes[aid].append(item)
            decisions.append(
                RoutingDecision(
                    post_id=post.post_id,
                    recipient_id=aid,
                    delivered=True,
                    relevance_score=1.0,
                    urgency=Urgency.URGENT,
                    rationale=item.rationale,
                )
            )
        self.decisions.extend(decisions)
        return decisions


class RecommendationFeedRouter(BaseRouter):
    """Arm C: Personalized 'For You' feed with self-tuning strictness and urgency bypass."""

    name = "recommendation_feed"

    def __init__(
        self,
        scorer: RelevanceScorer | None = None,
        threshold_ctrl: SelfTuningThreshold | None = None,
        max_catchup_items: int = 5,
    ) -> None:
        super().__init__()
        self.scorer: RelevanceScorer = scorer or HeuristicRelevanceScorer()
        self.threshold_ctrl = threshold_ctrl or SelfTuningThreshold()
        self.max_catchup_items = max_catchup_items

    def _score_and_decide(self, post: Post, profile: AgentProfile, step: int) -> RoutingDecision:
        res = self.scorer.score(post, profile)
        tau = self.threshold_ctrl.threshold_for(len(self.profiles), post_type=post.post_type)
        deliver = res.urgent or (res.score >= tau)
        urgency = Urgency.URGENT if res.urgent else Urgency.ROUTINE

        if deliver:
            self.inboxes[profile.agent_id].append(
                InboxItem(
                    post=post,
                    relevance_score=res.score,
                    urgency=urgency,
                    rationale=res.rationale,
                    delivered_at_step=step,
                )
            )

        decision = RoutingDecision(
            post_id=post.post_id,
            recipient_id=profile.agent_id,
            delivered=deliver,
            relevance_score=res.score,
            urgency=urgency,
            rationale=res.rationale,
            router_input_tokens=res.router_input_tokens,
            router_output_tokens=res.router_output_tokens,
        )
        self.decisions.append(decision)
        return decision

    def route(self, post: Post) -> list[RoutingDecision]:
        return [
            self._score_and_decide(post, profile, step=post.step)
            for aid, profile in self.profiles.items()
            if aid != post.author_id
        ]

    def on_agent_spawn(self, profile: AgentProfile, existing_posts: list[Post]) -> None:
        """Instant context catch-up: seed newly spawned worker's inbox with top relevant posts."""
        candidates: list[tuple[float, Post, ScoreResult]] = []
        tau = self.threshold_ctrl.threshold_for(max(len(self.profiles), 1))
        for post in existing_posts:
            if post.author_id == profile.agent_id:
                continue
            res = self.scorer.score(post, profile)
            if res.urgent or res.score >= tau:
                candidates.append((res.score, post, res))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for _, post, res in candidates[: self.max_catchup_items]:
            self.inboxes[profile.agent_id].append(
                InboxItem(
                    post=post,
                    relevance_score=res.score,
                    urgency=Urgency.ROUTINE,
                    rationale=f"cold-start catch-up ({res.rationale})",
                    delivered_at_step=profile.spawned_at_step,
                )
            )

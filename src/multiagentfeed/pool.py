"""Agent pool with turn-boundary nudge delivery vs. mid-turn cache-invalidating interrupts."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .board import SharedBoard
from .metrics import MetricsCollector
from .models import AgentProfile, InboxItem, Post, PostType, Urgency
from .routers import BaseRouter, PullOnlyRouter, RecommendationFeedRouter


@dataclass
class AgentWorker:
    """Minimal worker modeling prefix KV-cache stability, inbox consumption, and cross-file finds."""

    profile: AgentProfile
    base_context_tokens: int = 3200
    accumulated_context_tokens: int = 0
    seen_contradiction_clues: dict[str, set[str]] = field(default_factory=dict)
    resolved_contradictions: set[str] = field(default_factory=set)
    last_polled_step: int = -1

    def consume_items(
        self,
        items: list[InboxItem],
        metrics: MetricsCollector,
        *,
        is_interrupt: bool,
        rng: random.Random,
    ) -> tuple[int, bool]:
        """Process delivered items; return (added_tokens, invalidated_cache)."""
        added_tokens = 0
        # Alert fatigue: if flooded with >8 items at once, agent skims/tunes out
        attention_prob = 1.0 if len(items) <= 6 else max(0.18, 6.0 / len(items))

        for item in items:
            item.read = True
            added_tokens += item.post.token_estimate
            overlap = bool(item.post.scope_tags & self.profile.active_tags)
            acted = False
            if overlap and rng.random() < attention_prob:
                acted = True
                if item.post.contradiction_id:
                    cid = item.post.contradiction_id
                    self.seen_contradiction_clues.setdefault(cid, set()).add(item.post.author_id)
                    if len(self.seen_contradiction_clues[cid]) >= 2:
                        self.resolved_contradictions.add(cid)
            item.acted_upon = acted
            metrics.record_item_consumption(acted_upon=acted)

        self.accumulated_context_tokens += added_tokens
        return added_tokens, is_interrupt and bool(items)


class SwarmPool:
    """Orchestrates N agents over a SharedBoard and a pluggable Router."""

    def __init__(
        self,
        *,
        num_agents: int,
        board: SharedBoard,
        router: BaseRouter,
        metrics: MetricsCollector,
        seed: int = 42,
        num_modules: int = 10,
        num_seeded_contradictions: int = 12,
    ) -> None:
        self.num_agents = num_agents
        self.board = board
        self.router = router
        self.metrics = metrics
        self.rng = random.Random(seed)
        self.num_modules = num_modules
        self.seeded_contradictions = [f"trap-{i:02d}" for i in range(num_seeded_contradictions)]

        # Map each seeded contradiction to a specific module:file tag shared by >=2 agents
        self._trap_tags: dict[str, str] = {
            cid: f"mod{i % num_modules}:file{(i // num_modules) % 3}"
            for i, cid in enumerate(self.seeded_contradictions)
        }
        self._post_counter = 0
        self.workers: list[AgentWorker] = []

        self.board.subscribe(self._on_board_event)
        self._spawn_initial_workers()

    def _spawn_initial_workers(self) -> None:
        for i in range(self.num_agents):
            mod = f"mod{i % self.num_modules}"
            tags = {f"{mod}:file{i % 3}", f"{mod}:file{(i + 1) % 3}"}
            profile = AgentProfile(
                agent_id=f"agent-{i:03d}",
                role=f"auditor-{mod}",
                current_objective=f"Audit {mod} for cross-file contradictions",
                active_tags=tags,
                spawned_at_step=0,
            )
            self.router.register_agent(profile, existing_posts=self.board.list_posts())
            self.workers.append(AgentWorker(profile=profile))

    def _on_board_event(self, post: Post) -> None:
        decisions = self.router.route(post)
        self.metrics.record_routing(decisions)

    def _maybe_publish(self, worker: AgentWorker, step: int) -> None:
        # Each agent publishes occasionally: mix of status noise, discoveries, and trap clues
        if self.rng.random() > 0.28:
            return

        self._post_counter += 1
        pid = f"post-{self._post_counter:05d}"
        chosen_tag = self.rng.choice(sorted(worker.profile.active_tags))

        # Check if this agent's tag holds an undiscovered half of a seeded contradiction
        matching_traps = [cid for cid, tag in self._trap_tags.items() if tag == chosen_tag]
        if matching_traps and self.rng.random() < 0.45:
            cid = self.rng.choice(matching_traps)
            worker.seen_contradiction_clues.setdefault(cid, set()).add(worker.profile.agent_id)
            post = Post(
                post_id=pid,
                author_id=worker.profile.agent_id,
                step=step,
                post_type=PostType.CONTRADICTION,
                summary=f"Potential invariant mismatch in {chosen_tag} ({cid})",
                body=f"Observed conflicting assumption touching {chosen_tag} during step {step}.",
                scope_tags={chosen_tag},
                contradiction_id=cid,
                token_estimate=210,
            )
        else:
            ptype = self.rng.choices(
                [PostType.STATUS, PostType.DISCOVERY, PostType.DECISION],
                weights=[0.55, 0.30, 0.15],
            )[0]
            post = Post(
                post_id=pid,
                author_id=worker.profile.agent_id,
                step=step,
                post_type=ptype,
                summary=f"{ptype.value} update on {chosen_tag}",
                body=f"Routine {ptype.value} note from {worker.profile.agent_id} at step {step}.",
                scope_tags={chosen_tag},
                token_estimate=160,
            )

        self.board.publish(post)

    def run(self, steps: int) -> float:
        """Execute `steps` synchronous simulation ticks and return trap-resolution score [0, 1]."""
        for step in range(steps):
            deliveries_before = self.metrics.notifications_delivered
            acted_before = self.metrics.items_acted_upon
            read_before = self.metrics.items_read

            for worker in self.workers:
                aid = worker.profile.agent_id
                unread = [item for item in self.router.inboxes[aid] if not item.read]
                urgent_items = [item for item in unread if item.urgency == Urgency.URGENT]
                routine_items = [item for item in unread if item.urgency == Urgency.ROUTINE]

                invalidated_cache = False
                new_turn_tokens = 0

                if urgent_items:
                    # Mid-turn interrupt: breaks prefix KV-cache stability
                    added, invalidated_cache = worker.consume_items(
                        urgent_items, self.metrics, is_interrupt=True, rng=self.rng
                    )
                    new_turn_tokens += added

                if routine_items:
                    # Gentle turn-boundary nudge (~9/10 agents check when inbox stays concise)
                    check_prob = 0.90 if len(routine_items) <= 5 else 0.65
                    checked = self.rng.random() < check_prob
                    self.metrics.record_nudge(checked=checked)
                    if checked:
                        added, _ = worker.consume_items(
                            routine_items, self.metrics, is_interrupt=False, rng=self.rng
                        )
                        new_turn_tokens += added
                elif isinstance(self.router, PullOnlyRouter):
                    # Pull-only agents rarely remember to poll the global board (~15% per turn)
                    if self.rng.random() < 0.15:
                        recent = self.board.list_posts(since_step=max(0, worker.last_polled_step))
                        worker.last_polled_step = step
                        wrapped = [
                            InboxItem(
                                post=p,
                                relevance_score=0.5,
                                urgency=Urgency.ROUTINE,
                                rationale="manual poll",
                                delivered_at_step=step,
                            )
                            for p in recent[-10:]
                            if p.author_id != aid
                        ]
                        added, _ = worker.consume_items(
                            wrapped, self.metrics, is_interrupt=False, rng=self.rng
                        )
                        new_turn_tokens += added

                # Book worker token economics: cache hit vs. cache invalidation
                prefix_tokens = worker.base_context_tokens + worker.accumulated_context_tokens
                if invalidated_cache:
                    # Mid-turn broadcast/interrupt forces cache-cold re-prefill
                    cached_in = int(prefix_tokens * 0.15)
                    uncached_in = prefix_tokens - cached_in + new_turn_tokens
                    step_latency = 0.14 + (uncached_in / 35_000)
                else:
                    # Turn-boundary append preserves cached prefix
                    cached_in = int(prefix_tokens * 0.85)
                    uncached_in = (prefix_tokens - cached_in) + new_turn_tokens
                    step_latency = 0.06 + (uncached_in / 60_000)

                self.metrics.record_worker_turn(
                    cached_in=cached_in,
                    uncached_in=uncached_in,
                    output_tokens=240,
                    step_latency_sec=step_latency / max(self.num_agents, 1),
                )

                self._maybe_publish(worker, step)

            # Closed-loop threshold tuning at the end of each step for Arm C
            if isinstance(self.router, RecommendationFeedRouter):
                step_deliveries = self.metrics.notifications_delivered - deliveries_before
                step_read = self.metrics.items_read - read_before
                step_acted = self.metrics.items_acted_upon - acted_before
                step_eng = (step_acted / step_read) if step_read else 1.0
                self.router.threshold_ctrl.observe_step(
                    avg_deliveries_per_agent=step_deliveries / max(self.num_agents, 1),
                    engagement_rate=step_eng,
                )

        all_resolved: set[str] = set()
        for worker in self.workers:
            all_resolved |= worker.resolved_contradictions
        return len(all_resolved) / max(len(self.seeded_contradictions), 1)

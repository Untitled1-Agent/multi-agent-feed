"""Iso-dollar telemetry, cache accounting, notification tracking, and JSONL export."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import RoutingDecision, TokenPricing


@dataclass
class RunSummary:
    arm: str
    num_agents: int
    steps: int
    seed: int
    task_score: float
    worker_tokens_uncached: int
    worker_tokens_cached: int
    worker_tokens_output: int
    router_tokens_in: int
    router_tokens_out: int
    cache_hit_rate: float
    worker_usd: float
    router_usd: float
    total_usd: float
    notifications_total: int
    notifications_per_agent: float
    router_drop_rate: float
    nudge_check_rate: float
    engagement_rate: float
    sim_latency_sec: float


class MetricsCollector:
    """Tracks full economics (including router + cache misses) and feed health."""

    def __init__(self, pricing: TokenPricing | None = None) -> None:
        self.pricing = pricing or TokenPricing()
        self.worker_uncached_in: int = 0
        self.worker_cached_in: int = 0
        self.worker_out: int = 0
        self.router_in: int = 0
        self.router_out: int = 0
        self.notifications_delivered: int = 0
        self.routing_evaluations: int = 0
        self.routing_dropped: int = 0
        self.nudges_sent: int = 0
        self.nudges_checked: int = 0
        self.items_read: int = 0
        self.items_acted_upon: int = 0
        self.sim_latency_sec: float = 0.0

    def record_worker_turn(
        self,
        *,
        cached_in: int,
        uncached_in: int,
        output_tokens: int,
        step_latency_sec: float,
    ) -> None:
        self.worker_cached_in += cached_in
        self.worker_uncached_in += uncached_in
        self.worker_out += output_tokens
        self.sim_latency_sec += step_latency_sec

    def record_routing(self, decisions: list[RoutingDecision]) -> None:
        for d in decisions:
            self.routing_evaluations += 1
            self.router_in += d.router_input_tokens
            self.router_out += d.router_output_tokens
            if d.delivered:
                self.notifications_delivered += 1
            else:
                self.routing_dropped += 1

    def record_nudge(self, *, checked: bool) -> None:
        self.nudges_sent += 1
        if checked:
            self.nudges_checked += 1

    def record_item_consumption(self, *, acted_upon: bool) -> None:
        self.items_read += 1
        if acted_upon:
            self.items_acted_upon += 1

    def summarize(
        self,
        *,
        arm: str,
        num_agents: int,
        steps: int,
        seed: int,
        task_score: float,
    ) -> RunSummary:
        total_in = self.worker_cached_in + self.worker_uncached_in
        cache_hit_rate = (self.worker_cached_in / total_in) if total_in else 0.0

        p = self.pricing
        worker_usd = (
            (self.worker_uncached_in / 1_000_000) * p.worker_uncached_in_per_m
            + (self.worker_cached_in / 1_000_000) * p.worker_cached_in_per_m
            + (self.worker_out / 1_000_000) * p.worker_out_per_m
        )
        router_usd = (
            (self.router_in / 1_000_000) * p.router_in_per_m
            + (self.router_out / 1_000_000) * p.router_out_per_m
        )
        drop_rate = (
            self.routing_dropped / self.routing_evaluations if self.routing_evaluations else 0.0
        )
        nudge_check_rate = (self.nudges_checked / self.nudges_sent) if self.nudges_sent else 0.0
        engagement_rate = (self.items_acted_upon / self.items_read) if self.items_read else 0.0

        return RunSummary(
            arm=arm,
            num_agents=num_agents,
            steps=steps,
            seed=seed,
            task_score=round(task_score, 4),
            worker_tokens_uncached=self.worker_uncached_in,
            worker_tokens_cached=self.worker_cached_in,
            worker_tokens_output=self.worker_out,
            router_tokens_in=self.router_in,
            router_tokens_out=self.router_out,
            cache_hit_rate=round(cache_hit_rate, 4),
            worker_usd=round(worker_usd, 4),
            router_usd=round(router_usd, 4),
            total_usd=round(worker_usd + router_usd, 4),
            notifications_total=self.notifications_delivered,
            notifications_per_agent=round(self.notifications_delivered / max(num_agents, 1), 2),
            router_drop_rate=round(drop_rate, 4),
            nudge_check_rate=round(nudge_check_rate, 4),
            engagement_rate=round(engagement_rate, 4),
            sim_latency_sec=round(self.sim_latency_sec, 2),
        )


def append_jsonl(path: Path, summary: RunSummary) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(summary)) + "\n")

"""CLI runner comparing Arm A (pull_only), Arm B (broadcast_push), and Arm C (recommendation_feed)."""

from __future__ import annotations

import argparse
from pathlib import Path

from .board import SharedBoard
from .metrics import MetricsCollector, RunSummary, append_jsonl
from .pool import SwarmPool
from .routers import (
    BaseRouter,
    BroadcastPushRouter,
    PullOnlyRouter,
    RecommendationFeedRouter,
)


def make_router(arm: str) -> BaseRouter:
    if arm == "pull_only":
        return PullOnlyRouter()
    if arm == "broadcast_push":
        return BroadcastPushRouter()
    if arm == "recommendation_feed":
        return RecommendationFeedRouter()
    raise ValueError(f"Unknown arm: {arm}")


def run_once(*, arm: str, num_agents: int, steps: int, seed: int) -> RunSummary:
    board = SharedBoard()
    router = make_router(arm)
    metrics = MetricsCollector()
    pool = SwarmPool(
        num_agents=num_agents,
        board=board,
        router=router,
        metrics=metrics,
        seed=seed,
    )
    score = pool.run(steps=steps)
    return metrics.summarize(
        arm=arm,
        num_agents=num_agents,
        steps=steps,
        seed=seed,
        task_score=score,
    )


def format_table(rows: list[RunSummary]) -> str:
    header = (
        "| N | Arm | Score | Total USD (Router) | Cache Hit | Notif/Agent | Drop Rate | Eng Rate |"
    )
    sep = "|---:|:---|---:|---:|---:|---:|---:|---:|"
    lines = [header, sep]
    for r in rows:
        lines.append(
            f"| {r.num_agents} | {r.arm} | {r.task_score:.2f} | "
            f"${r.total_usd:.2f} (${r.router_usd:.2f}) | "
            f"{r.cache_hit_rate * 100:.1f}% | {r.notifications_per_agent:.1f} | "
            f"{r.router_drop_rate * 100:.1f}% | {r.engagement_rate * 100:.1f}% |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Dry-run simulator comparing Pull-Only, Broadcast Push, and Recommendation Feed."
    )
    parser.add_argument(
        "--agents",
        default="15,50,100",
        help="Comma-separated swarm sizes to sweep (default: 15,50,100)",
    )
    parser.add_argument("--steps", type=int, default=12, help="Simulation steps per run")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to append JSONL run summaries",
    )
    args = parser.parse_args()

    sizes = [int(x.strip()) for x in args.agents.split(",") if x.strip()]
    arms = ["pull_only", "broadcast_push", "recommendation_feed"]

    results: list[RunSummary] = []
    for n in sizes:
        for arm in arms:
            summary = run_once(arm=arm, num_agents=n, steps=args.steps, seed=args.seed)
            results.append(summary)
            if args.output is not None:
                append_jsonl(args.output, summary)

    print(format_table(results))


if __name__ == "__main__":
    main()

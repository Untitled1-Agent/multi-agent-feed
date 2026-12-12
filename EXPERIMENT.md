# Experiment Harness (`src/multiagentfeed/`)

This directory contains a minimal, dependency-free harness skeleton for comparing the three swarm communication arms under unified telemetry:

- **Arm A (`pull_only`):** Global board, no notifications; workers must explicitly poll.
- **Arm B (`broadcast_push`):** Global board, every new/edited post pushed immediately to all other workers (causes context bloat + mid-turn KV-cache invalidation).
- **Arm C (`recommendation_feed`):** Global board + asynchronous relevance classifier + per-agent personal inboxes + turn-boundary batched nudges + `@mention`/reply urgency bypass + new-worker cold-start catch-up + self-tuning drop threshold by swarm size $N$.

---

## Architecture Overview

```
src/multiagentfeed/
├── models.py    # Post, AgentProfile, InboxItem, Urgency, RoutingDecision, TokenPricing
├── board.py     # SharedBoard (single global feed, no private DMs, create/edit hooks)
├── routers.py   # PullOnlyRouter, BroadcastPushRouter, RecommendationFeedRouter + SelfTuningThreshold
├── pool.py      # AgentWorker, SwarmPool (turn-boundary nudge vs mid-turn interrupt + cache model)
├── metrics.py   # MetricsCollector (worker/router tokens, cache-adjusted USD, engagement, JSONL dump)
└── runner.py    # CLI runner (dry-run simulation out of the box; swap in real LLM adapters)
```

---

## Running the Dry-Run Simulator

No API keys or third-party packages are required to test the harness end-to-end:

```bash
PYTHONPATH=src python3 -m multiagentfeed.runner --agents 15,50,100 --steps 12 --seed 42
```

Optional JSONL export:

```bash
PYTHONPATH=src python3 -m multiagentfeed.runner \
  --agents 15,50,100 \
  --steps 12 \
  --seed 42 \
  --output runs/dryrun.jsonl
```

The dry-run uses a synthetic cross-file contradiction workload (`SyntheticBackend`) to verify:
1. $O(N^2)$ notification and uncached-token explosion under Arm B (`broadcast_push`).
2. Idea-basin / low cross-file recall under Arm A (`pull_only`).
3. Bounded inbox traffic, high KV-cache hit rate, and self-tuning drop rate (~15% at $N=15$ rising to >60% at $N=100$) under Arm C (`recommendation_feed`).

---

## Wiring Real LLM Providers

To run live API benchmarks (see [`docs/experiments.md`](docs/experiments.md)), implement two small protocols:

1. **Worker backend (`WorkerBackend` in `pool.py`):**
   Replace `SyntheticBackend` with an adapter calling Anthropic / OpenAI / local vLLM with explicit prompt-caching headers (`cache_control` / cached-token usage reporting). Record `cached_input_tokens`, `uncached_input_tokens`, and `output_tokens` directly from API responses.
2. **Relevance classifier (`RelevanceScorer` in `routers.py`):**
   Replace `HeuristicRelevanceScorer` with a fast, cheap classifier (e.g., Haiku / Flash / mini / Jev-style classifier) scoring `(post, agent_profile) -> (score: float, rationale: str, is_urgent: bool)` and returning exact router input/output token counts so `MetricsCollector` books router USD into `total_usd`.

### Minimal Provider Adapter Sketch

```python
from multiagentfeed.models import AgentProfile, Post
from multiagentfeed.routers import ScoreResult

class FastLLMRelevanceScorer:
    """Drop-in replacement for HeuristicRelevanceScorer using a fast classifier model."""

    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def score(self, post: Post, profile: AgentProfile) -> ScoreResult:
        # Prompt asks for strict JSON: {"score": 0.0-1.0, "urgent": bool, "rationale": str}
        # Book exact prompt/completion tokens into ScoreResult so router USD is tracked.
        raise NotImplementedError("Plug in your provider SDK call here.")
```

---

## Logging Contract

Every completed run produces one `RunSummary` record (printed to stdout and optionally written to JSONL):

```json
{
  "arm": "recommendation_feed",
  "num_agents": 50,
  "steps": 12,
  "seed": 42,
  "task_score": 0.917,
  "worker_tokens_uncached": 148200,
  "worker_tokens_cached": 612400,
  "router_tokens": 94100,
  "cache_hit_rate": 0.805,
  "worker_usd": 0.92,
  "router_usd": 0.04,
  "total_usd": 0.96,
  "notifications_per_agent": 4.2,
  "router_drop_rate": 0.48,
  "nudge_check_rate": 0.89,
  "engagement_rate": 0.84,
  "sim_latency_sec": 31.4
}
```

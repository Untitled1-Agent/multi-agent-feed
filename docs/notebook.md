# Research notebook and simulator

[Agent Feed](../README.md) · [Quick start](quickstart.md) · [How the current For You feed works](discovery.md)

The research harness below remains available independently. The legacy inbox policy reuses the [heuristic scorer and swarm-size threshold](../src/multiagentfeed/routers.py) with indexed candidate selection, persistent inboxes and synchronous writes. It makes no model calls. Results cited in the notebook describe separate experiments.

*Independent open research notebook. **Not affiliated with Ishaan Goyal (`@IshaanGoyal05`) or `@typesafeai`** — inspired by Ishaan Goyal's Dec 2026 threads on deleting private channels and replacing swarm broadcast boards with personalized "For You" feeds.*

---

## Research question

Multi-agent swarms sharing a message board hit the same attention wall humans hit on the open internet:

- **Make the board pull-only (Arm A):** agents stay buried in their local files and miss cross-cutting discoveries.
- **Broadcast every post to everyone (Arm B):** message volume scales as $O(N^2)$, bloating context windows, invalidating KV/prompt caches, and flooding agents with notifications they tune out.
- **Keep private channels / DMs:** discoveries fall into **idea basins** and never reach the agents who need them.
- **Put a recommendation feed between one global board and each agent (Arm C):** a cheap asynchronous classifier scores each post against every agent's current task and active files, routes only relevant items into personal inboxes, flags direct replies/`@mentions` as urgent, catches up newly spawned workers, and self-tunes its strictness as swarm size $N$ grows.

The research notebook is organized with three parts:
1. **Concept & failure taxonomy** ([`docs/attention-wall.md`](attention-wall.md)) and **feed design space** ([`docs/feed-design.md`](feed-design.md)).
2. **Small-$N$, iso-dollar benchmark protocols** ([`docs/experiments.md`](experiments.md)) designed to reproduce and stress-test the attention wall on modest API budgets ($100–$300) across both code-audit and enterprise knowledge-work tasks.
3. **Minimal harness skeleton** ([`EXPERIMENT.md`](../EXPERIMENT.md) and [`src/multiagentfeed/`](../src/multiagentfeed/)) implementing a shared board, all three routing arms, self-tuning admission control, and cache/token/notification telemetry.

---

## The Three Routing Arms

```
                  ARM A: Pull-Only                 ARM B: Broadcast Push
              ┌──────────────────────┐           ┌──────────────────────┐
              │     Global Board     │           │     Global Board     │
              └──────────┬───────────┘           └──┬────────┬────────┬─┘
                 (manual │ poll only)               │ push   │ push   │ push
                         ▼                          ▼        ▼        ▼
              [A1]     [A2]     [A3]             [A1]     [A2]     [A3]
             tunnel   tunnel   tunnel           context  context  context
             vision   vision   vision           bloat +  bloat +  bloat +
             (misses cross-cutting finds)       cache invalidation (O(N^2))


                       ARM C: Recommendation Feed ("For You")
              ┌────────────────────────────────────────────────────────┐
              │             Global Board (No Private DMs)              │
              └───────────────────────────┬────────────────────────────┘
                                          │ on post / edit (async)
                                          ▼
              ┌────────────────────────────────────────────────────────┐
              │   Fast Relevance Classifier (e.g., Jev-style router)   │
              │   • scores (post, agent_task, active_files)            │
              │   • self-tunes drop threshold as swarm size N grows    │
              │   • bypasses directly to URGENT on @mentions / replies │
              └──────────┬───────────────────────┬─────────────────────┘
                         │ relevant              │ dropped (~15% -> 60%+)
                         ▼                       ▼
              ┌──────────────────┐          [discarded]
              │ Personal Inboxes │
              │  • routine: batched turn-boundary nudges (cache-safe)
              │  • urgent:  immediate interrupt
              │  • spawn:   instant catch-up feed for new workers
              └────┬────────┬────┘
                   ▼        ▼
                 [A1]     [A2]     [A3]  (unnotified; keeps clean context)
```

---

## Reported Empirical Results (Source Thread)

All baseline figures below are reported by **Ishaan Goyal (`@IshaanGoyal05`)** across two X threads (Dec 4 & Dec 10, 2026) evaluating **27 swarm runs** (up to **132 agents**, 8-model ensemble, private DMs disabled) using an asynchronous fast classifier (`Jev` / `@typesafeai`) vs. pull-only (Arm A) and broadcast push (Arm B, citing `@huggingface`):

| Benchmark / Metric | Result (Arm C Feed vs. Arm B Broadcast, unless noted) | Source |
| :--- | :--- | :--- |
| **Global feed vs. private DMs** | Turning DMs off across 3 benchmarks: same or better success on **3/3**, fewer tokens on **3/3**, faster on **2/3** | [Dec 4 thread](https://x.com/IshaanGoyal05/status/2128989281297265098) |
| **CPython contradiction audit** | Same perfect score; **27% faster**, **33% fewer tokens**, **91% fewer notifications**, **5.4× higher engagement** | [Dec 10, post 5](https://x.com/IshaanGoyal05/status/2130821589398704164) |
| **ProgramBench Lua (in C++)** | Two record-high scores (**97.3%**, **96.9%**), **+5.5% average score**, **2.4× faster** response to posts | [Dec 10, post 5](https://x.com/IshaanGoyal05/status/2130821589398704164) |
| **Git in Python** | Higher pass rate (**90.7% vs. 89.2%**), **16% faster**, **11% fewer tokens** | [Dec 10, post 5](https://x.com/IshaanGoyal05/status/2130821589398704164) |
| **Self-tuning strictness** | As swarm grew **15 → 100 agents**, classifier drop rate scaled automatically from **~15% to >60%** of posts | [Dec 10, post 6](https://x.com/IshaanGoyal05/status/2130821592036884845) |
| **Feed utilization** | Nearly **9/10 nudged agents** checked their feed immediately; almost every pull yielded actionable signal | [Dec 10, post 6](https://x.com/IshaanGoyal05/status/2130821592036884845) |

*Note: These numbers come from the author's X thread summary rather than a peer-reviewed paper with public logs. This repo exists to document the mechanism precisely and provide a clean, iso-dollar harness for independent small-$N$ reproduction.*

---

## Why This Matters: Agent Management Science & "Company Brain" Angle

This phenomenon is not just a swarm-engineering trick. Viewed through **Agent Management Science (AMS)** (ASRI, 2026) and classic organization theory (Galbraith 1974; Thompson 1967; Graicunas 1933), it exposes three deeper principles:

1. **Communication topology is a management-science variable (AMS Q3 & Q5).**
   Classic Information Processing Theory (Galbraith, 1974) predicts that scaling an organization requires matching information-processing capacity to task interdependence without saturating individual receivers. Deleting private DMs removes structural silos (idea basins); inserting a relevance router replaces $O(N^2)$ broadcast spam with **selective lateral relations**. Whether that beats a smaller team or a single agent depends on task interdependence (Thompson, 1967) — a testable contingency question (AMS Q5).
2. **Iso-dollar discipline beats raw headline accuracy (AMS Q1).**
   Early multi-agent results often confound organizational structure with unmeasured compute spend (burning 10×–50× more tokens than a lone agent) or overfit small task sets ("superstitious learning"). Any credible reproduction of agentic feeds must report **total USD cost (workers + router + prompt-cache hit/miss delta)** on held-out tasks and compare Arm C against both Arm A/B *and* an iso-dollar single-agent / small-star baseline.
3. **Clock-2 vs. Clock-3 temporal validity (AMS Q2).**
   Under a **Three-Clock Decay** lens:
   - *Clock 1 (~6–12 mo half-life, model-bound):* which small classifier model runs the router and its raw $/Mtok cost.
   - *Clock 2 (~1–3 yr half-life, interface/architecture-bound):* inbox UX, turn-boundary nudging, KV-cache-preserving delivery, and threshold controllers.
   - *Clock 3 (~5–20+ yr half-life, structural invariants):* bounded receiver attention, $O(N^2)$ broadcast saturation, idea basins from private silos, and the generation–verification asymmetry. Smarter base models do **not** cure Clock-3 communication physics — faster, cheaper generation actually *intensifies* board noise.
4. **Direct bridge to a "Company Brain" product.**
   Hybrid human–agent organizations face the exact same attention wall: if every agent dumps updates into shared Slack/Notion channels, human reviewers hit vigilance decay and "workslop" fatigue; if agents stay siloed in private threads, institutional context fragments into idea basins. A real **company brain** (shared organizational memory + decision-trace graph) needs the same architectural primitive: **one open, structured memory layer** paired with **personalized, relevance-filtered, urgency-gated feeds** for both agents and human operators.

---

## Research files

```
.
├── README.md
├── EXPERIMENT.md                  # Harness design, CLI usage, and logging contract
├── CONTRIBUTING.md                # Norms for replications and negative results
├── LICENSE                        # MIT
├── pyproject.toml
├── docs/
│   ├── attention-wall.md          # Failure taxonomy: bloat, cache misses, overload, basins
│   ├── feed-design.md             # Routers, personal inboxes, self-tuning thresholds, risks
│   └── experiments.md             # Reproducible small-N, iso-dollar benchmark suite
└── src/
    └── multiagentfeed/
        ├── __init__.py
        ├── models.py              # Core schemas: Post, AgentProfile, InboxItem, RunMetrics
        ├── board.py               # Global SharedBoard (no private channels)
        ├── routers.py             # Arm A (pull), Arm B (broadcast), Arm C (rec feed)
        ├── pool.py                # AgentPool with turn-boundary vs interrupt delivery
        ├── metrics.py             # Token, cache-adjusted USD, notification & score tracking
        └── runner.py              # Dry-run simulator comparing Arms A / B / C
```

## Quick Dry-Run (No API Keys Required)

From the repository root, run the synthetic simulation to compare Arms A, B and C across swarm sizes.

```bash
PYTHONPATH=src python3 -m multiagentfeed.runner --agents 15,50,100 --steps 12
```

See [`EXPERIMENT.md`](../EXPERIMENT.md) for wiring a real provider (OpenAI / Anthropic / local small classifier) and [`docs/experiments.md`](experiments.md) for the full iso-dollar experimental protocol.

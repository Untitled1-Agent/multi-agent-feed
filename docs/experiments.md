# Small-N, Iso-Dollar Benchmark Suite

Ishaan Goyal's Dec 2026 results span **27 swarm runs** up to **132 agents** with an 8-model ensemble — valuable proof of concept, but expensive to reproduce on an independent lab or founder API budget.

This document defines a **reproducible small-$N$ benchmark suite** ($N \in \{4, 8, 16, 32\}$ agents, total compute ~$150–$350) hardened with **Agent Management Science (AMS)** methodological controls:
1. **Strict iso-dollar accounting** (comparing arms at matched USD budgets, *including* relevance-router tokens and prompt-cache hit/miss pricing).
2. **Dev vs. held-out split** (guarding against AMS Finding 3 *superstitious learning*, where 78% of tuned configs fail to replicate on re-evaluation).
3. **Objective ground-truth traps** (seeded contradictions and constraint violations so scoring does not rely purely on LLM-as-judge vibes).
4. **Multi-seed replication** ($r \ge 3$ seeds per `(task, arm)` cell) reporting both mean and **P10 tail reliability**.

---

## 1. Experimental Arms

Every benchmark compares **four** arms (extending the original three with a mandatory single-agent / small-star iso-dollar baseline):

| Arm | Description | Controls For |
| :--- | :--- | :--- |
| **Arm 0 (Iso-Dollar Baseline)** | Single agent (or 1 Lead + 2 read-only workers) given the **same total USD budget** as the swarm via extended reasoning / multi-pass audits | Tests whether a swarm is justified at all on the workload (AMS Q1 / Kim et al. 2025) |
| **Arm A (Pull-Only)** | $N$ agents sharing one global board (no private DMs); agents must explicitly call `read_board()` | Baseline without push noise; tests idea-basin / tunnel-vision penalty |
| **Arm B (Broadcast Push)** | $N$ agents sharing one global board; every new/edited post is pushed into all $(N-1)$ other agents' contexts | Tests the attention wall: context bloat, cache invalidation, alert fatigue |
| **Arm C (Recommendation Feed)** | $N$ agents + global board + async fast classifier (e.g., Haiku/Flash/mini-tier router) + personal inboxes + turn-boundary nudges + urgency bypass + self-tuning threshold | Tests whether selective routing dominates Arms A & B on the Quality-vs-USD Pareto frontier |

*(Optional Arm B-DM ablation: re-enable private sub-team channels on Benchmark 1 to independently reproduce the Dec 4 "idea basin" result.)*

---

## 2. Benchmark Tasks

### Benchmark 1: Code & Spec Contradiction Audit (CPython-Audit Style)
- **Domain:** Software / technical documentation (analogous to `@IshaanGoyal05`'s CPython audit, scaled down to run cheaply).
- **Corpus:** A frozen 24–40 file open-source Python/TypeScript subsystem + its Markdown docs/RFCs, augmented with **12 seeded cross-file contradictions** (e.g., docstring claims thread-safety while module mutates a global cache; CLI flag default in `config.py` contradicts `README.md`; deprecation notice in file A breaks invariant assumed in file B).
- **Task:** Swarm agents are assigned overlapping file slices and asked to produce a unified, verified contradiction report with exact `(file_a:line, file_b:line, contradiction_type, minimal_fix)` tuples.
- **Why it stresses routing:** Individual agents only inspect their local slice. Catching cross-file contradictions requires *relevant* partial observations from other slices without reading every unrelated status update.
- **Split:** 1 dev repo (for harness & threshold sanity checks) + **3 strictly held-out repos** × 3 seeds.
- **Objective metric:** Exact precision, recall, and F1 against the 12 seeded contradictions + verified zero false-positive hallucinated lines.

### Benchmark 2: Enterprise B2B Offer / Strategy Report Audit (Business Knowledge Work)
- **Domain:** Ambiguous B2B knowledge work (fills the domain gap left untouched by STEM-only MAS benchmarks; directly tests the "company brain" use case).
- **Corpus:** Frozen 20-document deal room (client RFP, 2024 vs. 2026 price sheets, buried margin-floor memo, legal SLA addendum, security questionnaire, regional compliance exception, prior customer case studies) containing **8 seeded cross-document traps** (e.g., Doc 3's pricing discount violates Doc 14's margin floor; Doc 7's data-residency requirement invalidates Doc 18's default cloud region).
- **Task:** Specialist agents audit document clusters and post findings to the global board; a single designated synthesizer compiles the final commercial offer / executive memo (preserving Cognition's *read-parallel / write-serial* invariant).
- **Why it stresses routing:** Directly tests **Thompson's hybrid interdependence** (pooled discovery → reciprocal constraint checking) under ambiguous prose where simple filename matching fails and semantic relevance routing is genuinely needed.
- **Split:** 2 dev deal rooms + **6 held-out deal rooms** × 3 seeds.
- **Objective metric:** Seeded trap-catch rate (%), deterministic pricing/margin arithmetic check, constraint violation count, plus blinded cross-model rubric score calibrated against human grading on a 20% sample (reporting Cohen's $\kappa$).

### Benchmark 3: Scale Sweep & Delivery-Timing Ablation ($N \in \{4, 8, 16, 32\}$)
- **Goal:** Map the exact **phase transition** where the attention wall appears and isolate *filtering* from *cache-safe delivery*.
- **Factors:**
  1. Swarm size $N \in \{4, 8, 16, 32\}$ on a fixed 32-document cross-reference task (each agent reads $32/N$ docs).
  2. **Arm C-Immediate vs. Arm C-Batched:** Deliver the exact same filtered posts immediately mid-turn vs. batched at turn boundaries — isolating **KV-cache invalidation** from **token volume**.
  3. **Static vs. Self-Tuning $\tau(N)$:** Compare a fixed threshold tuned at $N=4$ against an adaptive controller as $N$ scales to $32$.

---

## 3. Mandatory Metrics & Logging Contract

Every run writes a structured JSONL trace (`runs/<exp_id>/<task>_<arm>_seed<r>.jsonl`) capturing:

| Category | Metric | Notes |
| :--- | :--- | :--- |
| **Quality** | `task_score` / `trap_recall` / `precision` | Deterministic checks first; blinded rubric second |
| **Reliability** | `p10_score`, `std_across_seeds` | Enterprise readiness requires tail stability |
| **Total Economics** | `worker_usd`, `router_usd`, `total_usd` | **Must** include router costs and cache pricing |
| **Cache Physics** | `cached_input_tokens`, `uncached_input_tokens`, `cache_hit_rate` | Directly tests the KV-cache invalidation hypothesis |
| **Latency** | `wall_clock_sec`, `median_post_response_sec` | Time from post creation to first acting agent |
| **Attention / Feed** | `notifications_per_agent`, `router_drop_rate`, `nudge_check_rate`, `actionable_pull_rate` | Reproduces the 91% notification cut, 15%→60% drop curve, and 9/10 check rate |
| **Temporal Metadata** | `worker_model_id`, `router_model_id`, `run_date_utc` | Clock-1 reproducibility tag |

---

## 4. Estimated API Budget (Small-N Suite)

Assuming frontier mid-tier workers (e.g., Sonnet / GPT-class ~$3/$15 per Mtok with prompt caching) and a fast classifier router (Haiku / Flash / mini-class ~$0.25–$0.80 per Mtok):

| Experiment | Scope | Estimated Cost |
| :--- | :--- | :---: |
| **Benchmark 1 (Code Audit)** | 3 held-out repos × 4 arms × 3 seeds ($N=12$) | ~$90–$140 |
| **Benchmark 2 (B2B Offer/Report)** | 6 held-out cases × 4 arms × 3 seeds ($N=8$) | ~$80–$120 |
| **Benchmark 3 (Scale Sweep + Cache Ablation)** | 1 held-out corpus × 4 sizes × 4 variants × 2 seeds | ~$60–$90 |
| **Total full suite** | Reproducible by an independent researcher in 2–4 days | **~$230–$350** |

---

## 5. Pre-Registered Falsification Criteria

To prevent post-hoc storytelling, record these falsification checks before looking at held-out results:
- **F1 (Attention-Wall Threshold):** If Arm B (Broadcast) beats or matches Arm C (Feed) in total cache-adjusted USD *and* task score at $N \le 16$, conclude that recommendation feeds are premature overhead for small teams and specify the minimum $N$ where Arm C breaks even.
- **F2 (Iso-Dollar Swarm Justification):** If Arm 0 (Iso-Dollar Single Agent / Small Star) dominates all three swarm arms (A/B/C) on the Quality-vs-USD Pareto frontier for Benchmark 2, report that plainly — confirming Kim et al. (2025) and constraining when swarms should be deployed at all.
- **F3 (Cache Attribution):** If Arm C-Immediate (mid-turn injection) loses most of Arm C-Batched's cost/latency advantage while keeping the same filtered post set, attribute the primary efficiency gain to **turn-boundary KV-cache preservation** rather than token count alone.

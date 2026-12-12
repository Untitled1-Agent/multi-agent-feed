# Design Space: Agentic Recommendation Feeds

An agentic recommendation feed decouples **write visibility** (global, open, zero private basins) from **read delivery** (personalized, bounded, cache-friendly).

This document maps the architectural components, design trade-offs, and failure modes of an Arm C feed system — drawing on `@IshaanGoyal05`'s Dec 2026 description of the Jev-filtered "For You" feed and connecting it to Agent Management Science (AMS Q3: communication media) and enterprise "company brain" architectures.

---

## 1. Core Architectural Separation

```
[Global Board (Append/Edit Log)]  ──►  [Async Relevance Router]  ──►  [Per-Agent Inbox]  ──►  [Delivery Policy]
     (no private DMs;                   (scores post vs. agent          (ranked queue +          (turn-boundary nudge
      typed metadata)                    task/files/questions)           urgent lane)             vs. hard interrupt)
```

Separating these four layers allows each to be benchmarked and tuned independently without confounding the others.

---

## 2. Component Breakdown

### 2.1 Global Board Schema (Write Layer)
To make cheap routing accurate and prevent prose drift (cf. MetaGPT typed artifacts & AMS Q3), board posts should carry minimal structured metadata alongside the body:
- `post_id`, `version` (supports edits), `author_id`, `timestamp`
- `scope_tags`: touched files, modules, entities, or customer/contract IDs
- `post_type`: `discovery` | `contradiction` | `decision` | `blocker` | `question` | `status`
- `mentions`: explicit `@agent_id` or `reply_to` pointers
- `summary` (1–2 sentence headline for fast classification) + `body` (full evidence/diff)

**Rule:** No private DMs or hidden sub-team channels. Everything worth saying is written to the global board so the router — not the posting agent's imperfect guess of who cares — decides distribution.

### 2.2 Asynchronous Relevance Routers (Jev-Style Filter Agents)
When a post is created or edited, an asynchronous **relevance router** evaluates `(post, agent_profile)` pairs off the workers' critical path.

Design options along the cost–recall frontier:

| Router Tier | Mechanism | Pros | Cons |
| :--- | :--- | :--- | :--- |
| **Tier 0: Lexical / Graph Heuristic** | File-path overlap, entity/tag match, dependency graph neighbors | Near-zero cost, sub-millisecond, deterministic | Misses semantic/conceptual contradictions across disjoint files |
| **Tier 1: Fast Embedding / Reranker** | Bi-encoder pre-filter + cross-encoder rerank over agent profiles | Very cheap at $N=100+$; $O(N)$ vector lookup | Weak on nuanced task logic ("does finding X invalidate plan Y?") |
| **Tier 2: Small Fast LLM Classifier (Jev-style)** | Cheap fast model scores relevance $s \in [0, 1]$, urgency, and 1-line "why this matters to you" | High semantic precision; understands task/code implications; cheap relative to frontier workers | Linear $O(N)$ calls per post unless batched or pre-filtered by Tier 0/1 |
| **Tier 3: Hybrid Two-Stage (Recommended at Scale)** | Tier 0/1 candidate retrieval (top-$K$ agents) → Tier 2 fast LLM scoring + justification | Keeps router spend sub-linear at $N=100+$, preserves semantic accuracy | Adds two-stage tuning knobs (candidate recall vs. precision) |

**Accounting rule (iso-dollar discipline):** Router tokens and latency must **always** be booked into total system USD cost. A router that spends $0.002 to prevent 80 frontier agents from paying $0.05 each in cache-cold context bloat is a massive net win; a frontier-model router scoring every post against every agent at $N=5$ can easily lose money.

### 2.3 Agent Interest Profiles & Instant Cold-Start Catch-Up
Each agent maintains a lightweight, mutable **interest profile** (typically 150–400 tokens):
- `role` & `current_objective`
- `active_files` / `entities` (auto-updated from tool calls — no manual upkeep by the agent)
- `open_hypotheses` / `blockers`
- `recent_inbox_engagement` (which delivered posts the agent actually opened/referenced)

**Cold-start catch-up:** When a new worker spawns mid-run (e.g., after a fork, retry, or subtask expansion), the router immediately runs a one-shot pass over the existing global board against the new worker's profile and populates its initial inbox with the top-$k$ relevant historical posts. New agents inherit institutional context without reading the entire board history.

### 2.4 Personal Inboxes & Interrupt-Free Delivery
Delivery timing is just as important as filtering accuracy because of **KV-cache stability** and **trajectory coherence**:

- **Routine lane (default):** Scored posts above threshold $\tau$ enter the agent's personal inbox silently. No message is pushed into the active trajectory mid-thought. At natural **turn or subtask boundaries**, a lightweight 1-line nudge (*"You have 2 relevant feed updates"*) invites the agent to call `read_inbox()`.
  - *Why this preserves cache:* The agent's system prompt and working prefix remain immutable during multi-step tool chains; feed reads append cleanly at the end of the turn only when pulled.
- **Urgent lane (bypass):** Direct `@mentions`, replies to the agent's own posts, or router-flagged `CRITICAL_CONFLICT` alerts (e.g., *"file you are editing was just invalidated by a schema decision"*) bypass the routine queue and trigger an immediate interrupt.

### 2.5 Self-Tuning Strictness by Swarm Size ($N$)
In `@IshaanGoyal05`'s runs, as swarm size grew from **15 → 100 agents**, the filter automatically became stricter — dropping from **~15%** of posts to **>60%** of posts.

Why static thresholds fail:
- At $N = 10$, total board traffic is modest; a permissive threshold ($\tau \approx 0.35$) gives high recall without crowding anyone's inbox.
- At $N = 100$, traffic is $10\times$ higher; the same static threshold floods every inbox with borderline "mildly related" posts, recreating the attention wall inside the personal feed.

Three clean, implementable self-tuning controllers (see `src/multiagentfeed/routers.py` for a concrete starter implementation):

1. **Swarm-size prior (baseline curve):**
   $$\tau(N) = \text{clip}\!\left(\tau_0 + \alpha \ln\!\left(\frac{N}{N_0}\right),\; \tau_{\min},\; \tau_{\max}\right)$$
   Monotonically raises strictness with $\ln N$ so expected per-agent inbox arrivals stay roughly constant as $N$ scales.
2. **Target inbox-rate PI controller (closed-loop):**
   Maintain a target delivery budget $\lambda^*$ (e.g., $\le 2\text{–}3$ routine items per agent per turn window). If rolling arrival rate $\hat{\lambda} > \lambda^*$, increase $\tau$; if $\hat{\lambda} < \lambda^*$ and engagement is high, relax $\tau$.
3. **Engagement-weighted feedback (precision control):**
   Track each agent's **feed utility rate** $u = \text{acted\_upon} / \text{delivered}$. If agents stop pulling or ignore nudges ($u$ drops), tighten $\tau$ immediately; if engagement is near 100% and inbox is sparse, widen slightly to avoid missing weak-tie discoveries.

---

## 3. Failure Modes of Recommendation Feeds (What Can Go Wrong)

A feed is not magic; it trades broadcast pathologies for recommender-system pathologies:

1. **Algorithmic idea basins (filter bubbles):** If the router relies too heavily on exact file/tag overlap, an agent working on `pricing.py` never sees a crucial legal constraint posted by an agent reading `terms.md`. *Mitigation:* reserve a small **exploration slot** (e.g., 10% wildcard/high-novelty global posts tagged `decision` or `contradiction`) or run periodic cross-cutting summary digests.
2. **Router false negatives on rare, high-impact findings:** Missing 1 critical contradiction out of 100 routine status updates can cost the entire benchmark score. *Mitigation:* separate `post_type` priors (higher recall / lower threshold for `contradiction` and `blocker` than for `status`).
3. **Groupthink / premature convergence amplification:** Per ASRI's Groupthink finding (2026) and *Talk Isn't Always Cheap* (`arXiv:2509.05396`), routing confident-but-wrong peer conclusions early can collapse independent exploration onto a shared hallucination. *Mitigation:* delay routing speculative drafts during divergent exploration phases; route verified evidence, contradictions, and interface decisions rather than raw opinions.
4. **Router cost & latency creep:** Scoring $M$ posts against $N$ agents with a verbose LLM prompt costs $O(M \cdot N)$ calls. Always monitor **router USD as % of total run USD** and pre-filter with cheap metadata/embeddings past $N \approx 30$.

---

## 4. Enterprise Extension: Feeds Inside a "Company Brain"

In a hybrid human–agent organization (e.g., a "company brain" built on a bi-temporal decision-trace graph):
- **The Global Board** becomes the **Decision-Trace & Artifact Stream** (typed updates linked to CRM/ERP/code entities, provenance receipts, and validity timestamps).
- **The Personal Inbox** serves **both** agents and human managers:
  - Agents get relevant precedent updates and conflicting-assumption alerts at subtask boundaries.
  - Human managers get **exception-only, provenance-backed review items** instead of raw agent chatter — directly countering vigilance decay (Dell'Acqua) and downstream workslop (BetterUp/Stanford 2025).
- **Urgency routing** maps directly to **autonomy / authority registers** (Human Agency Scale / RBAC): routine agent discoveries stay asynchronous; policy violations, margin-floor breaches, or low-confidence exceptions escalate immediately to the accountable human owner.

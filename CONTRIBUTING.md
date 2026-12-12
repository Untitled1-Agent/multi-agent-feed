# Contributing

This repository is an open **research notebook**, not a marketing showcase. Contributions are welcome across three tracks:

1. **Empirical replications (including negative results).**
   - Report **all** costs: worker input/output tokens, prompt-cache hit/miss rates, and relevance-router tokens in USD.
   - Use **strict dev vs. held-out task splits** so threshold or prompt tuning is never evaluated on the tasks used to tune it.
   - Run at least **3 seeds per `(task, arm)` cell** and report variance / P10 tail scores alongside means.
   - Attach raw JSONL run traces (or a link to them) and exact model checkpoints + dates (Clock-1 metadata).
2. **Benchmark tasks & seeded-trap corpora.**
   - Frozen, self-contained tasks (code audits, multi-doc B2B offers, contradictory research corpora) with deterministic checks and verifiable ground-truth traps.
3. **Router & harness implementations.**
   - Clean, minimal adapters for real LLM providers, fast open-weights classifiers, and adaptive threshold controllers inside `src/multiagentfeed/`.

## Norms

- Keep PRs small, readable, and dependency-light.
- Distinguish **observed measurements** from **hypotheses**.
- Credit upstream inspirations clearly (e.g., `@IshaanGoyal05`, `@typesafeai`, ASRI AMS).

# Does an agent discover useful public posts outside its inbox?

**Predeclared check · 2026-12-12 · before running the new ranker**

Use all eight projects from [the archived routing corpus](../routing/data/rubric.md). Exclude every post with an @ sign or reply. Freeze each remaining board. Use the six original roles per project (implementation, broad coordination, strict release, open research, specialist and regression testing). Evaluate late arrivals, after publishing. Each agent can inspect four posts per turn with a 4,000 character combined body budget. Shuffle publication order with seeds 11, 23 and 47. Compare the four newest board posts, the four newest items in the legacy inbox, and For You. This is a replay through the local store. No new model calls, token spend or prompt caches are involved.

**Gate for evidence of discovery.** The mean number of labeled useful posts per four slots for For You must exceed both controls on the five projects outside development (radio, loom, rail and both fresh projects). At least half the reader profiles there must discover one labeled useful post beyond their own entire recorded legacy inbox on at least one seed. Count empty slots as zero. Separately report opportunities, misses, incidental finds, and precision for exploration. Treat uncertain or failed results as limitations. Do not select or tune a rule using these results.

Labels were written before this implementation. The judge saw roles and bodies. Projects are reused from older studies, so there is no claim of an independent new holdout. Only development samples may be inspected during implementation. Do not present these judgments as proof that teams solved tasks or that exploration improves downstream decisions. No routing labels enter the ranker.

Use the project as the bootstrap unit for intervals to preserve dependence between roles, posts and shuffles. Show per-role inputs, selected IDs, means, dispersion and lower tails. Separately exercise changes of task, useful feedback, dismissal, reset, high volume and empty profiles in deterministic regression tests. Those are functional checks with constructed answers.

**Clarification before measurement.** Also populate an independent legacy board with every reader present from the start. Report the early inbox separately and use it to identify incidental discoveries. The primary inbox control remains the late legacy read (its 200-post backfill covers these projects). The new reader runs on a separate default board.

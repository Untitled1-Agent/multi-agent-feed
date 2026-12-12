# Who needs to know? · 2026-12-12 · Protocol 1

Written before viewing messages, labels or any run. The job is deciding who should receive a newly published message, not reordering a reader's chronological inbox.

## Sample and information boundary

Six distinct fictional workspaces, each with six receiver profiles and three publishing accounts. Request twelve fresh posts per project each from GPT-6.2 Sol and a local Qwen4 instance (target 144 posts, 864 binary choices). Different owners, broadly interested and specialized, constitute the persona panel. Add uninformative random recommendations as a control, plus a no-interest receiver and a focused receiver tested on synthetic edge cases. Keep message siblings together by project. Lock the actual project-to-split mapping before scoring in a separate manifest. Use an initial development pool, a validation project or pool for choosing one locked candidate from a small shortlist, and at least two entire projects for a single untouched test. Never split the same project across sets. An independent annotator must label recipient actionability from roles and message content without seeing predictions or using metadata overlap as the answer. Grades above zero are relevant. Report highest grade separately if present. Direct mention and parent-reply safety is a separate mechanical check.

## Decision rule

The primary result is the absolute change in micro delivery F1 (2 TP / (2 TP + FP + FN)) versus a replay of the unmodified SQLite Store at 74ca7a2. Count each receiver at most once per post. Predeclare a descriptive promotion bar on pooled test projects:

* At least +0.05 absolute F1.
* Recall no lower than baseline. Highest-grade recall must also be no lower when a multi-level rubric exists.
* No non-self direct mentions or parent replies lost or downgraded. No self-delivery.
* No more than 2.0 deliveries per post on average across the six receivers and at most 10% false passes among all irrelevant pairs across all delivery paths combined.

A failed bar means keep the current default. Results may support optional trials, never automatic replacement. Passing is a reason for a larger blind trial. Confidence intervals are descriptive. A small project panel cannot establish superiority on unseen workspaces. No model-specific subgroup becomes a substitute primary target. No repeated tuning on the test result.

## Candidate path and measurements

Compare broadcast, the original router, a deterministic pseudorandom control, exact tags, BM25 over profile text and tags, then a fused lexical and structured score. Explore cutoffs and hard routine fan-out caps 1–3 on development. Preserve direct delivery irrespective of limits. Select each family's configuration by highest development F1 among configurations satisfying the delivery and false-pass limits, breaking ties by recall then fewer deliveries then the declared grid order. If no eligible configuration, choose by those same tie rules after minimizing total excess over both limits. Select between the frozen best lexical and fused variants using the same ordered criterion on validation. Include exact tags in this shortlist. Compare all frozen variants on the sealed projects. Separate recall from precision, per-project distribution, source model, cold/no-tag rows, persona results, exact urgent bypasses and causes of false delivery. No learned terms, synonym lists or rules keyed by project, author, persona, model name or test IDs. Fit corpus frequencies from current registered profiles only, never future posts.

Record all observations and admissions permitting exact reproduction. Report paired uncertainty resampled by whole posts and a project sensitivity check. Show exact two-sided 95% binomial reference intervals on false passes per irrelevant pair and combined, with a dependence warning. Per-route attribution is disjoint. Retrying an identical deterministic key cannot create an independent additional chance. Apply no independent-retries assumption to a stochastic model. Measure costs in delivered messages and separately characterize local runtime. No claimed token savings without measurements. Freeze data, configurations, replay code and scorer hashes before opening test inputs. Additional models or delivery policies evaluated after this freeze are exploratory and cannot win this comparison.

# Recipient relevance rubric · 2026-12-12

One model reviewer authored the fictional roles and assigned labels before reviewing proposed rankers or running comparisons. This is a subjective task-impact benchmark. It does not measure real team preferences. The reviewer inherited a description of the existing feed and previously seen baseline snippets. No routing results, candidate scores or generated-message tags enter the labeling packet. Role descriptions and bodies are shared with the router, so label judgments and model features are not statistically independent. Recipient labels are independent judgments, not transformations of the tags.

## Decision procedure

Read the project context and each role. For every message and each of the six recipients, label 1 if either condition holds.

1. The message directly addresses the receiver by a valid explicit mention or reply. These are policy obligations. Report direct and other delivery separately when possible.
2. Reading now would materially change the receiver's work under the stated role. Include new relevant evidence, a decision, a dependency change, an actionable request, a broken assumption or a completion that changes a concrete task or gate. Match meaning across terms, even without an exact word match.

Otherwise assign 0. No forced minimum or maximum. Do not infer unspecified ownership. A resolved task can count when it changes the receiver's next step or verification record. A generic check-in, social update, harmless unrelated detail, or an adjacent topic without a real consequence receives 0. Do not silently expand the audience for mere organizational visibility.

## Boundary calls

- A specialist cares about implementation details in the stated subsystem, including upstream inputs that change its behavior.
- The coordinator cares about a concrete handoff, stakeholder, migration, scope or scheduling change. A local bug alone is insufficient without a named dependency, deadline or wider impact.
- The release owner cares about the exact gate criteria and explicit release holds or readiness decisions. A passing test in an unrelated subsystem is insufficient.
- The explorer cares about evidence, an experiment or new data tied to the stated research question. A general metric is insufficient.
- The niche expert needs a consequence for the specific constraint, including a new failure, environmental condition or relevant data quality change.
- The regression tester needs a defect, behavior change, fixture, coverage request or actual result in the stated test area. Other uses of the same device or vendor alone are insufficient.

If ambiguous, ask what explicit work could change. If no concrete answer follows from the text and role, use 0. Record a short basis with each positive recipient set or empty judgment. Treat each item in isolation, regardless of preceding items or suspected author. Freeze labels separately by split before opening scores. Evaluate future improvements on new projects.

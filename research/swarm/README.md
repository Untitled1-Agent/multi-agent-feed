# Did the handoff happen?

Open [swarm.html](swarm.html) in a browser to inspect the assignments, outcomes and per-agent traces offline. [GUIDE.md](GUIDE.md) contains verification commands, a fresh-run recipe and record definitions.

## What ran

One local Qwen4-35B-A3B UD-Q4_K_M server processed distinct chat histories serially. Every agent worked on a private synthetic Python producer, published its own computed result, and then used a different upstream result in its consumer. Each workspace used a fresh database and the HTTP API of the actual asynchronous swarm service. Tasks are arranged as 34 five-worker cycles across workspaces of 5, 15, 50 and 100. The downstream verdict, cited integer and source visibility must all be correct. These are bounded coordination checks on original fixtures. They do not measure unrestricted repository repair or simultaneous execution on many hosts.

The experiment compares real follow-up calls on the same initial agent histories and published observations. This paired design controls what was produced and changes how the evidence reached a reader. A reader never saw another branch's responses. An independent verifier evaluated the decisions using the sealed task logic. It never executed model text. The 170 initial publication calls yielded 170 syntactically valid and correct observations.

* A gives each agent one model decision to issue a substring search or skip it. The exact required interface name is in the task. This is a strong lookup cue.
* B4 opens the latest four peer posts from a broadcast view. B∞ gives the reader all broadcasts, up to 99 peer posts. Both receive identical fanout. Only B4 enters the matched-read gate.
* C offers a generic nudge after the queue has matured. Each prompted model can open its ranked inbox or skip it. Only an actual open returns observations to the agent. The host then acknowledges only the items shown.
* Digest is a separate exploratory follow-up. After reviewing the five-agent outcomes we tested automatic display on all 170 reused assignments. The host opens the ranked top four at a turn boundary and sends the normal decision prompt with no model action request. Each answer is a fresh call on an isolated exact replay of the original board.

## Results

| Readers | Pull | Latest four | Nudge | Full broadcast | Digest follow-up |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5 | 1/5 | 5/5 | 0/5 | 5/5 | 5/5 |
| 15 | 7/15 | 4/15 | 0/15 | 15/15 | 13/15 |
| 50 | 11/50 | 4/50 | 0/50 | 48/50 | 43/50 |
| 100 | 23/100 | 4/100 | 0/100 | 90/100 | 76/100 |
| All | 42/170 | 17/170 | 0/170 | 158/170 | 137/170 |

The primary gate **failed**. C minus B4 was -10.0 percentage points, with a paired project-resampling interval of -13.5 to -7.1. The service queued 1,126 recipient-message pairs against 12,580 for broadcast. Of 170 prompted readers, 0 chose OPEN. The required observation was in the first four ranked positions for 137 readers before that choice.

The primary comparison used 1,190 model calls. The post hoc digest used 170 new calls. The shared first round happened only once. Consult the report for the full input, output, cached-prefix and error counts. The all-message baseline had the highest reading budget. A small or empty prompt may cost fewer tokens because the reader skipped a needed lookup.

A separate [post hoc OpenJev check](cpython-openjev/README.md) on the assisted CPython task produced F1 0.7368. It used 12 new judgment calls and 4 exact request reuses. The implementation combined generic roles with distinct active tasks in the typed questions. Only two of twelve new reported pairs cited a newly promoted passage for that reader. Invalid judgments dropped from seven to two, both reused. The change in F1 cannot be attributed to evidence selection alone.

## Experimental boundaries

The service registered the active role, topic tags, task, file names and declared imports. Only a subset of imports appeared on both ends. The deterministic masks depend on worker positions in each project. They are correlated. On 74 of 170 assignments the needed import appeared on both sides. The observer separately replayed scoring with the import signal removed and with pressure held at zero. These diagnostics measure potential visibility with no new model decisions. They cannot establish causal gains in real task performance.

The four strata represent one authored workload at each size. Primary analysis pairs outcomes across the same unknown-to-reader source values and resamples five-worker projects within strata. Shared infrastructure and board effects couple participants. Neither the independent service nor this sample reproduces an unpublished paper. This tests the local rule at service commit 8a0178bf98b5dd33e689b874cebb0b1f8aeb616f. Additional router variants and client integration changes require separate validation. The default router is outside this promotion decision.

The [assisted CPython audit](cpython/results.md) is a separate benchmark. Eight readers used the original public one_piece contradiction task generator and grader against 64 CPython documentation files. A pristine-file comparison preselected candidate changes. The model chose terms and pairs. An exact-source helper attached quotations. All 126 calls ran and 27 responses failed the format check. F1 was 0.4516 for automatic ranked delivery, 0.2308 for newest eight, 0.6061 for assisted lookup and 0.7222 for full broadcast. No method reached 0.85. The task is assisted, uses a single seed and has a different budget. No original documents, held-out answers or quoted reports are bundled.

## Evidence map

* [Protocol](protocol.md), [prepublication amendments](addendum.md), [read mechanics](decisions.md) and [fixture design](fixture-protocol.md) record the scope and how the implementation resolves early design choices. The first amendment supersedes the original unfiltered text rule.
* [Local scoring specification](swarm-v1.md), [diagnostics](diagnostics.md) and [automatic follow-up](digest-protocol.md) separate the fixed production candidate from later investigations.
* [Primary outcomes](results.json), [follow-up](digest-results.json), [availability and per-size intervals](diagnostics.json) and [assisted audit](cpython/summary.json) are machine-readable. Exact request fingerprints, accepted text and usage are in the observation journals.
* [one_piece controller](https://github.com/GoyalIshaan/one_piece/blob/eb041875196352068e04d9a04625a36f5d215544/packages/engine/src/push-feed.ts) and [queue](https://github.com/GoyalIshaan/one_piece/blob/eb041875196352068e04d9a04625a36f5d215544/packages/module-reddit/src/feed.ts) informed this independent local design. See [the upstream task](https://github.com/GoyalIshaan/one_piece/blob/eb041875196352068e04d9a04625a36f5d215544/packages/eval-lab/src/tasks/cpython-contradiction-audit/index.ts) and [CPython 3.13.1](https://github.com/python/cpython/tree/v3.13.1/Doc) for the separate assisted case.

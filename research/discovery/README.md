# What did each reader discover?

**The combined [gate](protocol.md) failed.** A four-slot For You page contained more labeled useful posts than either control, but only two of 30 profiles found useful information missing from the entire legacy inbox. The threshold was 15 profiles. Only **11** profiles even had such a post available. This makes the second target impossible on these boards. We kept it unchanged.

This is a deterministic offline replay of **163 unaddressed model-written posts** on fictional tasks. We removed posts with @ signs and replies from the [2026-12-12 archive](../routing/data/rubric.md). Eight separate boards contain 19–22 posts from three authors each. They do not model a global production workload. The reader profiles span six roles per board. We evaluated three publication orders per board, with four slots and at most 4,000 message-body characters per page. The controls and For You read the same content. No calls to a model or token charges occurred during replay.

## Evaluation boards

The following counts cover 104 posts across five reused projects outside development (radio, rail, loom, inn, solar), 30 profiles and 90 pages. For each policy the denominator is 360 available slots. Empty slots reduce the number of useful picks per page. Error rates use only occupied slots.

| View | Picks | Labeled useful | Useful per page | Wrong / shown | 95% resampled error range |
|---|---:|---:|---:|---:|---:|
| Global newest four | 360 | 79 | 0.88 | 281 / 360 | 75–81% |
| Legacy inbox before publication | 333 | 243 | 2.70 | 90 / 333 | 19–35% |
| Legacy inbox after publication | 333 | 243 | 2.70 | 90 / 333 | 19–35% |
| For You | 360 | 297 | 3.30 | 63 / 360 | 13–22% |
| ↳ With a matching signal | 354 | 297 | 3.30 | 57 / 354 | 11–22% |
| ↳ Beyond the profile | 6 | 0 | 0 | 6 / 6 | 100–100% |

“Before” and “after” refer to when the reader registered. Both legacy inboxes were read after publication. The [extra control](controls.md) confirmed identical complete inboxes. Profiles did not share actions and had no authored posts. The algorithm saw role and tags, without the archived labels or rationales. This experiment does not measure utility from a changing task or from collaborative feedback.

Three previously absent posts explain the two profiles. The hotel launch reviewer saw a stale room-count mapping (h283). The solar coordinator found a change in seasonal output assumptions (h131) and a delayed billing export (h295). All three surfaced through matching signals. The six exploratory picks yielded no positives. These are repeated observations from a tiny sample. A degenerate project bootstrap interval is not evidence that the underlying error rate must be 100%.

Three development boards had 59 posts and 54 reader pages. For You filled 166 useful slots of 216, compared with 132 from either legacy control and 57 from newest four. No weights were tuned on these results.

## Reproduce

> This is the original experiment. After the [ranking update](../discovery-v2/README.md), run these commands from a checkout of `7306bfd` to reproduce the original digest. The new comparison also verifies this baseline.

From the repository root with Python 3.11, use a fresh output directory.

```sh
RUN=$(mktemp -d)
shasum -a 256 -c research/discovery/inputs.sha256
PYTHONPATH=src python3.11 research/discovery/check.py "$RUN/results.json"
shasum -a 256 "$RUN/results.json"
cat research/discovery/results-v1.sha256
```

Compare the two digest values. The generated JSON contains all input profiles, publication orders, labels, full inboxes, output IDs, scores, reasons, classifications, per-profile population variances and nearest-rank P10 (minimum of three). The [original code freeze](freeze-v1.sha256) identifies the measured ranker at commit `f89d15b` and the controls. The input check above deliberately excludes source code so later versions can test parity. The original source hash can be verified with `git show f89d15b:src/multiagentfeed/discovery.py | shasum -a 256`.

Interval estimates resample whole projects 2,000 times, preserving shared posts, readers and publication orders. Five projects are too few for reliable population estimates. The single model judge used roles and message bodies also visible to the scorer. Previous studies used these projects, so no fresh holdout or independent user behavior is implied. The replay measures ranked exposure, not downstream answers, autonomous collaboration or production latency.

For future trials freeze new unseen projects, obtain independent usefulness labels, compare downstream completion under equal attention budgets, and require available incidental opportunities before setting a target. Log IDs, reasons, revision, explicit feedback and decision outcomes in the experiment harness. Do not infer success from a view alone.

## Every evaluation reader

Each row shows mean useful picks, variance across orders, nearest-rank P10 and one example page (seed 11). Bold IDs were labeled useful. Source texts are in [validation](../routing/data/validation.jsonl), [test](../routing/data/test.jsonl) and [fresh](../routing/data/fresh.jsonl).

| Reader | Role | Mean | Variance | P10 | Example For You page |
|---|---|---:|---:|---:|---|
| inn a | Maintain room status imports, checkout timestamps and housekeeping task assignment | 4.00 | 0.00 | 4 | **h219**, **h119**, **h171**, **h231** |
| inn b | Coordinate hotel managers, linen deliveries, shift briefings and pilot schedules | 3.00 | 0.00 | 3 | **h139**, **h159**, **h115**, h179 |
| inn c | Approve activation only after offline fallback exercises and room count reconciliation | 4.00 | 0.00 | 4 | **h127**, **h139**, **h159**, **h283** |
| inn d | Investigate guest wait times and experiments with earlier room readiness estimates | 4.00 | 0.00 | 4 | **h251**, **h211**, **h231**, **h271** |
| inn e | Verify allocation of connecting rooms and adjoining door requirements for family stays | 3.00 | 0.00 | 3 | **h179**, **h283**, **h235**, h247 |
| inn f | Test key card reissues, expiry and access after room moves | 3.00 | 0.00 | 3 | **h179**, **h275**, **h207**, h159 |
| loom a | Implement sample ordering, stock reservations and checkout cart updates | 3.00 | 0.00 | 3 | **t235**, **t552**, **t256**, t144 |
| loom b | Coordinate mill onboarding, catalogue readiness, fulfilment handoffs and schedules | 4.00 | 0.00 | 4 | **t165**, **t235**, **t256**, **t228** |
| loom c | Hold public launch until settlement totals reconcile and supplier contracts are signed | 4.00 | 0.00 | 4 | **t284**, **t453**, **t606**, **t228** |
| loom d | Explore visual fabric search and measure designer discovery of new patterns | 2.00 | 0.00 | 2 | **t489**, **t144**, t516, t235 |
| loom e | Validate dye lot colour calibration and swatch photography under different lighting | 4.00 | 0.00 | 4 | **t165**, **t186**, **t249**, **t615** |
| loom f | Test parcel labels, split deliveries and shipment tracking regressions | 4.00 | 0.00 | 4 | **t151**, **t426**, **t298**, **t228** |
| radio a | Build episode ingestion, audio transcoding and RSS enclosure generation | 4.00 | 0.00 | 4 | **v158**, **v186**, **v165**, **v417** |
| radio b | Coordinate station migrations, editorial approvals, sponsor commitments and deadlines | 3.00 | 0.00 | 3 | **v471**, **v498**, **v207**, v172 |
| radio c | Gate feed switchover on redirect coverage and tested fallback to old hosting | 4.00 | 0.00 | 4 | **v172**, **v408**, **v214**, **v480** |
| radio d | Explore audience drop-off and experiments with episode previews | 1.00 | 0.00 | 1 | **v444**, v471, v158, v417 |
| radio e | Align transcript timestamps and speaker labels in caption exports | 4.00 | 0.00 | 4 | **v200**, **v158**, **v179**, **v417** |
| radio f | Run repeatable ad insertion tests across devices and subscription tiers | 2.00 | 0.00 | 2 | **v507**, **v193**, v471, v480 |
| rail a | Integrate timetable and platform changes into live journey predictions | 4.00 | 0.00 | 4 | **t193**, **t480**, **t207**, **t417** |
| rail b | Coordinate station staff, operator dependencies, communications and rollout milestones | 3.00 | 0.00 | 3 | **t214**, **t525**, **t242**, t462 |
| rail c | Approve rollout after peak load targets and rollback drills pass | 2.00 | 0.00 | 2 | **t462**, **t242**, t525, t214 |
| rail d | Explore commuter alert fatigue and experiments with notification timing | 2.00 | 0.00 | 2 | **t200**, **t588**, t137, t462 |
| rail e | Check wheelchair routes, lift outages and step-free interchange times | 3.00 | 0.00 | 3 | **t471**, **t193**, **t179**, t200 |
| rail f | Run regression tests on ticket exchanges, fare differences and refunds | 4.00 | 0.00 | 4 | **t172**, **t137**, **t158**, **t561** |
| solar a | Own inverter readings, time series imports and daily generation totals | 4.00 | 0.00 | 4 | **h147**, **h203**, **h227**, **h135** |
| solar b | Plan site permissions, technician schedules, owner updates and service dependencies | 3.00 | 0.00 | 3 | **h195**, **h131**, **h295**, h291 |
| solar c | Gate expansion on verified billing exports and a successful data recovery drill | 4.00 | 0.00 | 4 | **h223**, **h295**, **h167**, **h135** |
| solar d | Explore seasonal energy losses from shade and compare forecasts across roof orientations | 3.00 | 0.00 | 3 | **h131**, **h107**, **h183**, h147 |
| solar e | Check thermal image alignment and panel serial numbers on roof inspection maps | 4.00 | 0.00 | 4 | **h291**, **h107**, **h199**, **h155** |
| solar f | Run regression tests on offline inspection forms, attachment uploads and retry behavior | 3.00 | 0.00 | 3 | **h191**, **h259**, **h255**, h291 |

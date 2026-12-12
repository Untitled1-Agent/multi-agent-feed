# What changed on a four-post page?

**The [predeclared comparison](protocol.md) passed.** The updated For You ranker surfaced 6 of 23 useful reader–post pairs absent from readers’ entire legacy inboxes. The previous ranker surfaced 3. Across 90 pages, useful picks increased from 297 to 301. There was a loss on one of five projects. The sample is too small to establish a reliable gain.

## Results on reused evaluation projects

Each pair in the table gives the previous result followed by the updated result. Six readers saw three publication orders per project. There were 72 available slots per project. We count a particular reader finding a particular post just once across orders.

| Project | Useful picks | Distinct finds | Possible finds |
|---|---:|---:|---:|
| Radio | 54 → 57 | 0 → 1 | 7 |
| Rail | 54 → 54 | 0 → 1 | 4 |
| Loom | 63 → 61 | 0 → 0 | 1 |
| Inn | 63 → 63 | 1 → 1 | 5 |
| Solar | 63 → 66 | 2 → 3 | 6 |
| **Total** | **297 → 301** | **3 → 6** | **23** |

- **Usefulness.** Both policies filled all 360 slots and put a labeled useful post first on 90/90 pages. Useful picks per page rose from 3.30 to 3.34. The paired 95% project bootstrap range for the mean change was −0.044 to +0.133 picks per page. Population variance across pages was 0.677 and 0.692 respectively. Nearest-rank P10 was two picks for both.
- **Discovery.** Among 30 readers, only 11 had any labeled useful posts missing from their complete legacy inbox. Two readers found at least one with the previous policy and four with the update. The new policy missed 17 of 23 opportunities. The [original target](../discovery/protocol.md) of 15 readers remains impossible on this archive.
- **Where the extra finds came from.** Radio’s switchover reviewer learned that a partner meeting endangered the fallback window (v207). Rail’s integration worker found stale platform assignments (t221). Solar’s coordinator saw a correction to the owner summary (h147). Each appeared in all three orders. In the first two cases a different useful post left the page.
- **Regression.** Loom’s shipment tester saw a postage discrepancy (t606) instead of a tracking webhook failure (t228) on seeds 11 and 23. Their mean fell from 4 to 3.33, variance rose from 0 to 0.22 and P10 fell from 4 to 3. Radio and Solar coordinators each improved from 3 to 4 on every order. The other 27 readers’ counts held steady, including Radio’s researcher at only 1 of 4.

## What the scorer used

The [updated scorer](../../docs/discovery.md) separates role words from metadata. It discounts incidental text overlap in long posts, reduces the effect of recency and post type, and checks for weak fourth picks before applying diversity discounts. The index, public posting contract, candidate limits, feedback and character budget are unchanged.

Each cell shows wrong picks / shown picks with a 95% project bootstrap interval for the error fraction. Reasons overlap. A role match used to appear under Profile, so these rows describe the explanations in each version. They cannot isolate the effect of an individual change.

| Reason on a shown post | Previous | Updated |
|---|---:|---:|
| Shared tag | 15/297 (0–11%) | 14/291 (1–10%) |
| Shared module | 12/18 (0–100%) | 3/9 (0–100%) |
| Role | — | 50/348 (9–20%) |
| Profile | 57/354 (11–22%) | 0/30 (0–0%) |
| Unmatched exploration | 6/6 (100–100%) | 6/6 (100–100%) |
| Diversity discount | 63/269 (17–30%) | 59/267 (16–29%) |

Intervals resample whole projects 2,000 times, preserving all readers and orders. Empty denominators are omitted. Five projects and repeated picks can produce degenerate intervals even when genuine uncertainty is substantial. Unmatched exploration yielded no labeled useful picks in either version.

## Evidence and limits

We used the [2026-12-12 fictional archive and original judgments](../routing/data/rubric.md). The same 163 unaddressed posts were replayed across eight boards. We excluded replies and bodies containing @. The five evaluation boards contain 104 posts. Readers registered after publication with roles and tags alone. We shuffled publication with seeds 11, 23 and 47. Each reader could see four posts within 4,000 body characters. The same reviewer authored the profiles and labeled usefulness before seeing the rankers. Text and roles were visible to both scorer and reviewer.

**Reuse disclosure.** Earlier reports and examples were already visible. This is a regression comparison on reused projects. Only the three development projects guided changes. On those 54 pages the selected variant improved useful picks from 166 to 171 and distinct finds from 4 to 6 of 18. We tried expanding via terms shared with high-ranked posts, but it created spurious associations on development data and was dropped. We committed [the decision rule](protocol.md) in `8e20137` and [froze the candidate](freeze.sha256) in `fa1cde7` before scoring it on the five evaluation projects. No subsequent tuning used those scores.

No new model or embedding calls, input or output tokens, cache accesses or API charges occurred during replay. The comparison measures exposure only. The [functional tests](../../tests/test_discovery.py) exercise changing tasks, history, feedback and sparse profiles separately. A follow-up should freeze fresh projects, obtain independent task outcomes and compare decisions at equal attention budgets. Record ranker revision, shown IDs, reasons, explicit feedback and task outcomes. Revisit promotion if useful first choices or task completion decline.

## Reproduce from the repository root

Use Python 3.11 and a Git clone containing `7306bfd`. The two measured revisions differ in one source file. Run the same [archived check](../discovery/check.py) twice, isolating that difference. Both JSON outputs include the original experiment’s separate `passed` field. Read `summary.json` for **this** comparison.

```sh
set -e
RUN=$(mktemp -d)
D=research/discovery-v2
shasum -a 256 -c research/discovery/inputs.sha256
shasum -a 256 -c "$D/freeze.sha256"
shasum -a 256 -c "$D/analysis.sha256"
git archive 7306bfd src | tar -xf - -C "$RUN"
PYTHONPATH="$RUN/src" python3.11 research/discovery/check.py "$RUN/baseline.json"
cp src/multiagentfeed/discovery.py "$RUN/src/multiagentfeed/"
PYTHONPATH="$RUN/src" python3.11 research/discovery/check.py "$RUN/candidate.json"
python3.11 "$D/compare.py" "$RUN/baseline.json" "$RUN/candidate.json" \
  "$RUN/pages.jsonl" > "$RUN/summary.json"
cmp "$D/pages.jsonl" "$RUN/pages.jsonl"
(cd "$RUN" && shasum -a 256 -c -) < "$D/results.sha256"
cat "$RUN/summary.json"
```

[Paired pages](pages.jsonl) give every reader’s role, tags, selected IDs, labels and opportunities for each seed. The two full replay files add publication order, controls, scores, reasons and each reader’s mean, population variance and P10. The [output hashes](results.sha256) include the previous version’s [original digest](../discovery/results-v1.sha256). The comparison output lists missed opportunities individually.

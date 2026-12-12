# Assisted audit results

Eight independent Qwen4 histories shared one resident model. The real upstream generator inserted changes into 64 CPython documentation files. A pristine-file comparison supplied 62 candidate lines to the auditors. They selected index terms and chose pairs. The harness published and cited exact source lines. This assistance removes the original task of finding the passages. The single seed tests collaboration after that step.

The upstream grader counted 22 contradictions, 10 within files and 12 between files. None of the four reports reached the required 0.85 F1. Grounding checks passed for all four. Grounded quotes can still support a false positive.

| Method | Peer reads | Deliveries | Hits | False positives | F1 | Within-file recall | Between-file recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Keyword lookup | 47 | 0 | 10 | 1 | 0.6061 | 4/10 | 6/12 |
| Newest eight | 64 | 399 | 3 | 1 | 0.2308 | 1/10 | 2/12 |
| Ranked inbox | 64 | 217 | 7 | 2 | 0.4516 | 4/10 | 3/12 |
| Full broadcast | 399 | 399 | 13 | 1 | 0.7222 | 7/10 | 6/12 |

Lookup used 57 searches based on the selected terms. No extra model turn chose whether to search. The ranked inbox opened at a fixed boundary without consulting a nudge. It found four more true pairs than the newest-eight window but three fewer than lookup. Full broadcast read over six times as many peer posts as the ranked view. A peer read counts one distinct post within a reader's view. Two separate decisions used each view. Summing peer appearances in prompts would double these figures. All 64 selected inbox records were acknowledged.

Each viewer also had private source material. Of the submitted pairs, 4/11 for lookup, 2/4 for newest eight, 2/9 for ranked inbox and 4/14 for full broadcast came entirely from one reader's own material. These are submissions before determining correctness. A cross-file match does not necessarily require cross-agent communication.

| Stage | Turns | Invalid, including length stops | Length stops | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shared indexing | 62 | 5 | 2 | 39,951 | 142 |
| Keyword lookup | 16 | 5 | 1 | 26,414 | 217 |
| Newest eight | 16 | 0 | 0 | 27,606 | 47 |
| Ranked inbox | 16 | 7 | 1 | 27,586 | 243 |
| Full broadcast | 16 | 10 | 3 | 50,328 | 400 |

All 126 scheduled calls ran once without transport errors. The model service reported 171,885 input tokens and 1,049 output tokens. Sequential request times summed to 268.46 seconds, including any cache effects. Five invalid indexing turns meant 57 posts reached the board. The 22 invalid pairing turns yielded no pairs. No malformed or truncated response was replaced. These outcomes reflect both the model's adherence to the format and the information available to it.

## Verification

The 509 staged RST files and the two imported upstream TypeScript files matched the pinned archives. All 76 submitted quote occurrences passed full source-line checks. All four report hashes were fixed before grader access. A second isolated replay reproduced the workspace fingerprint, request digests, exact report hashes, public checks, grader results and final summary. A separate local service replay reproduced all four views, delivery records and acknowledgements from the 57 accepted choices.

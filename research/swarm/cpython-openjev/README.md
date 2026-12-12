# Optional reranker on the assisted CPython case

Read the [preflight correction](correction.md) alongside the [original addendum](addendum.md) and [primary audit](../cpython/README.md). The correction supersedes the role assumption in the original addendum. This separate post hoc check changes only the feed's optional ranking stage. All eight auditors have the same generic role. The feed appends each auditor’s active task to that role. The local OpenJev backend therefore sees individualized task excerpts and the posted passage. It receives no grader data. These data only test a change in which already delivered messages enter an eight-item window.

The initial generic-role guard failed after three typed requests. A second attempt retained those three scores and reached the original 20-second board drain timeout at 49 completed batches. A third finished from this checkpoint. The two checkpoints and combined 57-row trace preserve full request fingerprints. No pairing decisions ran on partial boards. Every batch was scored once. The service recorded 57 ranked and zero skipped or fallback outcomes. The final board drain used 49 cached scores, so its wall time cannot estimate fresh scoring throughput.

## Independent replay

Use the original audit instructions to obtain the verified sources and define ROOT, RUN, DOC and LAB. From this directory use Python 3.11 and Node 26 as in the original audit. Keep the new disposable workspace private. No model endpoints are required.

```sh
export PYTHONPATH="../cpython:$RUN/src"
node supplement.mjs prepare "$RUN/extra" "$LAB" "$DOC"
python3.11 rerank.py replay "$RUN/extra" "$DOC" --trace traces
node supplement.mjs grade "$RUN/extra" "$LAB"
python3.11 summarize_j.py "$RUN/extra" traces "$RUN/extra-result.json"
cmp "$RUN/extra-result.json" summary.json
```

This checks all 62 indexing decisions, verifies all pairing request hashes, checks source provenance, reconstructs the J report and invokes the same upstream public checker and grader on a locked report. The supplemental adapter only changes which report is submitted. The primary reports are never rewritten. Replay uses recorded numerical choices. It cannot certify what a model reasoned. As for the original study, restore access to the scratch sealed directory before local cleanup.

To additionally verify actual routing with recorded score batches, use a fresh service export. This opens a temporary loopback HTTP feed on port 8743 and needs no OpenJev instance. The time-sensitive ranking assumes a burst shorter than one minute. Each score batch is bound to the exact typed request hash. A missing or invalid response remains a fallback.

```sh
mkdir "$RUN/service-j"
git -C "$ROOT" archive 81d83804ecd4a9877510865d7f074a6c25c9f1ae src | tar -xf - -C "$RUN/service-j"
export PYTHONPATH="../cpython:$RUN/service-j/src"
python3.11 rerank.py rebuild "$RUN/extra" "$DOC" --trace traces
```

## Optional new inference

Use the same service export. Install [OpenJev 1.1.0](https://github.com/razorback16/openjev/tree/779a8040f4591382cf61472078d14015479c7b37) with its Verdict dependencies in a dedicated environment. Set MODEL_DIR to the local [Verdict checkpoint](https://huggingface.co/heman10x/rlcd-modernbert-151m/tree/8af2496eb63c7fa66d7d234e1f62629380030eb4) with model.safetensors SHA-256 d252823994d47a7933217fc86449493299643af6a0c0d83d6bd5a7666d3253ef. Start the same local Qwen server as in the original audit and set PORT. The board helper starts a separate temporary loopback-only CPU scorer with offline loading and terminates it after routing. This helper always restores the first 49 recorded score batches by request hash from traces/checkpoint.jsonl and requests the remaining eight. The earlier three rows are included in those 49. Pairing calls reuse complete primary request matches, including failures. Only unmatched judgments use Qwen. New model results may vary.

```sh
node supplement.mjs prepare "$RUN/live-j" "$LAB" "$DOC"
python3.11 open_board.py "$MODEL_DIR" "$RUN/live-j" "$DOC"
python3.11 rerank.py judge "$RUN/live-j" "$DOC" --port "$PORT"
node supplement.mjs grade "$RUN/live-j" "$LAB"
python3.11 summarize_j.py "$RUN/live-j" "$RUN/live-j" "$RUN/live-j-result.json"
```

In traces/views.json the original dispatch helper uses C for the selected inbox. This key represents J inside the supplement. Passage numbers in changes.json are local excerpt identifiers, not feed timestamps or upstream labels. The delivery list and acknowledgement IDs are sequential message numbers. The posted array maps those numbers to passage identifiers starting from message one. Every reused row carries its original arm, recorded token counts and timing. Only new judgments contribute to fresh token and time totals in summary.json.

## Observations

The primary inbox found 7 of 22 contradictions with F1 0.4516. The supplemental report found 14, split evenly between within-file and cross-file conflicts. It submitted 16 pairs, including two false positives, for F1 0.7368. It passed the public evidence check but missed the original 0.85 threshold. The grader and exact reading windows were independently replayed from the numeric traces.

Both supplied 217 deliveries and 64 reads. Twelve of 64 selections changed across six readers. Four identical prompts reused C responses including two invalid outputs, one length-limited. Twelve changed prompts received fresh responses, all parseable. The fresh calls took 35.245 seconds in aggregate with 20,960 prompt and 121 completion tokens. The 57 scored requests contained 159 typed questions and took 23.648 seconds in aggregate, excluding server startup.

Only **two** of the twelve newly reported pairs directly cited an excerpt newly promoted for the reporting auditor. Four reported pairs persisted and five disappeared. This counts citations before grading. It does not say whether those two pairs were correct. The original C branch had seven invalid decisions versus two here. The difference in F1 cannot be treated as seven additional contradictions unlocked by routing. Prompt context and output validity also changed. This is a single exploratory comparison after seeing the primary outcome.

With the same PYTHONPATH as the replay, run `python3.11 check_changes.py` to check cache overlap, typed question counts and citations from the numeric records alone. Exact promotions and displacements are recorded in [changes.json](traces/changes.json).

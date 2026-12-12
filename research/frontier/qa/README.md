# Deadline decisions and external evidence retrieval

## Recheck C without a model

Run from this directory in a checkout with Python 3.11. The following audits the frozen fictional decisions, message visibility, answer keys and prompt hashes and reproduces the summaries from stored outputs. No model server, packages or network are needed. Output paths must be fresh.

```sh
RUN=$(mktemp -d)
for manifest in FREEZE.sha256 REPLAY.sha256 HOTPOT.sha256 SUPPLEMENTAL.sha256 RESULTS.sha256; do
  shasum -a 256 -c "$manifest" || exit 1
done
python3.11 tasks.py
python3.11 summarize.py "$RUN/c_summary.json"
cmp "$RUN/c_summary.json" c_summary.json
python3.11 supplemental.py results/rrf.jsonl "$RUN/rrf_live.json"
cmp "$RUN/rrf_live.json" rrf_live.json
```

[Protocol](protocol.md) and [pre-run addendum](addendum.md) define the primary study. The addendum supersedes the earlier five-arm reader design. The 60 calls used three bounded sessions of 24, 18 and 18. [Supplement](supplemental.md) records the separate exploratory ten-call fused-search follow-up, selected after seeing the primary results. Its observations never enter the primary totals. No responses were replaced. Identical prompts may benefit from runtime caches. Timing, model-response counts and input token totals are local observations.

The source fixtures and their generating script include authoritative constraints. Only shuffled message bodies, natural-language profiles and tags reach the routing policies, plus service fields such as IDs and types. Only the question, option table and selected text reach the reader. Each schedule in results/blind.jsonl records visible and available message IDs. IDs 11 and 12 arrived too late. For pull views, displaced facts were outside the selected window. For push views, distinguish facts never delivered from facts displaced by newer posts. Each project contributes three schedules. Treat each project as a single statistical unit. No independent task-completion threshold was met by the selective semantic candidate.

## Rerun routing and E without live generation

Use the parent directory's pinned BGE encoder assets and environment. Set MODEL to the local directory containing tokenizer.json and onnx/model.onnx. The measurements used Python 3.11, NumPy 2.4.6, ONNX Runtime 1.32.0, tokenizers 0.23.3 and, for E, pyarrow 26.0.1. Use the same activated environment throughout. The following uses an exported service baseline and a clean output path. Review the [HotpotQA protocol and attribution](hotpot-protocol.md) before obtaining the external file. The dataset, passages and question-level labels are excluded from the package.

```sh
ROOT=$(git rev-parse --show-toplevel)
RUN=$(mktemp -d)
git -C "$ROOT" archive fc8eb9d src | tar -xf - -C "$RUN"
export PYTHONPATH="$RUN/src"
export TOKENIZERS_PARALLELISM=false
python cbench.py "$MODEL" "$RUN/replay"
cmp results/dev.jsonl "$RUN/replay/dev.jsonl"
cmp results/blind.jsonl "$RUN/replay/blind.jsonl"
curl -fL 'https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/1908d6afbbead072334abe2965f91bd2709910ab/distractor/validation-00000-of-00001.parquet' -o "$RUN/hotpot.parquet"
python hotpot.py "$RUN/hotpot.parquet" "$MODEL" "$RUN/e_summary.json"
cmp e_summary.json "$RUN/e_summary.json"
```

The E script verifies the external file hash before reading the records. It computes the paired bootstrap with NumPy's default_rng(711). It uses the same lexical scoring and fixed reciprocal-rank formula as C, with question-specific document counts. Floating-point ties can vary across CPU builds.

## Optional new reader run

The stored observations are sufficient for replay. To collect new responses separately, use a local OpenAI-compatible chat-completions server with the checkpoint and settings named in tasks.py. Set PORT to its loopback port. This sends only the fictional prompts. Timing and answers can differ.

```sh
RUN=$(mktemp -d)
for session in 1 2 3; do
  python3.11 live.py "$session" "$PORT" "$RUN" || exit 1
done
python3.11 supplemental.py "$RUN/rrf.jsonl" "$RUN/rrf_live.json" --live-port "$PORT"
```

These commands leave the published observations unchanged. To summarize new primary outputs, use a scratch copy of this folder with the new live1.jsonl, live2.jsonl and live3.jsonl in its results directory. A partial set cannot reproduce the complete summary.

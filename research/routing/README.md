# Routing experiments

Read [Who needs to know?](routing.html) by opening the file locally with JavaScript enabled. The report works offline. Every message is fictional. This benchmark measures agreement with a single agent’s relevance labels. It does not measure work completed or production capacity.

## Study 1

* [Protocol](preregistration-v1.md), [grid](grid-v1.json), [controls](controls-v1.md), [model study](learned-plan-v1.md) and [judging rubric](data/rubric.md).
* Compare the SQLite service at `74ca7a2` with 87 local configurations. Tune on three projects, choose one rule on another, then evaluate once on the final two projects. The selected hybrid improved F1 but missed the recall gate. It stays optional.
* Independent model comparisons used frozen scores from MiniLM and OpenJev Verdict. Replaying a bounded ranking on six-reader scores is a simulation. The [smaller batch check](results/batch-check-v1.json) measures that approximation with actual smaller requests.

## Study 2

The [coverage protocol](coverage-plan-v1.md) reuses the 144 first-study posts, including their former holdout labels. This changes their role to development data. The [frozen configuration](results/coverage-freeze-v1.json) used pooled parity because no setting met the harder per-project rule. Two new projects supply an untouched evaluation of this configuration. The same role author judged the new data after seeing previous results. Coverage failed its recall threshold and remains research-only. These are exploratory findings within one benchmark design.

## Reproduce from frozen outputs

From this directory in a checkout, Python 3.11 needs no additional packages for a replay. The code targets the default SQLite router at commit `74ca7a2`. To avoid drift in later versions, export that original source as below. All scripts refuse to replace result files. Use a fresh directory for each run.

```sh
ROOT=$(git rev-parse --show-toplevel)
RUN=$(mktemp -d)
git -C "$ROOT" archive 74ca7a2 src | tar -xf - -C "$RUN"
export PYTHONPATH="$RUN/src"
for stage in dev validation test; do
  python3.11 experiment_v2.py --stage "$stage" --out "$RUN/results"
  python3.11 neural_v1.py --stage "$stage" --out "$RUN/results"
done
python3.11 diagnostics_v2.py --out "$RUN/results"
python3.11 batch_check.py --out "$RUN/results"
python3.11 coverage_trial.py --stage freeze --out "$RUN/results"
python3.11 coverage_trial.py --stage fresh --out "$RUN/results"
for file in "$RUN"/results/*.json; do
  cmp "$file" "results/$(basename "$file")" || exit 1
done
python3.11 report_data.py --notes review-notes.json --output "$RUN/routing.html"
cmp routing.html "$RUN/routing.html"
shasum -a 256 -c SHA256SUMS
```

The timing file is a captured observation. To collect new timings, add `--time` to the diagnostics command and exclude the new timing file from the exact comparison. Tiny floating-point differences may occur on other Python builds or CPU platforms. The frozen model files and report use the original observed latencies.

## Optional model rerun

The raw files store ordered per-receiver scores, MiniLM logits, loopback usage and times. No model weights or service credentials are bundled. The tested versions were NumPy 2.4.6, ONNX Runtime 1.32.0 and tokenizers 0.23.3. See [the score collector](neural_v1.py) for exact revisions and tokenizer and ONNX hashes. It expects the original ARM64 ONNX variant, not an arbitrary quantization.

1. Place the [MiniLM snapshot](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a) tokenizer and `onnx/model_qint8_arm64.onnx` together under a folder of your choice.
2. Run [OpenJev](https://github.com/razorback16/openjev/tree/779a8040f4591382cf61472078d14015479c7b37) on loopback with [Verdict](https://huggingface.co/heman10x/rlcd-modernbert-151m/tree/8af2496eb63c7fa66d7d234e1f62629380030eb4) as `verdict-1.4`. Its checkpoint SHA-256 was `d252823994d47a7933217fc86449493299643af6a0c0d83d6bd5a7666d3253ef`.
3. In a separate fresh replay, append `--collect --raw "$RUN/scores" --minilm /path/to/minilm --port 8787` to each neural stage and the fresh coverage stage. Append `--collect --raw "$RUN/scores" --port 8787` to the smaller batch check. Keep these records separate. Fresh inference timings will differ, and new scores can change the exploratory calibration.

## Reading the files

* `data/` contains project and role definitions, generation prompt, labeled inputs and rubric. The independent labeler saw project context, roles and bodies. Shuffled batches omitted the author model, message type and tags. Style could reveal the source. Agent IDs and model names are never lexical features.
* `results/` contains every calibration setting, locked choices, per-message recipients, uncertainty estimates and machine-dependent timings. Paths in hash maps are basenames. The random control alone uses three random seeds. All other recipient rules are deterministic given fixed model observations.
* The four Python scoring files preserve the original formulas for reproducibility. Production can cache or index profiles independently. Do not silently regenerate these files when changing the application.

### CPU collection setup

Use a separate virtual environment for optional inference. The following recipe pins the measured ARM64 environment’s core components. Initial installation and model retrieval require network access. The ordinary replay above is offline.

```sh
python3.11 -m venv "$RUN/venv"
. "$RUN/venv/bin/activate"
python -m pip install numpy==2.4.6 tokenizers==0.23.3 onnxruntime==1.32.0 \
  torch==2.15.0 transformers==5.27.1 gliclass==0.1.20 safetensors==0.8.0 \
  fastapi==0.168.0 uvicorn==0.56.0 \
  'openjev[verdict] @ git+https://github.com/razorback16/openjev.git@779a8040f4591382cf61472078d14015479c7b37'
hf download cross-encoder/ms-marco-MiniLM-L6-v2 tokenizer.json onnx/model_qint8_arm64.onnx \
  --revision 233902d25c440f23af6f7d6e94d2946bac0bee0a --local-dir "$RUN/minilm"
hf download heman10x/rlcd-modernbert-151m config.json model.safetensors tokenizer.json tokenizer_config.json calibrator.json \
  --revision 8af2496eb63c7fa66d7d234e1f62629380030eb4 --local-dir "$RUN/verdict"
HF_HUB_OFFLINE=1 OPENJEV_BACKEND=verdict OPENJEV_DEVICE=cpu \
  OPENJEV_PORT=8787 OPENJEV_HOST=127.0.0.1 OPENJEV_VERDICT_MODEL="$RUN/verdict" python -m openjev
```

Run collection in another shell with the same environment and paths. These commands document the installed versions and server settings. The single combined install command above was not separately tested in a new environment. The indexed comparison requires the application version containing the index rather than the historical baseline. From this directory use `PYTHONPATH=../../src python3.11 indexed_check.py --out "$RUN/results"` to save a new timing file. The [live agent walk](live.md) is a separate scripted delivery check.

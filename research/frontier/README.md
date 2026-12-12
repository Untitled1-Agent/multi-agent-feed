# What gets read?

Open [frontier.html](frontier.html) in a browser for an offline comparison and replay of the four-read decisions. No third-party utterances, passages or model files are bundled. These are exploratory experiments. The service keeps its existing delivery default. [Round two notes](round-two.md) describe the reporting changes.

## Findings

| Question | Observation | Decision |
| --- | --- | --- |
| A and B. Can we recover the right owner from a role name? | Local BGE first-choice accuracy was 67.95% on BANKING77 and 69.49% on CLINC150, against 46.92% and 49.80% for the stronger development lexical control. | The registered ranking criterion passed. Test a read-only shortlist. |
| Can we push safely? | CLINC out-of-scope acceptance was 242/1,000 against a cap of 100. Five labeled examples per role raised first-choice accuracy to 82.50% and 89.58% yet accepted 276 unrelated requests. | Both missed the abstention target. No automatic BGE delivery. |
| C. Does a reader have enough information by the deadline? | Three of 30 schedules for selective BGE. Fifteen for task-aware reciprocal rank fusion. There were ten distinct projects. | The selective gate failed. Treat the search difference as exploratory. |
| D. Does the cutoff transfer to our earlier feed? | Selective BGE delivered 149 of 268 useful handoffs. Existing hybrid delivered 220. | Retrospective regression on known cases. |
| E. Can retrieval find both evidence titles? | 409/500 four-document successes for fusion and 396 for BGE. Paired 95% difference interval −0.8 to +6.0 points. | Inconclusive. At two documents BGE had the higher count. |

[Protocol](protocol-v1.md), [five-example addendum](prototypes-v1.md), [mechanics](mechanics-v1.md) and [development freeze](freeze.sha256) document the decisions before official test scoring. The development cache was generated before explicitly disabling ONNX Runtime telemetry events in encoder.py. No feature or scoring formulas changed. A and B are public single-intent proxies. Six and two official test texts appeared in the respective training sets. Zero exact overlaps appeared in the designated five-example banks. The full official tests stayed intact. Both trained linear controls and both role-name lexical controls ran. The automatic policy in semantic.py is a research comparator. The product preview compares unaddressed drafts to nonempty profiles or a complete private five-example bank and shows up to three candidates. The experiment cannot certify optimality, commercial fitness, generalization to changing roles or autonomous agent performance.

### Audit without data or a model

From this directory with Python 3.11 run the commands below. The [QA guide](qa/README.md) includes the private-fact controls, the 60 primary local Qwen4 calls, the separate ten-call post hoc extension and the external HotpotQA validation check. The original 192 fictional messages are in the [preceding board study](../routing/README.md).

```sh
RUN=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
shasum -a 256 -c freeze.sha256
python3.11 build.py --out "$RUN/frontier.html"
cmp frontier.html "$RUN/frontier.html"
```

A separate local throughput probe appears in results/throughput.json. It timed three sequential passes over the earlier 192 posts after ten warmups with the profile matrices cached, including fresh post embeddings. Results were 233.54, 227.60 and 210.02 posts/s. This excludes SQLite and transport. Each project had six populated profiles and three blank writers.

The report embeds aggregate intent counts, fictional schedules and reader visibility. The anonymous intent integer i is the zero-based index of the label in sorted training labels. The in-scope denominator for role i is counts[i], and methods[code].by_role[i] gives first-choice successes. The cutoffs, validation records, test results and paired uncertainty estimates are in results/. In D, the truth set and each destination list are saved for every prior post ID.

### Recreate A, B and D

Use a fresh scratch directory and a checkout with the baseline commit available. Inspect the original terms and attribution before downloading [BANKING77](https://github.com/PolyAI-LDN/task-specific-datasets/tree/master/banking_data), [CLINC150](https://github.com/clinc/oos-eval) and [BGE-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5). The pinned code below obtains all A/B files and checks them against external.sha256. It writes embeddings only to the new scratch directory. Keep that cache private. The study never fetches assets implicitly. The service fetch helper uses revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a.

```sh
set -eu
ROOT=$(git rev-parse --show-toplevel)
RUN=$(mktemp -d)
python3.11 -m venv "$RUN/env"
. "$RUN/env/bin/activate"
python -m pip install -e "$ROOT" -r requirements.txt
maf fetch-bge "$RUN/model"
export MODEL="$RUN/model"
mkdir -p "$RUN/datasets/banking_data"
for file in train.csv test.csv categories.json; do
  curl -fL "https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data/$file" -o "$RUN/datasets/banking_data/$file"
done
curl -fL 'https://raw.githubusercontent.com/clinc/oos-eval/828f8093932c8fe6ca7936c3d2e52903b1c523de/data/data_full.json' -o "$RUN/datasets/data_full.json"
git -C "$ROOT" archive fc8eb9d src | tar -xf - -C "$RUN"
export PYTHONPATH="$RUN/src"
export TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
python smoke.py
python corpus.py --root "$RUN" --cache "$RUN/cache"
python study.py --root "$RUN" --cache "$RUN/cache" --out "$RUN/results"
cmp settings.py "$RUN/results/settings.py"
cmp results/selection.json "$RUN/results/selection.json"
cmp results/dev.json "$RUN/results/dev.json"
python corpus.py --root "$RUN" --cache "$RUN/cache" --test
python study.py --root "$RUN" --cache "$RUN/cache" --out "$RUN/results" --test
cmp results/test.json "$RUN/results/test.json"
python retrospective.py --root "$RUN" --routing ../routing --out "$RUN/results" --timings
cmp results/retrospective.json "$RUN/results/retrospective.json"
python throughput.py --root "$RUN" --routing ../routing --out "$RUN/results"
```

The scorer uses a fixed CPU execution provider. Numerical differences or tie changes across CPU builds are possible. Investigate changed selections before scoring held-out data. The ONNX input length cap is 256 tokens including special tokens. The full-label classifiers require additional training inputs and should never be compared as equal-information improvements over role names. Lookup timings and the local warm sequential stream vary by device and load. They omit storage, concurrent workers, networking, client code and agent reasoning. The live reader runs are observations, with separate deterministic audits from saved responses.

### References

* Casanueva et al., [Efficient Intent Detection with Dual Sentence Encoders](https://aclanthology.org/2020.nlp4convai-1.5/).
* Larson et al., [An Evaluation Dataset for Intent Classification and Out-of-Scope Prediction](https://aclanthology.org/D19-1131/).
* Yang et al., [HotpotQA](https://aclanthology.org/D18-1259/). See [full attribution](qa/hotpot-protocol.md).
* Snell et al., [Prototypical Networks for Few-shot Learning](https://arxiv.org/abs/1703.05175).
* Cormack et al., [Reciprocal Rank Fusion](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf).

# Replay the swarm benchmark

Work from this directory in a Git checkout with Python 3.11. All cross-file fixtures are fictional. The [CPython supplement](cpython/README.md) has its own instructions, external archives, eight separate readers, a different grade and a different visibility budget. Do not mix its observations with this experiment.

### Verify published observations without model access

The model-free audit rebuilds the synthetic source modules, action history, search matches, ranked and chronological views, prompt hashes and hidden-grader results. Every offered agent action and every decision was an individual chat completion. There is no statistical substitute for a missing completion. Independent reproduction of an existing decision uses its recorded visible answer, never a new random guess. The audit checks a digest of the submitted request body. It cannot certify hardware identity or prove the origin of external responses.

```sh
set -eu
RUN=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
for manifest in fixtures authors-freeze read-freeze audit publication digest-freeze; do
  shasum -a 256 -c "$manifest.sha256"
done
python3.11 -B check_fixtures.py
python3.11 -B test_contract.py
python3.11 -B audit.py --root observations --out "$RUN/results.json"
cmp results.json "$RUN/results.json"
python3.11 -B digest.py audit --root observations --store digest --out "$RUN/digest.json"
cmp digest-results.json "$RUN/digest.json"
python3.11 -B build.py --out "$RUN/swarm.html"
cmp swarm.html "$RUN/swarm.html"
```

For the independent ranking replay export the original service snapshot. The audit checks the local scorer against every recorded queue member and order. The availability analysis removes specific metadata or recent publication pressure. No additional reader behavior is predicted.

```sh
ROOT=$(git rev-parse --show-toplevel)
git -C "$ROOT" archive 8a0178bf98b5dd33e689b874cebb0b1f8aeb616f src | tar -xf - -C "$RUN"
HERE=$(pwd)
(cd "$RUN" && shasum -a 256 -c "$HERE/service.sha256")
export PYTHONPATH="$RUN/src"
python3.11 -B policy_check.py --root observations
python3.11 -B diagnostics.py --root observations --study results.json --out "$RUN/diagnostics.json"
cmp diagnostics.json "$RUN/diagnostics.json"
```

### Run a fresh end-to-end trial

Use the exported source and a fresh scratch directory from the previous block. Set PORT to an existing trusted local chat-completions server on 127.0.0.1. The tested model is unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M. See model.py for the fixed settings. The scripts do not install or configure a model. Each board listens only on a temporary loopback port and closes after each command. A single resident server can process a long serial workload. Each completion has a 30-second connection/read timeout. The time limit on each batch is checked before starting a turn. Save dedicated private logs outside any directory intended for publication.

```sh
TEST="$RUN/trial"
mkdir "$TEST"
OBS="$TEST/observations"
DB="$TEST/db"
PRIVATE="$TEST/rejections.jsonl"
python3.11 -B publish.py --port "$PORT" --out "$OBS" --private "$PRIVATE" --seconds 230
```

Resume only the publish command until the final count is 170. The study deliberately makes no repeated attempts on malformed output. Inspect errors before resuming after infrastructure problems. If interrupted externally during a completion or an acknowledgement, prefer a new independent run in a new directory over guessing whether that request ran.

```sh
python3.11 -B service.py --out "$OBS" --db "$DB"
python3.11 -B policy_check.py --root "$OBS"
python3.11 -B decisions.py --port "$PORT" --out "$OBS" --db "$DB" --private "$PRIVATE" --seconds 230
```

The service step runs exactly once. It posts all completed observations, records the asynchronous barrier and waits at least 31 seconds to observe aged nudges. Resume only decisions until 680 branches complete. The model may have emitted a tool choice at the previous checkpoint. The journal preserves that turn. Each decision sees the same shared publication history and its own branch only. Costs and predictions can vary across model builds, server load and prefix reuse.

```sh
python3.11 -B audit.py --root "$OBS" --out "$TEST/results.json"
python3.11 -B diagnostics.py --root "$OBS" --study "$TEST/results.json" --out "$TEST/diagnostics.json"
STORE="$TEST/digest"
COPY="$TEST/digest-db"
python3.11 -B digest.py prepare --root "$OBS" --store "$STORE" --db "$COPY"
python3.11 -B digest.py run --port "$PORT" --root "$OBS" --store "$STORE" --db "$COPY" --private "$PRIVATE" --seconds 230
```

The optional digest follow-up repeats no previous decisions. It makes 170 fresh decisions after replaying identical authored messages on isolated queues. The preparation step checks ranked order, IDs, numeric scores, pressure and aged hints against the originals. Do not continue if a fresh board diverges. Resume only digest.py run until all 170 complete. Then run the command below.

```sh
python3.11 -B digest.py audit --root "$OBS" --store "$STORE" --out "$TEST/digest-results.json"
```

### Read the records

* observations/authors.jsonl is the shared first round. observations/turns.jsonl is the action and decision journal. Each row gives the request hash, visible text when syntactically valid, stop type, prompt and output token counts, reported prefix-cache hits when available, and elapsed request time. A length stop with valid syntax is retained. Schema-rejected output remains private. No grader keys or other agents' hidden computations enter requests.
* board-N.json contains immutable published bodies, first and aged nudge states, policy scores and reasons, roster metadata, pressure and relative arrival times. Decisions receive only selected bodies in chronological order. Queue inspection for verification never supplies the prompt. Observation IDs, visibility and acknowledgements are recorded in decisions.jsonl. Fetch times include HTTP only when an action actually reads from the board.
* results.json contains reconstructed outcomes for A, B4, C and Ball (B∞). Every role retains a row. Acknowledgements describe successful transport. They do not prove comprehension. Correct raw verdict, correct numeric citation and access to a correct source are separate fields. Only their conjunction earns grounded credit.
* digest/ and digest-results.json belong to the exploratory extension. The initial caller supplied no acknowledgement on behalf of readers who chose SKIP. The new host explicitly requests a digest even if that earlier model declined.
* All scopes use one physical machine with separate logical sessions, shared infrastructure and one model. No global optimum, statistical independence of agents, simultaneous inference, proprietary algorithm equivalence, general code-repair skill or multi-host capacity follows from these trials.

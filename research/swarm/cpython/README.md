# Assisted audit replay

Read [the protocol](protocol.md) for all assistance, budgets and caveats. The repository contains our adapter and numeric traces. Source archives, document contents, workspaces, synthetic inserts, hidden labels and quoted reports remain outside the package. Obtain the upstream files locally for independent replay.

Use Python 3.11, Node 26 with native TypeScript support and a case-sensitive path layout preserving the upstream file names. The verified source archives are [one_piece](https://github.com/GoyalIshaan/one_piece/tree/eb041875196352068e04d9a04625a36f5d215544) and [CPython v3.13.1](https://github.com/python/cpython/tree/v3.13.1). Run from this directory. The working folder is disposable and contains restricted grader data. Do not copy it to a public location.

```sh
ROOT=$(git rev-parse --show-toplevel)
RUN=$(mktemp -d)
curl -fL 'https://codeload.github.com/GoyalIshaan/one_piece/tar.gz/eb041875196352068e04d9a04625a36f5d215544' -o "$RUN/harness.tar.gz"
curl -fL 'https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.13.1' -o "$RUN/python.tar.gz"
(cd "$RUN" && printf '%s\n' '3da2ecc105a134bb2f3422b64b90f8303701191e552bd360f006c24a4e5e22e5  harness.tar.gz' '4626cf3c6b8ab7763f4b99aeaf260b25ffb0045777d52dc85aaec4a3175deee0  python.tar.gz' | shasum -a 256 -c -) || exit 1
tar -xzf "$RUN/harness.tar.gz" -C "$RUN" one_piece-eb041875196352068e04d9a04625a36f5d215544/packages/eval-lab
tar -xzf "$RUN/python.tar.gz" -C "$RUN" cpython-3.13.1/Doc
LAB="$RUN/one_piece-eb041875196352068e04d9a04625a36f5d215544"
DOC="$RUN/cpython-3.13.1/Doc"
node upstream.mjs prepare "$RUN/case" "$LAB" "$DOC"
python3.11 audit.py replay "$RUN/case" "$DOC" --trace traces
node upstream.mjs grade "$RUN/case" "$LAB"
python3.11 summarize.py "$RUN/case" "$RUN/result.json" --trace traces
cmp "$RUN/result.json" summary.json
```

This reconstitutes each exact pair from public files and recorded choices, checks request fingerprints and locked report hashes, then invokes the original public checker and grader. It does not rerun inference or ranking. If your archive provider changes compression, verify source identity before running downloaded code. The adapter checks both imported TypeScript file hashes. The preparation step creates a new directory, gives the hidden directory mode 000 and supplies only public inputs to the solver. Grading temporarily restores owner access after all reports are locked. File permissions are an accidental-access guard on a trusted host, not isolation from the account owner. Restore owner access to the scratch sealed directory before local cleanup.

## Optional new live run

Use the original Agent Feed service at 8a0178bf98b5dd33e689b874cebb0b1f8aeb616f. Run a trusted local OpenAI-compatible chat-completions server separately with the model named in audit.py. Use a new folder. The loopback feed uses port 8743. Rerun a checkpointed index or judge command only to finish unattempted turns. Results and timing can differ.

```sh
git -C "$ROOT" archive 8a0178bf98b5dd33e689b874cebb0b1f8aeb616f src | tar -xf - -C "$RUN"
export PYTHONPATH="$RUN/src"
node upstream.mjs prepare "$RUN/live" "$LAB" "$DOC"
python3.11 audit.py index "$RUN/live" "$DOC" --port "$PORT"
python3.11 audit.py board "$RUN/live" "$DOC"
python3.11 audit.py judge "$RUN/live" "$DOC" --port "$PORT"
python3.11 audit.py seal "$RUN/live" "$DOC"
node upstream.mjs grade "$RUN/live" "$LAB"
python3.11 summarize.py "$RUN/live" "$RUN/live-result.json"
```

## Check the evidence windows

The post-run checker validates recorded choices and source ownership without consulting the answer key. With the optional final flag it also repeats the authenticated local service operations in an empty scratch database. This reconstructs the board from recorded model choices, not fresh model output. Use the same exported service version and the same public fixture created above. The original run inserted all 57 valid observations in a burst. Ranking depends on time and recent pressure, so a replay that pauses for a minute mid-burst could differ.

```sh
python3.11 verify_views.py "$RUN/case" "$DOC" --trace traces
# Optional service replay. Requires port 8743 and the exported PYTHONPATH above.
python3.11 verify_views.py "$RUN/case" "$DOC" --trace traces --rebuild
```

The pair parser rejects an entire response on an invalid reference, self-pair or pair without a focus passage. The exact-quote check uses the complete public source line before the original checker and grader run. A worker may find a contradiction entirely inside its private assignment. Cross-file recall and cooperation across workers measure different things. Private here means the script chose the model's context. Any trusted client with the workspace credential can read the stored context. This is not a test of tenant isolation.

Each recorded completion's request fingerprint covers all model settings and input messages. Valid choices are stored as numbers or normalized pairs. Rejected free text, model reasoning, credentials, quotations, lookup terms, document filenames and unfiltered grader details are omitted. The replay verifies visible evidence and regenerates the same ordered pair sets. It cannot verify the original model's internal reasoning or guarantee an identical new sample.

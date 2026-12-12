#!/usr/bin/env bash
# Replay the published experiment locally without any models, requests or external data.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root/research/swarm"
baseline=8a0178bf98b5dd33e689b874cebb0b1f8aeb616f
typed=81d83804ecd4a9877510865d7f074a6c25c9f1ae
git merge-base --is-ancestor "$baseline" HEAD
git merge-base --is-ancestor "$typed" HEAD
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
git -C "$root" archive "$baseline" src | tar -xf - -C "$scratch"
(cd "$scratch" && shasum -a 256 -c "$root/research/swarm/service.sha256")
for file in SHA256SUMS fixtures.sha256 authors-freeze.sha256 read-freeze.sha256 audit.sha256 publication.sha256 digest-freeze.sha256; do
    shasum -a 256 -c "$file"
done
for folder in cpython cpython-openjev; do
    (cd "$folder" && shasum -a 256 -c SHA256SUMS && shasum -a 256 -c freeze.sha256)
done

export PYTHONPATH="$scratch/src"
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
python check_fixtures.py
python test_contract.py
python policy_check.py --root observations
python audit.py --root observations --out "$scratch/results.json"
cmp results.json "$scratch/results.json"
python diagnostics.py --root observations --study results.json --out "$scratch/diagnostics.json"
cmp diagnostics.json "$scratch/diagnostics.json"
python digest.py audit --root observations --store digest --out "$scratch/digest.json"
cmp digest-results.json "$scratch/digest.json"
PYTHONPATH="$PWD/cpython:$PYTHONPATH" python cpython-openjev/check_changes.py
node --check report.js
python build.py --out "$scratch/swarm.html"
cmp swarm.html "$scratch/swarm.html"

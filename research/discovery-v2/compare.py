"""Pair two complete discovery/check.py replays, one per checkout."""

import argparse
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path


def paired(before, after):
    old, new = (json.loads(path.read_text())["rows"] for path in (before, after))
    for a, b in zip(old, new, strict=True):
        # Same publication sequence, profiles, ground truth and control opportunities.
        for key in ("project", "seed", "agent", "profile", "board", "split", "relevant",
                    "early_inbox", "late_inbox", "outside"):
            if a[key] != b[key]:
                raise ValueError(f"Unpaired {key}")
        yield a, b


def summarize(rows):
    by_reader = defaultdict(list)
    by_project = defaultdict(int)
    available, found = set(), set()
    first = 0
    for row in rows:
        key = row["project"], row["agent"]
        ids = row["selected"]["personal"]
        positives = set(row["relevant"])
        opportunities = positives - set(row["early_inbox"])
        available.update((*key, mid) for mid in opportunities)
        found.update((*key, mid) for mid in opportunities.intersection(ids))
        hits = len(positives.intersection(ids))
        by_reader[key].append(hits)
        by_project[row["project"]] += hits
        first += bool(ids and ids[0] in positives)
    hits = [n for values in by_reader.values() for n in values]
    return dict(pages=len(rows), hits=sum(hits), first=first, mean=statistics.mean(hits),
                variance=statistics.pvariance(hits), p10=sorted(hits)[(len(rows)-1)//10],
                projects=dict(by_project), opportunities=len(available), discoveries=len(found),
                eligible_readers=len({key[:2] for key in available}),
                reached_readers=len({key[:2] for key in found}), misses=sorted(available - found))


def interval(groups):
    """Project bootstrap for a ratio. Skip draws with an empty denominator."""
    rng = random.Random(237)
    draws = []
    for _ in range(2000):
        sampled = rng.choices(groups, k=len(groups))
        denominator = sum(n for _, n in sampled)
        if denominator:
            draws.append(sum(x for x, _ in sampled) / denominator)
    draws.sort()
    return [draws[int(p * len(draws))] for p in (.025, .975)] if draws else []


def signals(rows):
    projects = sorted({r["project"] for r in rows})
    result = {}
    for label in ("Shared tag ", "Shared module ", "Role · ", "Profile · ", "Explore · ", "Discount "):
        groups = []
        for project in projects:
            errors = [m["id"] not in r["relevant"] for r in rows if r["project"] == project
                      for m in r["detail"] if label in m["reason"]]
            groups.append((sum(errors), len(errors)))
        result[label.strip()] = dict(wrong=sum(w for w, _ in groups), shown=sum(n for _, n in groups),
                                     error_interval=interval(groups))
    return result


def compare(pairs):
    old, new = zip(*(p for p in pairs if p[0]["split"] != "dev"))
    if len(old) != 90:
        raise ValueError("Expected 90 evaluation pages")
    a, b = summarize(old), summarize(new)
    passed = (b["hits"] >= a["hits"] and b["discoveries"] >= a["discoveries"]
              and (b["hits"] > a["hits"] or b["discoveries"] > a["discoveries"])
              and b["reached_readers"] >= a["reached_readers"] and b["first"] >= a["first"] - 3)
    deltas = [(b["projects"][p] - a["projects"][p], sum(r["project"] == p for r in old))
              for p in sorted(a["projects"])]
    return dict(passed=passed, baseline=a, candidate=b, paired_mean_change_interval=interval(deltas),
                baseline_signals=signals(old), candidate_signals=signals(new),
                development=[summarize([pair[k] for pair in pairs if pair[0]["split"] == "dev"])
                             for k in (0, 1)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("pages", type=Path)
    args = parser.parse_args()
    pairs = list(paired(args.baseline, args.candidate))
    result = compare(pairs)
    with args.pages.open("x", encoding="utf-8") as f:
        for a, b in pairs:
            row = {key: a[key] for key in ("project", "agent", "seed", "profile", "relevant", "outside")}
            row.update(baseline=a["selected"]["personal"], candidate=b["selected"]["personal"])
            print(json.dumps(row, ensure_ascii=False), file=f)
    print(json.dumps(result, indent=2, sort_keys=True))

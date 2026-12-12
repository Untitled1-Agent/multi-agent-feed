"""Reproducible read-side discovery check. Run from repository root with PYTHONPATH=src."""

import argparse
import json
import random
import statistics
import tempfile
from pathlib import Path

from multiagentfeed.store import Store

DATA = Path("research/routing/data")
SEEDS = (11, 23, 47)
ARMS = ("latest", "inbox", "early", "personal")


def replay(path, project, posts, variant):
    board = Store(path, legacy=variant != "personal")
    for author in sorted({p["author"] for p in posts}):
        board.register(author)

    def readers():
        for agent, profile in project["agents"].items():
            board.register(agent, **profile)

    if variant == "early":
        readers()
    by_id = {}
    for post in posts:
        # Only the public fields are written. Scores and roles never see labels.
        row = board.post(**{k: post[k] for k in ("author", "body", "tags", "type")})
        by_id[row["id"]] = post["id"]
    if variant != "early":
        readers()
    if variant == "personal":
        return {agent: [dict(id=by_id[m["id"]], score=m["score"], reason=m["reason"],
                             exploration=m["exploration"])
                        for m in board.for_you(agent)["messages"]] for agent in project["agents"]}
    return {agent: [by_id[m["id"]] for m in board.feed(inbox=agent, limit=100)["messages"]]
            for agent in project["agents"]}


def measure(project, seed):
    name = project["project"]
    posts = [json.loads(line) for line in (DATA / (project["split"] + ".jsonl")).read_text().splitlines()]
    posts = [p for p in posts if p["project"] == name and "@" not in p["body"] and not p.get("reply_to")]
    assert posts and {p["author"] for p in posts} <= {"x", "y", "z"}
    assert sum(sorted((len(p["body"]) for p in posts), reverse=True)[:4]) <= 4000
    random.Random(seed).shuffle(posts)
    with tempfile.TemporaryDirectory() as tmp:
        views = {k: replay(Path(tmp) / k, project, posts, k) for k in ARMS[1:]}
    for agent, profile in project["agents"].items():
        relevant = {p["id"] for p in posts if agent in p["relevant"]}
        picks = views["personal"][agent]
        inbox = views["early"][agent]
        available = relevant - set(inbox)
        selected = dict(latest=[p["id"] for p in posts[-4:][::-1]],
                        early=inbox[:4], inbox=views["inbox"][agent][:4],
                        personal=[p["id"] for p in picks])
        incidental = available.intersection(selected["personal"])
        yield dict(project=name, split=project["split"], seed=seed, agent=agent,
                   profile=profile, board=[p["id"] for p in posts], relevant=sorted(relevant),
                   early_inbox=inbox, late_inbox=views["inbox"][agent], selected=selected, detail=picks,
                   outside=sorted(available), discovered=sorted(incidental),
                   hits={k: len(relevant.intersection(ids)) for k, ids in selected.items()})


def summary(rows):
    by_project = {p: [r for r in rows if r["project"] == p] for p in sorted({r["project"] for r in rows})}
    result = {}
    for arm in (*ARMS, "explore", "matched"):
        groups = []
        for examples in by_project.values():
            if arm in ARMS:
                chosen = [r["selected"][arm] for r in examples]
            else:
                chosen = [[m["id"] for m in r["detail"] if m["exploration"] == (arm == "explore")]
                          for r in examples]
            count = sum(map(len, chosen))
            correct = sum(len(set(ids) & set(r["relevant"])) for ids, r in zip(chosen, examples))
            groups.append((count, correct))
        n = len(rows)
        count = sum(v[0] for v in groups)
        hits = sum(v[1] for v in groups)
        rng = random.Random(237)
        samples = []
        for _ in range(2000):
            boot = rng.choices(groups, k=len(groups))
            picked = sum(g[0] for g in boot)
            if picked:
                samples.append(1 - sum(g[1] for g in boot) / picked)
        samples.sort()
        result[arm] = dict(picks=count, correct=hits, errors=count-hits, mean=hits/n,
                           error_interval=[samples[int(p * len(samples))] for p in (.025, .975)] if samples else [])
    return result


def run():
    projects = json.loads((DATA / "projects.json").read_text()) + json.loads((DATA / "fresh-projects.json").read_text())
    rows = [r for p in projects for seed in SEEDS for r in measure(p, seed)]
    assert len(rows) == 8 * 6 * len(SEEDS)
    test = [r for r in rows if r["split"] != "dev"]
    summary_test = summary(test)
    readers = {(r["project"], r["agent"]) for r in test}
    finds = {(r["project"], r["agent"]) for r in test if r["discovered"]}
    possible = {(r["project"], r["agent"]) for r in test if r["outside"]}
    passed = (summary_test["personal"]["mean"] > max(summary_test[k]["mean"] for k in ("inbox", "latest"))
              and len(finds) >= len(readers)/2)
    per_reader = []
    for project, agent in sorted({(r["project"], r["agent"]) for r in rows}):
        examples = [r for r in rows if (r["project"], r["agent"]) == (project, agent)]
        hits = [r["hits"]["personal"] for r in examples]
        per_reader.append(dict(project=project, agent=agent, mean=statistics.mean(hits),
                               variance=statistics.pvariance(hits), p10=min(hits)))
    return dict(passed=passed, readers=len(readers), discovery_profiles=len(finds), possible=len(possible),
                test=summary_test, development=summary([r for r in rows if r["split"] == "dev"]),
                per_reader=per_reader, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run()
    with args.output.open("x") as stream:
        print(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2), file=stream)
    print({k: v for k, v in result.items() if k not in ("rows", "per_reader")})

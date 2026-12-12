"""Reproduce the three routing stages. Run with multiagentfeed importable."""
import argparse
import hashlib
import itertools
import json
import random
import tempfile
from pathlib import Path
from statistics import mean, pstdev

from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.store import MENTION, Store, validate_tags

from ranking_v1 import rank

HERE = Path(__file__).resolve().parent
SPLITS = ('dev', 'validation', 'test')
AGENTS = tuple('abcdef')
PUBLISHERS = tuple('xyz')
SEEDS = (42, 43, 44)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with path.open('x', encoding='utf-8') as file:
        json.dump(data, file, ensure_ascii=False, sort_keys=True, indent=2)
        file.write('\n')


def cases(folder, split):
    manifest = read(HERE / 'split-v1.json')
    projects = folder / 'projects.json'
    assert sha(projects) == manifest['projects_sha256']
    info = {p["project"]: p for p in read(projects) if p["split"] == split}
    assert sorted(info) == sorted(p for p, s in manifest["assignment"].items() if s == split)
    path = folder / (split + '.jsonl')
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    assert len({r['id'] for r in rows}) == len(rows)
    assert {r['project'] for r in rows} == set(info)
    for r in rows:
        assert r['author'] in PUBLISHERS and set(r['relevant']) <= set(AGENTS)
        assert len(set(r['relevant'])) == len(r['relevant'])
    return info, rows


def roster(p):
    assert set(p["agents"]) == set(AGENTS)
    return [AgentProfile(a, v['role'].strip(), "", set(validate_tags(v['tags'])))
            for a, v in p["agents"].items()] + [AgentProfile(a, "", "") for a in PUBLISHERS]


def model_post(row):
    body = row["body"].strip()
    return Post(str(row['id']), row["author"], 0, PostType(row["type"]), "", body,
                set(validate_tags(row["tags"])), set(MENTION.findall(body)))


def store_results(info, rows, factory=Store):
    """Call the workspace, including the SQL candidate filter, for the exact baseline."""
    hits = {r["id"]: {} for r in rows}
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, project) in enumerate(info.items()):
            board = factory(Path(tmp) / str(i))
            for person in roster(project):
                board.register(person.agent_id, person.role, sorted(person.active_tags))
            ids = {}
            for row in rows:
                if row["project"] != name:
                    continue
                saved = board.post(row["author"], row["body"], row["type"], row["tags"])
                ids[saved["id"]] = row["id"]
            for recipient in AGENTS:
                page = board.feed(inbox=recipient, limit=100)
                assert not page["more"]
                for msg in page["messages"]:
                    hits[ids[msg["id"]]][recipient] = {
                        "urgent": msg["urgency"] == "urgent", "reason": msg["reason"]}
    return [hits[r["id"]] for r in rows]


def compare(info, rows, params):
    people = {p: roster(v) for p, v in info.items()}
    ranked = []
    for row in rows:
        post = model_post(row)
        recipients = rank(post, people[row["project"]], **params)
        hits = {h.agent_id: {"urgent": h.urgent, "reason": h.reason, "score": round(h.score, 8)}
                for h in recipients}
        assert len(hits) == len(recipients) and set(hits) <= set(AGENTS)
        assert all(hits[a]["urgent"] for a in post.mentions if a in AGENTS)
        ranked.append(hits)
    return ranked


def control(rows, seed=None):
    rng = random.Random(seed) if seed is not None else None
    results = []
    for r in rows:
        direct = model_post(r).mentions & set(AGENTS)
        remaining = sorted(set(AGENTS) - direct)
        picked = remaining if rng is None else rng.sample(remaining, min(len(remaining), 1))
        results.append({a: {"urgent": a in direct, "reason": "Direct" if a in direct else
                                  ("Broadcast" if rng is None else "Random")} for a in [*direct, *picked]})
    return results


def counts(r, hits):
    gold = set(r["relevant"])
    return (len(gold & hits.keys()), len(hits.keys() - gold), len(gold - hits.keys()),
            len(AGENTS) - len(gold | hits.keys()))


def metrics(values):
    values = list(values)
    tp, fp, fn, tn = map(sum, zip(*values))
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, f1=2 * tp / max(1, 2 * tp + fp + fn),
                recall=tp / max(1, tp + fn), precision=tp / max(1, tp + fp),
                fpr=fp / max(1, fp + tn), sent=(tp + fp) / len(values))


def summarize(rows, predictions):
    return metrics(counts(r, h) for r, h in zip(rows, predictions, strict=True))


def order(entry):
    m = entry["metrics"]
    return (max(m["sent"] - 2, 0) + max(m["fpr"] - 0.1, 0),
            -m["f1"], -m["recall"], m["sent"])


def grid(family, values):
    keys = list(values)
    for row in itertools.product(*values.values()):
        yield {"method": family, **dict(zip(keys, row))}


def edge_tests(params):
    people = [AgentProfile(a, "", "") for a in "abcdefx"]
    people.append(AgentProfile('z', "Specialist", "", {"rare:phrase"}))
    for mentions, reply, expected in [(set("abcde"), "f", set("abcdef")), ({"x","b"}, "b", {"b"}),
                                      (set(), "x", set())]:
        post = Post("edge", "x", 0, PostType.STATUS, "", "", mentions=mentions, reply_to_author=reply)
        hits = rank(post, people, **params)
        assert len(hits) == len(expected) and {h.agent_id for h in hits if h.urgent} == expected
    post = Post("edge", "x", 0, PostType.CONTRADICTION, "", "Specialist", {"rare:phrase"})
    hits = rank(post, people, **params)
    # With only one nonempty profile, low IDF can legitimately cause abstention.
    assert not hits or (len(hits) == 1 and hits[0].agent_id == "z" and hits[0].urgent)
    for i, p in enumerate(people[:-1]):
        p.role = f"Independent unrelated task {i}"
    hits = rank(post, people, **params)
    assert len(hits) == 1 and hits[0].agent_id == "z" and hits[0].urgent


def run(folder, dest, split):
    inputs = [HERE / name for name in ['preregistration-v1.md','controls-v1.md','split-v1.json',
                                      'grid-v1.json','ranking_v1.py','experiment_v2.py']]
    inputs += [folder / 'projects.json', folder / (split + '.jsonl')]
    stage = SPLITS.index(split)
    if stage:
        previous = dest / (SPLITS[stage-1] + '-v1.json')
        prior = read(previous)
        for path in inputs[:-1]:
            assert prior['hashes'][path.name] == sha(path), path
        inputs.append(previous)
    info, rows = cases(folder, split)
    out = {'split': split, 'hashes': {p.name: sha(p) for p in inputs}, 'messages': len(rows)}
    configs = read(HERE / 'grid-v1.json')['tuning']
    if split == "dev":
        out['grid'] = {}
        out['shortlist'] = {}
        for family, options in configs.items():
            runs = [{'params': p, 'metrics': summarize(rows, compare(info, rows, p))}
                    for p in grid(family, options)]
            out['grid'][family] = runs
            out['shortlist'][family] = min(runs, key=order)['params']
    else:
        out['shortlist'] = prior['shortlist']

    for params in out['shortlist'].values():
        edge_tests(params)
    policies = {'baseline': store_results(info, rows), 'broadcast': control(rows)}
    random_scores = []
    for seed in SEEDS:
        random_hits = control(rows, seed)
        if seed == SEEDS[0]:
            policies['random'] = random_hits
        random_scores.append(summarize(rows, random_hits)['f1'])
    out['random'] = {"seeds": SEEDS, "f1": random_scores, "mean": mean(random_scores),
                     "sd": pstdev(random_scores), "p10_nearest_rank": min(random_scores)}
    for family in configs:
        policies[family] = compare(info, rows, out['shortlist'][family])
    out['metrics'] = {k: summarize(rows, v) for k, v in policies.items()}
    if split == 'validation':
        out["choice"] = min(configs, key=lambda k: order({"metrics": out['metrics'][k]}))
    if split == 'test':
        out["choice"] = prior["choice"]
        picked = out["metrics"][out["choice"]]
        base = out["metrics"]["baseline"]
        out['gate'] = {
            'f1_gain': picked['f1'] - base['f1'] >= 0.05,
            'recall': picked['recall'] >= base['recall'],
            'delivery_budget': picked['sent'] <= 2.0,
            'false_pass_budget': picked['fpr'] <= 0.10,
            'direct_and_self': True,  # assertions in compare and edge_tests
        }
    out['trace'] = [{"id":row["id"], "hits":{k:pred[i] for k,pred in policies.items()}}
                    for i,row in enumerate(rows)]
    dest.mkdir(parents=True, exist_ok=True)
    write(dest / (split + '-v1.json'), out)
    print(json.dumps({k:v for k,v in out.items() if k not in ('grid','trace','hashes')},indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HERE / "data")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--stage", choices=SPLITS, required=True)
    args = parser.parse_args()
    run(args.data, args.out, args.stage)

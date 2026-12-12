"""Descriptive paired uncertainty and local scaling checks for the fixed router."""
import argparse
import math
import random
import statistics
import time
from collections import Counter
from pathlib import Path

from experiment_v2 import (AGENTS, HERE, SPLITS, cases, counts, metrics, model_post,
                           read, roster, sha, summarize, write)
from multiagentfeed.models import AgentProfile
from ranking_v1 import rank


def upper(k, n, probability=.025):
    """Solve BinomCDF(k;n,p) = .025, including the zero-event case."""
    if k == n:
        return 1.
    if k == 0:
        return 1 - probability ** (1 / n)
    lo, hi = 0., 1.
    for _ in range(50):
        p = (lo + hi) / 2
        tail = math.fsum(math.comb(n, i)*p**i*(1-p)**(n-i) for i in range(k + 1))
        if tail < probability:
            hi = p
        else:
            lo = p
    return (lo + hi) / 2


def cp(k,n):
    if n == 0:
        return [None, None]
    return [1 - upper(n-k,n), upper(k,n)]


def interval(xs):
    xs = sorted(xs)
    return [xs[math.ceil(q*len(xs))-1] for q in (.025, .975)]


def diagnostics(rows, policies, chosen):
    cfg = read(HERE / 'grid-v1.json')['bootstrap']
    rng = random.Random(cfg['seed'])
    stats = {k: [counts(r,h) for r,h in zip(rows,hits,strict=True)] for k,hits in policies.items()}
    paired = []
    draws = {p:[] for p in policies}
    for _ in range(cfg['replicates']):
        indices = rng.choices(range(len(rows)), k=len(rows))
        for p, sample in stats.items():
            draws[p].append(metrics(sample[i] for i in indices))
        paired.append(draws[chosen][-1]['f1'] - draws['baseline'][-1]['f1'])
    report = {}
    for p, hits in policies.items():
        m = summarize(rows,hits)
        negatives = m['fp'] + m['tn']
        direct, ordinary = Counter(), Counter()
        for row, h in zip(rows,hits,strict=True):
            for agent in h:
                section = direct if agent in model_post(row).mentions else ordinary
                section['sent'] += 1
                section['fp'] += int(agent not in row['relevant'])
        paths = {name:{'sent':c['sent'], 'fp':c['fp'], 'ci':cp(c['fp'],negatives)}
                 for name,c in [('direct',direct),('other',ordinary)]}
        report[p] = {'observed':m, 'paths':paths, 'cp':cp(m['fp'],negatives),
                     'intervals': {k:interval([v[k] for v in draws[p]])
                                   for k in ('fp','sent','f1','recall','precision','fpr')}}
    return {'paired_f1':interval(paired), 'table': report}


def scaling(params,info,rows):
    """Pure CPU only. Pad with unrelated synthetic profiles, rotate real dev messages."""
    out = []
    for n in (9, 100, 1000, 10000):
        pool = {}
        for slug, project in info.items():
            pool[slug] = roster(project) + [
                AgentProfile(f'worker-{i}', f'Owner of module number {i}', '', {f'part:{i}'})
                for i in range(n - 9)]
        rng = random.Random(20261212)
        items = [(model_post(r), pool[r['project']]) for r in rng.choices(rows, k=33)]
        times, sent = [], []
        for i, (post, people) in enumerate(items):
            start = time.perf_counter_ns()
            hits = rank(post,people,**params)
            end = time.perf_counter_ns()
            if i>=3:
                times.append((end-start)/1e6)
                sent.append(len(hits))
        times.sort()
        out.append(dict(n=n,sent=statistics.mean(sent),total_sent=sum(sent),median_ms=statistics.median(times),p95_ms=times[28],ms=times))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=HERE / 'data')
    parser.add_argument('--out', type=Path, default=HERE / 'results')
    parser.add_argument('--time', action='store_true')
    args = parser.parse_args()
    result = read(args.out / "test-v1.json")
    chosen = result['choice']
    _, rows = cases(args.data,"test")
    policies = {name:[r['hits'][name] for r in result['trace']] for name in result['metrics']}
    neural = read(args.out / "test-neural-v1.json")
    for key,v in neural['policies'].items():
        policies[key] = [dict.fromkeys(picks) for picks in v['picks']]
    report = diagnostics(rows, policies, chosen)
    write(args.out / 'diagnostics-v1.json', report)
    if args.time:
        write(args.out / 'timing-v1.json', scaling(result['shortlist'][chosen], *cases(args.data,"dev")))

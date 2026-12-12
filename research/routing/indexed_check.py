"""Measure reused production profile indexes separately from rebuild and scan."""
import argparse
import random
import statistics
import time

from pathlib import Path
from experiment_v2 import HERE, cases, model_post, roster, write
from multiagentfeed.models import AgentProfile
from multiagentfeed.ranking import ProfileIndex


def run(info,rows):
    measurements = []
    for n in (9,100,1000,10000):
        pool = {}
        elapsed = []
        for slug, project in info.items():
            people = roster(project)+[
                AgentProfile(f'worker-{i}', f'Owner of module number {i}', '', {f'part:{i}'})
                for i in range(n - 9)]
            roster_map={p.agent_id:p for p in people}
            start=time.perf_counter_ns()
            pool[slug]=ProfileIndex(roster_map)
            elapsed.append((time.perf_counter_ns()-start)/1e6)
        for stress in (False,True):
            rng=random.Random(20261212)
            items = [(model_post(r), pool[r['project']]) for r in rng.choices(rows,k=33)]
            times, sent = [], []
            for i,(post,index) in enumerate(items):
                if stress:
                    post.body += " module"
                start=time.perf_counter_ns()
                hits=index.rank(post)
                end=time.perf_counter_ns()
                if i>=3:
                    times.append((end-start)/1e6)
                    sent.append(len(hits))
            times.sort()
            measurements.append(dict(n=n,dense=stress,sent=statistics.mean(sent),
                index_ms=statistics.median(elapsed),median_ms=statistics.median(times),
                p95_ms=times[28],ms=times))
    return measurements


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--out',type=Path,default=HERE/'results')
    args=parser.parse_args()
    measured=run(*cases(args.data,'dev'))
    print([{k:v for k,v in m.items() if k!='ms'} for m in measured])
    write(args.out/'indexed-v1.json',measured)

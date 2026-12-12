"""One sequential local stream over 192 fictional messages, repeated three times."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.store import MENTION
from encoder import Encoder
from semantic import SemanticIndex


def stream(root, routing):
    encoder = Encoder(root/'model')
    src = routing/'data'
    indexes = {}
    for filename in ('projects.json', 'fresh-projects.json'):
        for p in json.loads((src/filename).read_text()):
            profiles = {a: AgentProfile(a,v['role'],'',set(v['tags'])) for a,v in p['agents'].items()}
            profiles.update({a:AgentProfile(a,'','') for a in 'xyz'})
            indexes[p['project']] = SemanticIndex(profiles,encoder)
    work = []
    for split in ('dev','validation','test','fresh'):
        for line in (src/(split+'.jsonl')).read_text().splitlines():
            r = json.loads(line)
            post = Post(r['id'],r['author'],len(work),PostType(r['type']),'',r['body'],set(r['tags']),
                        set(MENTION.findall(r['body'])))
            work.append((indexes[r['project']],post))
    assert len(work)==192
    for index,post in work[:10]:
        index.rank(post)
    rates = []
    for _ in range(3):
        start = perf_counter()
        picked = sum(len(index.rank(post)) for index,post in work)
        elapsed = perf_counter()-start
        assert picked == 176
        rates.append(round(len(work)/elapsed,2))
    return {'posts_per_second':rates,'median':median(rates),'posts':len(work),'sends':picked}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--routing',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a = p.parse_args()
    result = stream(a.root,a.routing)
    (a.out/'throughput.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)

"""Re-evaluate the earlier board corpus with a policy frozen elsewhere."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.store import MENTION
from encoder import Encoder
from semantic import SemanticIndex


def tallies(rows, policy, reader=None):
    counts = dict(sends=0, right=0, needed=0)
    for r in rows:
        audience = set(r[policy])
        useful = set(r['relevant'])
        if reader is not None:
            audience &= {reader}
            useful &= {reader}
        counts['sends'] += len(audience)
        counts['needed'] += len(useful)
        counts['right'] += len(audience & useful)
    return counts


def compare(src, encoder):
    read = lambda name: (src/name).read_text(encoding="utf-8")
    projects = json.loads(read('data/projects.json')) + json.loads(read('data/fresh-projects.json'))
    rows, prior = [], {}
    for split in ('dev','validation','test','fresh'):
        rows.extend(json.loads(r) for r in read('data/'+split+'.jsonl').splitlines())
        prior.update({r['id']:r['hits'] for r in json.loads(read('results/'+split+'-v1.json'))['trace']})
    assert len(rows)==len(prior)==192
    methods = ('baseline','hybrid','semantic','dense2')
    records = []
    viewers = {}
    for p in projects:
        profiles = {a:AgentProfile(a, v['role'], '', set(v['tags'])) for a,v in p['agents'].items()}
        profiles.update({a:AgentProfile(a, '', '') for a in 'xyz'})
        index = SemanticIndex(profiles,encoder)
        subset = []
        for i,r in enumerate(rows):
            if r['project'] != p['project']:
                continue
            post = Post(r['id'],r['author'],i,PostType(r['type']),'',r['body'],set(r['tags']),
                        set(MENTION.findall(r['body'])))
            item = {k:r[k] for k in ('id','project','relevant','model')}
            item['baseline'] = sorted(prior[r['id']]['baseline'])
            item['hybrid'] = sorted(h.agent_id for h in index.sparse.rank(post))
            assert item['hybrid']==sorted(prior[r['id']]['hybrid'])
            for mode, kwargs in [('semantic',{}),('dense2',{'threshold':-1.})]:
                hits = index.rank(post, **kwargs)
                item[mode] = sorted(h.agent_id for h in hits)
                direct = (post.mentions & profiles.keys()) - {post.author_id}
                assert direct <= {h.agent_id for h in hits if h.urgent}
                assert post.author_id not in item[mode]
            subset.append(item)
        assert len(subset)==24
        records.extend(subset)
        viewers[p['project']] = {a:{k:tallies(subset,k,a) for k in methods} for a in p['agents']}
    return dict(results={k:tallies(records,k) for k in methods}, viewers=viewers, records=records)


def latency(fn, n=100):
    for _ in range(10):
        fn()
    samples = []
    for _ in range(n):
        start = perf_counter()
        fn()
        samples.append((perf_counter()-start)*1000)
    return dict(p50=round(median(samples),5), p95=round(float(np.quantile(samples,.95)),5))


def benchmark(encoder):
    text = 'Can we release the new checkout to partner accounts after the billing retry?'
    post = Post('probe','sender',0,PostType.STATUS,'',text)
    query = encoder.encode([text])[0]
    output = {'encode':latency(lambda:encoder.encode([text])), 'rosters':{}}
    for size in (10,100,1000,10000):
        profiles = {}
        for i in range(size):
            agent = f'r{i:05}'
            text_role = ('Manage billing and partner accounts' if i==0 else
                         'Review monthly volume for warehouse number '+str(i))
            profiles[agent] = AgentProfile(agent,text_role,'')
        start = perf_counter()
        index = SemanticIndex(profiles,encoder)
        setup = round((perf_counter()-start)*1000,2)
        query3 = lambda: index.rank(post,threshold=-1.,cap=3)
        output['rosters'][size] = {'profile_setup_ms':setup,'matrix_bytes':index.matrix.nbytes,
                                   'dot':latency(lambda:index.matrix@query),
                                   'rank3':latency(query3), 'inbox':latency(lambda:index.rank(post))}
        print('roster',size,output['rosters'][size],flush=True)
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--routing',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--timings',action='store_true')
    a = p.parse_args()
    start = perf_counter()
    encoder = Encoder(a.root/'model')
    setup = round((perf_counter()-start)*1000,2)
    a.out.mkdir(exist_ok=True, parents=True)
    result = compare(a.routing,encoder)
    (a.out/'retrospective.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print(result['results'],flush=True)
    if a.timings:
        timings = benchmark(encoder)
        timings['model_setup_ms'] = setup
        (a.out/'latency.json').write_text(json.dumps(timings,sort_keys=True,indent=2)+'\n')

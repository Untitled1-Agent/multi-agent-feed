"""Secondary, deterministic availability checks without fabricated model decisions."""
import argparse
import json
from pathlib import Path
import random

from fixtures import generate
from multiagentfeed.models import Post,PostType
from multiagentfeed.swarm_rank import SwarmIndex
from publish import SIZES


def availability(board,n,mode):
    workers=generate(n)
    by_agent={w['id']:w for w in workers}
    imports=mode!='no_import'
    rows=[dict(id=w['id'],generation=1,task=w['task'],role=w['role'],
               tags=json.dumps(w['tags']),files=json.dumps(w['files']),
               dependencies=json.dumps(w['dependencies'] if imports else [])) for w in workers]
    index=SwarmIndex(rows)
    queues={w['id']:[] for w in workers}
    for mid,raw in board['posts'].items():
        author=by_agent[raw['author']]
        post=Post(mid,author['id'],int(mid),PostType.STATUS,'',raw['body'],set(author['post_tags']))
        recent=board['pressure'][mid] if mode!='quiet' else 0
        deps=author['post_dependencies'] if imports else []
        for hit in index.rank(post,author['post_files'],deps,recent):
            weight=hit.score+.05*board['arrival_ms'][mid]/3600000
            queues[hit.agent_id].append((weight,int(mid),author['event']))
    available=0
    four=0
    for agent,hits in queues.items():
        ranked=sorted(hits,reverse=True)
        if mode=='live':
            assert [mid for _,mid,_ in ranked]==[r['id'] for r in board['ranked'][agent]]
        needed=by_agent[agent]['query']
        available+=any(event==needed for _,_,event in ranked)
        four+=any(event==needed for _,_,event in ranked[:4])
    return dict(deliveries=sum(map(len,queues.values())),queued=available,top4=four)


def paired(rows,arm):
    deltas={}
    for r in rows:
        key=r['project']
        delta=int(r['grounded'])*((r['arm']=='C')-(r['arm']==arm))
        deltas[key]=deltas.get(key,0)+delta
    values=[deltas[k] for k in sorted(deltas)]
    n=5*len(values)
    result={'delta':sum(values)/n,'ci':None}
    if len(values)>1:
        rng=random.Random(12122026)
        sampled=sorted(sum(rng.choice(values) for _ in values)/n for _ in range(10000))
        result['ci']=[sampled[249],sampled[9749]]
    return result


def summarize(root,study,sizes):
    out={}
    for n in sizes:
        board=json.loads((root/f'board-{n}.json').read_text())
        rows=[r for r in study['rows'] if r['size']==n]
        hold={name:availability(board,n,name) for name in ('live','no_import','quiet')}
        hold['paired']={arm:paired(rows,arm) for arm in ('B4','A','Ball')}
        hold['aligned']=sum(r['aligned'] and r['arm']=='C' for r in rows)
        out[n]=hold
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--study',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--sizes',nargs='+',type=int,choices=SIZES,default=SIZES)
    args=p.parse_args()
    result=summarize(args.root,json.loads(args.study.read_text()),args.sizes)
    with args.out.open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
        out.write('\n')
    print(result)

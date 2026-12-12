"""Recompute C delivery membership and scores from frozen inputs without network calls."""
import argparse
import json
from pathlib import Path

from fixtures import generate
from multiagentfeed.models import Post,PostType
from multiagentfeed.swarm_rank import SwarmIndex, cutoff
from publish import SIZES


def verify(root,n):
    workers=generate(n)
    profile={w['id']:w for w in workers}
    b=json.loads((root/f'board-{n}.json').read_text())
    rows=[dict(id=w['id'],generation=1,task=w['task'],role=w['role'],
               tags=json.dumps(w['tags']),files=json.dumps(w['files']),
               dependencies=json.dumps(w['dependencies'])) for w in workers]
    index=SwarmIndex(rows)
    reconstructed={w['id']:{} for w in workers}
    for mid,raw in b['posts'].items():
        author=profile[raw['author']]
        post=Post(mid,author['id'],int(mid),PostType.STATUS,'',raw['body'],set(author['post_tags']))
        recent=b['pressure'][mid]
        for hit in index.rank(post,author['post_files'],author['post_dependencies'],recent):
            assert hit.agent_id!=author['id']
            assert mid not in reconstructed[hit.agent_id]
            assert hit.score>=cutoff(n,recent)
            reconstructed[hit.agent_id][mid]=hit.score
    for a,hits in reconstructed.items():
        actual=b['ranked'][a]
        assert set(hits)=={str(r['id']) for r in actual}
        for r in actual:
            assert abs(hits[str(r['id'])]-r['score'])<1e-10
        ordered=sorted(hits,key=lambda i:(hits[i]+.05*b['arrival_ms'][i]/3600000,int(i)),reverse=True)
        assert [int(i) for i in ordered]==[r['id'] for r in actual]
    print(n,'agents,',sum(len(r) for r in reconstructed.values()),'deliveries verified')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--sizes',nargs='+',type=int,choices=SIZES,default=SIZES)
    args=p.parse_args()
    for size in args.sizes:
        verify(args.root,size)

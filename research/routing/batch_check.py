"""Exploratory paired check of smaller System One requests versus frozen panel decisions."""
import argparse
import json
import statistics
import time
from pathlib import Path

from experiment_v2 import HERE, cases, read, sha, summarize, write
from neural_v1 import batches, verdict
from typed_v1 import blend


def main(args):
    teams,rows=cases(args.data,'test')
    original=args.raw/'test-scores-v1.jsonl'
    bounded=args.raw/'test-bounded-v1.jsonl'
    reference=args.out/'test-neural-v1.json'
    panel=read(reference)['policies']['verdict_bounded']
    records=batches(teams,rows,original)
    if args.collect:
        with bounded.open('x',encoding='utf-8') as f:
            for r,record in zip(rows,records,strict=True):
                agents=teams[r['project']]['agents']
                order=list(record['lexical'])[:3]
                roles=[agents[a]['role'].strip() or ', '.join(sorted(agents[a]['tags'])) for a in order]
                t=time.perf_counter()
                scores=verdict(r['body'].strip(),roles,args.port) if roles else {'scores':[]}
                ms=round((time.perf_counter()-t)*1000,3)
                print(json.dumps(dict(id=r['id'],order=order,result=scores,ms=ms)),file=f,flush=True)
    data=[json.loads(line) for line in bounded.read_text(encoding='utf-8').splitlines()]
    diffs=[]
    times=[]
    changed=[]
    predictions=[]
    for r,record,actual,picks in zip(rows,records,data,panel['picks'],strict=True):
        assert actual['id']==r['id'] and actual['order']==list(record['lexical'])[:3]
        orig=dict(zip(record['order'],record['verdict']['scores'],strict=True))
        branch=dict(zip(actual['order'],actual['result']['scores'],strict=True))
        lex={a:record['lexical'][a] for a in branch}
        ranked=blend(lex,branch,**panel['params'])
        pred={**dict.fromkeys(record['direct'],1.0),**dict(ranked)}
        predictions.append(pred)
        if set(pred)!=set(picks):
            changed.append(dict(id=r['id'],panel=picks,live=list(pred)))
        if branch:
            times.append(actual['ms'])
        diffs.extend(abs(score-orig[a]) for a,score in branch.items())
    out=dict(questions=len(diffs),requests=len(times),max_abs=max(diffs),mean_abs=statistics.mean(diffs),
             p50_ms=statistics.median(times),changed=changed,metrics=summarize(rows,predictions),
             hashes={p.name:sha(p) for p in (original,bounded,reference,HERE/'batch_check.py')})
    print(json.dumps(out,indent=2))
    write(args.out/'batch-check-v1.json',out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--raw',type=Path,default=HERE/'scores')
    parser.add_argument('--out',type=Path,default=HERE/'results')
    parser.add_argument('--port',type=int,default=8787)
    parser.add_argument('--collect',action='store_true')
    main(parser.parse_args())

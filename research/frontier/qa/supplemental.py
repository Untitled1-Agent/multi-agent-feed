"""Exploratory C only. Uses the same prompt and inference function as primary."""
import argparse
import http.client
import json
import time
from pathlib import Path
from tasks import HERE, SEEDS, prompt, tasks
from live import infer, digest, write_jsonl

def views():
    records = [json.loads(line) for line in (HERE/'results'/'blind.jsonl').read_text().splitlines()]
    picks = {row['project']:row for row in records if row['method']=='rrf' and row['seed']==SEEDS[0]}
    for trial in tasks('blind'):
        if trial['seed']==SEEDS[0]:
            row=picks[trial['project']]
            yield row,prompt(trial,row['visible'])

def run(port,path):
    start=time.perf_counter()
    failures=0
    with path.open('x') as out:
        for view,question in views():
            t=time.perf_counter()
            left=220-(t-start)
            if left<1:
                return
            failure=False
            try:
                result=infer(port,question,min(20,left))
            except (OSError,http.client.HTTPException) as exc:
                result=dict(error=type(exc).__name__)
                failure=True
            except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
                result=dict(error=type(exc).__name__)
            failures=failures+1 if 'error' in result else 0
            elapsed=round(time.perf_counter()-t,4)
            write_jsonl(out,dict(project=view['project'],method='rrf',seconds=elapsed,
                                 prompt_sha256=digest(question),**result))
            print(view['project'],elapsed,result.get('error','ok'),flush=True)
            if failure or failures>=3:
                return

def summarize(path):
    records=[json.loads(line) for line in path.read_text().splitlines()]
    summary=dict(method='rrf',scheduled=10,enough=0,grounded=0,lucky=0,wrong_with_evidence=0,
                 wrong_without_evidence=0,abstain_with_evidence=0,abstain_without_evidence=0,
                 technical=0,prompt_tokens=0,output_tokens=0,
                 caveats='Post hoc, selected after observing promising deterministic C results. Same ten questions. Excluded from the 60 primary outcomes.')
    for i,(view,question) in enumerate(views()):
        summary['enough']+=view['completed']
        if i>=len(records):
            summary['technical']+=1
            continue
        r=records[i]
        assert view['project']==r['project'] and r['prompt_sha256']==digest(question)
        summary['prompt_tokens']+=r.get('prompt_tokens') or 0
        summary['output_tokens']+=r.get('output_tokens') or 0
        if 'error' in r:
            key='technical'
        elif r['response']==view['answer']:
            key='grounded' if view['completed'] else 'lucky'
        else:
            key=('abstain' if r['response']=='?' else 'wrong')
            key+=('_with_evidence' if view['completed'] else '_without_evidence')
        summary[key]+=1
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace',type=Path)
    parser.add_argument('summary',type=Path)
    parser.add_argument('--live-port',type=int)
    args=parser.parse_args()
    if args.live_port is not None:
        run(args.live_port,args.trace)
    with args.summary.open('x') as out:
        json.dump(summarize(args.trace),out,indent=2)
        out.write('\n')

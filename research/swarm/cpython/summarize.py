"""Aggregate sealed report grades. No documents, free text or hidden facts exported."""
import argparse
from pathlib import Path
from audit import ARMS, dump, read, records

NAMES={'A':'Keyword search','B':'Latest eight','C':'Ranked inbox','F':'Full broadcast'}

def stats(rows):
    return dict(turns=len(rows),invalid=sum(r['choice'] is None for r in rows),
                errors=sum(r['stop']=='error' for r in rows),length=sum(r['stop']=='length' for r in rows),
                prompt=sum(r.get('prompt',0) for r in rows),output=sum(r.get('output',0) for r in rows),
                ms=round(sum(r['ms'] for r in rows),1))

def summary(root,trace):
    grades=read(root/'grades.json')
    plan=read(trace/'views.json')
    views=list(plan['views'].values())
    shared=records(trace/'index.jsonl')
    calls=records(trace/'judgments.jsonl')
    assert len(shared)==62 and len(calls)==64
    methods=[]
    for arm in ARMS:
        grade=grades['result'][arm]
        scores=grade['metrics']
        reported=scores['totalReported']
        assert reported==len(read(root/(arm+'.json'))['contradictions'])
        arm_calls=[c for c in calls if c['arm']==arm]
        assert len(arm_calls)==16
        read_count=sum(len(v['selected'][arm]) for v in views)
        fanout=sum(len(v['deliveries']) for v in views) if arm=='C' else (
            len(plan['posted'])*7 if arm in ('B','F') else 0)
        methods.append(dict(code=arm,name=NAMES[arm],score=grade['score'],passed=grade['passed'],
            public_check=grade['publicCheck']['passed'],quoted=2*reported,precision=scores['precision'],
            recall=scores['overallRecall'],cross=scores['crossFileRecall'],intra=scores['intraFileRecall'],
            read=read_count,reported=reported,tp=scores['matchedCount'],fp=scores['falsePositives'],
            fanout=fanout,**stats(arm_calls)))
    return dict(overview='Eight Qwen4 auditors selected index terms for changed passages. An automated comparison with pristine CPython documentation supplied candidate lines. Each agent then checked its own changes against peer observations in four separate views. The original task grader scored the resulting exact-quote reports.',
                fixture=read(root/'fixture.json'),counts=grades['counts'],methods=methods,
                shared=stats(shared),posted=len(plan['posted']),
                acknowledged=read(trace/'acks.json')['acknowledged'],
                queries=sum(v['queries'] for v in views),**stats(shared+calls),
                caveats='One assisted seed with 64 real documentation files and planted changes. The diff removes discovery work. Index terms are chosen from the excerpts. Only model-selected pairs enter reports. Counts of peer reads cover distinct posts per reader, each shown in two packet decisions. Full broadcast exceeds the eight-post budget. Scores cannot establish performance on unrestricted repositories.',
                links=[['Upstream task','https://github.com/GoyalIshaan/one_piece/blob/eb041875196352068e04d9a04625a36f5d215544/packages/eval-lab/src/tasks/cpython-contradiction-audit/index.ts'],
                       ['CPython documentation','https://github.com/python/cpython/tree/v3.13.1/Doc']])
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--trace',type=Path)
    args=parser.parse_args()
    dump(args.output,summary(args.folder,args.trace or args.folder))

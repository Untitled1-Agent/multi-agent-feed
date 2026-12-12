"""Summarize only recorded numeric traces and grader metrics."""
import sys
from pathlib import Path
from audit import records, read, dump

work, trace, output=map(Path,sys.argv[1:])
plan=read(trace/'views.json')
changes=read(work/'changes.json')
grade=read(work/'grades.json')['result']['J']
scores=records(trace/'scores.jsonl')
turns=records(trace/'judgments.jsonl')
assert len(turns)==16 and sum(plan['outcomes'].values())==57
fresh=[r for r in turns if 'reused' not in r]
assert all(r['stop']=='stop' or r['choice'] is None for r in turns)
out=dict(metrics=grade['metrics'], passed=grade['passed'], publicCheck=grade['publicCheck']['passed'],
         fresh=len(fresh), reused=len(turns)-len(fresh), invalid=sum(r['choice'] is None for r in turns),
         length=sum(r['stop']=='length' for r in turns), errors=sum(r['stop']=='error' for r in turns),
         freshInvalid=sum(r['choice'] is None for r in fresh),
         prompt=sum(r.get('prompt',0) for r in fresh), output=sum(r.get('output',0) for r in fresh),
         cached=sum(r.get('cached',0) for r in fresh), modelMs=round(sum(r['ms'] for r in fresh),1),
         typedMs=round(sum(r['ms'] for r in scores),1), changedReaders=sum(bool(v['promoted']) for v in changes.values()),
         promoted=sum(len(v['promoted']) for v in changes.values()), changes=changes,
         reads=sum(len(v['acknowledge']) for v in plan['views'].values()),
         deliveries=sum(len(v['deliveries']) for v in plan['views'].values()),
         **{k:plan['outcomes'].get(k,0) for k in ('ranked','skipped','fallback')})
dump(output,out)

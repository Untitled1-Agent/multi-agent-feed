"""Check supplemental overlap, promotion citations and cache consistency from numeric records."""
from pathlib import Path
from audit import records, read
import audit

trace=Path(__file__).parent/'traces'
baseline=Path(audit.__file__).parent/'traces'
scores=records(trace/'scores.jsonl')
for file,count in [('preflight',3),('checkpoint',49),('scores',57)]:
    rows=records(trace/(file+'.jsonl'))
    assert len({r['request'] for r in rows})==len(rows)==count
    assert all(r in scores for r in rows)
assert all(1<=len(r['scores'])<=3 for r in scores)
print('Typed questions',sum(len(r['scores']) for r in scores))
previous=records(baseline/'judgments.jsonl')
current=records(trace/'judgments.jsonl')
assert len(current)==16 and sum(r.get('reused')=='C' for r in current)==4
assert all((r['request'] in {old['request'] for old in previous})==('reused' in r) for r in current)
changes=read(trace/'changes.json')
old_pairs={tuple(x) for r in previous if r['arm']=='C' for x in r['choice'] or []}
pairs={tuple(x) for r in current for x in r['choice'] or []}
citing={tuple(x) for r in current for x in r['choice'] or []
        if set(x)&set(changes[r['agent']]['promoted'])}
print('Retained',len(old_pairs & pairs),'Lost',len(old_pairs-pairs),'New',len(pairs-old_pairs))
print('New pairs citing a promotion for the reporting reader',len(citing-old_pairs))

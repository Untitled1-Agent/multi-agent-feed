"""Post hoc host-driven digest replay using isolated service boards and real answers."""
import argparse
import json
from pathlib import Path
import shutil
from time import perf_counter

from decisions import candidates, visible
from fixtures import generate, score, second_prompt
from model import append, body, context, fingerprint, message, records, safe_call
from publish import SIZES
from service import initialize, serve


def check(root,store):
    for n in SIZES:
        before=json.loads((root/f'board-{n}.json').read_text())
        after=json.loads((store/f'board-{n}.json').read_text())
        for field in ('posts','ranked','pressure','aged','roster_revision','context_epoch'):
            assert before[field]==after[field],(n,field)


def prepare(root,store,db):
    store.mkdir(exist_ok=False,parents=True)
    shutil.copyfile(root/'authors.jsonl',store/'authors.jsonl')
    initialize(store,db,SIZES)
    check(root,store)


def run(root,store,db,private,port,seconds):
    started=perf_counter()
    check(root,store)
    authors={r['id']:r for r in records(root/'authors.jsonl')}
    journal=store/'turns.jsonl'
    final=store/'decisions.jsonl'
    seen={r['id']:r for r in records(journal)}
    done={r['id'] for r in records(final)}
    count=len(done)
    for n in SIZES:
        board=json.loads((root/f'board-{n}.json').read_text())
        filename=db/f'{n}.db'
        assert filename.is_file()
        with serve(filename) as client:
            for w in generate(n):
                agent=w['id']
                if agent in done:
                    continue
                if perf_counter()-started>seconds:
                    print('stopped after',count,'digests',flush=True)
                    return
                identity={'size':n,'id':agent,'arm':'digest'}
                rows=candidates(client,agent,'C','OPEN',board)
                view=visible(rows,'C')
                mids=[m['id'] for m in view]
                history=context(w,authors[agent])+[message('user',second_prompt(w,view))]
                row=seen.get(agent)
                if row is None:
                    row={**identity,**safe_call(port,history,'answer',private,identity)}
                    append(journal,row)
                    if row.get('error'):
                        raise RuntimeError('Model error logged. Inspect service before resuming.')
                assert row['digest']==fingerprint(body(history,'answer'))
                ack=[]
                if mids and not row.get('error'):
                    ack=client.put('ack',agent=agent,ids=mids)['acknowledged']
                    assert sorted(ack)==mids
                    assert not set(ack)&{r['id'] for r in client.get('unread',agent=agent,limit=100)['messages']}
                append(final,{**identity,'visible':mids,'ack':ack})
                count+=1
                if count%10==0:
                    print(count,'digests',round(perf_counter()-started,1),'s',flush=True)


def audit_digest(root,store):
    from audit import verify_call,account
    check(root,store)
    authors={r['id']:r for r in records(root/'authors.jsonl')}
    decisions=records(store/'decisions.jsonl')
    calls=records(store/'turns.jsonl')
    assert len(calls)==len(decisions)==sum(SIZES)
    scored=[]
    work=[(n,generate(n)) for n in SIZES]
    for n,workers in work:
        original=json.loads((root/f'board-{n}.json').read_text())
        for w in workers:
            i=len(scored)
            row=decisions[i]
            response=calls[i]
            agent=w['id']
            assert (row['size'],row['id'],row['arm'])==(n,agent,'digest')
            entries=original['ranked'][agent]
            mids=sorted(x['id'] for x in entries[:4])
            assert row['visible']==mids and sorted(row['ack'])==([] if response.get('error') else mids)
            view=[dict(id=mid,**original['posts'][str(mid)]) for mid in mids]
            history=context(w,authors[agent])+[message('user',second_prompt(w,view))]
            verify_call(response,history,'answer',n,agent)
            upstream=next(u for u in workers if u['event']==w['query'])
            aligned=bool(set(w['dependencies'])&set(upstream['post_dependencies']))
            scheduled=any(original['posts'][str(r['id'])]['author']==upstream['id'] for r in entries)
            result=score(workers,w,view,response['text'])
            scored.append(dict(size=n,arm='digest',id=agent,project=w['project'],
                               aligned=aligned,source=upstream['id'],choice='',
                               answer=response['text'],reads=len(mids),visible_ids=mids,
                               ack=len(row['ack']),deliveries=len(entries),early=False,
                               due=False,scheduled=scheduled,**account([response]),**result))
    return dict(cost=account(calls),rows=scored)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=('prepare','run','audit'))
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--store',type=Path,required=True)
    p.add_argument('--db',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--port',type=int)
    p.add_argument('--private',type=Path)
    p.add_argument('--seconds',type=int,default=225)
    a=p.parse_args()
    if a.stage=='prepare':
        assert a.db
        prepare(a.root,a.store,a.db)
    elif a.stage=='run':
        assert a.db and a.port and a.private
        run(a.root,a.store,a.db,a.private,a.port,a.seconds)
    else:
        scored=audit_digest(a.root,a.store)
        with a.out.open('x') as out:
            json.dump(scored,out,sort_keys=True,indent=2)
            out.write('\n')
        print(scored['cost'])
        for n in SIZES:
            print(n,{k:sum(r[k] for r in scored['rows'] if r['size']==n) for k in
                  ['grounded','usable','visible','scheduled','reads','deliveries','rejected']})

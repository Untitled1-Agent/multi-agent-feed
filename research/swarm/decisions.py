"""Issue one real reader decision in each branch. Resume from model-turn checkpoints."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from fixtures import generate, pull_prompt, second_prompt
from model import append, body, context, fingerprint, message, nudge, records, safe_call
from publish import SIZES
from service import serve,select

ARMS=('A','B4','C','Ball')


def order(i):
    k=i%len(ARMS)
    return ARMS[k:]+ARMS[:k]


def action_prompt(worker,arm,due):
    if arm=='A':
        return 'query',pull_prompt(worker)
    if arm=='C' and due:
        return 'open',nudge(worker)
    return None,None


def candidates(board,agent,arm,action,report):
    if arm=='C':
        if action!='OPEN':
            return []
        rows=board.get('unread',agent=agent,limit=4)['messages']
        assert [m['id'] for m in rows]==[x['id'] for x in report['ranked'][agent][:4]]
    else:
        query={}
        if arm=='A':
            if not action.startswith('SEARCH '):
                return []
            query['q']=action.removeprefix('SEARCH ')
        feed=board.get('messages',limit=100,**query)
        assert not feed['more']
        rows=[r for r in feed['messages'] if r['author']!=agent]
        if arm!='A':
            assert len(rows)==sum(r['author']!=agent for r in report['posts'].values())
    assert len(rows)==len(set(r['id'] for r in rows)) and all(r['author']!=agent for r in rows)
    assert all(report['posts'][str(m['id'])]==select(m,'author','body') for m in rows)
    return rows


def visible(rows,arm):
    chosen=rows if arm=='Ball' else rows[:4]
    return [select(m,'id','author','body') for m in sorted(chosen,key=lambda r:r['id'])]


class Checkpoint(Exception):
    pass


def read(root,db,private,port,sizes,seconds,dev=False):
    started=perf_counter()
    journals=root/'turns.jsonl'
    final=root/'decisions.jsonl'
    seen={(r['id'],r['arm'],r['action']):r for r in records(journals)}
    done={(r['id'],r['arm']) for r in records(final)}
    count=len(done)

    def request(history,kind,identity):
        key=(identity['id'],identity['arm'],kind)
        if key in seen:
            row=seen[key]
            assert row['digest']==fingerprint(body(history,kind))
            return row
        if perf_counter()-started>seconds:
            raise Checkpoint
        row={**identity,**safe_call(port,history,kind,private,identity)}
        append(journals,row)
        seen[key]=row
        if row.get('error'):
            raise RuntimeError('Model error logged. Inspect service before resuming.')
        return row

    authors={r['id']:r for r in records(root/('pilot.jsonl' if dev else 'authors.jsonl'))}
    try:
        for size in sizes:
            work=generate(size,'dev' if dev else 'test')
            if all((w['id'],arm) in done for w in work for arm in ARMS):
                continue
            report=json.loads((root/f'board-{size}.json').read_text())
            filename=db/f'{size}.db'
            assert filename.is_file()
            with serve(filename) as board:
                assert not board.get('swarm')['pending'] and not board.get('swarm')['failed']
                for i,w in enumerate(work):
                    agent=w['id']
                    for arm in order(i):
                        if (agent,arm) in done:
                            continue
                        identity=dict(id=agent,size=size,arm=arm)
                        history=context(w,authors[agent])
                        action=''
                        due=report['aged'][agent]['due']
                        kind,prompt=action_prompt(w,arm,due)
                        if kind:
                            history.append(message('user',prompt))
                            action=request(history,kind,identity)['text']
                            history.append(message('assistant',action))
                        t=perf_counter()
                        rows=candidates(board,agent,arm,action,report)
                        fetch_ms=round((perf_counter()-t)*1000,3)
                        view=visible(rows,arm)
                        mids=[m['id'] for m in view]
                        history.append(message('user',second_prompt(w,view)))
                        answer=request(history,'answer',identity)
                        ack=[]
                        if arm=='C' and mids and not answer.get('error'):
                            ack=board.put('ack',agent=agent,ids=mids)['acknowledged']
                            assert set(ack)==set(mids)
                            after=board.get('unread',agent=agent,limit=100)
                            assert not set(ack)&{r['id'] for r in after['messages']}
                            assert len(after['messages'])+len(ack)==report['aged'][agent]['unread']
                        append(final,{**identity,'visible':mids,'ack':ack,
                                      'retrieved':len(rows),'fetch_ms':fetch_ms})
                        count+=1
                        if count%10==0 or count==1:
                            print(count,'branches',len(seen),'reader calls',round(perf_counter()-started,1),'s',flush=True)
    except Checkpoint:
        pass
    print('stopped after',count,'branches',len(seen),'calls',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--port',type=int,required=True)
    p.add_argument('--private',type=Path,required=True)
    p.add_argument('--sizes',nargs='+',type=int,choices=SIZES,default=SIZES)
    p.add_argument('--seconds',type=int,default=225)
    p.add_argument('--dev',action='store_true')
    a=p.parse_args()
    read(a.out,a.db,a.private,a.port,a.sizes,a.seconds,a.dev)

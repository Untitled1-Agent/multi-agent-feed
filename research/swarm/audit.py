"""Model-free reconstruction from official requests, board snapshots and responses."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median

from fixtures import generate, producer_score, score, second_prompt
from decisions import action_prompt, order, ARMS
from model import body, context, fingerprint, initial, message, records, FORMAT
from gate import gate
from publish import SIZES


def verify_call(row, history, action, size, agent):
    assert (row['size'],row['id'],row['action'])==(size,agent,action)
    assert row['digest']==fingerprint(body(history,action))
    assert bool(re.fullmatch(FORMAT[action],row['text']))!=bool(row.get('invalid'))
    assert row['ms']>=0
    if not row.get('error'):
        assert 0<=row['output']<=body(history,action)['max_tokens']
        assert 0<row['prompt']


def account(calls):
    return dict(calls=len(calls),
                errors=sum('error' in r for r in calls),
                truncated=sum(r['stop']=='length' for r in calls),
                rejected=sum(bool(r.get('invalid')) for r in calls),
                accepted_length=sum(r['stop']=='length' and bool(r['text']) for r in calls),
                prompt=sum(r['prompt'] or 0 for r in calls),
                output=sum(r['output'] or 0 for r in calls),
                cached=sum(r.get('cached') or 0 for r in calls),
                cached_reported=sum(r.get('cached') is not None for r in calls),
                ms=round(sum(r['ms'] for r in calls),2))


def authors(work,rows):
    lookup={r['id']:r for r in rows}
    assert len(lookup)==len(rows)==len(work)
    for w in work:
        verify_call(lookup[w['id']],initial(w),'publish',len(work),w['id'])
    return lookup


def validate_snapshot(report,work,by_id):
    labels=[w['id'] for w in sorted(work,key=lambda w:(sha256(w['id'].encode()).hexdigest(),w['id']))
            if by_id[w['id']]['text']]
    assert report['posts']=={str(i):dict(author=a,body=by_id[a]['text']) for i,a in enumerate(labels,1)}
    assert report['pressure']=={str(i):min(24,i-1) for i in range(1,len(labels)+1)}
    assert report['aged_seconds']>=31 and not report['status']['failed'] and not report['status']['pending']
    for w in work:
        a=w['id']
        ranked=[m['id'] for m in report['ranked'][a]]
        assert len(set(ranked))==len(ranked)==report['aged'][a]['unread']==report['early'][a]['unread']
        assert report['aged'][a]['due']==bool(ranked)
        assert all(report['posts'][str(i)]['author']!=a for i in ranked)


def available(worker,board,lookup,arm,action):
    a=worker['id']
    if arm=='C':
        return [r['id'] for r in board['ranked'][a][:4]] if action=='OPEN' else []
    if arm=='A' and not action.startswith('SEARCH '):
        return []
    key=action.removeprefix('SEARCH ').casefold() if arm=='A' else ''
    candidates=[]
    for mid,m in board['posts'].items():
        author=m['author']
        w=lookup[author]
        fields=[author,m['body'],*w['post_tags'],*w['post_files'],*w['post_dependencies']]
        if author!=a and any(key in field.casefold() for field in fields):
            candidates.append(int(mid))
    return sorted(candidates,reverse=True)


def evaluate(root,sizes=SIZES):
    articles=records(root/'authors.jsonl')
    calls=records(root/'turns.jsonl')
    decisions=records(root/'decisions.jsonl')
    answered={(r['id'],r['arm']):r for r in decisions}
    by_turn={(r['id'],r['arm'],r['action']):r for r in calls}
    assert len(decisions)==len(answered) and len(calls)==len(by_turn)
    traces=[]
    boards={}
    publication={}
    expected=[]
    for n in sizes:
        work=generate(n)
        profiles={w['id']:w for w in work}
        by_id=authors(work,[r for r in articles if r['size']==n])
        board=json.loads((root/f'board-{n}.json').read_text())
        validate_snapshot(board,work,by_id)
        publication[n]={**account(list(by_id.values())),'posts':len(board['posts']),
                        'correct':sum(producer_score(w,by_id[w['id']]['text']) for w in work)}
        boards[n]={k:board[k] for k in ('register_ms','publish_ms','drain_ms','aged_seconds',
                                        'roster_revision','context_epoch','status')}
        for index,w in enumerate(work):
            agent=w['id']
            upstream=next(u for u in work if u['event']==w['query'])
            aligned=bool(set(w['dependencies'])&set(upstream['post_dependencies']))
            ranked=[m['id'] for m in board['ranked'][agent]]
            scheduled=any(board['posts'][str(i)]['author']==upstream['id'] for i in ranked)
            for arm in order(index):
                choice=''
                history=context(w,by_id[agent])
                chain=[]
                due=board['aged'][agent]['due']
                kind,prompt=action_prompt(w,arm,due)
                if kind:
                    action=by_turn[agent,arm,kind]
                    expected.append((agent,arm,kind))
                    history.append(message('user',prompt))
                    verify_call(action,history,kind,n,agent)
                    chain.append(action)
                    choice=action['text']
                    history.append(message('assistant',choice))
                answer=by_turn[agent,arm,'answer']
                expected.append((agent,arm,'answer'))
                chain.append(answer)
                record=answered[agent,arm]
                assert record['size']==n
                ids=available(w,board,profiles,arm,choice)
                assert len(ids)==record['retrieved']
                shown=sorted(ids if arm=='Ball' else ids[:4])
                assert record['visible']==shown
                assert sorted(record['ack'])==(shown if arm=='C' and not answer.get('error') else [])
                view=[dict(id=i,**board['posts'][str(i)]) for i in shown]
                assert all(m['author']!=agent for m in view)
                history.append(message('user',second_prompt(w,view)))
                verify_call(answer,history,'answer',n,agent)
                result=score(work,w,view,answer['text'])
                delivery=len(ranked) if arm=='C' else (0 if arm=='A' else len(ids))
                traces.append(dict(size=n,arm=arm,id=agent,project=w['project'],
                                   aligned=aligned,source=upstream['id'],choice=choice,
                                   answer=answer['text'],reads=len(shown),visible_ids=shown,
                                   ack=len(record['ack']),deliveries=delivery,
                                   early=arm=='C' and board['early'][agent]['due'],
                                   due=arm=='C' and due,scheduled=arm=='C' and scheduled,
                                   fetch_ms=record['fetch_ms'],**account(chain),**result))
    assert [(r['id'],r['arm'],r['action']) for r in calls if r['size'] in sizes]==expected
    all_calls=[r for r in articles+calls if r['size'] in sizes]
    stats=account(all_calls)
    decision=gate(traces,not stats['errors']) if tuple(sizes)==SIZES else None
    return dict(boards=boards,publication=publication,cost=stats,gate=decision,rows=traces)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--sizes',nargs='+',type=int,choices=SIZES,default=SIZES)
    args=p.parse_args()
    result=evaluate(args.root,args.sizes)
    with args.out.open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
        out.write('\n')
    print(result['cost'])
    print(result['gate'])
    for n in args.sizes:
        for code in ARMS:
            records_n=[r for r in result['rows'] if r['size']==n and r['arm']==code]
            print(n,code,{k:sum(r[k] for r in records_n) for k in
                  ['grounded','usable','reads','deliveries','early','due','rejected']})

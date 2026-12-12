"""Post-run evidence audit. No grading or generation, and no document text in output."""
import argparse
import re
import tempfile
from pathlib import Path
from audit import extract, annotate, Calls, board, dispatch, read, records, PEOPLE, ARMS, decide

def verify(folder,docs,trace,rebuild):
    items=extract(folder/'public-workspace'/'corpus',docs)
    plan=read(trace/'views.json')
    index=records(trace/'index.jsonl')
    decisions=records(trace/'judgments.jsonl')
    assert len(index)==62 and len(decisions)==64
    for row in index+decisions:
        assert set(row)<=set('agent claim packet arm request stop prompt output cached ms error choice'.split())
        assert row['agent'] in PEOPLE and re.fullmatch('[a-f0-9]{64}',row['request'])
        assert row['stop'] in ('stop','length','error')
        assert row.get('error') is None or re.fullmatch('[a-zA-Z]+',row['error'])
        assert row['stop']=='stop' or row['choice'] is None
    private,cues=annotate(items,Calls(trace/'index.jsonl',None,1))
    pairs=decide(items,private,plan,Calls(trace/'judgments.jsonl',None,1))
    assert plan['posted']==sorted(cues,key=lambda i:items[i]['digest'])
    assert sorted(plan['views'])==sorted(PEOPLE)
    for who,view in plan['views'].items():
        selected=view['selected']
        assert sorted(selected)==ARMS
        all_peer=[i for i in plan['posted'] if items[i]['author']!=who]
        assert selected['F']==all_peer
        assert selected['B']==all_peer[-8:]
        assert len(selected['A'])<=8 and len(selected['C'])<=8
        for visible in selected.values():
            assert visible==[i for i in all_peer if i in visible]
        assert [plan['posted'][i-1] for i in view['acknowledge']]==selected['C']
        assert set(view['acknowledge'])<=set(view['deliveries'])
    total=sum(len(view['acknowledge']) for view in plan['views'].values())
    assert total==read(trace/'acks.json')['acknowledged']
    if rebuild:
        with tempfile.TemporaryDirectory() as work:
            with board(Path(work)/'verify.db') as api:
                restored=dispatch(api,items,cues)
                assert restored==plan
                for who,view in restored['views'].items():
                    ids=view['acknowledge']
                    if not ids:
                        continue
                    assert api('ack',dict(agent=who,ids=ids))['acknowledged']==ids
                    remaining=api('unread',agent=who,limit=100)['messages']
                    assert {r['id'] for r in remaining}==set(view['deliveries'])-set(ids)
        print('Service replay matched all views, delivery records and acknowledgements.')
    print('Accepted pairs by source ownership. Same owner and cross-owner, before grading.')
    for arm,choices in pairs.items():
        local=sum(items[x]['author']==items[y]['author'] for x,y in choices)
        print(arm,local,len(choices)-local)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('docs',type=Path)
    parser.add_argument('--trace',type=Path)
    parser.add_argument('--rebuild',action='store_true')
    args=parser.parse_args()
    verify(args.folder,args.docs,args.trace or args.folder,args.rebuild)

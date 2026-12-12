"""Supplemental audit. Imports the original audit.py from PYTHONPATH."""
import argparse
import time
from functools import partial
from pathlib import Path
from unittest.mock import patch
import audit as a


def rank(work, items, cues, base, port, replay):
    from multiagentfeed import server, typed_v1
    from multiagentfeed.routing import OpenJev
    from multiagentfeed.delivery import Unavailable
    backend = OpenJev(port) if port else None
    recorded = a.records(replay/'scores.jsonl') if replay else []
    scores = []
    preflight = {r['request']:r for r in a.records(Path(__file__).parent/'traces'/'checkpoint.jsonl')}
    assert len(preflight)==49
    roles = ['Audit CPython specifications and interface guarantees '+
             '\n'.join(items[i]['quote'] for i in a.owned(items,p)) for p in a.PEOPLE]
    allowed = {typed_v1.payload('',[r])['questions']['q0']['instructions'] for r in roles}

    def score(query):
        fingerprint = a.sha(a.encode(query))
        count = len(query['questions'])
        assert query['model'] == 'verdict-1.4' and 1 <= count <= 3
        assert all(q['instructions'] in allowed for q in query['questions'].values())
        if replay or fingerprint in preflight:
            entry = recorded[len(scores)] if replay else preflight[fingerprint]
            if fingerprint in preflight:
                assert preflight.pop(fingerprint) == entry
            if not replay:
                with (work/'scores.jsonl').open('ab') as out:
                    out.write(a.encode(entry)+b'\n')
            assert fingerprint == entry['request']
            scores.append(entry)
            if entry['scores'] is None:
                raise Unavailable('Recorded fallback')
            return dict(model=query['model'], answers={
                f'q{i}': dict(type='noul', noul=x) for i,x in enumerate(entry['scores'])})
        start = time.monotonic()
        values = None
        try:
            result = backend(query)
            if result.get('model') == query['model']:
                values = typed_v1.unpack_scores(result, count)
            return result
        finally:
            row = dict(request=fingerprint, scores=values, ms=round(1000*(time.monotonic()-start),1))
            scores.append(row)
            with (work/'scores.jsonl').open('ab') as out:
                out.write(a.encode(row)+b'\n')

    constructor = partial(server.Server, swarm_scorer=score)
    with patch.object(server,'Server',constructor), a.board(work/'board.db') as api:
        plan = a.dispatch(api, items, cues)
        status = api('swarm')
        assert not status['pending'] and not status['failed']
        plan['outcomes'] = status['openjev']['outcomes']
    assert not preflight and len({r["request"] for r in scores}) == len(scores)
    assert len(scores) == plan['outcomes'].get('ranked',0)+plan['outcomes'].get('fallback',0)
    assert sum(plan['outcomes'].values()) == 57
    if replay:
        assert scores == recorded and plan == a.read(replay/'views.json')
    else:
        a.dump(work/'views.json', plan)
    return plan


def compare(plan,base):
    assert plan['posted'] == base['posted'] and len(plan['posted']) == 57
    changes = {}
    for p in a.PEOPLE:
        current, previous = (p0['views'][p] for p0 in (plan,base))
        assert current['deliveries'] == previous['deliveries']
        for k in ('A','B','F'):
            assert current['selected'][k] == previous['selected'][k]
        before, after = (set(v['selected']['C']) for v in (previous,current))
        assert len(after) == len(before) == 8
        assert [plan['posted'][i-1] for i in current['acknowledge']] == current['selected']['C']
        assert set(current['acknowledge']) <= set(current['deliveries'])
        changes[p] = dict(promoted=sorted(after-before), displaced=sorted(before-after))
    return changes


def judge(work, items, histories, plan, primary, port, replay):
    old = a.records(primary/'judgments.jsonl')
    calls = a.Calls((replay or work)/'judgments.jsonl',port,160)
    pairs = set()
    for person in a.PEOPLE:
        local = a.owned(items, person)
        peers = plan['views'][person]['selected']['C']
        assert not set(peers)&set(local)
        visible = set(local+peers)
        for packet in range(2):
            focus = local[4*packet:4*packet+4]
            history = histories[person]+[a.verdict_turn(items,focus,local,peers)]
            def validate(text):
                return a.parse_pair(text,visible,focus)
            request = a.sha(a.encode(dict(model=a.MODEL,messages=history,temperature=0,
                     reasoning_effort='low',chat_template_kwargs=dict(enable_thinking=False),
                     max_tokens=40,stream=False)))
            prior = next((r for arm in 'CABF' for r in old if r['arm']==arm and
                          r['packet']==packet and r['agent']==person and r['request']==request),None)
            if prior:
                row = dict(prior,arm='J',reused=prior['arm'])
                if calls.index >= len(calls.existing):
                    assert replay is None
                    with calls.path.open('ab') as out:
                        out.write(a.encode(row)+b'\n')
                    calls.existing.append(row)
                assert calls.existing[calls.index] == row
            elif calls.index < len(calls.existing):
                assert 'reused' not in calls.existing[calls.index]
            choice = calls.turn(dict(arm='J',agent=person,packet=packet),history,validate,40)
            if calls.index > len(calls.existing):
                calls.existing = a.records(calls.path)
            for x,y in choice or []:
                assert 0<x<y and {x,y}<=visible and {x,y}.intersection(focus)
                pairs.add((x,y))
    assert len(calls.existing)==calls.index==16
    return sorted(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['board','judge','replay','check','rebuild'])
    parser.add_argument('work', type=Path)
    parser.add_argument('docs', type=Path)
    parser.add_argument('--trace',type=Path)
    parser.add_argument('--port',type=int)
    args = parser.parse_args()
    work = args.work
    primary = Path(a.__file__).parent/'traces'
    base = a.read(primary/'views.json')
    assert a.sha((primary/'views.json').read_bytes())=='44a38c900cd2afe88762502adb139f53a129f559749bc586164f60a6f42cf5e5'
    assert a.sha((primary/'index.jsonl').read_bytes())=='e533789a307d91be3926e99fc405ab8c600a96c49a99508e616b63c15ea54463'
    assert a.sha((primary/'judgments.jsonl').read_bytes())=='2ba5212d21a3f6d2a0d899c5c25c4cbfc765aa98c8ddaad3d47d3fd1b4df58d0'
    items = a.extract(work/'public-workspace'/'corpus',args.docs)
    histories,cues = a.annotate(items,a.Calls(primary/'index.jsonl',None,1))
    if args.stage in ('board','rebuild'):
        assert bool(args.port) != bool(args.trace)
        plan = rank(work,items,cues,base,args.port,args.trace)
        print(compare(plan,base),plan['outcomes'])
        return
    if args.stage=='check':
        assert not args.port
        pairs = judge(work,items,histories,base,primary,None,None)
        assert all(r['reused']=='C' for r in a.records(work/'judgments.jsonl'))
        print('Matched all C requests')
    else:
        plan = a.read((args.trace or work)/'views.json')
        assert bool(args.trace)==(args.stage=='replay')
        changes = compare(plan,base)
        pairs = judge(work,items,histories,plan,primary,args.port,args.trace)
        a.dump(work/'changes.json',changes)
        if args.stage=='judge':
            with a.board(work/'board.db') as api:
                for person,view in plan['views'].items():
                    ids = view['acknowledge']
                    assert api('ack',dict(agent=person,ids=ids))['acknowledged']==ids
                    remaining = api('unread',agent=person,limit=100)['messages']
                    assert {r['id'] for r in remaining}==set(view['deliveries'])-set(ids)
    with patch.object(a,'ARMS',['J']):
        a.lock_reports(items,dict(J=pairs),work)
    sealed = a.read(work/'sealed-reports.json')['J']
    if args.stage=='check':
        assert sealed == a.read(primary/'sealed-reports.json')['C']
    if args.stage=='replay':
        assert sealed == a.read(args.trace/'sealed-reports.json')['J']
        assert changes == a.read(args.trace/'changes.json')

if __name__=='__main__':
    main()

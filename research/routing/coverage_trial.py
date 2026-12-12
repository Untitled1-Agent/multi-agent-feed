"""Prespecified coverage trial. All earlier data become development examples."""
import argparse
import itertools
import json
from pathlib import Path

from coverage_v1 import coverage
from diagnostics_v2 import diagnostics
from experiment_v2 import (AGENTS, HERE, SPLITS, cases, compare, model_post, rank,
                           read, roster, sha, store_results, summarize, write)
from neural_v1 import apply, batches, collect, prepare


def route(info,rows,cfg):
    people = {k:roster(p) for k,p in info.items()}
    predictions = []
    for r in rows:
        post = model_post(r)
        hits = coverage(post,people[r['project']],rank=rank,**cfg)
        selected = {h.agent_id:{"reason":h.reason,"urgent":h.urgent,"score":round(h.score,8)} for h in hits}
        assert set(selected)<=set(AGENTS) and len(selected)==len(hits)
        assert all(selected[a]["urgent"] for a in set(AGENTS)&post.mentions)
        predictions.append(selected)
    return predictions


def edge_checks(info,cfg):
    profiles = roster(next(iter(info.values())))
    post = model_post({'id':'edge','author':'x','type':'status','tags':[],
                       'body':'@a @b @c @d @e @x'})
    post.reply_to_author = "f"
    hits = coverage(post,profiles,rank=rank,**cfg)
    assert sorted(h.agent_id for h in hits if h.urgent) == list(AGENTS) and len(hits)==6
    post.mentions = set()
    post.reply_to_author = "x"
    post.body = ""
    assert not coverage(post,profiles,rank=rank,**cfg)


def slices(rows,preds):
    return {p:summarize([r for r in rows if r['project']==p],
                        [v for r,v in zip(rows,preds,strict=True) if r['project']==p])
            for p in sorted({r['project'] for r in rows})}


def loss(stats,base):
    return (max(0,stats['fpr']-.1) + max(0,stats['sent']-2)
            + max(0,base['recall']-stats['recall']))


def key(candidate):
    m = candidate['metrics']
    return candidate['tier'],candidate['loss'],-m['f1'],-m['recall'],m['sent']


def common():
    return [HERE / f for f in ('coverage-plan-v1.md','coverage_v1.py','coverage_trial.py',
            'ranking_v1.py','experiment_v2.py','typed_v1.py','neural_v1.py','diagnostics_v2.py')]


def freeze(args):
    info, rows = {}, []
    inputs = common()+[args.data/'projects.json']
    for split in SPLITS:
        projects, examples = cases(args.data,split)
        info.update(projects)
        rows.extend(examples)
        inputs.append(args.data/(split+'.jsonl'))
    baseline = store_results(info,rows)
    base = summarize(rows,baseline)
    local = slices(rows,baseline)
    grid = []
    for t,k,w in itertools.product(range(30,81,5), (2,3,4), (.3,.6,.9)):
        cfg = {'threshold':t/100, 'cap':k, 'weight':w}
        predictions = route(info,rows,cfg)
        m = summarize(rows,predictions)
        partial = slices(rows,predictions)
        per_project = all(partial[p]['recall'] >= local[p]['recall'] for p in info)
        excess = loss(m,base)
        tier = 3 if excess else (1 if per_project else 2)
        grid.append({'params':cfg,'metrics':m,'tier':tier,'loss':excess})
    winner = min(grid,key=key)
    edge_checks(info,winner['params'])
    pred = route(info,rows,winner['params'])
    out = {'winner':winner,'baseline':base, 'grid':grid,'baseline_by_project':local,
           'winner_by_project':slices(rows,pred),'hashes':{p.name:sha(p) for p in inputs}}
    args.out.mkdir(exist_ok=True,parents=True)
    write(args.out/'coverage-freeze-v1.json',out)
    print(json.dumps({k:v for k,v in out.items() if k not in ('grid','baseline_by_project','winner_by_project')},indent=2))


def trial(args):
    frozen = args.out/'coverage-freeze-v1.json'
    chosen = read(frozen)
    for path in common():
        assert chosen['hashes'][path.name] == sha(path)
    sources = [frozen,args.data/'fresh-projects.json',args.data/'fresh.jsonl',
               args.out/'validation-v1.json',args.out/'dev-neural-v1.json',
               args.raw/'fresh-scores-v1.jsonl']
    info = {p['project']:p for p in read(sources[1])}
    assert len(info)==2 and not (info.keys() & chosen['baseline_by_project'].keys())
    rows = [json.loads(line) for line in sources[2].read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len({r['id'] for r in rows}) == len(rows)
    assert set(r['project'] for r in rows) == set(info)
    assert all(set(r["relevant"]) <= set(AGENTS) for r in rows)
    primary = read(sources[3])
    params = primary['shortlist'][primary['choice']]
    typed = read(sources[4])['policies']['verdict_bounded']['params']
    coverage_cfg = chosen['winner']['params']
    edge_checks(info,coverage_cfg)
    if args.collect:
        collect(info,rows,sources[5],args.minilm,args.port)
    data = batches(info,rows,sources[5])
    policies = {'baseline':store_results(info, rows),
                'hybrid':compare(info, rows, params),
                'coverage':route(info, rows, coverage_cfg),
                'verdict_bounded':apply(prepare(data,'verdict','bounded'),**typed)}
    metrics = {k:summarize(rows,v) for k,v in policies.items()}
    picked = metrics['coverage']
    base = metrics['baseline']
    out = {'metrics':metrics,'gate':{
           'f1_gain':picked['f1']-base['f1']>=.05, 'recall':picked['recall']>=base['recall'],
           'delivery_budget':picked['sent']<=2, 'false_pass_budget':picked['fpr']<=.10,
           'direct_and_self':True},
           'by_project':{k:slices(rows,v) for k,v in policies.items()},
           'trace':[{'id':r['id'],'hits':{k:v[i] for k,v in policies.items()}} for i,r in enumerate(rows)],
           'uncertainty':diagnostics(rows,policies,'coverage'),
           'hashes':{p.name:sha(p) for p in sources}}
    write(args.out/'fresh-v1.json',out)
    print(json.dumps({'metrics':metrics,'gate':out['gate'],'paired_f1':out['uncertainty']['paired_f1']},indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--out',type=Path,default=HERE/'results')
    parser.add_argument('--raw',type=Path,default=HERE/'scores')
    parser.add_argument('--stage',choices=['freeze','fresh'],required=True)
    parser.add_argument('--minilm',type=Path,default=HERE/'models'/'minilm')
    parser.add_argument('--port',type=int,default=8787)
    parser.add_argument('--collect',action='store_true')
    args=parser.parse_args()
    (freeze if args.stage=='freeze' else trial)(args)

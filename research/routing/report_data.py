"""Generate one self-contained report from frozen local test records."""
import argparse
import json
from pathlib import Path
from experiment_v2 import AGENTS, HERE, SPLITS, cases, compare, model_post, read, sha

FILES = ['controls-v1.md','preregistration-v1.md','learned-plan-v1.md','grid-v1.json','split-v1.json',
         'ranking_v1.py','typed_v1.py','experiment_v2.py','neural_v1.py','diagnostics_v2.py',
         'reading-v2.json','report_data.py','report-template.html','report.js']


def collect(folder, root, raw, extra):
    files = [HERE / name for name in FILES]
    files += [HERE / "batch_check.py", HERE / "indexed_check.py", root / 'indexed-v1.json',
              root / 'batch-check-v1.json', raw / 'test-bounded-v1.jsonl']
    files += [folder / 'projects.json', folder / 'generation.txt',
              root / 'diagnostics-v1.json', root / 'timing-v1.json']
    data = {'rows': [], 'projects': {}, 'lex': {}, 'neural': {}, 'reading': read(HERE / 'reading-v2.json'),
            'uncertainty': read(root / 'diagnostics-v1.json'), 'time': read(root / 'timing-v1.json'),
            'notes':read(extra) if extra else {},'batches':read(root / 'batch-check-v1.json'),
            'indexed':read(root / 'indexed-v1.json'),
            'protocol': '\n\n'.join(path.read_text(encoding="utf-8") for path in files[:5])}
    if extra:
        files.append(extra)
    for split in SPLITS:
        projects, rows = cases(folder,split)
        data["projects"].update(projects)
        lexical = root / (split+'-v1.json')
        neural = root / (split+'-neural-v1.json')
        scores = raw / (split+'-scores-v1.jsonl')
        files.extend([folder / (split+'.jsonl'), lexical, neural, scores])
        lex = read(lexical)
        traces = lex.pop('trace')
        data['lex'][split] = lex
        learned = read(neural)
        learned.pop("grid",None)
        picks = {k:v.pop('picks') for k,v in learned['policies'].items()}
        data['neural'][split] = learned
        models = [json.loads(line) for line in scores.read_text(encoding='utf-8').splitlines()]
        short = compare(projects, rows, dict(method="hybrid",weight=.6,threshold=1e-9,cap=len(AGENTS)))
        for i, (row, trace, model, shortlist) in enumerate(zip(rows,traces,models,short,strict=True)):
            assert row['id'] == trace['id'] == model['id']
            row['hits'] = trace['hits']
            row['direct'] = sorted(model_post(row).mentions & set(AGENTS))
            row['shortlist'] = [a for a in shortlist if a not in row['direct']][:3]
            row['lexical'] = {a:v['score'] for a,v in shortlist.items()}
            row['scores'] = {k:dict(zip(AGENTS,model[k]['scores'])) for k in ('minilm','verdict')}
            for key, decisions in picks.items():
                row['hits'][key] = {a:{'reason':"Direct" if a in row['direct'] else key}
                                    for a in decisions[i]}
            row['split'] = split
            data['rows'].append(row)
    if (root / 'fresh-v1.json').exists():
        supplement = [root / 'fresh-v1.json',root / 'coverage-freeze-v1.json',
                      folder / 'fresh-projects.json',folder / 'fresh.jsonl',
                      raw / 'fresh-scores-v1.jsonl', HERE / 'coverage-plan-v1.md',
                      HERE / 'coverage_v1.py',HERE / 'coverage_trial.py']
        files.extend(supplement)
        trials, freeze, profiles = map(read,supplement[:3])
        data['protocol']+='\n\n'+supplement[5].read_text(encoding="utf-8")
        fresh_rows = [json.loads(line) for line in supplement[3].read_text(encoding='utf-8').splitlines() if line.strip()]
        for row, trace in zip(fresh_rows,trials.pop('trace'),strict=True):
            assert row['id']==trace['id']
            row['hits']=trace['hits']
            row['direct']=sorted(model_post(row).mentions & set(AGENTS))
        data['follow'] = {'trial':trials,'freeze':freeze, 'profiles':profiles,'rows':fresh_rows}
    data['hashes'] = {p.name:sha(p) for p in files}
    return data


def build(data, out):
    template = (HERE / 'report-template.html').read_text(encoding='utf-8')
    js = (HERE / 'report.js').read_text(encoding='utf-8')
    payload = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    with out.open('x',encoding='utf-8') as file:
        file.write(template.replace('__CODE__',js).replace('__DATA__',payload))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--results',type=Path,default=HERE/'results')
    parser.add_argument('--raw',type=Path,default=HERE/'scores')
    parser.add_argument('--notes',type=Path)
    parser.add_argument('--output',type=Path,default=HERE/'routing-r1.html')
    args = parser.parse_args()
    build(collect(args.data,args.results,args.raw,args.notes),args.output)

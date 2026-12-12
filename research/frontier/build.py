"""Generate a standalone report. No external scripts, fonts or data requests."""
import argparse
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def data(results, qa, e):
    obj = {name:read(results/(name+'.json')) for name in
           ['dev','test','selection','retrospective','latency','throughput']}
    obj['c'] = read(qa/'c_summary.json')
    obj['e'] = read(e)
    obj['rrf'] = read(qa/'rrf_live.json')
    spec = importlib.util.spec_from_file_location('fixture', qa/'tasks.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    obj['tasks'] = [{k:v for k,v in t.items() if k in
                    ('project','seed','question','options','columns','messages','query')}
                    for t in module.tasks('blind')]
    obj['traces'] = [json.loads(line) for line in (qa/'results/blind.jsonl').read_text().splitlines()]
    return obj


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qa',type=Path,default=HERE/'qa')
    p.add_argument('--e',type=Path)
    p.add_argument('--results',type=Path,default=HERE/'results')
    p.add_argument('--out',type=Path,required=True)
    a = p.parse_args()
    payload = json.dumps(data(a.results,a.qa,a.e or a.qa/'e_summary.json'),separators=(',',':'))
    rendered = (HERE/'study.html.in').read_text().replace('/*SCRIPT*/',(HERE/'charts.js').read_text())
    a.out.write_text(rendered.replace('/*DATA*/',payload.replace('<',r'\u003c')),encoding='utf-8')

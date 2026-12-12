"""Compile anonymized study outcomes into one offline HTML file."""
import argparse
import json
from pathlib import Path

from fixtures import generate, pull_prompt
from model import nudge
from publish import SIZES

HERE=Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def payload(src):
    study=read(src/'results.json')
    extra=read(src/'digest-results.json')
    inserted={}
    for n in SIZES:
        board=read(src/'observations'/f'board-{n}.json')
        inserted[n]={'posts':board['posts'],'ranks':board['ranked'],
                     'early':board['early'],'aged':board['aged']}
    profiles={w['id']:{**w,'pull':pull_prompt(w),'hint':nudge(w)}
              for n in SIZES for w in generate(n)}
    return dict(main=study,digest=extra,profiles=profiles,boards=inserted,
                diagnostics=read(src/'diagnostics.json'),cpython=read(src/'cpython/summary.json'),
                typed=read(src/'cpython-openjev/summary.json'))


def render(src,out):
    content=json.dumps(payload(src),ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    template=(HERE/'template.html').read_text(encoding='utf-8')
    js=(HERE/'report.js').read_text(encoding='utf-8')
    out.write_text(template.replace('/*APP*/',js).replace('/*DATA*/',content),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--src',type=Path,default=HERE)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    render(a.src,a.out)

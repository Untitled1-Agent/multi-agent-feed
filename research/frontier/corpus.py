"""Local readers. No dataset is downloaded or embedded in this study."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np

from encoder import Encoder

HERE = Path(__file__).resolve().parent


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def key(text):
    return hashlib.sha256(text.encode()).digest()


def verify(root):
    for line in (HERE/'external.sha256').read_text().splitlines():
        digest, filename = line.split()
        if sha(root/filename) != digest:
            raise ValueError(f"Unexpected digest for {filename}")


def banking(path, test=False):
    with path.open(encoding='utf-8-sig',newline='') as source:
        values = [(r['text'].strip(),r['category']) for r in csv.DictReader(source)]
    if test:
        return {'test':values}
    groups = defaultdict(list)
    for i,(text,label) in enumerate(values):
        groups[label].append((key(text),i,text))
    blocked = set()
    for rows in groups.values():
        blocked.update(list(dict.fromkeys(t for _,_,t in sorted(rows)))[:20])
    return {'train':[(q,l) for q,l in values if q not in blocked],
            'val':[(q,l) for q,l in values if q in blocked]}


def load(root, test=False):
    src = root/'datasets'
    a = banking(src/'banking_data'/('test.csv' if test else 'train.csv'),test)
    groups = ('test','oos_test') if test else ('train','val','oos_val')
    parsed = json.loads((src/'data_full.json').read_text(encoding="utf-8"))
    b = {g:[(text.strip(),label) for text,label in parsed[g]] for g in groups}
    return {'A':a, 'B':b}


def labels(data):
    return sorted({label for _,label in data['train']})


def names(keys):
    return [s.replace('_',' ') for s in keys]


def path_for(cache,name,subset,texts):
    digest=key(json.dumps(texts,ensure_ascii=False)).hex()[:16]
    return cache/f"{name}-{subset}-{digest}.npy"


def prepare(root, cache, test=False):
    verify(root)
    cache.mkdir(parents=True,exist_ok=True)
    encoder = Encoder(root/'model')
    for name,data in load(root,test).items():
        tasks = [] if test else [('roles', names(labels(data)))]
        tasks.extend((subset,[q for q,_ in rows]) for subset,rows in data.items())
        for subset,texts in tasks:
            path=path_for(cache,name,subset,texts)
            if path.exists():
                print(name,subset,'already cached',flush=True)
                continue
            start=perf_counter()
            feats=[]
            for pos in range(0,len(texts),1024):
                features=encoder.encode(texts[pos:pos+1024])
                feats.append(features)
            with path.open("xb") as f:
                np.save(f,np.vstack(feats),allow_pickle=False)
            print(name,subset,len(texts),round(perf_counter()-start,2),'seconds',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--test',action='store_true')
    a=p.parse_args()
    prepare(a.root,a.cache,a.test)

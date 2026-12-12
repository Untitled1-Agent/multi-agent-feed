"""Public aggregate-only replay of E. See hotpot-protocol.md for the sampling lock."""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from tasks import HERE

SHA = 'c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6'
URL = ('https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/'
       '1908d6afbbead072334abe2965f91bd2709910ab/distractor/validation-00000-of-00001.parquet')
NAMES = dict(latest='Shuffled newest',random='Random order',pull_lex='Lexical search',
             pull_dense='Dense search',rrf='Fused search')

def hashed(value):
    return hashlib.sha256(value.encode()).digest()

def load(path):
    with open(path,'rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
    table = pq.read_table(path,columns=['id','question','context','supporting_facts','type'])
    selected = sorted(range(len(table)),key=lambda i:hashed(table['id'][i].as_py()))[:500]
    rows = table.take(selected).to_pylist()
    assert len({r['id'] for r in rows})==500
    return rows

def project(row):
    context = row['context']
    key = lambda i:row['id']+'|'+str(i)
    order = sorted(range(len(context['title'])),key=lambda i:hashed(key(i)))
    docs = {mid:dict(body=context['title'][idx]+'\n'+' '.join(
        text.strip() for text in context['sentences'][idx])) for mid,idx in enumerate(order,1)}
    gold = set(row['supporting_facts']['title'] or [])
    titles = {mid:context['title'][idx] for mid,idx in enumerate(order,1)}
    random_order = sorted(docs,key=lambda mid:hashed('random|'+key(order[mid-1])))
    return dict(query=row['question'],messages=docs,titles=titles,gold=gold,
                random=random_order,kind=row['type'])

class Batch:
    def __init__(self, encoder, group):
        texts = list(dict.fromkeys(text for item in group for text in (
            item['query'],*(doc['body'] for doc in item['messages'].values()))))
        self.vectors = dict(zip(texts,encoder.encode(texts),strict=True))

    def encode(self, texts):
        return np.stack([self.vectors[text] for text in texts])

def evaluate(case,encoder):
    from multiagentfeed.models import AgentProfile,Post,PostType
    from multiagentfeed.ranking import ProfileIndex
    ids = list(case['messages'])
    documents = [case['messages'][i]['body'] for i in ids]
    profiles = {str(i):AgentProfile(str(i),body,'',set()) for i,body in zip(ids,documents)}
    post = Post('query','reader',0,PostType('status'),'',case['query'],set(),set())
    terms = ProfileIndex(profiles).rank(post,threshold=0,cap=len(ids))
    lex = {int(h.agent_id):h.score for h in terms}
    dense = dict(zip(ids,map(float,encoder.encode(documents) @ encoder.encode([case['query']])[0])))
    def ordered(scores):
        return sorted(ids,key=lambda i:(-scores.get(i,0),-i))
    a,b = ordered(lex),ordered(dense)
    rrf = ordered({i:1/(11+a.index(i))+1/(11+b.index(i)) for i in ids})
    picks = dict(latest=ids[::-1],random=case['random'],pull_lex=a,pull_dense=b,rrf=rrf)
    def hits(order,k):
        return int(bool(case['gold']) and case['gold']<={case['titles'][i] for i in order[:k]})
    return {name:[hits(order,k) for k in (2,4)] for name,order in picks.items()}

def summarize(cases,rows):
    data = np.array([[r[k] for k in NAMES] for r in rows],dtype=np.int32)
    methods=[]
    for j,(k,name) in enumerate(NAMES.items()):
        results = data[:,j]
        item = dict(code=k,name=name,total=len(rows),completed=int(results[:,1].sum()),
                    at2=int(results[:,0].sum()))
        for kind in ('bridge','comparison'):
            sub = results[[c['kind']==kind for c in cases]]
            item[kind] = dict(n=len(sub),at2=int(sub[:,0].sum()),at4=int(sub[:,1].sum()))
        methods.append(item)
    rng = np.random.default_rng(711)
    overall = data[:,:,1].mean(axis=0)
    samples = np.vstack([data[rng.integers(len(rows),size=(100,len(rows))),:,1].mean(axis=1)
                         for _ in range(100)])
    def contrast(x, y):
        return dict(delta=round(float(x),6),ci=[round(float(v),6) for v in np.quantile(y,[.025,.975])])
    comp=contrast(overall[4]-max(overall[2:4]),samples[:,4]-samples[:,2:4].max(axis=1))
    comp['stronger'] = list(NAMES)[2+int(np.argmax(overall[2:4]))]
    comp['pairs'] = {list(NAMES)[j]:contrast(overall[4]-overall[j],samples[:,4]-samples[:,j])
                     for j in (2,3)}
    return dict(overview="HotpotQA distractor validation. On 500 questions selected by hashed ID, count a success only if every supporting title is among the first four documents. Also measure the first two. No answer or metadata enters retrieval.",
        methods=methods,comparison=comp,
        candidate_counts=dict(Counter(len(c['titles']) for c in cases)),
        supporting_title_counts=dict(Counter(len(c['gold']) for c in cases)),
        missing_support=sum(not c['gold'] or not c['gold']<=set(c['titles'].values()) for c in cases),
        caveats="Fixed candidate pools and shuffled order. The question is known. Scores measure support retrieval, not answers, live coordination or official leaderboard performance. Paired 95% intervals resample questions 10,000 times and reselect the stronger channel per draw. Public validation data may be familiar to pretrained models.",
        links=[['Yang et al., EMNLP 2018','https://aclanthology.org/D18-1259/'],['HotpotQA','https://hotpotqa.github.io/'],['CC BY-SA 4.0','https://creativecommons.org/licenses/by-sa/4.0/'],['Pinned validation set',URL]])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parquet',type=Path)
    parser.add_argument('model',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--library',type=Path,default=HERE.parent)
    args=parser.parse_args()
    assert not args.output.exists()
    sys.path.insert(0,str(args.library.resolve()))
    from encoder import Encoder
    encoder=Encoder(args.model)
    cases=list(map(project,load(args.parquet)))
    rows=[]
    for i in range(0,len(cases),50):
        group=cases[i:i+50]
        batch=Batch(encoder,group)
        rows.extend(evaluate(c,batch) for c in group)
        print(len(rows),'questions processed',flush=True)
    with args.output.open('x') as out:
        json.dump(summarize(cases,rows),out,indent=2)
        out.write('\n')
if __name__=='__main__':
    main()

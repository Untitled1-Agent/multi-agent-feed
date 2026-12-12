"""Replay the role handoff task over real SQLite inboxes and deadline-limited board reads."""
import argparse
import json
import random
import sys
import tempfile
from pathlib import Path
from statistics import mean

from tasks import BUDGET, DEADLINE, HERE, integer, solve, tasks
from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.ranking import Hit, ProfileIndex
from multiagentfeed.routing import Ranked
from multiagentfeed.store import Store

PUSH = ('legacy','hybrid','semantic','lex2','dense2','random')
PULL = ('latest','pull_lex','pull_dense','rrf','full','oracle')
ALL = (*PUSH,*PULL)

def control(profiles, post, random_seed, index):
    readers = sorted(p for p,r in profiles.items() if r.role)
    direct = set(readers).intersection(post.mentions)
    eligible = sorted(set(readers)-direct)
    if index is None:
        picks = random.Random(random_seed).sample(eligible,2)
    else:
        hits = index.rank(post, threshold=0, cap=len(profiles))
        score = {h.agent_id:h.score for h in hits}
        picks = sorted(eligible,key=lambda a:(-score.get(a,0),a))[:2]
    return [Hit(p,0,False,"fanout control") for p in picks]

def factory(mode,t,encoder):
    if mode=='legacy':
        return None
    if mode=='hybrid':
        return Ranked
    class Select:
        def __init__(self,profiles):
            self.profiles = profiles
            self.mid = 0
            self.index = None
            if mode=='lex2':
                self.index = ProfileIndex(profiles)
            if mode in ('semantic','dense2'):
                from semantic import SemanticIndex
                self.index = SemanticIndex(profiles,encoder)
        def select(self,post,*,local_only):
            self.mid += 1
            if mode=='semantic':
                return self.index.rank(post,cap=2)
            if mode=='dense2':
                return self.index.rank(post,cap=2,weight=1.,threshold=-1.)
            return control(self.profiles,post,
                           integer(t['project'],t['seed'],self.mid,"control"),self.index)
    return Select

def inbox(t,mode,encoder,root):
    store = Store(root/(mode+'.db'),routing=factory(mode,t,encoder))
    for p,r in t['profiles'].items():
        store.register(p,**r)
    for i,message in t['messages'].items():
        assert store.post(**message)['id']==i
    readers = 0
    writers = 0
    direct = []
    for p,r in t['profiles'].items():
        entries = store.feed(inbox=p,before=DEADLINE+1,limit=100)['messages']
        if r['role']:
            readers += len(entries)
        else:
            writers += len(entries)
        if p==t['owner']:
            available = sorted(m['id'] for m in entries)
            direct = [m['id'] for m in entries if m['urgency']=='urgent']
    for i,m in t['messages'].items():
        if '@'+t['owner'] in m['body'] and i<=DEADLINE:
            assert i in direct
    return score(t,mode,available,available[-BUDGET:],readers,writers,0)

def retrieve(t,encoder):
    ids = list(range(1,DEADLINE+1))
    bodies = [t['messages'][i]['body'] for i in ids]
    profiles = {str(i):AgentProfile(str(i),body,'',set()) for i,body in zip(ids,bodies)}
    post = Post('query','reader',0,PostType('status'),'',t['query'],set(),set())
    terms = ProfileIndex(profiles).rank(post,threshold=0,cap=len(ids))
    lex = {int(h.agent_id):h.score for h in terms}
    matrix = encoder.encode(bodies)
    dense = dict(zip(ids,map(float,matrix @ encoder.encode([t['query']])[0])))
    def ordered(scores):
        return sorted(ids,key=lambda i:(-scores.get(i,0),-i))
    a,b = ordered(lex),ordered(dense)
    rrf = ordered({i:1/(11+a.index(i))+1/(11+b.index(i)) for i in ids})
    views = dict(latest=ids[::-1][:BUDGET],pull_lex=a[:BUDGET],pull_dense=b[:BUDGET],
                 rrf=rrf[:BUDGET],full=ids,oracle=sorted(t['predicates']))
    for mode,visible in views.items():
        row = score(t,mode,ids,sorted(visible),0,0,
                    DEADLINE if mode!='latest' else BUDGET)
        if mode in ('pull_dense','pull_lex','rrf'):
            row['ranked']=visible
        yield row

def score(t,mode,available,visible,readers,writers,inspected):
    truth = set(t['predicates'])
    feasible = solve(t,visible)
    assert len(feasible)>0 and sorted(set(visible))==visible
    assert max(visible,default=0)<=DEADLINE
    return dict(project=t['project'],seed=t['seed'],method=mode,
                facts=sorted(truth),available=available,visible=visible,
                possible=feasible,answer=solve(t,truth)[0],completed=len(feasible)==1,
                sufficient_before=truth.issubset(available),
                missed=sorted(truth-set(available)),
                displaced=sorted(truth.intersection(available)-set(visible)),
                reads=len(visible),notifications=readers,writers=writers,inspected=inspected)

def evaluate(split,encoder):
    for trial in tasks(split):
        with tempfile.TemporaryDirectory() as temp:
            for mode in PUSH:
                yield inbox(trial,mode,encoder,Path(temp))
        yield from retrieve(trial,encoder)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--library',type=Path,default=HERE.parent)
    args = parser.parse_args()
    sys.path.insert(0,str(args.library.resolve()))
    from encoder import Encoder
    encoder = Encoder(args.model)
    args.output.mkdir(exist_ok=False)
    for split in ('dev','blind'):
        with (args.output/(split+'.jsonl')).open('x') as out:
            for row in evaluate(split,encoder):
                print(json.dumps(row,separators=(',',':')),file=out)
        print(split,'finished',flush=True)

if __name__=='__main__':
    main()

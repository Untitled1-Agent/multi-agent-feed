"""Generate one real outgoing observation per logical agent without exposing outcomes."""
import argparse
from pathlib import Path
from time import perf_counter

from fixtures import generate
from model import append, initial, records, safe_call

SIZES=(5,15,50,100)


def publish(output,private,port,seconds,dev=False):
    started=perf_counter()
    output.mkdir(exist_ok=True,parents=True)
    file=output/('pilot.jsonl' if dev else 'authors.jsonl')
    done=records(file)
    work=[(n,w) for n in ((5,) if dev else SIZES)
          for w in generate(n,'dev' if dev else 'test')]
    assert [(r['size'],r['id']) for r in done]==[(n,w['id']) for n,w in work[:len(done)]]
    count=len(done)
    for n,w in work[len(done):]:
        if perf_counter()-started>seconds:
            break
        identity={'size':n,'id':w['id']}
        response=safe_call(port,initial(w),'publish',private,identity)
        append(file,{**identity,**response})
        count+=1
        if count%10==0 or count in (1,5,20,70,170):
            print(count,'of',len(work),'sessions',round(perf_counter()-started,1),'s',flush=True)
        if response.get('error'):
            raise RuntimeError('Model error logged. Inspect service before resuming.')
    print('stopped after',count,'total sessions',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--private',type=Path,required=True)
    p.add_argument('--port',type=int,required=True)
    p.add_argument('--seconds',type=int,default=225)
    p.add_argument('--dev',action='store_true')
    a=p.parse_args()
    publish(a.out,a.private,a.port,a.seconds,a.dev)

"""Loopback HTTP execution and audit. Only use fresh benchmark databases."""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import json
import sqlite3
from pathlib import Path
from threading import Thread
from time import perf_counter,sleep
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler, Request

from fixtures import generate
from model import records, encode


class Board:
    def __init__(self,port):
        self.base=f'http://127.0.0.1:{port}/api/v1/'
        self.opener=build_opener(ProxyHandler({}))

    def get(self,path,**query):
        with self.opener.open(self.base+path+'?'+urlencode(query),timeout=10) as f:
            return json.load(f)

    def put(self,path,**obj):
        request=Request(self.base+path,data=encode(obj),headers={'Content-Type':'application/json'})
        with self.opener.open(request,timeout=10) as f:
            return json.load(f)


@contextmanager
def serve(path):
    from multiagentfeed.server import Server
    with Server(('127.0.0.1',0),path,swarm=True) as server:
        thread=Thread(target=server.serve_forever,kwargs={'poll_interval':.05},daemon=True)
        thread.start()
        try:
            yield Board(server.server_port)
        finally:
            server.shutdown()
            thread.join(5)


def select(d,*fields):
    return {f:d[f] for f in fields}


def prepare(board,workers,articles):
    start=perf_counter()
    for w in workers:
        board.put('agents',**select(w,'id','role','tags'))
        board.put('context',**select(w,'id','task','files','dependencies'))
    ready=perf_counter()
    published={}
    for w in sorted(workers,key=lambda w:(sha256(w['id'].encode()).hexdigest(),w['id'])):
        article=articles[w['id']]['text']
        if not article:
            continue
        row=board.put('messages',author=w['id'],body=article,type='status',
                      tags=w['post_tags'],files=w['post_files'],dependencies=w['post_dependencies'],
                      key='report-'+w['id'])
        assert row['body']==article and row['author']==w['id']
        published[row['id']]=select(row,'author','body')
    end=perf_counter()
    assert end-ready<60, 'Publication exceeded the frozen pressure window'
    while True:
        status=board.get('swarm')
        assert not status['failed'] and perf_counter()-end<20, 'Queue did not drain'
        if not status['pending']:
            break
        sleep(.05)
    barrier=perf_counter()
    early={w['id']:board.get('nudge',agent=w['id']) for w in workers}
    assert perf_counter()-barrier<30
    return barrier,dict(posts=published,early=early,status=status,
                        register_ms=round(1000*(ready-start),3),publish_ms=round(1000*(end-ready),3),
                        drain_ms=round(1000*(barrier-end),3))


def observe(board,workers,barrier,record):
    record['aged_seconds']=round(perf_counter()-barrier,3)
    record['aged']={}
    record['ranked']={}
    for w in workers:
        agent=w['id']
        aged=board.get('nudge',agent=agent)
        response=board.get('unread',agent=agent,limit=100)
        rows=response['messages']
        assert not response['more'] and len(rows)==aged['unread']==record['early'][agent]['unread']
        assert len(rows)==len(set(r['id'] for r in rows)) and all(r['author']!=agent for r in rows)
        assert all(record['posts'][r['id']]==select(r,'author','body') for r in rows)
        record['aged'][agent]=aged
        record['ranked'][agent]=[select(r,'id','score','urgency','reason') for r in rows]


def initialize(root,db,sizes,dev=False):
    articles=records(root/('pilot.jsonl' if dev else 'authors.jsonl'))
    db.mkdir(exist_ok=True,parents=True)
    with ExitStack() as stack:
        stages={}
        for size in sizes:
            dst=db/f'{size}.db'
            assert not dst.exists() and not (root/f'board-{size}.json').exists()
            workers=generate(size,'dev' if dev else 'test')
            rows={r['id']:r for r in articles if r['size']==size}
            assert len(rows)==len(workers)
            board=stack.enter_context(serve(dst))
            stages[size]=(board,workers,*prepare(board,workers,rows))
        # One bounded wait shared by all workspaces. Do not fast-forward service clocks.
        sleep(max(0,max(s[2]+31 for s in stages.values())-perf_counter()))
        for size,(board,workers,barrier,record) in stages.items():
            observe(board,workers,barrier,record)
            # Observer-only integrity diagnostics from our own benchmark database.
            connection=sqlite3.connect((db/f'{size}.db').resolve().as_uri()+'?mode=ro',uri=True)
            try:
                record['roster_revision']=connection.execute('SELECT revision FROM roster').fetchone()[0]
                record['context_epoch']=connection.execute('SELECT version FROM swarm_epoch').fetchone()[0]
                record['pressure']=dict(connection.execute('SELECT message,recent FROM swarm_posts'))
                times=dict(connection.execute('SELECT id,created FROM messages ORDER BY id'))
                record['arrival_ms']={i:round((t-times[1])*1000,4) for i,t in times.items()}
            finally:
                connection.close()
            assert all(record['pressure'][mid]==min(mid-1,24) for mid in record['posts'])
            with (root/f'board-{size}.json').open('x') as out:
                json.dump(record,out,sort_keys=True,indent=2)
                out.write('\n')
            print('board',size,'ready',flush=True)


if __name__=='__main__':
    import argparse
    from publish import SIZES
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--sizes',nargs='+',type=int,choices=SIZES,default=SIZES)
    p.add_argument('--dev',action='store_true')
    a=p.parse_args()
    initialize(a.out,a.db,a.sizes,a.dev)

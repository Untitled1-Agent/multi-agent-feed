"""Optional local Qwen check. Reads only the frozen task views, never calls a router."""
import argparse
import hashlib
import http.client
import json
import time

from tasks import HERE, LIVE, MODEL, SEEDS, prompt, tasks

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def write_jsonl(output, row):
    print(json.dumps(row,separators=(',',':')),file=output,flush=True)

def cases():
    rows = [json.loads(line) for line in (HERE/'results'/'blind.jsonl').read_text().splitlines()]
    views = {(r['project'],r['method']):r for r in rows if r['seed']==SEEDS[0]}
    subset = [t for t in tasks('blind') if t['seed']==SEEDS[0]]
    for i,trial in enumerate(subset):
        k = i%len(LIVE)
        for method in LIVE[k:]+LIVE[:k]:
            view = views[trial['project'],method]
            question = prompt(trial,view['visible'])
            yield i,view,question

def infer(port,question,timeout):
    conn = http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        payload = dict(MODEL,messages=[dict(role='user',content=question)])
        conn.request('POST','/v1/chat/completions',json.dumps(payload),
                     {'Content-Type':'application/json'})
        response = conn.getresponse()
        if response.status!=200:
            return dict(error='http-'+str(response.status))
        obj = json.load(response)
    finally:
        conn.close()
    answer = obj['choices'][0]
    content = answer['message']['content'].strip()
    if '<think' in content or '</think>' in content:
        return dict(error='unexpected format')
    usage = obj.get('usage',{})
    row = dict(response=content,finish=answer['finish_reason'],
               prompt_tokens=usage.get('prompt_tokens'),output_tokens=usage.get('completion_tokens'))
    if content not in ('A','B','C','D','?') or row['finish']!='stop':
        row['error']='invalid completion'
    return row

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session',type=int,choices=(1,2,3))
    parser.add_argument('port',type=int)
    parser.add_argument('dest',type=str)
    args = parser.parse_args()
    folder = HERE/args.dest
    folder.mkdir(exist_ok=True)
    lo,hi = [(0,4),(4,7),(7,10)][args.session-1]
    previous = []
    for num in range(1,args.session):
        previous.extend(json.loads(l) for l in (folder/f'live{num}.jsonl').read_text().splitlines())
    assert len(previous)==lo*len(LIVE), "Earlier session incomplete"
    spent = sum(row['seconds'] for row in previous)
    failures = 0
    start = time.perf_counter()
    with (folder/f'live{args.session}.jsonl').open('x') as out:
        for i,view,question in cases():
            if not lo<=i<hi:
                continue
            t = time.perf_counter()
            left = min(265,600-spent)-(t-start)
            if left<1:
                break
            failure = False
            try:
                result = infer(args.port,question,min(20,left))
            except (OSError,http.client.HTTPException) as exc:
                result = dict(error=type(exc).__name__)
                failure = True
            except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
                result = dict(error=type(exc).__name__)
            failures = failures+1 if 'error' in result else 0
            elapsed = round(time.perf_counter()-t,4)
            row = dict(project=view['project'],method=view['method'],
                       prompt_sha256=digest(question),seconds=elapsed,**result)
            write_jsonl(out,row)
            print(row['project'],row['method'],elapsed,row.get('error','ok'),flush=True)
            if failure or failures>=3:
                break
if __name__=='__main__':
    main()

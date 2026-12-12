"""Summarize frozen or regenerated deadline traces without model inference."""
import argparse
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean

from tasks import HERE, SEEDS, solve, tasks
from live import cases, digest

METHODS = {
 'legacy': ('Legacy','Original selective delivery by tags and urgency.'),
 'hybrid': ('Hybrid','Role and tag scores with the shipped 0.8 cutoff.'),
 'semantic': ('BGE selective','Frozen role similarity at 0.685, up to two ordinary inboxes.'),
 'lex2': ('Lexical top two','Two highest lexical profile scores, including zero-score ties.'),
 'dense2': ('Dense top two','Two highest role similarities, no threshold.'),
 'random': ('Random two','Two ordinary recipients sampled with a fixed seed.'),
 'latest': ('Latest four','Read the four newest board messages.'),
 'pull_lex': ('Lexical search','Rank ten bodies against the task, role and column headings.'),
 'pull_dense': ('Dense search','Rank the same ten bodies by BGE similarity to the same query.'),
 'rrf': ('Fused search','Sum the two reciprocal ranks with a fixed offset of ten.'),
 'full': ('Full board','Read all ten timely posts, exceeding the four-read budget.'),
 'oracle': ('Evidence oracle','Read the three authoritative posts selected with access to the answer key.'),
}

def read(filename):
    return [json.loads(line) for line in (HERE/'results'/filename).read_text().splitlines()]

def interval(values,samples):
    estimates = sorted(sum(values[i] for i in draw)/len(values) for draw in samples)
    return [round(estimates[249],6),round(estimates[9749],6)]

def audit():
    traces = {}
    for split in ('dev','blind'):
        schedules = {(t['project'],t['seed']):t for t in tasks(split)}
        values = {}
        for r in read(split+'.jsonl'):
            t = schedules[r['project'],r['seed']]
            visible,available = r['visible'],r['available']
            assert visible==sorted(set(visible)) and set(visible)<=set(available)<=set(range(1,11))
            assert r['answer']==solve(t,t['predicates'])[0]
            assert r['possible']==solve(t,visible)
            assert r['completed']==(len(r['possible'])==1)
            assert r['sufficient_before']==(len(solve(t,available))==1)
            assert r['reads']==len(visible)<= (10 if r['method']=='full' else 4)
            assert set(r['facts'])==set(t['predicates'])
            assert set(r['missed'])==set(t['predicates'])-set(available)
            assert set(r['displaced'])==(set(t['predicates'])&set(available))-set(visible)
            key=(r['project'],r['seed'],r['method'])
            assert r['method'] in METHODS and key not in values
            values[key]=r
        assert len(values)==len(schedules)*len(METHODS)
        traces[split]=list(values.values())
    return traces

def live_scores():
    records = sum([read(f'live{i}.jsonl') for i in [1,2,3]],[])
    stats = {}
    counts = ['scheduled','enough','grounded','lucky','wrong_with_evidence',
              'wrong_without_evidence','abstain_with_evidence','abstain_without_evidence',
              'technical','prompt_tokens','output_tokens']
    for (_,view,prompt),r in zip(cases(),records,strict=True):
        assert (r['method'],r['project'])==(view['method'],view['project'])
        assert digest(prompt)==r['prompt_sha256']
        s=stats.setdefault(r['method'],dict.fromkeys(counts,0))
        s['scheduled']+=1
        s['enough']+=view['completed']
        s['prompt_tokens']+=r.get('prompt_tokens') or 0
        s['output_tokens']+=r.get('output_tokens') or 0
        if 'error' in r:
            key='technical'
        elif r['response']==view['answer']:
            key='grounded' if view['completed'] else 'lucky'
        else:
            key=('abstain' if r['response']=='?' else 'wrong')
            key+=('_with_evidence' if view['completed'] else '_without_evidence')
        s[key]+=1
    return stats

def summary():
    rows=audit()['blind']
    projects=sorted({r['project'] for r in rows})
    rng=random.Random(711)
    samples=[[rng.randrange(len(projects)) for _ in projects] for _ in range(10000)]
    methods=[]
    per={}
    for code,(name,desc) in METHODS.items():
        subset=[r for r in rows if r['method']==code]
        done=sum(r['completed'] for r in subset)
        per[code]=[mean(r['completed'] for r in subset if r['project']==p) for p in projects]
        methods.append(dict(name=name,code=code,description=desc,total=len(subset),completed=done,
            misses=len(subset)-done,reads=round(mean(r['reads'] for r in subset),3),
            notifications=round(mean(r['notifications']/10 for r in subset),3),
            extra_writers=sum(r['writers'] for r in subset),
            sufficient_before=sum(r['sufficient_before'] for r in subset),
            missing_facts=sum(len(r['missed']) for r in subset),
            displaced_facts=sum(len(r['displaced']) for r in subset),
            ci=interval(per[code],samples)))
    paired={}
    for arm,base in [('semantic','legacy'),('semantic','hybrid'),('rrf','pull_dense'),('rrf','pull_lex')]:
        differences=[a-b for a,b in zip(per[arm],per[base])]
        paired[arm+'-'+base]=dict(delta=round(mean(differences),6),ci=interval(differences,samples))
    examples=[]
    for t in tasks('blind'):
        if t['seed']!=SEEDS[0]:
            continue
        selected={r['method']:r for r in rows if r['project']==t['project'] and r['seed']==t['seed']}
        notes=[]
        for code in ('hybrid','semantic','pull_dense','rrf'):
            row=selected[code]
            count=3-len(row['missed'])-len(row['displaced'])
            notes.append(f"{METHODS[code][0]} {count}/3")
        examples.append(dict(project=t['project'],scenario=t['question'],
                             outcome="Required facts visible at seed 73. "+", ".join(notes)+"."))
    s=live_scores()
    live="Qwen4 had enough evidence and answered correctly on "+", ".join(
        f"{v['grounded']}/10 ({METHODS[k][0]})" for k,v in s.items())+". "
    live+=f"Across all 60 calls, {sum(v['lucky'] for v in s.values())} further answers matched the key without enough evidence. Those count as unsupported guesses."
    return dict(overview="Three writers each supplied one decisive fact. A single decision owner among 16 readers had to choose one of four options. Ten timely messages included seven distractions. The owner could read four before the deadline. Counts show when an ideal reader had all necessary evidence across 10 held-out projects, each with three shuffled schedules.",
        methods=methods,paired=paired,examples=examples,live=live,live_counts=s,
        gate="Failed. Selective BGE did not meet the minimum gain over hybrid or tie lexical search.",
        caveats="Authored scenarios, ten project clusters. Three schedules reuse each project. Intervals resample projects. Search saw all ten timely posts and a known task query. The oracle had the answer key. Full board exceeds the read limit. Only six policies received the separate live reader check, with one schedule per project. Fused search was not one of those six.",
        links=[])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    with parser.parse_args().output.open('x') as out:
        json.dump(summary(),out,indent=2,ensure_ascii=False)
        out.write('\n')

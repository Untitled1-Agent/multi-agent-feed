"""Frozen task representation and perfect-source solver for benchmark C."""
import hashlib
import itertools
import json
import operator
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEEDS = (73, 197, 401)
DEADLINE = 10
BUDGET = 4
LIVE = ('legacy','hybrid','semantic','latest','full','pull_dense')
PROMPT = """Select one option using only current applicable facts from these messages. Ignore obsolete facts and updates for other tasks. Do not infer missing constraints. If more than one option is possible, answer ?. Respond with exactly one letter A, B, C, D or ? and nothing else.
Question: {question}
Options ({columns}):
{options}
Messages:
{messages}"""
MODEL = dict(model='unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M',temperature=0,
             reasoning_effort='low',chat_template_kwargs=dict(enable_thinking=False),
             max_tokens=12,stream=False)

def integer(*parts):
    return int.from_bytes(hashlib.sha256(json.dumps(parts).encode()).digest()[:8], 'big')

def tasks(split):
    for case in json.loads((HERE/(split+'.json')).read_text()):
        for seed in SEEDS:
            yield schedule(case,seed)

def schedule(case,seed):
    project=case['project']
    rng=random.Random(integer(project,seed))
    ids=[f'r{i:02}' for i in range(16)]
    rng.shuffle(ids)
    owner=ids[0]
    profiles={i:dict(role=role,tags=tags.split()) for i,(role,tags) in zip(ids,case['roles'],strict=True)}
    writers=['w0','w1','w2']
    rng.shuffle(writers)
    profiles.update({i:dict(role='',tags=[]) for i in writers})
    options=dict(zip('ABCD',rng.sample(case['options'],4),strict=True))
    messages={}
    predicates={}
    order=rng.sample(range(10),10)+rng.sample(range(10,12),2)
    for mid,idx in enumerate(order,1):
        m=case['messages'][idx]
        author=writers[idx] if idx<3 else rng.choice(writers)
        messages[mid]=dict(body=m['body'].replace('@owner','@'+owner),tags=m['tags'],
                           author=author,type='status')
        if idx<3:
            op,value=case['constraints'][idx]
            predicates[mid]=(idx,op,int(value) if value.isdigit() else value)
    query=' '.join([profiles[owner]['role'],case['question'],*case['columns']])
    trial=dict(project=project,seed=seed,profiles=profiles,owner=owner,options=options,
               question=case['question'],columns=case['columns'],messages=messages,
               predicates=predicates,query=query)
    for n in range(4):
        for subset in itertools.combinations(predicates,n):
            assert len(solve(trial,subset))==4-n, (project,subset)
    assert max(predicates)<=DEADLINE
    return trial

def solve(trial,visible):
    ops={'>=':operator.ge,'<=':operator.le,'!=':operator.ne}
    rules=[rule for mid,rule in trial['predicates'].items() if mid in visible]
    return [label for label,row in trial['options'].items()
            if all(ops[op](row[column],value) for column,op,value in rules)]

def prompt(trial,visible):
    assert list(visible)==sorted(set(visible)) and all(i<=DEADLINE for i in visible)
    return PROMPT.format(
        question=trial['question'],columns=', '.join(trial['columns']),
        options='\n'.join(k+' '+', '.join(map(str,row)) for k,row in trial['options'].items()),
        messages='\n'.join(f"{n}. {trial['messages'][mid]['body']}"
                           for n,mid in enumerate(visible,1)) or '(none)')

if __name__=='__main__':
    for split in ('dev','blind'):
        trials=list(tasks(split))
        print(split,len(trials),'schedule validations passed')

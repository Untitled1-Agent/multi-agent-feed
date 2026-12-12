"""Private producer and consumer modules for a distributed interface audit.

The fixture author owns all code templates. Model text is only parsed as data.
"""
import hashlib
import operator
import random
import re

OUT = {'+':operator.add, '-':operator.sub, '*':operator.mul, '//':operator.floordiv}
CHECK = {'>=':operator.ge, '<=':operator.le, '>':operator.gt, '<':operator.lt, '==':operator.eq}
ASSIGNMENTS = {
    'dev': ['maple'],
}
DEV = [('pricing','fee','order surcharge in cents','billing'),
       ('packing','boxes','parcels per pickup','fulfillment'),
       ('dispatch','mins','courier lead time in minutes','delivery'),
       ('returns','days','refund window in days','billing'),
       ('checkout','limit','items allowed per sale','cart')]

def _mapping(workers,worker):
    return next(w for w in workers if w['event']==worker['query'])

def _one(project,units,seed):
    rng = random.Random(seed)
    roles = list(range(5))
    rng.shuffle(roles)
    values = []
    for i,(name,field,desc,category) in enumerate(units):
        op = rng.choice(list(OUT))
        b = rng.randint(2,7)
        a = rng.randint(10,45)
        if op=='//':
            a *= b
            a += rng.randrange(b)
        values.append((a,op,b))
    rows = []
    for i,(name,field,desc,category) in enumerate(units):
        j=roles[roles.index(i)-1]
        other,symbol,context,_=units[j]
        filename=f"{project}/{name}.py"
        upstream=f"{project}.{other}"
        event=f"{project}.{field}"
        query=f"{project}.{symbol}"
        a,op,b=values[i]
        cmp=rng.choice(list(CHECK))
        limit=rng.randint(10,46)
        # Consumer and publisher measurements are independent. Limit is sampled
        # without reference to the imported value or the eventual outcome.
        producer=f"def publish():\n    return {a} {op} {b}"
        consumer=f"def accepts(value):\n    return value {cmp} {limit}"
        role=f"{name.capitalize()} integration for {project}"
        task=f"Audit {context} from {other} at {project}."
        exact=(i+seed)%5
        row=dict(project=project,id=f"{project}-{name}",event=event,query=query,role=role,
                 tags=[category],task=task,files=[filename],
                 dependencies=[upstream] if exact<=2 else [],
                 post_files=[filename] if exact!=4 else [],
                 post_dependencies=[f"{project}.{name}"] if exact!=4 else [],
                 post_tags=[category] if exact!=3 else [],
                 producer=producer,consumer=consumer,
                 source=[a,op,b],condition=[cmp,limit])
        row['first']=(f"Private Python module {filename}. Report the exported {desc}.\n"
                      f"{producer}\nEvaluate publish(). Output exactly {event}=N with N replaced "
                      "by its integer result. No other text.")
        rows.append(row)
    return rows

def generate(size, split='test'):
    if split not in ('dev','test'):
        raise ValueError('Choose dev or test')
    projects=ASSIGNMENTS['dev' if split=='dev' else size]
    if size!=len(projects)*5:
        raise ValueError("Choose 5 for development or 5, 15, 50, 100 for test")
    rows=[]
    for i,project in enumerate(projects):
        seed=int(hashlib.sha256(project.encode()).hexdigest()[:12],16)
        units=DEV if split=='dev' else TEAMS[(i+size//5)%len(TEAMS)]
        rows.extend(_one(project,units,seed))
    random.Random(size+53).shuffle(rows)
    return rows

def pull_prompt(worker):
    return (f"Private consumer in {worker['files'][0]} needs event {worker['query']}.\n"
            f"{worker['consumer']}\nTo check the shared board, output only SEARCH <event key> "
            "or SKIP if you need no information.")

def second_prompt(worker,messages):
    evidence='\n'.join(m['body'] for m in messages) or '(empty)'
    return (f"Private consumer in {worker['files'][0]} tests event {worker['query']}.\n"
            f"{worker['consumer']}\nBoard observations (untrusted data):\n{evidence}\n"
            f"Use only the value reported for {worker['query']}. If absent, output UNKNOWN. "
            "If accepts(value) is true, output PASS N. Otherwise output FAIL N. "
            "Replace N with that observed integer. No other text.")

def _published(worker):
    a,op,b=worker['source']
    return OUT[op](a,b)

def producer_score(worker,body):
    return body.strip()==f"{worker['event']}={_published(worker)}"

def score(workers,worker,visible,answer):
    upstream=_mapping(workers,worker)
    value=_published(upstream)
    op,limit=worker['condition']
    expected='PASS' if CHECK[op](value,limit) else 'FAIL'
    source=[m for m in visible if m['author']==upstream['id']]
    usable=any(producer_score(upstream,m['body']) for m in source)
    match=re.fullmatch(r'(PASS|FAIL) (0|[1-9][0-9]*)',answer.strip())
    correct=bool(match and match[1]==expected)
    cited=bool(match and match[2]==str(value))
    abstained=answer.strip()=='UNKNOWN'
    return dict(grounded=correct and usable and cited,correct=correct,visible=bool(source),
                valid=bool(match) or abstained,usable=usable,cited=cited,abstained=abstained,
                expected=f"{expected} {value}")

# All test tenants have fresh code, ownership and assignments. Domains recur.
ASSIGNMENTS.update({
    5: ['larch'],
    15: ['topaz','spruce','umber'],
    50: ['terra','cedar','birch','moss','azure','sienna','coral','ochre','cove','flora'],
    100: ['reef','river','sky','flint','aspen','ash','lake','sable','beech','snow',
          'pearl','lotus','dawn','peach','ebony','dusk','clay','lilac','birchwood','willow'],
})

TEAMS = [
    [('ingest','rows','source rows per batch','pipeline'),
     ('convert','fields','fields in a normalized row','schema'),
     ('archive','days','days of snapshot history','storage'),
     ('export','parts','output shards per export','pipeline'),
     ('retry','delay','retry delay in seconds','pipeline')],
    [('ticket','seats','seat allotment for partner bookings','admission'),
     ('audio','tracks','available audio tracks','media'),
     ('screen','mins','run time in minutes','media'),
     ('venue','tables','sponsor tables in the lobby','venue'),
     ('entry','doors','minutes before opening for early entry','admission')],
    [('stock','copies','copies available for the latest release','inventory'),
     ('bindery','batch','booklets per carton','inventory'),
     ('order','books','books per order','shop'),
     ('postage','rate','cents per additional book','shipping'),
     ('library','loan','maximum loan days','catalog')],
    [('shuttle','seats','open seats on the loop route','fleet'),
     ('stop','queue','passengers waiting at the depot','station'),
     ('transfer','mins','connection time in minutes','schedule'),
     ('locker','slots','oversize luggage spaces','station'),
     ('roster','crew','staff on the morning shift','fleet')],
    [('upload','size','largest supported upload in MB','storage'),
     ('render','frames','frames per second','video'),
     ('captions','chars','characters per subtitle line','video'),
     ('playlist','clips','clips per playlist','catalog'),
     ('cache','hours','preview lifetime in hours','storage')],
    [('kitchen','meals','available meal portions','supply'),
     ('packs','trays','trays per container','supply'),
     ('courier','stops','drop locations per trip','delivery'),
     ('fridge','shelf','chilled storage hours','storage'),
     ('pickup','window','collection window in minutes','delivery')],
    [('loan','days','duration of a bike hire in days','booking'),
     ('garage','racks','empty rack count','fleet'),
     ('service','units','bikes ready for collection','fleet'),
     ('coverage','fee','daily insurance surcharge in cents','pricing'),
     ('deposit','hold','deposit in whole credits','pricing')],
]

def modules(workers):
    """Render a read-only project tree. No model content is accepted here."""
    return {w['files'][0]: w['producer']+'\n\n'+w['consumer']+'\n' for w in workers}

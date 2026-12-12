"""Fixed decision rule. Resample paired five-agent groups within each size."""
import random
from collections import defaultdict

from publish import SIZES


def compare(rows):
    groups=defaultdict(lambda:defaultdict(lambda:defaultdict(int)))
    for row in rows:
        groups[row['size']][row['project']][row['arm']]+=int(row['grounded'])
    rng=random.Random(12122026)
    samples={code:[] for code in ('B4','A','Ball')}
    for n in SIZES:
        assert len(groups[n])*5==n
    for _ in range(10000):
        totals=defaultdict(int)
        for n in SIZES:
            keys=sorted(groups[n])
            for i in range(len(keys)):
                draw=groups[n][rng.choice(keys)]
                for arm,v in draw.items():
                    totals[arm]+=v
        for arm in samples:
            samples[arm].append((totals['C']-totals[arm])/sum(SIZES))
    return {arm:[sorted(seq)[249],sorted(seq)[9749]] for arm,seq in samples.items()}


def gate(rows,complete):
    intervals=compare(rows)
    wins=defaultdict(int)
    alerts=defaultdict(int)
    for r in rows:
        wins[r['arm']]+=int(r['grounded'])
        alerts[r['arm']]+=r['deliveries']
    n=sum(SIZES)
    criteria={
        'complete':complete and len(rows)==4*n,
        'broadcast_gain':10*(wins['C']-wins['B4'])>=n,
        'lower_positive':intervals['B4'][0]>0,
        'pull_margin':20*(wins['C']-wins['A'])>=-n,
        'delivery_budget':alerts['B4']>0 and 2*alerts['C']<=alerts['B4'],
    }
    return dict(passed=all(criteria.values()),criteria=criteria,intervals=intervals)

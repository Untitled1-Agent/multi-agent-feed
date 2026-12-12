"""Reproduce the two development selections, then evaluate fixed test policies."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy import sparse
from scipy.stats import beta
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.preprocessing import normalize as rows
from sklearn.svm import LinearSVC

from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.ranking import ProfileIndex
from corpus import HERE, key, labels, load, names, path_for, sha, verify
from encoder import normalize

WEIGHTS = [60, 75, 85, 90, 95, 100]
REG = [0.1, 1, 10]
SEED = 20261212


def tfidf(texts, word=False):
    if word:
        return TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(texts)
    return TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), sublinear_tf=True).fit(texts)


def lexical(roles, queries):
    roster = {f'r{i:03}': AgentProfile(f'r{i:03}', role, '') for i,role in enumerate(roles)}
    index = ProfileIndex(roster)
    scores = np.zeros((len(queries), len(roles)))
    for i, q in enumerate(queries):
        post = Post(str(i), 'x', i, PostType.STATUS, '', q)
        for hit in index.rank(post, cap=len(roles), threshold=0):
            scores[i,int(hit.agent_id[1:])] = hit.score
    return scores


def subset(xs, y, seed):
    if seed is None:
        return list(range(len(xs)))
    chosen, seen = [], set()
    counts = np.zeros(y.max()+1, dtype=int)
    for i in sorted(range(len(xs)), key=lambda j: key(seed + xs[j])):
        if counts[y[i]] < 5 and (xs[i], y[i]) not in seen:
            seen.add((xs[i], y[i]))
            chosen.append(i)
            counts[y[i]] += 1
    assert min(counts) == 5
    return sorted(chosen)


def channels(xs, qs):
    vocab = [tfidf(xs, word) for word in (True, False)]
    def encode(texts):
        return sparse.hstack([v.transform(texts) for v in vocab], format='csr') * np.sqrt(.5)
    return encode(xs), encode(qs)


def scores(name, data, cache, test, settings):
    intents = labels(data)
    roles = names(intents)
    e = 'test' if test else 'val'
    q = [x for x,_ in data[e] + data.get('oos_'+e, [])]
    def features(group, texts):
        return np.load(path_for(cache, name, group, texts), allow_pickle=False)
    Q = np.vstack([features(k,[x for x,_ in data[k]]) for k in (e,'oos_'+e) if k in data])
    xs = [x for x,_ in data['train']]
    y = np.array([intents.index(label) for _,label in data['train']])
    X = features('train', xs)
    H = lexical(roles, q)
    yield 'hybrid', H
    vec = tfidf(roles)
    yield 'char', (vec.transform(q) @ vec.transform(roles).T).toarray()
    D = Q @ features('roles', roles).T
    for w in WEIGHTS:
        if not test or w in (100, settings['weight']):
            yield f'bge{w}', D.astype(float) * (w/100) + H * (1-w/100)
    for prefix, seed in [('five',''), ('five43','43:'), ('five44','44:'), ('full',None)]:
        idx = subset(xs, y, seed)
        A = sparse.csr_matrix((np.ones(len(idx)), (y[idx], np.arange(len(idx)))),
                              shape=(len(roles),len(idx)))
        P = normalize(np.vstack([X[np.array(idx)[y[idx] == c]].mean(0)
                                 for c in range(len(roles))]))
        dense = Q @ P.T
        yield prefix+'_bge', dense.astype(float)
        T, V = channels([xs[i] for i in idx], q)
        sparse_scores = (V @ rows(A @ T).T).toarray()
        yield prefix+'_tfidf', sparse_scores
    target = np.eye(len(roles))[y]
    for alpha in ([settings['alpha']] if test else REG):
        ridge = Ridge(alpha=alpha, solver='cholesky').fit(X.astype(float),target).predict(Q)
        yield f'ridge{alpha}', ridge
        yield f'blend{alpha}', (normalize(ridge) + normalize(dense)) * .5
    for c in ([settings['C']] if test else REG):
        model = LinearSVC(C=c, dual=True, random_state=SEED, max_iter=5000)
        yield f'svm{c}', model.fit(T, y).decision_function(V)


def interval(k,n):
    return [float(beta.ppf(.025,k,n-k+1)) if k else 0.,
            float(beta.ppf(.975,k+1,n-k)) if k<n else 1.]


def selective(vals, correct, cutoff, cap):
    keep = vals[:,:cap] >= cutoff
    accepts = keep.any(axis=1)
    right = (keep[:len(correct)] & correct[:,:cap]).any(axis=1)
    out = {'cut':cutoff, 'cap':cap, 'sends':int(keep[:len(correct)].sum()),
           'accepted':int(accepts[:len(correct)].sum()), 'right':int(right.sum())}
    if len(accepts)>len(correct):
        oos = accepts[len(correct):]
        out.update(false=int(oos.sum()), oos=len(oos), ci=interval(int(oos.sum()),len(oos)))
    return out


def evaluate(name,data,cache,test,settings,phase):
    intents = labels(data)
    e = 'test' if test else 'val'
    truth = np.array([intents.index(l) for _,l in data[e]])
    domain = {'train':len(data['train']), 'evaluation':len(truth),
              'oos':len(data.get('oos_'+e,[])), 'roles':len(intents),
              'counts':np.bincount(truth).tolist(), 'methods':{}}
    if test:
        domain['overlap'] = {}
        for src, dst in [('train','val'),('train','test'),('val','test'),('train','oos_test'),
                         ('val','oos_test'),('oos_val','oos_test')]:
            seen = set(x for x,_ in data.get(src,[]))
            if seen and dst in data:
                domain['overlap'][src+'-'+dst] = sum(x in seen for x,_ in data[dst])
    started = perf_counter()
    for code, matrix in scores(name,data,cache,test,settings):
        order = np.argsort(-matrix, axis=1, kind='stable')[:,:3]
        vals = np.take_along_axis(matrix, order, axis=1)
        correct = order[:len(truth)] == truth[:,None]
        first = correct[:,0]
        record = {'top1':int(first.sum()), 'top3':int(correct.any(1).sum()),
                  'by_role':np.bincount(truth, weights=first, minlength=len(intents)).astype(int).tolist(),
                  'no_evidence':int((vals[:len(truth),0]==0).sum())}
        if code=='hybrid':
            record.update(single=selective(vals,correct,.8,1), double=selective(vals,correct,.8,2))
        if code.startswith('bge') or code.endswith(('_bge','_tfidf')):
            if not test and name=='B':
                oos = vals[len(truth):,0]
                # Accepted correct count is non-increasing, so the first feasible grid point wins.
                settings['cuts'][code] = next((i/200 for i in range(201)
                                              if (oos>=i/200).mean() <= .1), 2.)
            if code in settings['cuts']:
                cut = settings['cuts'][code]
                record.update(single=selective(vals,correct,cut,1),
                              double=selective(vals,correct,cut,2))
        domain['methods'][code] = record
        print(phase,name,code,round(first.mean(),4),round(perf_counter()-started,1),flush=True)
    return domain


def choose(dev, settings):
    def quality(code):
        return sum(d['methods'][code]['top1']/d['evaluation'] for d in dev.values())/len(dev)
    settings.update(weight=max(reversed(WEIGHTS), key=lambda w: quality('bge'+str(w))),
                    comparator=max(['hybrid','char'], key=quality),
                    alpha=max(REG, key=lambda a: quality('ridge'+str(a))),
                    C=max(REG, key=lambda c: quality('svm'+str(c))))
    return settings


def paired(domain, settings):
    methods = domain['methods']
    selected = 'bge'+str(settings['weight'])
    n = np.asarray(domain['counts'])
    indexes = np.random.default_rng(SEED).integers(len(n), size=(2000,len(n)))
    pairs = {}
    for key, base in [(selected,'hybrid'),(selected,'char'),('five_bge','bge100'),
                      ('five_bge','five_tfidf'), ('full_bge','full_tfidf'),
                      ('ridge'+str(settings['alpha']),'svm'+str(settings['C']))]:
        diff = np.subtract(methods[key]['by_role'],methods[base]['by_role'])
        vals = diff[indexes].sum(axis=1) / n[indexes].sum(axis=1)
        pairs[key+'-'+base] = {'delta':float(diff.sum()/n.sum()),
                              'ci':np.quantile(vals,[.025,.975]).tolist(),
                              'better':int((diff>0).sum()), 'worse':int((diff<0).sum())}
    return pairs


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True)+'\n')


def main(args):
    verify(args.root)
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    test = args.test
    phase = 'test' if test else 'dev'
    settings = json.loads((out/'selection.json').read_text()) if test else {'cuts':{}}
    data = load(args.root)
    if test:
        for name,more in load(args.root,True).items():
            data[name].update(more)
    results = {}
    for name in ('B','A'):
        results[name] = evaluate(name,data[name],args.cache,test,settings,phase)
    if not test:
        choose(results, settings)
        print(settings,flush=True)
        write_json(out/'selection.json',settings)
        (out/'settings.py').write_text('# Frozen on development only.\n'
            f"DENSE_WEIGHT = {settings['weight']/100}\n"
            f"CUTOFF = {settings['cuts']['bge'+str(settings['weight'])]}\n"
            f"EXAMPLE_CUTOFF = {settings['cuts']['five_bge']}\n")
    else:
        for d in results.values():
            d['paired'] = paired(d,settings)
    write_json(out/(phase+'.json'), results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--test',action='store_true')
    main(p.parse_args())

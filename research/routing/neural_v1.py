"""Measure local model logits once, then replay all exploratory thresholds offline.

Collection needs numpy, onnxruntime, tokenizers and a loopback OpenJev instance.
Calibration and replay from a saved JSONL file need only the original package.
"""

import argparse
import http.client
import json
import math
import statistics
import time
from pathlib import Path

from typed_v1 import blend, payload, unpack_scores
from experiment_v2 import (AGENTS, HERE, SPLITS, cases, compare, model_post, order,
                           read, sha, summarize, write)

THRESHOLDS = (0.0001, 0.001, 0.01, 0.05, 0.10, 0.20, 0.30,
              0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95)
MODELS = ('minilm', 'verdict')
VARIANTS = ('alone', 'blend', 'bounded')
MINILM = 'cross-encoder/ms-marco-MiniLM-L6-v2@233902d25c440f23af6f7d6e94d2946bac0bee0a'
VERDICT = 'heman10x/rlcd-modernbert-151m@8af2496eb63c7fa66d7d234e1f62629380030eb4'
OPENJEV = 'razorback16/openjev@779a8040f4591382cf61472078d14015479c7b37'


def load_cross_encoder(folder):
    import numpy as np
    import onnxruntime as rt
    import tokenizers
    from tokenizers import Tokenizer

    rt.disable_telemetry_events()
    tok = folder / 'tokenizer.json'
    weights = folder / 'onnx/model_qint8_arm64.onnx'
    if (sha(tok) != 'd241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66' or
            sha(weights) != '3573b6b9593cb2f75987a31815d409ca3dd8808629118fd20451bb1a5d90cec7'):
        raise ValueError('Expected the pinned MiniLM tokenizer and ARM64 ONNX files')
    tokenizer = Tokenizer.from_file(str(tok))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding()
    options = rt.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    model = rt.InferenceSession(str(weights), options, providers=['CPUExecutionProvider'])

    def infer(body, roles):
        encoded = tokenizer.encode_batch([(role, body) for role in roles])
        values = {k: np.array([getattr(e, attr) for e in encoded], dtype=np.int64)
                  for k, attr in [('input_ids','ids'), ('attention_mask','attention_mask'),
                                  ('token_type_ids','type_ids')]}
        logits = model.run(['logits'], values)[0].ravel().tolist()
        scores = [1 / (1 + math.exp(-x)) for x in logits]
        return dict(logits=logits, scores=scores, tokens=int(values["attention_mask"].sum()))

    versions = {"numpy": np.__version__, "onnxruntime": rt.__version__, "tokenizers": tokenizers.__version__}
    return infer, versions


def verdict(body, roles, port):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
    query = payload(body, roles)
    try:
        c.request('POST', '/v1/systemone', json.dumps(query).encode(),
                  {'Content-Type': 'application/json'})
        r = c.getresponse()
        if r.status != 200:
            raise RuntimeError(f'OpenJev responded with status {r.status}')
        output = json.loads(r.read(1_000_000))
    finally:
        c.close()
    if output['model'] != query['model'] or output['answers'].keys() != query['questions'].keys():
        raise ValueError('Unexpected OpenJev response')
    return {'scores': unpack_scores(output, len(roles)),
            'model': output['model'], 'usage': output['usage']}


def collect(info, rows, path, weights, port):
    # Exclusive creation prevents accidentally replacing a previous experiment.
    cross_encoder, versions = load_cross_encoder(weights)
    with path.open('x', encoding='utf-8') as file:
        for row in rows:
            agents = info[row["project"]]['agents']
            roles = [agents[a]['role'].strip() or ', '.join(sorted(agents[a]['tags'])) for a in AGENTS]
            record = {"id": row["id"], "order": ''.join(AGENTS), "versions": versions}
            for name in MODELS:
                t = time.perf_counter()
                if name == 'minilm':
                    result = cross_encoder(row['body'].strip(), roles)
                else:
                    result = verdict(row['body'].strip(), roles, port)
                result["ms"] = round((time.perf_counter() - t) * 1000, 3)
                record[name] = result
            print(json.dumps(record, sort_keys=True, allow_nan=False), file=file, flush=True)


def batches(info, rows, raw):
    data = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    full = compare(info, rows, {'method': 'hybrid', 'threshold': 1e-9, 'weight': 0.6, 'cap': len(AGENTS)})
    for row, record, hits in zip(rows, data, full, strict=True):
        assert record['id'] == row['id'] and record['order'] == ''.join(AGENTS)
        direct = model_post(row).mentions & set(AGENTS)
        record['direct'] = sorted(direct)
        record['lexical'] = {a: h["score"] for a,h in hits.items() if a not in direct}
        for name in MODELS:
            scores = record[name]["scores"]
            assert len(scores) == len(AGENTS)
            assert all(type(v) in (float,int) and 0 <= v <= 1 for v in scores)
    return data


def prepare(records, name, variant):
    batches = []
    for r in records:
        values = dict(zip(AGENTS, r[name]['scores'], strict=True))
        lexical = r['lexical']
        shortlist = list(lexical)[:3]
        candidates = shortlist if variant == 'bounded' else sorted(set(values) - set(r['direct']))
        scores = {a: values[a] if variant == 'alone' else
                  (values[a] + lexical.get(a, 0.0)) / 2 for a in candidates}
        batches.append((r['direct'], sorted(scores.items(), key=lambda x: (-x[1],x[0]))))
    return batches


def apply(prepared, threshold, cap):
    return [{**{a:1.0 for a in direct}, **{a:v for a,v in scores[:cap] if v >= threshold}}
            for direct, scores in prepared]


def run(info, rows, args):
    raw = args.raw / f'{args.stage}-scores-v1.jsonl'
    if args.collect:
        args.raw.mkdir(exist_ok=True, parents=True)
        collect(info, rows, raw, args.minilm, args.port)
    data = batches(info, rows, raw)
    sources = [HERE / "typed_v1.py", HERE / "neural_v1.py", HERE / "learned-plan-v1.md", HERE / "ranking_v1.py",
               HERE / "experiment_v2.py", args.data / "projects.json", args.data / (args.stage+'.jsonl'), raw]
    if args.stage != 'dev':
        previous = args.out / 'dev-neural-v1.json'
        dev = read(previous)
        for path in sources[:6]:
            assert dev['hashes'][path.name] == sha(path)
        sources.append(previous)
    out = {'split': args.stage, 'hashes': {p.name: sha(p) for p in sources},
           'models': [MINILM, VERDICT, OPENJEV], 'policies': {}, 'runtime': {},
           'bounded_questions': sum(min(3, len(r["lexical"])) for r in data),
           'bounded_batches': sum(bool(r['lexical']) for r in data),
           'full_questions': len(AGENTS)*len(rows),
           'verdict_input_tokens': sum(r['verdict']['usage']['input_tokens'] for r in data),
           'minilm_input_tokens': sum(r['minilm']['tokens'] for r in data)}
    for model in MODELS:
        times = sorted(r[model]['ms'] for r in data)
        out['runtime'][model] = dict(median_ms=statistics.median(times),
                                     p95_ms=times[math.ceil(0.95 * len(times))-1])
        for variant in VARIANTS:
            key = model + "_" + variant
            prepared = prepare(data, model, variant)
            if args.stage == 'dev':
                grid = [{'threshold': t, 'cap': k,
                         'metrics': summarize(rows, apply(prepared, t, k))}
                        for t in THRESHOLDS for k in (1, 2, 3)]
                best = min(grid, key=order)
                cfg = {k: best[k] for k in ('threshold','cap')}
                out.setdefault('grid', {})[key] = grid
            else:
                cfg = dev["policies"][key]["params"]
            pred = apply(prepared, **cfg)
            if variant == 'bounded':
                for record, picks in zip(data, pred, strict=True):
                    lexical = dict(list(record['lexical'].items())[:3])
                    scores = dict(zip(AGENTS, record[model]['scores'], strict=True))
                    typed = {a:scores[a] for a in lexical}
                    assert dict(blend(lexical, typed, **cfg)) == {
                        a:v for a,v in picks.items() if a not in record['direct']}
            out['policies'][key] = {'params': cfg, 'metrics': summarize(rows,pred),
                                    'picks': [list(h) for h in pred]}
            print(key, cfg, out["policies"][key]["metrics"])
    args.out.mkdir(exist_ok=True, parents=True)
    write(args.out / f'{args.stage}-neural-v1.json', out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=SPLITS, required=True)
    parser.add_argument('--data', type=Path, default=HERE / 'data')
    parser.add_argument('--raw', type=Path, default=HERE / 'scores')
    parser.add_argument('--out', type=Path, default=HERE / 'results')
    parser.add_argument('--collect', action='store_true', help='Run local models, writing new score files')
    parser.add_argument('--minilm', type=Path, default=HERE / 'models' / 'minilm')
    parser.add_argument('--port', type=int, default=8787)
    args = parser.parse_args()
    run(*cases(args.data, args.stage), args)

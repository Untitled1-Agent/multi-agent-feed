"""Reproduce the benchmark C deadline using real posts and the production ranker."""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

from multiagentfeed.evidence import EvidenceSearch, load_encoder
from multiagentfeed.store import Store

QA = Path(__file__).resolve().parents[1] / "research/frontier/qa"


@unittest.skipUnless(os.getenv("MAF_TEST_BGE"), "Set MAF_TEST_BGE to a verified local model")
class ReplayTest(unittest.TestCase):
    def test_blind_task_rankings(self):
        spec = importlib.util.spec_from_file_location("trials", QA / "tasks.py")
        trials = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(trials)
        results = (QA / "results/blind.jsonl").read_text().splitlines()
        expected = {(r["project"], r["seed"], r["method"]): r["ranked"]
                    for r in map(json.loads, results) if r["method"] in {"pull_dense", "rrf"}}
        self.assertEqual(len(expected), 60)
        search = EvidenceSearch(load_encoder(os.environ["MAF_TEST_BGE"]))
        for trial in trials.tasks("blind"):
            with tempfile.TemporaryDirectory() as tmp:
                store = Store(Path(tmp) / "feed.db", search=search)
                posts = trial["messages"]
                for agent in {m["author"] for m in posts.values()}:
                    store.register(agent)
                for mid, message in posts.items():
                    self.assertEqual(store.post(**message)["id"], mid)
                for method, name in (("cosine", "pull_dense"), ("rrf", "rrf")):
                    key = (trial["project"], trial["seed"], name)
                    with self.subTest(key=key):
                        result = store.evidence(trial["query"], method=method, before=11)
                        self.assertEqual(result["examined"], 10)
                        self.assertEqual([m["id"] for m in result["messages"]], expected.pop(key))
        self.assertEqual(expected, {})

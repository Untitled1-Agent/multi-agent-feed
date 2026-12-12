"""Optional full production preview replay on the two external intent corpora."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multiagentfeed.evidence import EvidenceSearch, load_encoder
from multiagentfeed.store import Store

STUDY = Path(__file__).resolve().parents[1] / "research/frontier"


@unittest.skipUnless(os.getenv("MAF_TEST_FRONTIER"), "Set MAF_TEST_FRONTIER to verified local inputs")
class PreviewReplayTest(unittest.TestCase):
    def test_public_intent_proxies(self):
        from multiagentfeed import encoder

        spec = importlib.util.spec_from_file_location("corpus", STUDY / "corpus.py")
        corpus = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, encoder=encoder):
            spec.loader.exec_module(corpus)
        root = Path(os.environ["MAF_TEST_FRONTIER"])
        corpus.verify(root)
        model = load_encoder(root / "model")
        training = corpus.load(root)
        test = corpus.load(root, test=True)
        reference = json.loads((STUDY / "results/test.json").read_text())

        for name in ("A", "B"):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                db = folder / "test.db"
                board = Store(db)
                board.register("writer")
                labels = corpus.labels(training[name])
                ids = {label: f"r{i:03}" for i, label in enumerate(labels)}
                for agent, role in zip(ids.values(), corpus.names(labels), strict=True):
                    board.register(agent, role)
                # Five distinct training examples by digest, retaining corpus order for the mean.
                bank = {agent: {} for agent in ids.values()}
                rows = training[name]["train"]
                for i in sorted(range(len(rows)), key=lambda j: corpus.key(rows[j][0])):
                    text, label = rows[i]
                    if len(bank[ids[label]]) < 5:
                        bank[ids[label]].setdefault(text, i)
                examples = folder / "examples.json"
                examples.write_text(json.dumps({a: sorted(g, key=g.get) for a, g in bank.items()}))

                for method, example_path in (("bge100", None), ("five_bge", examples)):
                    with self.subTest(dataset=name, method=method):
                        reader = Store(db, search=EvidenceSearch(model), examples=example_path)
                        first = dict.fromkeys(ids.values(), 0)
                        top3 = 0
                        for query, label in test[name]["test"]:
                            result = reader.suggest("writer", query)
                            ranked = [r["id"] for r in result["candidates"]]
                            first[ids[label]] += ranked[0] == ids[label]
                            top3 += ids[label] in ranked
                        expected = reference[name]["methods"][method]
                        self.assertEqual(sum(first.values()), expected["top1"])
                        self.assertEqual(top3, expected["top3"])
                        self.assertEqual(list(first.values()), expected["by_role"])

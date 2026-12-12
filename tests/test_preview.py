"""Recipient preview is separate from all delivery and catch-up decisions."""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from multiagentfeed.evidence import EvidenceSearch, load_encoder
from multiagentfeed.store import Invalid, Store


class PreviewTest(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = folder / "test.db"
        self.examples = folder / "private.json"
        self.board = Store(self.path)
        self.board.register("writer")
        self.board.register("alpha", "Application", ["ui", "api"])

    def test_require_enabled_and_validate_private_bank_before_encoding(self):
        self.assertIsNone(self.board.capabilities()["suggest"])
        with self.assertRaises(Invalid) as missing:
            self.board.suggest("writer", "question")
        self.assertEqual(missing.exception.status, 501)
        with self.assertRaisesRegex(ValueError, "requires"):
            Store(self.path, examples=self.examples)
        encoder = Mock()
        private = ["Private example"] * 5
        for data in ({}, {"alpha": private[:4]}, {"writer": private}, {"alpha": private, "writer": private},
                     {"alpha": private + private}, {"alpha": [None] * 5}, {"alpha": [" "] * 5},
                     '{"alpha": null, "alpha": null}', "corrupt file"):
            self.examples.write_text(data if isinstance(data, str) else json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Invalid example file") as error:
                Store(self.path, search=EvidenceSearch(encoder), examples=self.examples)
            self.assertNotIn("Private", str(error.exception))
        encoder.encode.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "Needs the optional NumPy package")
    def test_cached_roles_mutation_and_exclusion(self):
        import numpy as np
        encoder = Mock()
        encoded = []

        def vectors(texts):
            texts = list(texts)
            encoded.append(texts)
            return np.array([[0, 1] if t == "wrong" else [1, 0] for t in texts])

        encoder.encode.side_effect = vectors
        for agent in ("writer", "beta", "gamma", "delta"):
            self.board.register(agent, "Application", ["api", "ui"])
        self.board.register("unused")
        search = EvidenceSearch(encoder)
        reader = Store(self.path, search=search)
        self.assertEqual(encoded, [["Application api ui"]])
        initial = self.board.state()
        draft = "Please help @unused"
        result = reader.suggest("alpha", draft)
        self.assertEqual(result["mode"], "roles")
        self.assertEqual(result["candidates"], [
            {"id": agent, "rank": rank, "score": 1.0}
            for rank, agent in enumerate(("beta", "delta", "gamma"), 1)
        ])
        self.assertEqual(result, reader.suggest("alpha", draft))
        self.assertEqual(encoded[1:], [[draft], [draft]])
        self.assertEqual(initial, self.board.state())
        self.assertEqual(self.board.feed()["messages"], [])
        self.board.register("beta", "wrong")
        self.assertEqual(reader.suggest("alpha", draft)["candidates"][0]["id"], "delta")
        self.assertEqual(encoded[-2], ["wrong"])
        with search.slot, self.assertRaises(Invalid) as busy:
            reader.suggest("writer", draft)
        self.assertEqual(busy.exception.status, 503)
        with self.assertRaises(Invalid) as missing:
            reader.suggest("ghost", draft)
        self.assertEqual(missing.exception.status, 404)
        with self.assertRaises(Invalid):
            reader.suggest("writer", "  ")

        def concurrent(texts):
            self.board.register("beta", "another role")
            return vectors(texts)

        encoder.encode.side_effect = concurrent
        with self.assertRaises(Invalid) as raced:
            reader.suggest("writer", draft)
        self.assertEqual(raced.exception.status, 409)

    @unittest.skipUnless(importlib.util.find_spec("onnxruntime"), "Needs the semantic extra")
    def test_normalized_means_private_and_fail_closed_when_roster_changes(self):
        import numpy as np
        encoder = Mock()
        encoder.encode.side_effect = lambda texts: np.array(
            [[1, 0] if t != "secret-y" else [0, 1] for t in texts], dtype=np.float32)
        bank = {"alpha": ["secret-x"] * 3 + ["secret-y"] * 2}
        self.examples.write_text(json.dumps(bank))
        reader = Store(self.path, search=EvidenceSearch(encoder), examples=self.examples)
        self.examples.write_text("changed")
        result = reader.suggest("writer", "draft")
        self.assertEqual(result["mode"], "examples")
        self.assertAlmostEqual(result["candidates"][0]["score"], 3 / (13 ** 0.5))
        self.assertNotIn("secret", json.dumps([result, reader.capabilities(), reader.state()]))
        self.board.register("alpha", "New role")
        with self.assertRaises(Invalid) as stale:
            reader.suggest("writer", "draft")
        self.assertEqual(stale.exception.status, 409)
        self.assertEqual(encoder.encode.call_count, 2)

    @unittest.skipUnless(os.getenv("MAF_TEST_BGE"), "Set MAF_TEST_BGE to a verified local model")
    def test_pinned_local_encoder(self):
        with patch("socket.socket.connect", side_effect=AssertionError):
            encoder = load_encoder(os.environ["MAF_TEST_BGE"])
            self.board.register("beta", "Baking sourdough bread")
            reader = Store(self.path, search=EvidenceSearch(encoder))
            task = "Baking sourdough bread"
            best = reader.suggest("writer", task)["candidates"][0]
            self.assertEqual(best["id"], "beta")
            self.assertAlmostEqual(best["score"], 1.0, places=5)
            self.examples.write_text(json.dumps({
                "alpha": [task] * 5, "beta": ["Ocean freight"] * 5,
            }))
            reader = Store(self.path, search=EvidenceSearch(encoder), examples=self.examples)
            best = reader.suggest("writer", task)["candidates"][0]
            self.assertEqual(best["id"], "alpha")
            self.assertAlmostEqual(best["score"], 1.0, places=5)

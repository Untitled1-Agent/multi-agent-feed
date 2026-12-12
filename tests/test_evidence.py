"""Task retrieval over a snapshot. All default tests run without model weights."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from multiagentfeed.delivery import Unavailable
from multiagentfeed.evidence import CachedVectors, EvidenceSearch, load_encoder
from multiagentfeed.store import Invalid, Store


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "feed.db"
        self.search = Mock()
        self.store = Store(self.path, search=self.search)
        self.store.register("a")
        for i in range(1, 13):
            self.store.post("a", f"Fact {i}", key=str(i))

    def test_deadline_and_history_are_exclusive_and_read_only(self):
        self.search.rank.side_effect = lambda task, rows, limit, method: rows[:limit]
        state = self.store.state()
        result = self.store.evidence("Public task", before=11, window=10)
        self.assertEqual(result["mode"], "cosine")
        self.assertEqual([m["id"] for m in result["messages"]], [10, 9, 8, 7])
        self.assertEqual((result["oldest"], result["newest"], result["examined"]), (1, 10, 10))
        self.assertFalse(result["more_history"])
        self.assertNotIn("request_key", result["messages"][0])
        last = self.store.evidence("Example", window=2)
        self.assertEqual(last["oldest"], 11)
        self.assertTrue(last["more_history"])
        self.assertEqual(self.store.evidence("Example", before=1)["messages"], [])
        self.assertEqual(self.store.state(), state)

    def test_validation_disabled_and_failure(self):
        for params in ({"limit": 21}, {"before": 0}, {"window": 201}, {"limit": False}, {"method": "other"}):
            with self.assertRaises(Invalid):
                self.store.evidence("query", **params)
        with self.assertRaises(Invalid):
            self.store.evidence("  ")
        disabled = Store(self.path)
        self.assertIsNone(disabled.capabilities()["evidence"])
        with self.assertRaises(Invalid) as missing:
            disabled.evidence("query")
        self.assertEqual(missing.exception.status, 501)
        self.search.rank.assert_not_called()
        self.search.rank.side_effect = Unavailable("Search failed")
        with self.assertRaises(Invalid) as error:
            self.store.evidence("query")
        self.assertEqual(error.exception.status, 503)

    def test_explicit_missing_assets_fail_offline(self):
        with patch("socket.socket.connect", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "semantic|fetch-bge"):
                load_encoder(self.path.parent / "missing")

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "Needs the optional NumPy package")
    def test_cosine_uses_raw_body_and_task_and_breaks_ties_by_recency(self):
        import numpy as np
        encoder = Mock()
        vectors = {"task": [1, 0], "hit": [1, 0], "noise": [0, 1]}
        encoder.encode.side_effect = lambda texts: np.array([vectors[t] for t in texts])
        search = EvidenceSearch(encoder)
        messages = [{"id": i, "body": body, "tags": ["irrelevant"]} for i, body in
                    enumerate(["hit", "noise", "hit"], 1)]
        for _ in range(2):
            rows = search.rank("task", messages, 2)
            self.assertEqual([(m["id"], m["score"]) for m in rows], [(3, 1.0), (1, 1.0)])
        self.assertEqual(encoder.encode.call_count, 3)  # two task queries, one batch of bodies
        rows = search.rank("task", messages, 3, "rrf")
        self.assertEqual([m["id"] for m in rows], [3, 2, 1])
        self.assertAlmostEqual(rows[1]["score"], 1/12 + 1/13)
        self.assertAlmostEqual(rows[0]["score"], 2/11)
        with search.slot, self.assertRaises(Unavailable):
            search.rank("task", messages, 2)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "Needs the optional NumPy package")
    def test_cache_is_bounded_and_deduplicates_before_inference(self):
        import numpy as np
        encoder = Mock()
        encoder.encode.side_effect = lambda texts: np.array([[int(t)] for t in texts])
        cached = CachedVectors(encoder, capacity=2)
        self.assertEqual(cached.encode(["1", "2", "3", "2"]).tolist(), [[1], [2], [3], [2]])
        self.assertEqual(len(cached.rows), 2)
        self.assertEqual(len(encoder.encode.call_args.args[0]), 3)
        cached.encode(["3", "2"])
        encoder.encode.assert_called_once()
        cached.encode(["1"])
        self.assertEqual(encoder.encode.call_count, 2)

    @unittest.skipUnless(importlib.util.find_spec("onnxruntime"), "Needs the semantic extra")
    def test_turn_off_runtime_telemetry_before_session_creation(self):
        from multiagentfeed.bge import FILES
        from multiagentfeed.encoder import rt

        calls = Mock()
        self.enterContext(patch.object(rt, "disable_telemetry_events", calls.disable))
        self.enterContext(patch.object(rt, "InferenceSession", calls.session))
        self.enterContext(patch("multiagentfeed.encoder.Tokenizer"))
        digest = self.enterContext(patch("multiagentfeed.encoder.hashlib.file_digest"))
        digest.return_value.hexdigest.side_effect = FILES.values()
        folder = self.path.parent
        for name in FILES:
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).touch()
        load_encoder(folder)
        self.assertEqual([c[0] for c in calls.mock_calls], ["disable", "session"])

    @unittest.skipUnless(os.getenv("MAF_TEST_BGE"), "Set MAF_TEST_BGE to a verified local model")
    def test_pinned_offline_encoder(self):
        with patch("socket.socket.connect", side_effect=AssertionError):
            encoder = load_encoder(os.environ["MAF_TEST_BGE"])
            search = EvidenceSearch(encoder)
            rows = search.rank("The package arrived", [
                {"id": 1, "body": "The package arrived"},
                {"id": 2, "body": "The color palette uses three shades of green"},
            ], 1)
            self.assertEqual(rows[0]["id"], 1)
            self.assertAlmostEqual(rows[0]["score"], 1, places=5)

        task = "The package arrived"
        store = Store(self.path.parent / "mirror.db", search=search)
        store.register("seller")
        for i in range(1, 12):
            text = task if i in (2, 7, 11) else f"Color swatch number {i} is blue"
            store.post("seller", text, key=str(i))
        first = store.evidence(task, before=11, window=10)
        store.post("seller", task, key="12")
        repeat = store.evidence(task, before=11, window=10)
        self.assertEqual(first, repeat)
        self.assertEqual(first["examined"], 10)
        self.assertEqual(len(first["messages"]), 4)
        self.assertEqual([m["id"] for m in first["messages"][:2]], [7, 2])
        self.assertEqual(len(store.evidence(task, before=3)["messages"]), 2)
        with search.slot, self.assertRaises(Invalid) as busy:
            store.evidence(task)
        self.assertEqual(busy.exception.status, 503)

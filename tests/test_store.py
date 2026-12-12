import tempfile
import unittest
from pathlib import Path

from multiagentfeed.store import Invalid, Store


class BoardTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "feed.db")
        self.store.register("a", "Scout", ["api"])

    def test_search_values(self):
        self.store.post("a", "New decision", tags=["café", "任务", "release"])
        for term in ("CAFÉ", "任务", "Release", "decision"):
            self.assertEqual(len(self.store.feed(q=term)["messages"]), 1)
        for term in ('"', "[", "]", ",", "u00e9"):
            self.assertEqual(self.store.feed(q=term)["messages"], [])

"""Optional reranking is bounded, explicit and independent of direct delivery."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from multiagentfeed.delivery import Unavailable
from multiagentfeed.store import Store


class TypedSwarmTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "feed.db"
        self.model = Mock()
        self.store = Store(self.path, swarm=True, swarm_scorer=self.model)
        self.store.register("writer")
        for agent in ("a", "b", "c", "d", "e"):
            self.store.register(agent, role="Review product " + agent)
            self.store.swarm.context(agent, files=["private/path.py"])

    def test_one_bounded_request_skips_direct_and_never_suppresses(self):
        self.model.return_value = {"model": "verdict-1.4", "answers": {
            f"q{i}": {"type": "noul", "noul": i / 2} for i in range(3)}}
        self.store.post("writer", "@a validate", files=["private/path.py"])
        queue = self.store.swarm
        self.assertEqual(queue.nudge("a")["urgent"], 1)
        self.model.assert_not_called()
        queue.step()
        self.model.assert_called_once()
        query = self.model.call_args.args[0]
        self.assertEqual(len(query["questions"]), 3)
        self.assertNotIn("private/path", str(query))
        self.assertNotIn("product a", str(query))
        self.assertEqual(queue.status()["openjev"]["outcomes"], {"ranked": 1})
        for agent in ("a", "b", "c", "d", "e"):
            self.assertEqual(queue.nudge(agent)["unread"], 1)
        self.assertLess(queue.unread("b")["messages"][0]["score"],
                        queue.unread("c")["messages"][0]["score"])

    def test_fallback_and_no_implicit_consent_on_restart(self):
        self.model.side_effect = [Unavailable("timeout"), {"model": "wrong"}]
        for _ in range(2):
            self.store.post("writer", "normal", files=["private/path.py"])
            self.store.swarm.step()
        local = Store(self.path, swarm=True)
        local.post("writer", "local only", files=["private/path.py"])
        self.store.swarm.step()
        self.store.post("writer", "operator disabled model", files=["private/path.py"])
        local.swarm.step()
        self.store.post("writer", "urgent only", type="blocker", files=["private/path.py"])
        self.store.swarm.step()
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(local.swarm.status()["openjev"]["outcomes"], {"fallback": 3, "skipped": 1})
        self.assertEqual(local.swarm.nudge("a")["unread"], 5)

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

    def test_delivery_catchup_urgency_and_threads(self):
        self.store = Store(self.store.path, legacy=True)
        post = self.store.post("a", "Ready", tags=["api"])
        self.store.post("a", "@b urgent")
        self.store.post("a", "Unrelated blocker", type="blocker", tags=["ui"])
        self.store.register("b", tags=["api"])
        feed = self.store.feed(inbox="b", after=0)["messages"]
        self.assertEqual([m["urgency"] for m in feed], ["routine", "urgent"])
        self.assertIn("api", feed[0]["reason"])
        self.store.register("b", tags=["ui"])
        self.store.post("a", "No longer relevant", tags=["api"])
        self.assertEqual(self.store.feed(inbox="b", after=2)["messages"], [])
        reply = self.store.post("b", "Agree @a", reply_to=post["id"])
        self.store.post("a", "Thanks", reply_to=reply["id"])
        urgent = self.store.feed(inbox="a", urgent="1")["messages"]
        self.assertEqual([m["id"] for m in urgent], [reply["id"]])
        thread = self.store.feed(thread=post["id"])["messages"]
        self.assertEqual(len(thread), 3)
        self.assertEqual(thread[0]["root"], post["id"])
        self.assertEqual(thread[-1]["replies"], 2)

    def test_filter_and_group_updates(self):
        for agent in ("b", "c"):
            self.store.register(agent)
        for agent in ("a", "b", "c", "a"):
            self.store.post(agent, f"by {agent}", type="decision")
        self.store.group("Team", ["a","b"])
        self.assertTrue(self.store.feed(group="Team", limit=2)["more"])
        self.assertEqual(len(self.store.feed(authors="a,b", type="decision")["messages"]), 3)
        self.assertEqual(len(self.store.feed(authors="a", before=4)["messages"]), 1)
        self.store.group("Team", ["c"])
        with self.assertRaises(Invalid):
            self.store.group("Team", ["a", "missing"])
        self.assertEqual([m["author"] for m in self.store.feed(group="Team")["messages"]], ["c"])

    def test_concurrent_retry_and_restart(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            writes = list(pool.map(lambda i: self.store.post("a", "@b", key=str(i % 20)), range(60)))
        self.assertEqual(len({m["id"] for m in writes}), 20)
        saved = Store(self.store.path)
        with self.assertRaises(Invalid) as conflict:
            saved.post("a", "changed", key="1")
        self.assertEqual(conflict.exception.status, 409)
        saved.register("b")
        cursor = 0
        received = []
        for _ in range(10):
            page = saved.feed(inbox="b", after=cursor, limit=3)
            received.extend(m["id"] for m in page["messages"])
            cursor = received[-1]
            if not page["more"]:
                break
        self.assertEqual(received, list(range(1,21)))

    def test_feed_across_swarm_cutovers(self):
        self.store.register("b")
        self.store.post("a", "Clock drift", dependencies=["clock"], key="one", tags=["api"])
        self.assertFalse(self.store.feed(inbox="b")["messages"])
        active = Store(self.store.path, swarm=True)
        active.context("b", dependencies=["clock"])
        self.assertTrue(active.swarm.step())
        self.assertEqual(active.swarm.nudge("b")["unread"], 1)
        self.assertEqual(active.for_you("b")["messages"][0]["id"], 1)
        active.feedback("b", 1, "dismiss")
        self.assertEqual(active.swarm.nudge("b")["unread"], 1)
        plain = Store(self.store.path)
        self.assertFalse(plain.for_you("b")["messages"])
        plain.context("b", dependencies=["graphics"])
        plain.post("a", "Updated fonts", dependencies=["graphics"])
        resumed = Store(self.store.path, swarm=True)
        self.assertTrue(resumed.swarm.step())
        self.assertEqual([m["id"] for m in resumed.swarm.unread("b")["messages"]], [2])
        self.assertEqual(resumed.for_you("b")["messages"][0]["id"], 2)

    def test_atomic_index_and_idempotent_labels(self):
        from unittest.mock import patch
        self.store.register("b")
        with patch("multiagentfeed.discovery.index_post", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.store.post("a", "Public note @b", key="one")
        self.assertFalse(self.store.feed()["messages"])
        self.assertFalse(self.store.feed(inbox="b")["messages"])
        fields = dict(author="a", body="Note", files=["docs/readme"], dependencies=["LIB"], key="one")
        saved = self.store.post(**fields)
        self.assertEqual(saved, self.store.post(**fields))
        with self.assertRaises(Invalid) as conflict:
            self.store.post(**{**fields, "files": []})
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(self.store.for_you("b")["messages"][0]["dependencies"], ["lib"])

    def test_legacy_expanded_dependency_can_be_replaced(self):
        import json
        raw = "vendor." + "x" * 115 + "straße"
        self.assertEqual((len(raw), len(raw.casefold())), (128, 129))
        for swarm in (False, True):
            with self.subTest(swarm=swarm):
                board = Store(self.store.path, swarm=swarm)
                # Reproduce the pre-upgrade snapshot, where only raw length was checked.
                with board.session(True) as db:
                    db.execute("UPDATE swarm_profiles SET dependencies=? WHERE agent='a'",
                               (json.dumps([raw.casefold()]),))
                old = board.for_you("a")["context"]
                old.pop("id")
                saved = board.context("a", task="New focus", dependencies=[raw[1:]], expected=old)
                self.assertEqual(saved["dependencies"], [raw[1:].casefold()])
                with self.assertRaises(Invalid) as conflict:
                    board.context("a", expected=old)
                self.assertEqual(conflict.exception.status, 409)
                with self.assertRaises(Invalid) as error:
                    board.context("a", dependencies=[raw])
                self.assertEqual(error.exception.status, 400)
                self.assertEqual(board.for_you("a")["context"], saved)

    def test_invalid_queries(self):
        for query in ({"after": 0, "before": 1}, {"limit": -1}, {"limit": 101},
                      {"urgent": "1"}, {"group": "unknown"}, {"before": 2**64}):
            with self.assertRaises(Invalid):
                self.store.feed(**query)

    def test_research_harness(self):
        from multiagentfeed.runner import run_once
        for arm in ("broadcast_push", "pull_only", "recommendation_feed"):
            self.assertEqual(run_once(arm=arm, num_agents=5, steps=3, seed=7).arm, arm)

"""Transactional routing tests with deterministic, injected selectors."""

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from multiagentfeed.delivery import Unavailable
from multiagentfeed.store import Store


def hit(agent):
    return SimpleNamespace(agent_id=agent, urgent=False, reason="Profile match")


class MatchRole:
    def __init__(self, profiles):
        self.by_role = {p.role: agent for agent, p in profiles.items()}

    def select(self, post, *, local_only):
        return [hit(self.by_role[post.body])] if post.body in self.by_role else []


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "feed.db"
        self.other = Store(self.path)
        self.other.register("a", "Scout")
        self.other.register("b", "Builder")

    def test_one_index_per_revision_and_legacy_restart(self):
        factory = Mock(side_effect=MatchRole)
        store = Store(self.path, routing=factory)
        store.post("a", "Builder")
        store.group("Pair", ["a", "b"])
        self.other.register("b", "Builder")  # no profile change
        store.post("a", "Builder")
        self.assertEqual(factory.call_count, 1)
        self.other.register("b", "QA")
        store.post("a", "Builder")
        store.post("a", "QA")
        self.assertEqual(factory.call_count, 2)
        default = Store(self.path)
        default.post("a", "QA")
        self.assertEqual([m["id"] for m in default.feed(inbox="b", after=0)["messages"]], [1, 2, 4])

    def test_direct_bypass_no_echo_and_bounded_fallback(self):
        self.other.register("c")
        policy = Mock()
        policy.select.side_effect = [Unavailable(), [hit("a"), hit("b"), hit("c")], []]
        store = Store(self.path, routing=lambda _: policy)
        first = store.post("a", "Check @b", key="one")
        self.assertEqual(store.post("a", "Check @b", key="one"), first)
        self.assertEqual([c.kwargs["local_only"] for c in policy.select.call_args_list], [False, True])
        self.assertFalse(store.feed(inbox="a")["messages"])
        self.assertEqual(store.feed(inbox="b")["messages"][0]["urgency"], "urgent")
        self.assertIn("fallback", store.feed(inbox="c")["messages"][0]["reason"])
        store.post("b", "Sent", reply_to=first["id"])
        self.assertEqual(store.feed(inbox="a")["messages"][0]["urgency"], "urgent")

    def test_slow_evaluation_does_not_hold_writer_or_lose_deliveries(self):
        entered, release = threading.Event(), threading.Event()

        class Delayed(MatchRole):
            def select(self, post, *, local_only):
                if not local_only:
                    entered.set()
                    if not release.wait(5):
                        raise AssertionError("Another writer could not commit during scoring")
                return super().select(post, local_only=local_only)

        store = Store(self.path, routing=Delayed)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(store.post, "a", "Builder")
            try:
                self.assertTrue(entered.wait(5))
                self.other.register("b", "QA")
                self.other.register("new", "Builder")
                earlier = self.other.post("a", "For @new")["id"]
            finally:
                release.set()
            result = future.result(timeout=5)
        self.assertFalse(store.feed(inbox="b")["messages"])
        self.assertGreater(result["id"], earlier)
        inbox = store.feed(inbox="new", after=earlier)["messages"]
        self.assertEqual([m["id"] for m in inbox], [result["id"]])

    def test_catchup_uses_one_local_index_and_includes_concurrent_post(self):
        self.other.post("a", "Builder")
        self.other.post("a", "For @new")
        remote = self.other
        calls = []

        class Interleaved(MatchRole):
            def select(self, post, *, local_only):
                if not calls:
                    remote.post("a", "Review")
                calls.append(local_only)
                return super().select(post, local_only=local_only)

        factory = Mock(side_effect=Interleaved)
        store = Store(self.path, routing=factory)
        store.register("new", "Review")
        self.assertEqual(calls, [True, True, True])
        self.assertEqual([m["id"] for m in store.feed(inbox="new")["messages"]], [3, 2])
        store.register("new", "Review")
        store.post("a", "Review")
        self.assertEqual(calls, [True, True, True, False])
        self.assertEqual(factory.call_count, 1)

    def test_large_roster_reuses_index(self):
        with self.other.session(True) as db:
            db.executemany("INSERT INTO agents VALUES(?,?,?)",
                           ((f"bot{i}", f"role{i}", "[]") for i in range(10000)))
        factory = Mock(side_effect=MatchRole)
        store = Store(self.path, routing=factory)
        for i in range(20):
            store.post("a", f"role{i}")
        self.assertEqual(factory.call_count, 1)
        self.assertEqual(store.feed(inbox="bot19")["messages"][0]["body"], "role19")

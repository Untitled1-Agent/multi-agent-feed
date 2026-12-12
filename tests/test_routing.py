"""Contract checks for the opt-in workspace policies. No live model needed."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from multiagentfeed.delivery import Unavailable
from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.ranking import ProfileIndex
from multiagentfeed.routing import OpenJev, Ranked, routing_factory
from multiagentfeed.store import Store


def answer(query, value=1.0):
    return {"model": query["model"], "answers": {
        key: {"type": "noul", "noul": value} for key in query["questions"]
    }}


class RoutingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "feed.db"
        default = Store(self.path)
        default.register("writer")
        default.register("worker", "Billing refund owner", ["billing"])
        for n in range(5):
            default.register(f"reader{n}", "Unrelated project", ["other"])

    def test_default_and_local_modes_make_no_requests(self):
        with patch("http.client.HTTPConnection", side_effect=AssertionError):
            for name in ("legacy", "hybrid"):
                store = Store(self.path, routing=routing_factory(name))
                store.post("writer", "Billing refund owner")
            messages = store.feed(inbox="worker")["messages"]
            self.assertEqual([m["id"] for m in messages], [2])
            self.assertIn("Profile terms", messages[0]["reason"])

    def test_catchup_can_add_recipients_after_publication_cap(self):
        board = Store(self.path, routing=routing_factory("hybrid"))
        for i in range(20):
            board.register(f"unused{i}", "Gardening")
        workers = [f"bot{i:02d}" for i in range(12)]
        for agent in workers[-2:]:
            board.register(agent, "Train ticket refund reconciliation", ["ticket"])
        post = board.post("writer", "Train ticket refund reconciliation", tags=["ticket"])
        # Equally ranked newcomers win the tie by ID, but older deliveries stay put.
        for agent in reversed(workers[:-2]):
            board.register(agent, "Train ticket refund reconciliation", ["ticket"])
        for agent in workers:
            historical = board.feed(inbox=agent)["messages"]
            self.assertEqual([(m["id"], m["urgency"]) for m in historical], [(post["id"], "routine")])
        board.post("writer", post["body"], tags=post["tags"])
        current = [a for a in workers if board.feed(inbox=a, after=post["id"])["messages"]]
        self.assertEqual(current, workers[:2])

    def test_shared_contradiction_can_miss_hybrid_threshold(self):
        for name in ("legacy", "hybrid"):
            board = Store(self.path.with_name(name), routing=routing_factory(name))
            board.register("writer")
            board.register("reader", tags=["api"])
            board.post("writer", "Inconsistent response", type="contradiction", tags=["api"])
            received = board.feed(inbox="reader")["messages"]
            self.assertEqual([m["urgency"] for m in received], ["urgent"] if name == "legacy" else [])
            board.post("writer", "@reader check this", type="contradiction", tags=["api"])
            self.assertEqual(board.feed(inbox="reader", after=1)["messages"][0]["urgency"], "urgent")

    def test_sparse_index_skips_unrelated_profiles(self):
        agents = {str(i): AgentProfile(str(i), f"component{i}", "") for i in range(10000)}
        index = ProfileIndex(agents)
        post = Post("1", "1", 0, PostType.STATUS, "", "component9876", mentions={"2"})
        with patch.object(index, "_score", wraps=index._score) as score:
            hits = index.rank(post)
        self.assertEqual([h.agent_id for h in hits], ["2", "9876"])
        self.assertEqual(score.call_count, 1)

    def test_typed_shortlist_and_direct_bypass(self):
        scorer = Mock(side_effect=answer)
        board = Store(self.path, routing=lambda profiles: Ranked(profiles, scorer=scorer, model="alias"))
        board.post("writer", "@reader0")
        scorer.assert_not_called()
        board.post("writer", "Unrelated project @reader0", tags=["other"])
        query = scorer.call_args.args[0]
        self.assertEqual(query["model"], "alias")
        self.assertEqual(len(query["questions"]), 3)
        self.assertEqual(query["state"], "Unrelated project @reader0")
        self.assertEqual(len(board.feed(inbox="reader0", urgent="1")["messages"]), 2)
        self.assertEqual(sum(bool(board.feed(inbox=f"reader{n}")["messages"])
                             for n in range(1,5)), 2)
        board.register("late", "Unrelated project", ["other"])
        scorer.assert_called_once()  # No inference on historical catch-up.

    def test_invalid_typed_results_fall_back_locally(self):
        scorer = Mock()
        board = Store(self.path, routing=lambda profiles: Ranked(profiles, scorer=scorer))
        key = {"model": "verdict-1.4", "questions": {"q0": {}}}
        for idx, result in enumerate([
            None, {"model": "other"}, answer(key, True), answer(key, -1.0),
            answer(key, float("nan")), answer(key, 1.01),
            {"model": "verdict-1.4", "answers": {}},
        ]):
            scorer.return_value = result
            board.post("writer", "Billing refund owner", tags=["billing"])
            rows = board.feed(inbox="worker", after=idx)["messages"]
            self.assertEqual(len(rows), 1)
            self.assertIn("Local fallback", rows[0]["reason"])

    @patch("multiagentfeed.routing.http.client.HTTPConnection")
    def test_loopback_timeout_bad_status_and_busy(self, connection):
        client = OpenJev(8910)
        response = connection.return_value.getresponse.return_value
        response.status = 302
        with self.assertRaises(Unavailable):
            client({})
        connection.assert_called_once_with("127.0.0.1", 8910, timeout=3.0)
        response.status = 200
        response.read.side_effect = TimeoutError
        with self.assertRaises(Unavailable):
            client({})
        response.read.side_effect = None
        response.read.return_value = b" " * 65537
        with self.assertRaises(Unavailable):
            client({})
        with client.slot, self.assertRaises(Unavailable):
            client({})
        response.read.return_value = json.dumps({"ok": True}).encode()
        self.assertEqual(client({}), {"ok": True})
        self.assertEqual(connection.return_value.close.call_count, 4)

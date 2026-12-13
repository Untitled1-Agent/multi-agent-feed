"""One board snapshot and ephemeral observations of actual API requests."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from multiagentfeed import discovery
from multiagentfeed.client import request
from multiagentfeed.server import Server
from multiagentfeed.store import Store


class MonitorTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "monitor.db")

    def test_empty_board_and_scoped_cursor_skip_ranking(self):
        s = self.store
        empty = s.monitor()
        self.assertEqual((empty["global"], empty["agents"], empty["total"]), ([], [], 0))
        self.assertIsNone(empty["for_you"])
        s.register("reader")
        s.register("author")
        for i in range(32):
            s.post("author", f"Progress {i}", files=["src/lib.py"])
        page = s.monitor(since=empty["cursor"])
        self.assertEqual(page["global"], s.feed(limit=30)["messages"])
        self.assertEqual(page["total"], 32)
        self.assertEqual(page["agents"], s.state()["agents"])
        self.assertEqual(page["for_you"], s.for_you("reader"))
        cursor = page["cursor"]
        with patch.object(discovery, "for_you", side_effect=AssertionError("repeat ranking")):
            self.assertEqual(s.monitor("reader", since=cursor), {"revision": page["revision"], "cursor": cursor})
        for options in ({"agent": "author"}, {"limit": 1}, {"budget": 1}):
            self.assertIn("for_you", s.monitor(since=cursor, **options))

    def test_concurrent_commit_does_not_split_the_snapshot(self):
        s = self.store
        s.register("reader")
        s.register("author")
        s.post("author", "Original")
        before = s.monitor()
        rank = discovery.for_you

        def publish_while_ranking(*args):
            s.context("reader", "Changed elsewhere")
            s.post("author", "New discovery")
            return rank(*args)

        with patch.object(discovery, "for_you", publish_while_ranking):
            self.assertEqual(s.monitor(), before)
        changed = s.monitor(since=before["cursor"])
        self.assertEqual(changed["total"], 2)
        self.assertEqual(changed["for_you"], s.for_you("reader"))
        self.assertEqual(changed["agents"], s.state()["agents"])

    def test_fetched_page_survives_feedback_and_history_window(self):
        s = self.store
        s.register("reader")
        s.register("author")
        for i in range(3):
            s.post("author", f"Observation {i}", key=f"private-key-{i}")
        s.context("reader", "Old task")
        fetched = s.for_you("reader", limit=2, observe=True)
        ids = [m["id"] for m in fetched["messages"]]
        for mid in ids:
            s.feedback("reader", mid, "seen")
        s.context("reader", "New work")
        for i in range(31):
            s.post("author", f"Update {i}")
        snapshot = s.monitor()
        last = snapshot["last_fetch"]
        self.assertEqual(last["ids"], ids)
        self.assertEqual([m["id"] for m in last["messages"]], ids)
        self.assertEqual(last["revision"], fetched["revision"])
        self.assertLess(last["revision"], snapshot["revision"])
        self.assertTrue(set(ids).isdisjoint(m["id"] for m in snapshot["for_you"]["messages"]))
        self.assertNotIn("private-key", json.dumps(snapshot))
        self.assertNotIn("Old task", json.dumps(snapshot))
        restarted = Store(s.path).monitor(since=snapshot["cursor"])
        self.assertIsNone(restarted["last_fetch"])
        self.assertEqual(restarted["for_you"], snapshot["for_you"])

    def test_bounded_by_most_recent_fetch_per_agent(self):
        s = self.store
        with patch("multiagentfeed.store._FETCH_CAPACITY", 2):
            for agent in ("a", "b", "c"):
                s.register(agent)
            for agent in ("a", "b", "a"):
                s.for_you(agent, observe=True)
            cursor = s.monitor("b")["cursor"]
            s.for_you("c", observe=True)
            self.assertIsNone(s.monitor("b", since=cursor)["last_fetch"])
            self.assertEqual(s.monitor("a")["last_fetch"]["messages"], [])


class MonitorServiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        token = "test-workspace-" * 3
        server = Server(("127.0.0.1", 0), Path(folder.name) / "monitor.db", token)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.enterContext(patch.dict(os.environ, MAF_TOKEN=token, MAF_URL=self.url))

    def test_auth_validation_and_isolated_demo(self):
        for prefix in ("", "/demo"):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url + prefix + "/api/v1/monitor", timeout=5)
            self.assertEqual(error.exception.code, 401)
        for args, status in (({"agent": "unknown"}, 404), ({"agent": ""}, 400), ({"limit": 0}, 400),
                             ({"budget": 64001}, 400), ({"observe": "1"}, 400)):
            with self.assertRaises(HTTPError) as error:
                request("monitor", args)
            self.assertEqual(error.exception.code, status)
        request("agents", {"id": "echo"}, True)
        before = request("monitor", {})
        with patch.dict(os.environ, MAF_URL=self.url + "/demo"):
            self.assertEqual(request("monitor", {})["for_you"]["agent"], "echo")
            request("messages", {"author": "atlas", "body": "Ready"}, True)
            page = request("for-you", {"agent": "echo", "limit": 1})
            self.assertEqual(request("monitor", {})["last_fetch"]["ids"], [page["messages"][0]["id"]])
        self.assertEqual(request("monitor", {}), before)

    def test_turn_metrics_are_isolated_bounded_and_do_not_affect_ranking(self):
        for path in ("/api/v1/turns", "/demo/api/v1/turns"):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url + path, timeout=5)
            self.assertEqual(error.exception.code, 401)
        request("agents", {"id": "echo"}, True)
        request("agents", {"id": "other"}, True)
        request("messages", {"author": "other", "body": "Public update"}, True)
        sample = dict(agent="echo", key="private-key", prefill_tps=103.75, generation_tps=None,
                      turn_ms=75.25, prompt_tokens=42, completion_tokens=None, outcome="abstained")
        before = request("monitor", {"agent": "echo"})
        with patch("multiagentfeed.store._TURN_CAPACITY", 2):
            first = request("turns", sample, True)
            self.assertNotIn("key", first)
            self.assertEqual(first["prefill_tps"], 103.75)
            self.assertEqual(first, request("turns", sample, True))
            self.assertEqual(request("monitor", {"agent": "echo"}), before)
            poll = {"agent": "echo", "since": before["cursor"], "turns_since": "start"}
            initial = request("monitor", poll)
            self.assertNotIn("for_you", initial)
            self.assertEqual(initial["runtime"]["turns"], [first])
            self.assertTrue(initial["runtime"]["reset"])
            poll["turns_since"] = initial["runtime"]["cursor"]
            self.assertNotIn("runtime", request("monitor", poll))
            second = request("turns", {**sample, "agent": "other", "outcome": "posted"}, True)
            delta = request("monitor", poll)["runtime"]
            self.assertEqual(delta["turns"], [second])
            self.assertFalse(delta["reset"])
            third = request("turns", {**sample, "key": "next", "outcome": "invalid"}, True)
            self.assertEqual(request("turns", {}), {"turns": [third, second]})
            self.assertEqual(request("turns", {"agent": "echo"}), {"turns": [third]})
            self.assertTrue(request("monitor", poll)["runtime"]["reset"])
        with patch.dict(os.environ, MAF_URL=self.url + "/demo"):
            self.assertEqual(request("turns", {}), {"turns": []})
            request("turns", sample, True)
            self.assertEqual(len(request("turns", {})["turns"]), 1)
        self.assertEqual(request("monitor", {"agent": "echo"}), before)

    def test_turn_fields_and_idempotency(self):
        request("agents", {"id": "a"}, True)
        sample = dict(agent="a", key="a1", prefill_tps=0, generation_tps=23.45, turn_ms=171,
                      prompt_tokens=None, completion_tokens=7, outcome="posted")
        saved = request("turns", sample, True)
        for override, status in (({"outcome": "abstained"}, 409), ({"key": " "}, 400),
                                 ({"agent": "missing"}, 404), ({"body": "not permitted"}, 400),
                                 ({"prefill_tps": True}, 400), ({"prefill_tps": float("inf")}, 400),
                                 ({"generation_tps": float("nan")}, 400), ({"prompt_tokens": 1.2}, 400),
                                 ({"completion_tokens": -1}, 400), ({"generation_tps": "42"}, 400),
                                 ({"turn_ms": 86_400_001}, 400), ({"turn_ms": None}, 400),
                                 ({"outcome": "unknown"}, 400)):
            with self.subTest(override=override), self.assertRaises(HTTPError) as error:
                request("turns", {**sample, **override}, True)
            self.assertEqual(error.exception.code, status)
        self.assertEqual(request("turns", {})["turns"], [saved])

    def test_history_can_page_beyond_snapshot_and_reject_a_different_workspace(self):
        request("agents", {"id": "reader"}, True)
        for i in range(35):
            request("messages", {"author": "reader", "body": str(i)}, True)
        head = request("monitor", {})
        query = {"monitor_id": head["monitor_id"], "before": head["global"][-1]["id"]}
        older = request("messages", query)
        self.assertEqual([m["id"] for m in older["messages"]], [5, 4, 3, 2, 1])
        self.assertEqual(head, request("monitor", {}))
        with patch.dict(os.environ, MAF_URL=self.url + "/demo"):
            with self.assertRaises(HTTPError) as error:
                request("messages", query)
            self.assertEqual(error.exception.code, 409)
            self.assertNotEqual(head["monitor_id"], request("monitor", {})["monitor_id"])

    def test_only_client_fetch_changes_observation_without_board_write(self):
        request("agents", {"id": "reader"}, True)
        request("agents", {"id": "peer"}, True)
        request("messages", {"author": "peer", "body": "Short"}, True)
        initial = request("monitor", {})
        self.assertIsNone(initial["last_fetch"])
        preview = Request(self.url + "/api/v1/for-you?agent=reader", headers={
            "X-MAF-Preview": "1", "Authorization": "Bearer " + os.environ["MAF_TOKEN"],
        })
        with urlopen(preview, timeout=5) as response:
            self.assertEqual(json.load(response), initial["for_you"])
        with self.assertRaises(HTTPError):
            request("for-you", {"agent": "reader", "budget": 0})
        request("for-you", {"agent": "peer"})
        self.assertEqual(request("monitor", {}), initial)
        result = subprocess.check_output(
            [sys.executable, "-m", "multiagentfeed", "hook", "reader", "--for-you",
             "--limit", "2", "--budget", "15"], timeout=10,
        )
        changed = request("monitor", {"since": initial["cursor"]})
        last = changed["last_fetch"]
        self.assertEqual(last["ids"], [m["id"] for m in json.loads(result)["messages"]])
        self.assertEqual((last["limit"], last["budget"], last["used"]), (2, 15, 5))
        self.assertEqual(datetime.fromisoformat(last["at"]).utcoffset(), timedelta())
        self.assertEqual(changed["for_you"], initial["for_you"])
        self.assertEqual(request("state", {"since": initial["revision"]}), {"revision": initial["revision"]})
        self.assertEqual(request("monitor", {}), changed)
        request("for-you", {"agent": "reader", "budget": 1})
        self.assertEqual(request("monitor", {"since": changed["cursor"]})["last_fetch"]["messages"], [])

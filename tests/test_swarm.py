"""Deterministic queue schedules exercising replay, edits, crashes and contention."""

import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from multiagentfeed.store import Invalid, Store
from multiagentfeed.swarm_rank import cutoff


class SwarmTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "feed.db"
        self.store = Store(self.path, swarm=True)
        self.store.register("a")
        self.store.register("b")
        self.board = self.store.swarm

    def drain(self):
        for _ in range(500):
            if not self.board.step():
                break
        self.assertEqual(self.board.status()["pending"], 0)
        self.assertEqual(self.board.status()["failed"], 0)

    def ids(self, agent="b"):
        return [r["id"] for r in self.board.unread(agent, limit=100)["messages"]]

    def test_direct_and_reply_are_immediate_idempotent_and_ack_is_atomic(self):
        before = self.store.post("a", "Ready @b @b @a", key="one", files=["src/lib.py"])
        self.assertEqual(before, self.store.post("a", "Ready @b @b @a", key="one", files=["src/lib.py"]))
        self.assertEqual(self.board.status()["pending"], 1)
        self.assertEqual(self.ids(), [1])
        self.assertEqual(self.ids("a"), [])
        self.assertEqual(self.board.nudge("b")["urgent"], 1)
        with self.assertRaises(Invalid) as conflict:
            self.store.post("a", "Ready @b @b @a", key="one", files=["other"])
        self.assertEqual(conflict.exception.status, 409)
        self.store.post("b", "Ack", reply_to=1)
        self.assertEqual(self.ids("a"), [2])
        with self.assertRaises(Invalid):
            self.board.ack("b", [1, 2])
        self.assertEqual(self.ids(), [1])
        for _ in range(2):
            self.assertEqual(self.board.ack("b", [1, 1])["acknowledged"], [1])
        self.drain()
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.ids("a"), [2])
        with self.assertRaises(Invalid):
            self.store.feed(inbox="b", after=0)
        self.assertEqual(self.store.feed(q="LIB.PY")["messages"][0]["id"], 1)

    def test_registration_mentions_survive_replaced_seed_under_both_worker_schedules(self):
        for delayed in (False, True):
            with self.subTest(delayed=delayed):
                self.store = Store(self.path.parent / f"schedule-{delayed}.db", swarm=True)
                self.board = self.store.swarm
                self.store.register("a")
                self.store.post("a", "Too old @late")
                for _ in range(63):
                    self.store.post("a", "Noise @late-not-this-reader")
                self.store.post("a", "Action @late @late")
                self.store.register("late")
                if not delayed:
                    self.drain()
                for _ in range(64):
                    self.store.post("a", "Further unrelated update")
                self.board.context("late", task="Audit pricing")
                self.drain()
                self.assertEqual(self.ids("late"), [65])
                self.assertEqual(self.board.nudge("late")["urgent"], 1)
                self.board.ack("late", [65])
                self.board.context("late", task="Check tax")
                self.drain()
                self.assertEqual(self.ids("late"), [])

    def test_backlog_and_cutover_keep_seed_bounded(self):
        for _ in range(70):
            self.store.post("a", "changed", files=["a.py"])
        peer = Store(self.path, swarm=True)
        peer.register("late")
        peer.swarm.context("late", files=["a.py"])
        self.store.post("a", "@late required")
        self.assertEqual(self.ids("late"), [71])
        self.drain()
        self.assertEqual(self.ids("late"), list(range(71, 6, -1)))
        self.board.ack("late", [70])
        peer.swarm.context("late", files=["b.py"])
        self.assertEqual(self.ids("late"), [71])
        self.drain()
        self.assertEqual(self.ids("late"), [71])
        peer.swarm.context("late", files=["a.py"])
        self.drain()
        self.assertNotIn(70, self.ids("late"))
        self.assertEqual(self.ids("late")[0], 71)

    def test_crash_after_publication_and_before_job_commit(self):
        self.board.context("b", files=["x"])
        program = """
import os, sys
from multiagentfeed.store import Store
board = Store(sys.argv[1], swarm=True)
board.post("a", "changed", files=["x"], key="retry")
import multiagentfeed.swarm
multiagentfeed.swarm.save = lambda *args: os._exit(73)
board.swarm.step()
"""
        result = subprocess.run([sys.executable, "-c", program, str(self.path)], timeout=15)
        self.assertEqual(result.returncode, 73)
        self.assertEqual(self.board.status()["pending"], 1)
        self.assertEqual(self.ids(), [])
        restarted = Store(self.path, swarm=True)
        restarted.post("a", "changed", files=["x"], key="retry")
        restarted.swarm.step()
        self.assertEqual(self.ids(), [1])
        self.board.ack("b", [1])
        self.assertEqual(Store(self.path, swarm=True).swarm.nudge("b")["unread"], 0)

    def test_roll_between_legacy_and_swarm(self):
        path = self.path.parent / "upgrade.db"
        legacy = Store(path)
        legacy.register("a")
        legacy.register("b")
        legacy.post("a", "legacy @b")
        active = Store(path, swarm=True)
        self.assertEqual(active.swarm.nudge("b")["unread"], 0)
        self.assertEqual(active.feed(inbox="b")["messages"][0]["id"], 1)
        active.swarm.context("b", files=["price.py"])
        active.swarm.step()
        active.swarm.ack("b", [1])
        active.post("a", "price", files=["price.py"])
        old = Store(path)
        self.assertIsNone(old.swarm)
        old.register("b", role="New task")
        old.post("a", "legacy post")
        resumed = Store(path, swarm=True)
        for _ in range(5):
            if not resumed.swarm.step():
                break
        self.assertEqual(resumed.swarm.status()["pending"], 0)
        self.assertEqual([m["id"] for m in resumed.swarm.unread("b")["messages"]], [2])
        self.assertEqual([m["id"] for m in Store(path).feed()["messages"]], [3, 2, 1])

    def test_two_workers_can_compute_only_one_result_commits(self):
        self.board.context("b", dependencies=["ledger.db"])
        self.store.post("a", "changed", dependencies=["Ledger.DB"])
        second = Store(self.path, swarm=True).swarm
        barrier = threading.Barrier(2)
        def run(worker):
            original = worker._plan
            def race(job):
                planned = original(job)
                barrier.wait(timeout=5)
                return planned
            with patch.object(worker, "_plan", race):
                return worker.step()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(run, [self.board, second])), [True, True])
        self.assertEqual(self.ids(), [1])
        self.assertEqual(self.board.status()["pending"], 0)

    def test_slow_ranker_cannot_hold_writer_or_publish_stale_results(self):
        paused = threading.Event()
        resume = threading.Event()
        original = self.board._plan
        def race(job):
            plan = original(job)
            paused.set()
            resume.wait(timeout=5)
            return plan
        self.board.context("b", task="Review prices", files=["price.py"])
        self.store.post("a", "Revised", files=["price.py"])
        peer = Store(self.path, swarm=True)
        with patch.object(self.board, "_plan", race), ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.board.step)
            self.assertTrue(paused.wait(timeout=5))
            try:
                peer.swarm.context("b", files=["other.py"])
                peer.post("a", "urgent @b")
                self.assertEqual(self.ids(), [2])
                self.assertFalse(result.done())
            finally:
                resume.set()
            self.assertTrue(result.result(timeout=5))
        self.assertEqual(self.ids(), [2])
        self.drain()
        self.assertEqual(self.ids(), [2])

    def test_dead_letter_and_explicit_redrive(self):
        self.board.context("b", files=["x"])
        self.store.post("a", "changed", files=["x"])
        with patch.object(self.board, "_plan", side_effect=ValueError("private")), \
             patch("multiagentfeed.swarm.time.time") as clock, \
             self.assertLogs("multiagentfeed.swarm", "WARNING") as logs:
            for stamp in (10, 11, 12):
                clock.return_value = stamp
                self.assertTrue(self.board.step())
            self.assertFalse(self.board.step())
        self.assertNotIn("private", str(logs.output))
        self.assertEqual(self.board.status()["failed"], 1)
        self.assertEqual(self.board.retry(), {"retried": 1})
        self.drain()
        self.assertEqual(self.ids(), [1])

    def test_scoring_freshness_critical_signals_and_pressure(self):
        self.board.context("b", task="reconcile inventory", files=["src/lib.py"], dependencies=["ledger"])
        start = time.time()
        # Exact file for an older post is overtaken by a fresh dependency hit.
        self.store.post("a", "changed", files=["src/lib.py"], now=start-7200)
        self.store.post("a", "changed", dependencies=["ledger"], now=start)
        self.store.post("a", "changed", files=["src/lib.py"], type="blocker", now=start-10800)
        self.drain()
        self.assertEqual(self.ids(), [3, 2, 1])
        self.assertEqual(self.board.unread("b", urgent="1")["messages"][0]["id"], 3)
        self.board.ack("b", [1, 2, 3])
        baseline = self.board.status()["threshold"]
        for _ in range(24):
            self.store.post("a", "changed", dependencies=["ledger"])
        self.assertGreater(self.board.status()["threshold"], baseline)
        self.drain()
        self.assertEqual(self.board.nudge("b"), {"urgent": 0, "unread": 24, "batch": 8, "due": True})
        self.assertEqual(len(self.board.unread("b")["messages"]), 8)
        self.assertGreater(cutoff(1000, 0), cutoff(8, 0))
        with patch("multiagentfeed.swarm.time.time", return_value=start + 120):
            self.assertEqual(self.board.nudge("b")["batch"], 2)
            self.assertEqual(self.board.status()["threshold"], cutoff(2, 0))

    def test_oldest_nudge_and_stale_ack_during_context_switch(self):
        self.board.context("b", files=["lib.py"])
        self.store.post("a", "changed", files=["lib.py"])
        self.drain()
        self.assertFalse(self.board.nudge("b")["due"])
        with patch("multiagentfeed.swarm.time.time", return_value=time.time()+31):
            self.assertTrue(self.board.nudge("b")["due"])
        self.board.context("b", files=["other.py"])
        self.board.ack("b", [1])
        self.board.context("b", files=["lib.py"])
        self.drain()
        self.assertEqual(self.ids(), [])

    def test_frozen_ranker_signals(self):
        # BM25 rarity needs a contrasting document. With only one nonempty
        # profile, three shared terms alone fall below the frozen threshold.
        self.store.register("a", role="analytics metadata review")
        self.store.register("b", role="catalog", tags=["shop:stock"])
        self.board.context("b", task="allocation inventory reconciliation")
        self.store.post("a", "inventory allocation reconciliation")
        self.store.post("a", "conflict", tags=["shop:stock"], type="contradiction")
        self.store.post("a", "unrelated", type="blocker")
        self.drain()
        self.assertEqual(self.ids(), [2, 1])
        self.assertEqual(self.board.nudge("b")["urgent"], 1)

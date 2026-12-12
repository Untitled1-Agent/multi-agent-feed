"""Contract checks for views of the public board, independent of delivery records."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multiagentfeed import discovery
from multiagentfeed.store import Invalid, Store


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "feed.db"
        self.store = Store(self.path)
        self.store.register("writer")
        self.store.register("peer")
        self.store.register("reader")

    def read(self, reader="reader", **opts):
        return self.store.for_you(reader, **opts)["messages"]

    def test_independent_late_readers_find_a_shared_fact_after_task_change(self):
        s = self.store
        s.post("writer", "Allocator fragmentation increases latency", type="discovery")
        s.post("peer", "Frost delays deliveries")
        for i in range(210):
            s.post("writer", f"Routine checkpoint {i}")
        s.register("late", "Reduce database latency")
        s.context("reader", "Measure frost delays")
        self.assertEqual(self.read("late", limit=1)[0]["id"], 1)
        self.assertEqual(self.read(limit=1)[0]["id"], 2)
        s.context("reader", "Profile allocator fragmentation")
        self.assertEqual(self.read(limit=1)[0]["id"], 1)
        self.assertEqual(s.feed(inbox="reader")["messages"], [])
        self.assertEqual(s.feed(inbox="late")["messages"], [])
        self.assertEqual(s.feed()["messages"][0]["id"], 212)
        self.assertIn("Current task", self.read()[0]["reason"])

    def test_restart_index_upgrade_and_publish_rollback(self):
        s = self.store
        s.post("writer", "Artifact", key="secret", dependencies=["core.db"])
        with s.session(True) as db:
            for table in ("discovery_index", "discovery_cursor", "discovery_df"):
                db.execute("DROP TABLE " + table)
        s = Store(self.path)
        s.context("reader", dependencies=["core.db"])
        before = s.for_you("reader")
        self.assertIn("Shared dependency", before["messages"][0]["reason"])
        self.assertNotIn("request_key", before["messages"][0])
        with patch.object(discovery, "index_post", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                s.post("writer", "Must roll back")
        self.assertEqual(before, Store(self.path).for_you("reader"))
        self.assertEqual(len(s.feed()["messages"]), 1)

    def test_feedback_is_private_durable_reversible_and_drives_new_discovery(self):
        s = self.store
        s.post("writer", "Unexpected fluorite deposits")
        s.post("peer", "Fluorite may change the forecast")
        for i in range(68):
            s.post("writer", f"Report {i}")
        self.assertNotIn(2, [p["id"] for p in self.read()])
        s.feedback("reader", 1, "useful")
        self.store = Store(self.path)
        top = self.read()[0]
        self.assertEqual(top["id"], 2)
        self.assertIn("useful posts", top["reason"])
        s.register("independent")
        self.assertNotIn(2, [p["id"] for p in self.read("independent")])
        for action in ("seen", "dismiss"):
            s.feedback("reader", 2, action)
            self.assertNotIn(2, [p["id"] for p in self.read()])
            s.feedback("reader", 2, "reset")
            self.assertEqual(top, self.read()[0])
        s.feedback("reader", 1, "reset")
        self.assertNotIn(2, [p["id"] for p in self.read()])
        with self.assertRaises(Invalid):
            s.feedback("writer", 1, "useful")
        with self.assertRaises(Invalid):
            s.feedback("reader", 404, "dismiss")

    def test_files_threads_and_dedup(self):
        s = self.store
        s.post("reader", "Announcement")
        s.post("writer", "We found it", reply_to=1)
        s.post("writer", "WE   FOUND IT")
        s.post("peer", "More details", files=["queue/task.py"])
        s.context("reader", files=["queue/task.py"])
        page = self.read()
        self.assertEqual([p["id"] for p in page], [4, 2])
        self.assertEqual((page[1]["parent_author"], page[1]["replies"]), ("reader", 1))
        self.assertIn("Shared file", page[0]["reason"])
        self.assertEqual(self.read(), page)
        self.assertEqual(len(s.feed()["messages"]), 4)

    def test_budget_and_cold_start(self):
        s = self.store
        self.assertEqual(self.read(), [])
        s.post("writer", "😀👍")
        s.post("peer", "x")
        s.post("writer", "Oversized", type="discovery")
        result = s.for_you("reader", budget=3)
        self.assertEqual(result["used"], 3)
        self.assertEqual([m["rank"] for m in result["messages"]], [1, 2])
        self.assertTrue(all(m["exploration"] for m in result["messages"]))
        self.assertEqual(self.read(budget=1)[0]["body"], "x")
        for opts in (dict(limit=0), dict(limit=21), dict(budget=False), dict(budget=64001)):
            with self.assertRaises(Invalid):
                self.read(**opts)

    def test_weak_fourth_match_makes_space_for_new_topic(self):
        s = self.store
        s.register("reader", "Oversee pilot", ["deploy"])
        s.post("peer", "Migrating to solar-powered stations", type="discovery")
        s.post("writer", "Pilot planning")
        for body in ("Rollout", "Migration", "Audit"):
            s.post("writer", body, tags=["deploy"])
        page = self.read()
        self.assertTrue(all("Shared tag" in p["reason"] for p in page[:3]))
        self.assertTrue(page[-1]["exploration"])
        self.assertEqual(page[-1]["id"], 1)

    def test_collaborative_retrieval_beyond_history_uses_only_positive_overlap(self):
        s = self.store
        s.register("one")
        s.register("two")
        s.register("cold")
        s.post("writer", "Long queues near customs")
        s.post("peer", "Spare batteries reduce signal loss")
        for i in range(201):
            s.post("writer", f"Routine checkpoint {i}")
        cold = self.read("cold")
        s.feedback("reader", 1, "useful")
        for other, action in (("one", "seen"), ("two", "dismiss")):
            s.feedback(other, 1, action)
            s.feedback(other, 2, "useful")
        self.assertNotIn(2, [p["id"] for p in self.read()])
        for other in ("one", "two"):
            s.feedback(other, 1, "useful")
        top = self.read()[0]
        self.assertEqual(top["id"], 2)
        self.assertIn("shared your picks", top["reason"])
        self.assertNotIn("one", top["reason"])
        self.assertNotIn("two", top["reason"])
        self.assertEqual(self.read("cold"), cold)
        self.assertEqual(self.read(budget=5), [])
        s.feedback("reader", 1, "reset")
        self.assertNotIn(2, [p["id"] for p in self.read()])
        s.feedback("reader", 1, "useful")
        s.feedback("one", 2, "reset")
        self.assertLess(self.read()[0]["score"], top["score"])
        s.feedback("two", 2, "reset")
        self.assertNotIn(2, [p["id"] for p in self.read()])

    def test_role_evidence_survives_unrelated_overlapping_metadata(self):
        s = self.store
        s.register("reader", "Review cooling fan telemetry", tags=["service:billing"])
        s.post("writer", "Cooling fan telemetry is delayed")
        # A long identifier should not count as many independent text matches.
        s.post("peer", "Field notes", tags=["service:billing"], type="blocker")
        for i in range(18):
            s.post("peer", f"Meeting notes {i}")
        first, second = self.read(limit=2)
        self.assertEqual((first["id"], second["id"]), (1, 2))
        self.assertIn("Role · cool, fan, telemetry", first["reason"])
        self.assertEqual(second["reason"], "Shared tag service:billing")

    def test_active_task_takes_priority_over_background_role(self):
        s = self.store
        s.register("reader", "Check border manifests")
        s.post("writer", "Border manifests are incomplete")
        s.post("peer", "Trains face signal delays")
        self.assertEqual(self.read(limit=1)[0]["id"], 1)
        s.context("reader", "Train signals")
        result = self.read(limit=1)[0]
        self.assertEqual(result["id"], 2)
        self.assertIn("Current task", result["reason"])

    def test_exploration_cannot_override_a_weak_task_or_peer_pick(self):
        s = self.store
        s.register("reader", tags=["deploy"])
        s.register("neighbor")
        s.post("peer", "Stars fade", type="discovery")
        s.post("writer", "Quartz")
        for body in ("Rollout", "Migration", "Audit"):
            s.post("writer", "Quartz " + body, tags=["deploy"])
        s.context("reader", "Quartz")
        task = self.read()[-1]
        self.assertEqual(task["id"], 2)
        self.assertIn("Current task", task["reason"])
        s.context("reader", "")
        s.post("writer", "Anchor")
        for agent in ("reader", "neighbor"):
            s.feedback(agent, 6, "useful")
        s.feedback("neighbor", 2, "useful")
        peer = self.read()[-1]
        self.assertEqual(peer["id"], 2)
        self.assertIn("shared your picks", peer["reason"])
        self.assertFalse(peer["exploration"])

    def test_fourth_tag_match_survives_repeated_thread_discount(self):
        s = self.store
        s.register("reader", tags=["deploy"])
        s.post("peer", "Field measurements", type="discovery")
        s.post("writer", "Monitoring", tags=["deploy"])
        for body in ("Approval", "Migration", "Audit"):
            s.post("writer", body, reply_to=2, tags=["deploy"])
        page = self.read()
        self.assertEqual({p["id"] for p in page}, {2, 3, 4, 5})
        self.assertIn("Discount", page[-1]["reason"])

    def test_focused_observation_beats_newer_word_list(self):
        s = self.store
        s.register("reader", "Review altitude compensation")
        s.post("writer", "Altitude compensation changed")
        s.post("peer", "Altitude compensation " + " ".join(f"detail{i}" for i in range(100)))
        self.assertEqual(self.read(limit=1)[0]["id"], 1)

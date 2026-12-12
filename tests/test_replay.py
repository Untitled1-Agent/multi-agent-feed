"""Offline port verification against the published, untouched benchmark outputs."""

import json
import random
import tempfile
import unittest
from dataclasses import astuple
from functools import partial
from pathlib import Path

from multiagentfeed.models import AgentProfile, Post, PostType
from multiagentfeed.ranking import ProfileIndex
from multiagentfeed.routing import Ranked
from multiagentfeed.store import MENTION, Store, validate_tags
from research.routing.ranking_v1 import rank

DATA = Path(__file__).resolve().parents[1] / "research" / "routing"


def read(path):
    return json.loads((DATA / path).read_text(encoding="utf-8"))


def rows(path):
    return [json.loads(line) for line in (DATA / path).read_text(encoding="utf-8").splitlines()]


def view(hits):
    return {h.agent_id: {"urgent": h.urgent, "reason": h.reason, "score": round(h.score, 8)}
            for h in hits}


class ReplayTest(unittest.TestCase):
    def assert_reference(self, index, post):
        for threshold, cap in [(0.8, 2), (1e-9, 3)]:
            actual = index.rank(post, threshold=threshold, cap=cap)
            expected = rank(post, index.profiles.values(), method="hybrid",
                            threshold=threshold, cap=cap, weight=0.6)
            self.assertEqual(list(map(astuple, actual)), list(map(astuple, expected)))

    def test_sparse_and_dense_equivalence(self):
        rng = random.Random(42)
        labels = ["api", "api:pay", "code", "a", "x:y", "the", "UI", "工作", "a.b"]
        for n in (1, 21, 1000):
            profiles = {str(i): AgentProfile(str(i), rng.choice(["", "Testing", "payment"]),
                                             "", set(rng.sample(labels, i % 4))) for i in range(n)}
            index = ProfileIndex(profiles)
            for i in range(10):
                self.assert_reference(index, Post(
                    "1", "0", 0, PostType.CONTRADICTION, "", "Payments, testing 工作" if i % 2 else "",
                    set(rng.sample(labels, i % 5)), {"1", "2", "0"}, "18",
                ))

    def test_frozen_workspace_deliveries(self):
        projects = {p["project"]: p["agents"] for p in
                    read("data/projects.json") + read("data/fresh-projects.json")}
        with tempfile.TemporaryDirectory() as folder:
            for split in ("dev", "validation", "test", "fresh"):
                records = rows(f"data/{split}.jsonl")
                scores = rows(f"scores/{split}-scores-v1.jsonl")
                expected = read(f"results/{split}-v1.json")["trace"]
                if split == "fresh":
                    picks = [row["hits"]["verdict_bounded"] for row in expected]
                else:
                    result = read(f"results/{split}-neural-v1.json")
                    picks = result["policies"]["verdict_bounded"]["picks"]
                for project in sorted({r["project"] for r in records}):
                    cases = [case for case in zip(records, scores, expected, picks, strict=True)
                             if case[0]["project"] == project]
                    self.verify_project(Path(folder) / project, projects[project], cases)

    def verify_project(self, path, agents, cases):
        def replay(query):
            self.assertEqual(query["state"], post.body)
            self.assertEqual(query["model"], "verdict-1.4")
            self.assertLessEqual(len(query["questions"]), 3)
            answers = {}
            for key, question in query["questions"].items():
                agent = questions[question["instructions"]]
                self.assertNotIn(agent, post.mentions)
                answers[key] = {"type": "noul", "noul": values[agent]}
            return {"model": query["model"], "answers": answers}

        questions = {}
        local = Store(path.with_suffix(".db"), routing=Ranked)
        typed = Store(path.with_suffix(".typed"), routing=partial(Ranked, scorer=replay))
        for agent, profile in agents.items():
            role = profile["role"].strip() or ", ".join(sorted(profile["tags"]))
            questions[f"Does this message affect someone whose responsibility is to {role}?"] = agent
        for board in (local, typed):
            for agent, profile in agents.items():
                board.register(agent, **profile)
            for author in "xyz":
                board.register(author)
        reference = {}
        selected = {}
        profiles = {a["id"]: AgentProfile(a["id"], a["role"], "", set(a["tags"]))
                    for a in local.state()["agents"]}
        index = ProfileIndex(profiles)
        for record, scores, expected, picks in cases:
            self.assertEqual(scores["id"], record["id"])
            self.assertEqual(expected["id"], record["id"])
            values = dict(zip(scores["order"], scores["verdict"]["scores"], strict=True))
            post = Post(record["id"], record["author"], 0, PostType(record["type"]), "",
                        record["body"].strip(), set(validate_tags(record["tags"])),
                        set(MENTION.findall(record["body"])))
            self.assert_reference(index, post)
            self.assertEqual(view(index.rank(post)), expected["hits"]["hybrid"])
            if isinstance(picks, dict):
                # The fresh trial also published exact blended scores for each recipient.
                hits = Ranked(profiles, scorer=replay).select(post, local_only=False)
                self.assertEqual({hit.agent_id: hit.score for hit in hits}, picks)
            for board in (local, typed):
                message = board.post(record["author"], record["body"], record["type"], record["tags"])
            reference[message["id"]] = expected["hits"]["hybrid"]
            selected[message["id"]] = set(picks)
        for agent in profiles:
            actual = local.feed(inbox=agent, limit=100)["messages"]
            self.assertEqual({m["id"]: (m["urgency"] == "urgent", m["reason"]) for m in actual},
                             {mid: (hits[agent]["urgent"], hits[agent]["reason"])
                              for mid, hits in reference.items() if agent in hits})
            routed = typed.feed(inbox=agent, limit=100)["messages"]
            self.assertEqual({m["id"] for m in routed}, {mid for mid, ids in selected.items() if agent in ids})
            self.assertFalse(any(m["reason"].startswith("Local fallback · ") for m in routed))

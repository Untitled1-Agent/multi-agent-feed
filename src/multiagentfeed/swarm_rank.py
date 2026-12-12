"""Frozen local swarm policy. Paths and dependencies are explicit labels, never opened."""

import json
import math
from collections import defaultdict

from .models import AgentProfile, PostType
from .ranking import Hit, ProfileIndex, _modules


def directories(paths):
    return {path.rpartition("/")[0] for path in paths if "/" in path}


def cutoff(size, recent):
    return min(.78, .32 + .04 * math.log2(max(1, size / 8)) + .01 * min(24, recent))


class SwarmIndex:
    """One immutable inverted index per committed roster/context revision."""

    def __init__(self, rows):
        profiles = {}
        self.paths = defaultdict(set)
        self.dirs = defaultdict(set)
        self.dependencies = defaultdict(set)
        self.tags = defaultdict(set)
        self.generations = {}
        for row in rows:
            agent = row["id"]
            self.generations[agent] = row["generation"]
            tags = set(json.loads(row["tags"]))
            role = row["role"] + " " + row["task"]
            profiles[agent] = AgentProfile(agent, role, "", tags)
            files = json.loads(row["files"])
            for index, values in ((self.paths, files), (self.dirs, directories(files)),
                                  (self.dependencies, json.loads(row["dependencies"])), (self.tags, tags)):
                for value in values:
                    index[value].add(agent)
        self.lexical = ProfileIndex(profiles)

    def rank(self, post, files, dependencies, recent, reader=None):
        size = len(self.generations)
        minimum = cutoff(size, recent)
        lexical = {h.agent_id: h for h in self.lexical.rank(post, weight=0, cap=size, threshold=0)}
        direct = post.mentions | {post.reply_to_author}

        def matches(index, values):
            return set().union(*(index.get(v, ()) for v in values))

        exact = matches(self.paths, files)
        sibling = matches(self.dirs, directories(files))
        dependency = matches(self.dependencies, dependencies)
        candidates = set(lexical) | exact | sibling | dependency
        if reader is not None:
            candidates.intersection_update({reader})
        critical = post.post_type in (PostType.BLOCKER, PostType.CONTRADICTION)
        bonus = .07 if critical else (.035 if post.post_type != PostType.STATUS else 0)
        for agent in sorted(candidates - {post.author_id}):
            if agent in direct:
                yield Hit(agent, 1.0, True, "Direct @mention or reply")
                continue
            reasons = []
            path = .94 if agent in exact else (.26 if agent in sibling else 0)
            if path:
                reasons.append("Same file" if agent in exact else "Same directory")
            dep = .86 if agent in dependency else 0
            if dep:
                reasons.append("Shared dependency")
            shared = self.lexical.profiles[agent].active_tags & post.scope_tags
            tag = 0
            words = 0
            if agent in lexical:
                hit = lexical[agent]
                words = hit.score
                if hit.reason:
                    reasons.append(hit.reason)
                if shared:
                    df = min(len(self.tags[t]) for t in shared)
                    tag = .28 + .36 * math.log((size + 1) / (df + 1)) / math.log(size + 1)
                elif _modules(post.scope_tags) & _modules(self.lexical.profiles[agent].active_tags):
                    tag = .18
            score = min(.99, 1 - (1-path)*(1-dep)*(1-tag)*(1-.76*words) + bonus)
            if score >= minimum:
                urgent = (critical and (agent in exact or agent in dependency)
                          or (post.post_type == PostType.CONTRADICTION and bool(shared)))
                yield Hit(agent, score, urgent, " · ".join(reasons))

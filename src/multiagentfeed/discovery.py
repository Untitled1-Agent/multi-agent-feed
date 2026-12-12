"""Reader-side retrieval over immutable public posts. No delivery or recipient joins."""

import json
import math
from collections import Counter
from dataclasses import dataclass

from .ranking import _modules, _terms
from .store import Invalid, MENTION, placeholders, unpack


# Document frequencies keep readers from counting large posting lists at query time.
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS discovery_index (
        feature TEXT, message INTEGER REFERENCES messages, PRIMARY KEY(feature,message)
    ) WITHOUT ROWID""",
    "CREATE TABLE IF NOT EXISTS discovery_cursor (id INTEGER PRIMARY KEY, through INTEGER)",
    "CREATE TABLE IF NOT EXISTS discovery_df (feature TEXT PRIMARY KEY, n INTEGER)",
    """CREATE TABLE IF NOT EXISTS discovery_actions (
        agent TEXT REFERENCES agents, message INTEGER REFERENCES messages, action TEXT,
        UNIQUE(agent,message)
    )""",
    "CREATE INDEX IF NOT EXISTS discovery_history ON discovery_actions(agent,action)",
    "CREATE INDEX IF NOT EXISTS discovery_neighbors ON discovery_actions(message,action)",
)
_POSTS = """SELECT m.id,m.body,m.author,m.type,m.tags,m.reply_to,m.root,m.created,
                   parent.author parent_author,s.files,s.dependencies
            FROM messages m LEFT JOIN messages parent ON m.reply_to=parent.id
            LEFT JOIN swarm_posts s ON s.message=m.id"""
_VALUE = {"contradiction": .09, "blocker": .0825, "discovery": .075, "decision": .0525, "status": 0.}


def _post(row):
    post = unpack(row)
    for field in ("files", "dependencies"):
        post[field] = json.loads(row[field] or "[]")
    return post


def _features(item, text):
    # Namespaces keep text from masquerading as a dependency, file or direct reply.
    tags = item["tags"]
    result = {"tag:" + tag for tag in tags}
    result.update("module:" + module for module in _modules(tags))
    result.update("file:" + path for path in item["files"])
    result.update("dependency:" + dep for dep in item["dependencies"])
    result.update("directory:" + path.rpartition("/")[0] for path in item["files"] if "/" in path)
    for term in _terms(" ".join([text, *tags, *item["files"], *item["dependencies"]])):
        if len(term) <= 64:
            result.add("word:" + term)
    return result


def _signals(post):
    keys = _features(post, post["body"])
    keys.update("mention:" + author for author in MENTION.findall(post["body"]))
    if post["parent_author"]:
        keys.add("reply:" + post["parent_author"])
    keys.add("thread:" + str(post["root"]))
    return keys


def index_post(db, mid):
    """Call once for each new post in the writer's existing transaction."""
    post = _post(db.execute(_POSTS + " WHERE m.id=?", (mid,)).fetchone())
    db.execute("INSERT OR REPLACE INTO discovery_cursor VALUES(1,?)", (mid,))
    keys = sorted(_signals(post))
    db.executemany("INSERT INTO discovery_index VALUES (?,?)", ((k, mid) for k in keys))
    db.executemany("""INSERT INTO discovery_df VALUES (?,1)
                      ON CONFLICT(feature) DO UPDATE SET n=n+1""", ((k,) for k in keys))


def install(db):
    for statement in _SCHEMA:
        db.execute(statement)
    # An explicit cursor covers upgrades from pre-index stores without rescanning
    # historical messages on each startup.
    through = db.execute("SELECT coalesce(max(through),0) FROM discovery_cursor").fetchone()[0]
    for mid, in db.execute("SELECT id FROM messages WHERE id>? ORDER BY id", (through,)):
        index_post(db, mid)


def feedback(db, agent, message, action):
    row = db.execute("SELECT author FROM messages WHERE id=?", (message,)).fetchone()
    if not row:
        raise Invalid("Unknown message", 404)
    if row["author"] == agent:
        raise Invalid("Choose another agent’s public post")
    if action == "reset":
        db.execute("DELETE FROM discovery_actions WHERE agent=? AND message=?", (agent, message))
    else:
        db.execute("INSERT OR REPLACE INTO discovery_actions VALUES (?,?,?)", (agent, message, action))


def _query(db, agent):
    """The current reader and their interests, rebuilt on every read."""
    profile = db.execute("""SELECT a.role,a.tags,p.task,p.files,p.dependencies FROM agents a
                            LEFT JOIN swarm_profiles p ON a.id=p.agent WHERE a.id=?""", (agent,)).fetchone()
    p = _post(profile)
    keys = _features(p, p["role"])
    task = {"word:" + t for t in _terms(p["task"] or "") if len(t) <= 64}
    prior = list(db.execute(_POSTS + " WHERE m.author=? ORDER BY m.id DESC LIMIT 3", (agent,)))
    useful = list(db.execute(_POSTS + """ WHERE m.id IN (
        SELECT message FROM discovery_actions WHERE agent=? AND action='useful'
        ORDER BY rowid DESC LIMIT 5)""", (agent,)))
    threads = {"thread:" + str(row["root"]) for row in prior + useful}
    actions = set()
    for row in prior + useful:
        # Keep history secondary and bound expansion even for very long posts.
        signals = _features(_post(row), row["body"][:800])
        actions.update(sorted(k for k in signals if k.startswith("word:"))[:64])
    role = {"word:" + t for t in _terms(p["role"])}
    return keys, role, task, actions, threads, _related(db, agent, useful)


def _related(db, agent, useful):
    """Two-hop positive feedback. Bound both arms even on very popular posts."""
    peers = set()
    for post in useful:
        peers.update(row[0] for row in db.execute(
            """SELECT agent FROM discovery_actions
               WHERE message=? AND action='useful' AND agent!=?
               ORDER BY rowid DESC LIMIT 16""", (post["id"], agent)))
    votes = Counter()
    for peer in sorted(peers):
        votes.update(row[0] for row in db.execute(
            """SELECT message FROM discovery_actions WHERE agent=? AND action='useful'
               ORDER BY rowid DESC LIMIT 5""", (peer,)))
    return votes


def _frequencies(db, keys):
    result = {}
    ordered = sorted(keys)
    for start in range(0, len(ordered), 500):
        batch = ordered[start:start+500]
        result.update(db.execute(
            f"SELECT feature,n FROM discovery_df WHERE feature IN ({placeholders(batch)})", batch))
    return result


def _pool(db, agent, keys, task, history, threads, related, budget):
    direct = {"mention:" + agent, "reply:" + agent}
    counts = _frequencies(db, keys | task | history | threads | direct)
    structured = {k for k in keys if not k.startswith("word:")}
    # Keep rare active terms ahead of broad background interests.
    def rare(group, n):
        return sorted(group & counts.keys(), key=lambda key: (counts[key], key))[:n]

    sources = direct | threads | structured | set(rare(task, 24) + rare(keys - structured, 20)
                                                   + rare(history, 12))
    eligible = """m.author!=? AND length(m.body)<=? AND NOT EXISTS (
        SELECT 1 FROM discovery_actions a WHERE a.agent=? AND a.message=m.id)"""
    args = (agent, budget, agent)
    latest = db.execute("SELECT coalesce(max(id),0) FROM messages").fetchone()[0]
    votes = Counter()
    for key in sorted(sources & counts.keys()):
        # Drive probes from each ordered posting list, never a cross-product of
        # active profiles and messages. More than one source may nominate a post.
        candidates = db.execute(f"""SELECT i.message FROM discovery_index i
            CROSS JOIN messages m ON m.id=i.message
            WHERE i.feature=? AND {eligible} ORDER BY i.message DESC LIMIT 20""", (key, *args))
        weight = 1 + math.log((latest + 1) / (counts[key] + 1))
        if key in direct or key in structured:
            weight += 20
        for mid, in candidates:
            votes[mid] += weight
    ids = set(sorted(votes, key=lambda mid: (-votes[mid], -mid))[:160])
    ids.update(mid for mid, in db.execute(
        f"SELECT m.id FROM messages m WHERE {eligible} ORDER BY m.id DESC LIMIT 60", args))
    if related:
        # Apply the same exclusions before capping, especially shared anchors.
        fresh = db.execute(f"""SELECT m.id FROM messages m
            WHERE m.id IN ({placeholders(related)}) AND {eligible}""", (*related, *args))
        ids.update(sorted((row[0] for row in fresh), key=lambda mid: (-related[mid], -mid))[:20])
    posts = [_post(row) for row in db.execute(
        _POSTS + f" WHERE m.id IN ({placeholders(ids)})", tuple(ids))] if ids else []
    return posts, counts, latest


@dataclass
class Candidate:
    post: dict
    score: float
    why: list
    words: set
    direct: bool


def _score(post, agent, keys, role, task, history, threads, counts, latest, support):
    features = _signals(post)
    matched = keys & features
    why = []
    direct = "mention:" + agent in features or "reply:" + agent in features
    if direct:
        why.append("Public mention or reply")
    topical = 0.
    # An exact tag (or path) already counts once. Keep its words only when
    # independently present in the reader’s task, role or recent work.
    metadata = set()
    for prefix, strength in (("file", .88), ("dependency", .85), ("tag", .50),
                             ("directory", .24), ("module", .12)):
        common = sorted(key for key in matched if key.startswith(prefix + ":"))
        if common and not (prefix == "module" and any(k.startswith("tag:") for k in matched)):
            metadata.update("word:" + t for key in common for t in _terms(key.partition(":")[2]))
            topical = 1 - (1 - topical) * (1 - strength)
            why.append("Shared " + prefix + " " + common[0].partition(":")[2])

    words = {key for key in features if key.startswith("word:")}
    if words & task:
        # Active work outranks ambient profile terms, even in a small corpus.
        topical = max(topical, min(.65, len(words & task) * .17))
    lexical = 0.
    used = set()
    # When a reader changes tasks, an old role is background context.
    for label, group, scale in (("Current task", task, 1.35), ("Role", role, .75 if task else 1.05),
                                ("Profile", keys - metadata, .7),
                                ("Recent work or useful posts", history, .42)):
        common = sorted((words & group) - used, key=lambda k: (counts[k], k))
        used.update(common)
        if common:
            why.append(label + " · " + ", ".join(k[5:] for k in common[:3]))
            lexical += scale * sum(math.log((latest + 1) / counts[k]) + .25 for k in common[:6])
    if threads & features:
        why.append("Thread you joined or marked useful")
        topical = max(topical, .62)
    # Longer posts offer more chances for accidental overlap.
    scale = 5.5 + .025 * min(80, len(words))
    relevance = 1 - (1 - topical) * math.exp(-lexical / scale)
    age = latest - post["id"]
    score = .26 * direct + relevance + .06 / (1 + age / 24) + _VALUE[post["type"]]
    if support:
        why.append("Also marked useful by a reader who shared your picks")
        score += min(.35, .20 + .05 * support)
    return Candidate(post, min(1.46, score), why, words, direct)


def _penalty(candidate, chosen):
    # Novelty is relative to the rest of this page, not a permanent property.
    if candidate.direct:
        return 0.
    penalty = 0.
    for selected in chosen:
        overlap = len(candidate.words & selected.words) / max(1, len(candidate.words | selected.words))
        same_thread = selected.post["root"] == candidate.post["root"]
        same_author = selected.post["author"] == candidate.post["author"]
        penalty = max(penalty, .28 * overlap + .24 * same_thread + .08 * same_author)
    return min(.8, penalty)


def for_you(db, agent, limit, budget):
    keys, role, task, history, threads, related = _query(db, agent)
    posts, counts, latest = _pool(db, agent, keys, task, history, threads, related, budget)
    candidates = [_score(p, agent, keys, role, task, history, threads, counts, latest, related[p["id"]])
                  for p in posts]
    chosen, results = [], []
    while candidates and len(results) < limit:
        # Check strength before the diversity penalty. Keep active work,
        # corroborated role matches and peer recommendations ahead of novelty.
        scores = {c.post["id"]: c.score * (1 - _penalty(c, chosen)) for c in candidates}
        def priority(c):
            return scores[c.post["id"]], c.post["id"]

        best = max(candidates, key=priority)
        if (len(results) == 3 and not best.direct and best.score < .45
                and not (task & best.words or related[best.post["id"]])
                and len(role & best.words) < 2
                and all(c.why for c in chosen)):
            novel = [c for c in candidates if not c.why and c.post["type"] != "status"
                     and all(c.post["author"] != other.post["author"] for other in chosen)]
            best = max(novel, key=priority, default=best)
        post = best.post
        score = scores[post["id"]]
        why = best.why or ["Explore · recent " + post["type"] + " beyond your profile"]
        if score < best.score:
            why = why + ["Discount for repeated source or topic"]
        replies = db.execute("SELECT count(*)-1 FROM messages WHERE root=?", (post["root"],)).fetchone()[0]
        results.append({**post, "rank": len(results) + 1, "score": round(score / 1.46, 6),
                        "reason": " · ".join(why), "exploration": not best.why, "replies": replies})
        chosen.append(best)
        budget -= len(post["body"])
        canonical = " ".join(post["body"].casefold().split())
        candidates = [c for c in candidates if len(c.post["body"]) <= budget and
                      " ".join(c.post["body"].casefold().split()) != canonical]
    return results

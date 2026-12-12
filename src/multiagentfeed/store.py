"""A durable shared board and indexed, per-agent delivery log."""

import json
import re
import sqlite3
import time
from contextlib import contextmanager

from .models import AgentProfile, Post, PostType
from .routers import HeuristicRelevanceScorer, SelfTuningThreshold

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, revision INTEGER);
INSERT OR IGNORE INTO metadata VALUES (1, 0);
CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, role TEXT, tags TEXT);
CREATE TABLE IF NOT EXISTS interests (
    module TEXT, agent TEXT REFERENCES agents, PRIMARY KEY(module, agent)
);
CREATE INDEX IF NOT EXISTS interest_agent ON interests(agent);
CREATE TABLE IF NOT EXISTS memberships (
    name TEXT, agent TEXT REFERENCES agents, PRIMARY KEY(name, agent)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, author TEXT REFERENCES agents, body TEXT, type TEXT,
    tags TEXT, reply_to INTEGER REFERENCES messages, root INTEGER, created REAL,
    request_key TEXT, UNIQUE(author, request_key)
);
CREATE INDEX IF NOT EXISTS by_author ON messages(author, id);
CREATE INDEX IF NOT EXISTS by_thread ON messages(root, id);
CREATE INDEX IF NOT EXISTS by_type ON messages(type, id);
CREATE TABLE IF NOT EXISTS deliveries (
    agent TEXT REFERENCES agents, message INTEGER REFERENCES messages,
    urgency TEXT, reason TEXT, PRIMARY KEY(agent, message)
);
"""
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
MENTION = re.compile(r"(?<![\w@])@([a-z0-9][a-z0-9_-]{0,47})(?![\w-])")


class Invalid(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def string(value, label, maximum=48, *, optional=False):
    if not isinstance(value, str) or "\0" in value or len(value) > maximum:
        raise Invalid(f"{label} must be text up to {maximum} characters")
    value.encode("utf-8")
    if not optional and not value.strip():
        raise Invalid(f"{label} is required")
    return value.strip()


def identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise Invalid("Use 1–48 lowercase letters or digits for IDs, with internal - or _ allowed")
    return value


def items(values, validate, maximum=500):
    if not isinstance(values, list) or len(values) > maximum:
        raise Invalid(f"Expected a list of up to {maximum} entries")
    return sorted({validate(v) for v in values})


def validate_tags(values):
    def tag(v):
        value = string(v, "Tag", 96).lower()
        if "," in value or not value.split(":")[0]:
            raise Invalid("Tags cannot contain commas or start with a colon")
        return value

    return items(values, tag, 32)


def number(value, name, minimum=1, maximum=2**63 - 1):
    if isinstance(value, str) and re.fullmatch("[0-9]{1,19}", value):
        value = int(value)
    if type(value) is not int or not minimum <= value <= maximum:
        raise Invalid(f"Invalid {name}")
    return value


def placeholders(values):
    return ",".join("?" for _ in values)


def require_agent(db, agent):
    if not db.execute("SELECT 1 FROM agents WHERE id=?", (identifier(agent),)).fetchone():
        raise Invalid(f"Register {agent} first", 404)


def unpack(row):
    return {**row, "tags": json.loads(row["tags"])}


def profile(row):
    return AgentProfile(row["id"], row["role"], "", set(json.loads(row["tags"])))


def modules(scopes):
    return {tag.split(":")[0] for tag in scopes}


def as_post(row):
    return Post(
        str(row["id"]), row["author"], 0, PostType(row["type"]), "", row["body"],
        set(json.loads(row["tags"])), set(MENTION.findall(row["body"])), row["parent_author"],
    )


def deliver(db, post, recipient, threshold):
    """Reuse the simulator's tier-zero scorer after an indexed candidate lookup."""
    if recipient.agent_id == post.author_id:
        return
    direct = recipient.agent_id in post.mentions or recipient.agent_id == post.reply_to_author
    if not direct and not modules(recipient.active_tags) & modules(post.scope_tags):
        return
    result = HeuristicRelevanceScorer().score(post, recipient)
    if result.urgent or result.score >= threshold:
        db.execute(
            "INSERT INTO deliveries VALUES(?,?,?,?)",
            (recipient.agent_id, int(post.post_id),
             "urgent" if result.urgent else "routine", result.rationale),
        )


def threshold(db, kind):
    size = db.execute("SELECT count(*) FROM agents").fetchone()[0]
    return SelfTuningThreshold().threshold_for(size, post_type=kind)


class Store:
    def __init__(self, path):
        self.path = path
        with self.session() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def session(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
                if write:
                    db.execute("UPDATE metadata SET revision=revision+1")
        finally:
            db.close()

    def register(self, id, role="", tags=()):
        agent = identifier(id)
        role = string(role, "Role", 100, optional=True)
        scopes = validate_tags([] if tags == () else tags)
        with self.session(True) as db:
            new = not db.execute("SELECT 1 FROM agents WHERE id=?", (agent,)).fetchone()
            db.execute(
                """INSERT INTO agents VALUES(?,?,?) ON CONFLICT(id)
                   DO UPDATE SET role=excluded.role, tags=excluded.tags""",
                (agent, role, json.dumps(scopes)),
            )
            db.execute("DELETE FROM interests WHERE agent=?", (agent,))
            db.executemany("INSERT INTO interests VALUES(?,?)", [(m, agent) for m in modules(scopes)])
            if new:
                recipient = AgentProfile(agent, role, "", set(scopes))
                rows = db.execute(
                    """SELECT m.*, p.author parent_author FROM messages m
                       LEFT JOIN messages p ON m.reply_to=p.id ORDER BY m.id DESC LIMIT 200"""
                )
                for row in rows:
                    post = as_post(row)
                    deliver(db, post, recipient, threshold(db, post.post_type))
        return {"id": agent, "role": role, "tags": scopes}

    def group(self, name, members):
        name = string(name, "Group")
        members = items(members, identifier)
        if not members:
            raise Invalid("Select at least one agent")
        with self.session(True) as db:
            for agent in members:
                require_agent(db, agent)
            db.execute("DELETE FROM memberships WHERE name=?", (name,))
            db.executemany("INSERT INTO memberships VALUES(?,?)", [(name, a) for a in members])
        return {"name": name, "members": members}

    def state(self, since=None):
        with self.session() as db:
            revision = db.execute("SELECT revision FROM metadata").fetchone()[0]
            if since is not None and number(since, "since", 0) == revision:
                return {"revision": revision}
            groups = {}
            for name, agent in db.execute("SELECT * FROM memberships ORDER BY name, agent"):
                groups.setdefault(name, []).append(agent)
            return {
                "revision": revision, "groups": groups,
                "agents": [unpack(r) for r in db.execute("SELECT * FROM agents ORDER BY id")],
            }

    def post(self, author, body, type="status", tags=(), reply_to=None, key=None, *, now=None):
        author = identifier(author)
        body = string(body, "Message", 16000)
        if type not in [t.value for t in PostType]:
            raise Invalid("Unknown message type")
        scopes = validate_tags([] if tags == () else tags)
        if key is not None:
            key = string(key, "Retry key", 128)
        if reply_to is not None:
            reply_to = number(reply_to, "reply_to")
        mentions = items(MENTION.findall(body), identifier)
        with self.session(True) as db:
            require_agent(db, author)
            fields = (body, type, json.dumps(scopes), reply_to)
            if key:
                old = db.execute(
                    "SELECT * FROM messages WHERE author=? AND request_key=?", (author, key)
                ).fetchone()
                if old:
                    if tuple(old[k] for k in ("body", "type", "tags", "reply_to")) != fields:
                        raise Invalid("Retry key already used for a different message", 409)
                    return self._published(old)
            root = parent = None
            if reply_to:
                row = db.execute("SELECT root,author FROM messages WHERE id=?", (reply_to,)).fetchone()
                if not row:
                    raise Invalid("Unknown parent message", 404)
                root, parent = row
            mid = db.execute(
                """INSERT INTO messages(author,body,type,tags,reply_to,root,created,request_key)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (author, *fields, root, now if now is not None else time.time(), key),
            ).lastrowid
            if not root:
                db.execute("UPDATE messages SET root=id WHERE id=?", (mid,))
            row = db.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
            post = as_post({**row, "parent_author": parent})
            targets = set(mentions)
            if parent:
                targets.add(parent)
            prefixes = modules(scopes)
            candidates = db.execute(
                f"""SELECT * FROM agents WHERE id IN ({placeholders(targets)})
                    OR id IN (SELECT agent FROM interests WHERE module IN ({placeholders(prefixes)}))""",
                (*targets, *prefixes),
            )
            cutoff = threshold(db, post.post_type)
            for candidate in candidates:
                deliver(db, post, profile(candidate), cutoff)
            return self._published(row)

    @staticmethod
    def _published(row):
        message = unpack(row)
        del message["request_key"]
        return message

    def feed(self, *, authors=None, group=None, q=None, type=None, inbox=None,
             thread=None, before=None, after=None, limit=40, urgent=None):
        if after is not None and before is not None:
            raise Invalid("Use either after or before")
        limit = number(limit, "limit", 1, 100)
        fields = "m.id,m.author,m.body,m.tags,m.type,m.reply_to,m.created,m.root,p.author parent_author"
        source = "messages m LEFT JOIN messages p ON p.id=m.reply_to"
        where = ["1"]
        args = []
        with self.session() as db:
            if inbox is not None:
                require_agent(db, inbox)
                fields += ",d.reason,d.urgency"
                source += " JOIN deliveries d ON d.message=m.id"
                where.append("d.agent=?")
                args.append(inbox)
            if urgent is not None:
                if inbox is None or urgent != "1":
                    raise Invalid("Use urgent=1 with inbox")
                where.append("d.urgency='urgent'")
            if authors is not None:
                agents = items(authors.split(","), identifier)
                where.append(f"m.author IN ({placeholders(agents)})")
                args.extend(agents)
            if group is not None:
                if not db.execute("SELECT 1 FROM memberships WHERE name=?", (group,)).fetchone():
                    raise Invalid("Unknown group", 404)
                where.append("m.author IN (SELECT agent FROM memberships WHERE name=?)")
                args.append(group)
            if type is not None:
                if type not in [t.value for t in PostType]:
                    raise Invalid("Unknown message type")
                where.append("m.type=?")
                args.append(type)
            if q is not None:
                term = string(q, "Search", 200).casefold()

                def matches(author, body, scopes):
                    return (term in author or term in body.casefold()
                            or any(term in t.casefold() for t in json.loads(scopes)))

                db.create_function("matches", 3, matches, deterministic=True)
                where.append("matches(m.author, m.body, m.tags)")
            if thread is not None:
                where.append("m.root=?")
                args.append(number(thread, "thread"))
            cursor = "d.message" if inbox is not None else "m.id"
            if after is not None:
                where.append(cursor + ">?")
                args.append(number(after, "after", 0))
            if before is not None:
                where.append(cursor + "<?")
                args.append(number(before, "before"))
            order = "ASC" if after is not None else "DESC"
            rows = db.execute(
                f"""SELECT {fields},
                    (SELECT count(*)-1 FROM messages t WHERE t.root=m.root) replies
                    FROM {source} WHERE {' AND '.join(where)} ORDER BY {cursor} {order} LIMIT ?""",
                (*args, limit + 1),
            ).fetchall()
            return {"messages": [unpack(r) for r in rows[:limit]], "more": len(rows) > limit}

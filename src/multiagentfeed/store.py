"""A durable shared board with reader-side feeds and optional delivery logs."""

import hashlib
import json
import re
import secrets
import sqlite3
import time
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock
from typing import Literal

from .delivery import Factory, Snapshot, Unavailable
from .evidence import METHODS, capability
from .models import AgentProfile, Post, PostType
from .preview import MAX_PROFILES, RecipientPreview
from .routers import HeuristicRelevanceScorer, SelfTuningThreshold

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, revision INTEGER);
INSERT OR IGNORE INTO metadata VALUES (1, 0);
CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, role TEXT, tags TEXT);
CREATE TABLE IF NOT EXISTS roster (id INTEGER PRIMARY KEY, revision INTEGER);
INSERT OR IGNORE INTO roster VALUES (1, 0);
CREATE TRIGGER IF NOT EXISTS roster_insert AFTER INSERT ON agents BEGIN
    UPDATE roster SET revision=revision+1;
END;
CREATE TRIGGER IF NOT EXISTS roster_update AFTER UPDATE ON agents
WHEN OLD.role != NEW.role OR OLD.tags != NEW.tags OR OLD.id != NEW.id BEGIN
    UPDATE roster SET revision=revision+1;
END;
CREATE TRIGGER IF NOT EXISTS roster_delete AFTER DELETE ON agents BEGIN
    UPDATE roster SET revision=revision+1;
END;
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
CREATE TABLE IF NOT EXISTS swarm_profiles(
    agent TEXT PRIMARY KEY REFERENCES agents, task TEXT DEFAULT '', files TEXT DEFAULT '[]',
    dependencies TEXT DEFAULT '[]', generation INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS swarm_posts(
    message INTEGER PRIMARY KEY REFERENCES messages, files TEXT, dependencies TEXT, recent INTEGER
);
CREATE TABLE IF NOT EXISTS pending_context (
    agent TEXT PRIMARY KEY REFERENCES agents
);
CREATE TABLE IF NOT EXISTS deliveries (
    agent TEXT REFERENCES agents, message INTEGER REFERENCES messages,
    urgency TEXT, reason TEXT, PRIMARY KEY(agent, message)
);
"""
_PUBLIC_FIELDS = ("m.id,m.author,m.body,m.tags,m.type,m.reply_to,m.created,m.root,"
                  "p.author parent_author,s.files,s.dependencies")
_PUBLIC_SOURCE = "messages m LEFT JOIN messages p ON p.id=m.reply_to LEFT JOIN swarm_posts s ON s.message=m.id"
_FETCH_CAPACITY = 512
_TURN_CAPACITY = 128
_UNSET = object()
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


def roster_revision(db):
    return db.execute("SELECT revision FROM roster WHERE id=1").fetchone()[0]


def history(db, after=0):
    return db.execute(
        """SELECT m.*, p.author parent_author FROM messages m
           LEFT JOIN messages p ON m.reply_to=p.id WHERE m.id>? ORDER BY m.id DESC LIMIT 200""",
        (after,),
    ).fetchall()


class Store:
    def __init__(self, path, *, routing: Factory | Literal["legacy"] | None = None, search=None, examples=None, swarm=False,
                 swarm_scorer=None, swarm_model="verdict-1.4", legacy=False):
        self.legacy = legacy or routing == "legacy"
        if routing == "legacy":
            routing = None
        self.path = path
        self._routing = routing
        self._search = search
        self._snapshot = None
        self._snapshot_lock = Lock()
        self._monitor_id = secrets.token_hex(16)
        self._fetch_lock = Lock()
        self._fetches = OrderedDict()
        self._turn_lock = Lock()
        self._turns = OrderedDict()
        self._turn_cursor = self._monitor_id
        with self.session() as db:
            db.executescript(SCHEMA)
        from . import discovery
        # Older workspaces stored active context only when swarm mode was on.
        # Index upgrades must not appear as new activity or rewrite delivery history.
        with self.session(write=True, notify=False) as db:
            db.execute("INSERT OR IGNORE INTO swarm_profiles(agent) SELECT id FROM agents")
            discovery.install(db)
        self.swarm = None
        if swarm:
            if routing:
                raise ValueError("Choose only one router")
            from .swarm import Swarm
            self.swarm = Swarm(self, swarm_scorer, swarm_model)
        if examples is not None and search is None:
            raise ValueError("--examples requires --bge-dir")
        if search is not None:
            self._preview = RecipientPreview(search.encoder)
            self._prepare_preview(examples=examples)

    @contextmanager
    def session(self, write=False, *, notify=True):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
                if write and notify:
                    db.execute("UPDATE metadata SET revision=revision+1")
        finally:
            db.close()

    def _index(self, db):
        """Cache only committed profiles. Other Store instances invalidate via SQLite."""
        version = roster_revision(db)
        with self._snapshot_lock:
            if self._snapshot is None or self._snapshot.revision != version:
                agents = (profile(r) for r in db.execute("SELECT * FROM agents ORDER BY id"))
                self._snapshot = Snapshot.build(version, agents, self._routing)
            return self._snapshot

    def _catchup(self, recipient):
        # Build a prospective index before acquiring the writer. It stays private
        # until the profile commits, including on rollback or registration races.
        with self.session() as db:
            if db.execute("SELECT 1 FROM agents WHERE id=?", (recipient.agent_id,)).fetchone():
                return None, {}
            rows = history(db)
            if not rows:
                return None, {}
            version = roster_revision(db)
            agents = [profile(r) for r in db.execute("SELECT * FROM agents")]
        agents.append(recipient)
        agents.sort(key=lambda p: p.agent_id)
        pending = Snapshot.build(version + 1, agents, self._routing)
        planned = {
            row["id"]: pending.deliveries(as_post(row), local_only=True).get(recipient.agent_id)
            for row in rows
        }
        return pending, planned

    def _commit_catchup(self, db, agent, pending, planned):
        version = roster_revision(db)
        if pending and pending.revision != version:
            # Registration raced with another change to the roster.
            pending, planned = None, {}
        rows = history(db, after=max(planned, default=0))
        if rows and pending is None:
            agents = (profile(r) for r in db.execute("SELECT * FROM agents ORDER BY id"))
            pending = Snapshot.build(version, agents, self._routing)
        for row in rows:
            # Include posts committed between planning and this insert.
            planned[row["id"]] = pending.deliveries(as_post(row), local_only=True).get(agent)
        for mid in sorted(planned, reverse=True)[:200]:
            if planned[mid]:
                db.execute("INSERT INTO deliveries VALUES(?,?,?,?)", (agent, mid, *planned[mid]))
        return pending

    def register(self, id, role="", tags=(), *, create_only=False):
        if not isinstance(create_only, bool):
            raise Invalid("create_only must be a boolean")
        agent = identifier(id)
        role = string(role, "Role", 100, optional=True)
        scopes = validate_tags([] if tags == () else tags)
        recipient = AgentProfile(agent, role, "", set(scopes))
        pending, planned = self._catchup(recipient) if self._routing else (None, {})
        with self.session(True) as db:
            old = db.execute("SELECT role,tags FROM agents WHERE id=?", (agent,)).fetchone()
            if create_only and old is not None:
                raise Invalid("Agent already registered", 409)
            new = old is None
            db.execute(
                """INSERT INTO agents VALUES(?,?,?) ON CONFLICT(id)
                   DO UPDATE SET role=excluded.role, tags=excluded.tags""",
                (agent, role, json.dumps(scopes)),
            )
            db.execute("DELETE FROM interests WHERE agent=?", (agent,))
            db.executemany("INSERT INTO interests VALUES(?,?)", [(m, agent) for m in modules(scopes)])
            if new:
                db.execute("INSERT INTO swarm_profiles(agent) VALUES(?)", (agent,))
            if self.swarm:
                if new or tuple(old) != (role, json.dumps(scopes)):
                    self.swarm.refresh(db, agent, registration=new)
            elif new and self._routing:
                pending = self._commit_catchup(db, agent, pending, planned)
            elif new and self.legacy:
                for row in history(db):
                    post = as_post(row)
                    deliver(db, post, recipient, threshold(db, post.post_type))
            elif new:
                for row in db.execute("""SELECT * FROM (
                         SELECT id,author,body FROM messages ORDER BY id DESC LIMIT 200
                         ) WHERE instr(body,'@')>0"""):
                    if agent in MENTION.findall(row["body"]):
                        self._notifications(db, row, {agent})
        if new and pending:
            with self._snapshot_lock:
                self._snapshot = pending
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

    def capabilities(self):
        return {"for_you": True, **self._tools(), **({"swarm": True} if self.swarm else {})}

    def _tools(self):
        if self._search is None:
            return {"evidence": None, "suggest": None}
        return {"evidence": capability(), "suggest": {
            "model": capability()["model"], "mode": self._preview.mode,
            "limit": 3, "max_profiles": MAX_PROFILES,
        }}

    def _prepare_preview(self, author=None, examples=None):
        with self.session() as db:
            if author is not None:
                require_agent(db, author)
            version = roster_revision(db)
            if version == self._preview.revision:
                return
            if self._preview.mode == "examples":
                raise Invalid("Roster changed. Update the example file and restart the server.", 409)
            rows = db.execute(
                "SELECT * FROM agents WHERE role!='' OR tags!='[]' ORDER BY id LIMIT ?",
                (MAX_PROFILES + 1,),
            ).fetchall()
        self._preview.prepare(version, [profile(r) for r in rows], examples)

    def suggest(self, author, body):
        if self._search is None:
            raise Invalid("Recipient previews are disabled. Start the server with --bge-dir.", 501)
        author = identifier(author)
        body = string(body, "Message", 16000)
        if not self._search.slot.acquire(blocking=False):
            raise Invalid("Local scorer is busy", 503)
        try:
            self._prepare_preview(author)
            candidates = self._preview.rank(author, body)
            with self.session() as db:
                if roster_revision(db) != self._preview.revision:
                    raise Invalid("Roster changed during preview. Retry with the updated roster.", 409)
            return {"candidates": candidates, "mode": self._preview.mode,
                    "model": capability()["model"], "roster_revision": self._preview.revision}
        except (Invalid, sqlite3.Error):
            raise
        except Exception:
            raise Invalid("Recipient scoring failed. Check roster size and local model.", 503) from None
        finally:
            self._search.slot.release()

    def evidence(self, task, limit=4, window=200, before=None, method="cosine"):
        if self._search is None:
            raise Invalid("Evidence search is disabled. Start the server with --bge-dir.", 501)
        if method not in METHODS:
            raise Invalid("Unsupported evidence method")
        task = string(task, "Task", 2000)
        limit = number(limit, "limit", 1, 20)
        window = number(window, "window", 1, 200)
        bound = 2**63 - 1 if before is None else number(before, "before") - 1
        with self.session() as db:
            rows = db.execute(
                "SELECT * FROM messages WHERE id<=? ORDER BY id DESC LIMIT ?", (bound, window + 1)
            ).fetchall()
        # Scoring sees a fixed snapshot and holds no database transaction.
        messages = [self._published(row) for row in rows[:window]]
        try:
            ranked = self._search.rank(task, messages, limit, method)
        except Unavailable as error:
            raise Invalid(str(error), 503) from None
        return {
            "messages": ranked, "mode": method, "model": capability()["model"],
            "examined": len(messages), "more_history": len(rows) > window,
            "oldest": messages[-1]["id"] if messages else None,
            "newest": messages[0]["id"] if messages else None,
        }

    def state(self, since=None):
        with self.session() as db:
            revision = db.execute("SELECT revision FROM metadata").fetchone()[0]
            if since is not None and number(since, "since", 0) == revision:
                return {"revision": revision}
            groups = {}
            for name, agent in db.execute("SELECT * FROM memberships ORDER BY name, agent"):
                groups.setdefault(name, []).append(agent)
            return {"revision": revision, "groups": groups, "agents": self._agents(db)}

    def _agents(self, db):
        return [{**unpack(r), **self._context_fields(r)} for r in db.execute(
            """SELECT id,role,tags,task,files,dependencies FROM agents
               JOIN swarm_profiles ON id=agent ORDER BY id"""
        )]

    @staticmethod
    def _context_fields(row):
        return {"task": row["task"], "files": json.loads(row["files"]),
                "dependencies": json.loads(row["dependencies"])}

    def context(self, id, task="", files=None, dependencies=None, *, expected=_UNSET):
        """Replace an agent's active work. Historical recommendations follow it immediately."""
        from .swarm import labels
        task = string(task, "Task", 2000, optional=True)
        paths, deps = labels([] if files is None else files, [] if dependencies is None else dependencies)
        fields = (task, json.dumps(paths), json.dumps(deps))
        if expected is not _UNSET:
            if not isinstance(expected, dict) or set(expected) != {"task", "files", "dependencies"}:
                raise Invalid("Expected previous task, files and dependencies")
            string(expected["task"], "Previous task", 2000, optional=True)
            # Compare the snapshot verbatim. Older versions could store a dependency
            # longer than today's input limit after Unicode case folding.
            for field in ("files", "dependencies"):
                if not isinstance(expected[field], list) or not all(isinstance(v, str) for v in expected[field]):
                    raise Invalid("Expected previous labels as lists of strings")
        with self.session(True) as db:
            require_agent(db, id)
            old = db.execute("SELECT task,files,dependencies FROM swarm_profiles WHERE agent=?", (id,)).fetchone()
            if expected is not _UNSET and expected != self._context_fields(old):
                raise Invalid("Focus changed elsewhere. Refresh before editing.", 409)
            if tuple(old) != fields:
                db.execute("UPDATE swarm_profiles SET task=?,files=?,dependencies=? WHERE agent=?",
                           (*fields, id))
                if self.swarm:
                    self.swarm.refresh(db, id)
                else:
                    # Re-evaluate old unread jobs if the operator switches back to swarm.
                    db.execute("INSERT OR IGNORE INTO pending_context VALUES(?)", (id,))
        return {"id": id, "task": task, "files": paths, "dependencies": deps}

    def _for_you(self, db, agent, limit, budget, revision):
        from . import discovery
        require_agent(db, agent)
        ctx = db.execute("SELECT * FROM swarm_profiles WHERE agent=?", (agent,)).fetchone()
        messages = discovery.for_you(db, agent, limit, budget)
        return {"agent": agent, "messages": messages, "budget": budget,
                "used": sum(len(m["body"]) for m in messages), "revision": revision,
                "context": {"id": agent, **self._context_fields(ctx)}}

    def for_you(self, agent, limit=4, budget=4000, *, observe=False):
        """Rank shared posts in one consistent, read-only snapshot."""
        limit = number(limit, "limit", 1, 20)
        budget = number(budget, "budget", 1, 64000)
        with self.session() as db:
            revision = db.execute("SELECT revision FROM metadata").fetchone()[0]
            page = self._for_you(db, agent, limit, budget, revision)
        if observe:
            # Successful API computation only. Keep neither context nor post content.
            with self._fetch_lock:
                self._fetches[agent] = (secrets.token_hex(16), {
                    "agent": agent, "at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    "limit": limit, "budget": budget, "used": page["used"], "revision": revision,
                    "ids": tuple(m["id"] for m in page["messages"]),
                })
                self._fetches.move_to_end(agent)
                if len(self._fetches) > _FETCH_CAPACITY:
                    self._fetches.popitem(last=False)
        return page

    @staticmethod
    def _last_fetch(db, fetch):
        if fetch is None:
            return None
        # Public posts are immutable. Rehydrate only the fields needed for display,
        # preserving the original page order even after feedback or task changes.
        ids = fetch["ids"]
        if not ids:
            return {**fetch, "ids": [], "messages": []}
        rows = db.execute(f"""SELECT id,author,type,body,created,root,tags FROM messages
                              WHERE id IN ({placeholders(ids)})""", ids)
        posts = {row["id"]: unpack(row) for row in rows}
        return {**fetch, "ids": list(ids), "messages": [posts[mid] for mid in ids]}

    def record_turn(self, agent, key, prefill_tps, generation_tps, turn_ms,
                    prompt_tokens, completion_tokens, outcome):
        """Keep model measurements separate from board activity and ranking."""
        key = string(key, "Turn key", 128)
        if outcome not in ("posted", "abstained", "invalid"):
            raise Invalid("Invalid turn outcome")
        if type(turn_ms) not in (int, float) or not 0 <= turn_ms <= 86_400_000:
            raise Invalid("Invalid turn duration")
        for value in (prefill_tps, generation_tps):
            if value is not None and (type(value) not in (int, float) or not 0 <= value <= 10**9):
                raise Invalid("Invalid token rate")
        for value in (prompt_tokens, completion_tokens):
            if value is not None and (type(value) is not int or not 0 <= value <= 10**9):
                raise Invalid("Invalid token count")
        with self.session() as db:
            require_agent(db, agent)
        sample = dict(agent=agent, prefill_tps=prefill_tps, generation_tps=generation_tps,
                      turn_ms=turn_ms, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                      outcome=outcome)
        with self._turn_lock:
            previous = self._turns.get((agent, key))
            if previous:
                _, saved = previous
                if saved != {**sample, "at": saved["at"]}:
                    raise Invalid("Turn key already used for a different measurement", 409)
                return saved.copy()
            sample["at"] = time.time()
            self._turn_cursor = secrets.token_hex(16)
            self._turns[agent, key] = (self._turn_cursor, sample)
            if len(self._turns) > _TURN_CAPACITY:
                self._turns.popitem(last=False)
            return sample.copy()

    def turns(self, agent=None):
        if agent is not None:
            with self.session() as db:
                require_agent(db, agent)
        with self._turn_lock:
            return {"turns": [sample.copy() for _, sample in reversed(self._turns.values())
                              if agent is None or sample["agent"] == agent]}

    def _turn_delta(self, since):
        # Cursors expire on restart and eviction. Only send new samples while
        # the caller's cursor is still in the ring.
        with self._turn_lock:
            if since == self._turn_cursor:
                return None
            turns = []
            for cursor, sample in reversed(self._turns.values()):
                if cursor == since:
                    break
                turns.append(sample.copy())
            return {"cursor": self._turn_cursor, "turns": turns, "capacity": _TURN_CAPACITY,
                    "reset": len(turns) == len(self._turns)}

    def monitor(self, agent=None, limit=4, budget=4000, since=None, turns_since=None):
        """Preview both feeds together without registering a client fetch."""
        limit = number(limit, "limit", 1, 20)
        budget = number(budget, "budget", 1, 64000)
        if agent is not None:
            identifier(agent)
        with self.session() as db:
            # Synchronize only the start of the SQLite snapshot with the observation.
            # Ranking, rendering and network I/O never hold the fetch lock.
            with self._fetch_lock:
                revision = db.execute("SELECT revision FROM metadata").fetchone()[0]
                if agent is None:
                    first = db.execute("SELECT id FROM agents ORDER BY rowid LIMIT 1").fetchone()
                    agent = first[0] if first else None
                event, fetch = self._fetches.get(agent, (None, None))
            scope = (self._monitor_id, revision, agent, limit, budget, event)
            cursor = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
            result = {"cursor": cursor, "revision": revision}
            if turns_since is not None:
                delta = self._turn_delta(turns_since)
                if delta is not None:
                    result["runtime"] = delta
            if since == cursor:
                return result
            page = self._for_you(db, agent, limit, budget, revision) if agent else None
            return {**result, "monitor_id": self._monitor_id, "agents": self._agents(db), "for_you": page,
                    "total": db.execute("SELECT count(*) FROM messages").fetchone()[0],
                    "global": self._messages(db, 30)["messages"],
                    "last_fetch": self._last_fetch(db, fetch)}

    def feedback(self, agent, message, action, *, expected=_UNSET):
        from . import discovery
        message = number(message, "message")
        if action not in ("seen", "useful", "dismiss", "reset"):
            raise Invalid("Choose seen, useful, dismiss or reset")
        if expected is not _UNSET and (action != "reset" or expected not in ("seen", "useful", "dismiss")):
            raise Invalid("Undo requires a previous seen, useful or dismiss action")
        with self.session(True) as db:
            require_agent(db, agent)
            if expected is not _UNSET:
                current = db.execute("SELECT action FROM discovery_actions WHERE agent=? AND message=?",
                                     (agent, message)).fetchone()
                if not current or current["action"] != expected:
                    raise Invalid("Feedback changed elsewhere. Refresh before trying again.", 409)
            discovery.feedback(db, agent, message, action)
        return {"agent": agent, "message": message, "action": action}

    def post(self, author, body, type="status", tags=(), reply_to=None, key=None, *, now=None, files=None, dependencies=None):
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
        fields = (body, type, json.dumps(scopes), reply_to)

        from . import discovery
        from .swarm import labels
        paths, deps = labels([] if files is None else files, [] if dependencies is None else dependencies)
        extra = {"files": paths, "dependencies": deps}
        signals = (json.dumps(paths), json.dumps(deps))

        def resolve(db):
            require_agent(db, author)
            if key:
                old = db.execute(
                    "SELECT * FROM messages WHERE author=? AND request_key=?", (author, key)
                ).fetchone()
                if old:
                    saved = db.execute("SELECT files,dependencies FROM swarm_posts WHERE message=?",
                                       (old["id"],)).fetchone()
                    if tuple(saved or ("[]", "[]")) != signals:
                        raise Invalid("Retry key already used for a different message", 409)
                    if tuple(old[k] for k in ("body", "type", "tags", "reply_to")) != fields:
                        raise Invalid("Retry key already used for a different message", 409)
                    return old, None, None
            if reply_to:
                row = db.execute("SELECT root,author FROM messages WHERE id=?", (reply_to,)).fetchone()
                if not row:
                    raise Invalid("Unknown parent message", 404)
                return None, row["root"], row["author"]
            return None, None, None

        routes = None
        if self._routing:
            with self.session() as db:
                previous, _, parent = resolve(db)
                if previous:
                    return {**self._published(previous), **extra}
                index = self._index(db)
            draft = Post("", author, 0, PostType(type), "", body, set(scopes), set(mentions), parent)
            routes = index.deliveries(draft)

        # No message ID is visible until the post and all deliveries commit.
        with self.session(True) as db:
            previous, root, parent = resolve(db)
            if previous:
                return {**self._published(previous), **extra}
            if self._routing and index.revision != roster_revision(db):
                # New profiles may change the result. Never do model I/O under this lock.
                routes = self._index(db).deliveries(draft, local_only=True)
            mid = db.execute(
                """INSERT INTO messages(author,body,type,tags,reply_to,root,created,request_key)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (author, *fields, root, now if now is not None else time.time(), key),
            ).lastrowid
            if not root:
                db.execute("UPDATE messages SET root=id WHERE id=?", (mid,))
            row = db.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
            if self.swarm:
                self.swarm.publish(db, row, mentions, parent, signals)
            else:
                if paths or deps:
                    db.execute("INSERT INTO swarm_posts VALUES(?,?,?,0)", (mid, *signals))
                if routes is not None:
                    db.executemany("INSERT INTO deliveries VALUES(?,?,?,?)",
                                   [(agent, mid, *route) for agent, route in routes.items()])
                elif self.legacy:
                    self._legacy(db, as_post({**row, "parent_author": parent}))
                else:
                    self._notifications(db, row, set(mentions) | {parent})
            discovery.index_post(db, mid)
            return {**self._published(row), **extra}

    @staticmethod
    def _notifications(db, row, targets):
        # Compatibility alerts only. A plain post has no per-agent publication cost.
        targets = targets - {None, row["author"]}
        if targets:
            db.execute(f"""INSERT INTO deliveries
                          SELECT id,?, 'urgent','Direct @mention or reply' FROM agents
                          WHERE id IN ({placeholders(targets)})""", (row["id"], *targets))

    @staticmethod
    def _legacy(db, post):
        targets = set(post.mentions)
        if post.reply_to_author:
            targets.add(post.reply_to_author)
        prefixes = modules(post.scope_tags)
        candidates = db.execute(
            f"""SELECT * FROM agents WHERE id IN ({placeholders(targets)})
                OR id IN (SELECT agent FROM interests WHERE module IN ({placeholders(prefixes)}))""",
            (*targets, *prefixes),
        )
        cutoff = threshold(db, post.post_type)
        for candidate in candidates:
            deliver(db, post, profile(candidate), cutoff)

    @staticmethod
    def _published(row):
        message = unpack(row)
        del message["request_key"]
        return message

    def feed(self, *, authors=None, group=None, q=None, type=None, inbox=None,
             thread=None, before=None, after=None, limit=40, urgent=None, monitor_id=None):
        if monitor_id is not None and monitor_id != self._monitor_id:
            raise Invalid("Monitor changed. Refresh the snapshot.", 409)
        if after is not None and before is not None:
            raise Invalid("Use either after or before")
        limit = number(limit, "limit", 1, 100)
        fields, source = _PUBLIC_FIELDS, _PUBLIC_SOURCE
        where = ["1"]
        args = []
        with self.session() as db:
            if inbox is not None:
                if self.swarm and after is not None:
                    raise Invalid("Async delivery requires unread and ack instead of an inbox cursor")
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

                def matches(author, body, scopes, *signals):
                    return (term in author or term in body.casefold()
                            or any(term in t.casefold() for field in (scopes, *signals)
                                   for t in json.loads(field or "[]")))

                db.create_function("matches", -1, matches, deterministic=True)
                where.append("matches(m.author,m.body,m.tags,s.files,s.dependencies)")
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
            return self._messages(db, limit, fields, source, " AND ".join(where), args, cursor, order)

    @staticmethod
    def _messages(db, limit, fields=_PUBLIC_FIELDS, source=_PUBLIC_SOURCE, where="1",
                  args=(), cursor="m.id", order="DESC"):
        rows = db.execute(
            f"""SELECT {fields},
                (SELECT count(*)-1 FROM messages t WHERE t.root=m.root) replies
                FROM {source} WHERE {where} ORDER BY {cursor} {order} LIMIT ?""",
            (*args, limit + 1),
        ).fetchall()
        messages = [unpack(r) for r in rows[:limit]]
        for message in messages:
            for key in ("files", "dependencies"):
                message[key] = json.loads(message[key] or "[]")
        return {"messages": messages, "more": len(rows) > limit}

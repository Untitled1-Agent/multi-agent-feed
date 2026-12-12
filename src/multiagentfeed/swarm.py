"""Durable background retrieval and per-reader acknowledgments for swarm mode."""

import json
import logging
import sqlite3
import time
from threading import Event, Thread

from . import typed_v1
from .delivery import Unavailable
from .ranking import Hit
from .store import MENTION, Invalid, as_post, items, number, placeholders, require_agent, string, unpack
from .swarm_rank import SwarmIndex, cutoff

SCHEMA = """
CREATE TABLE IF NOT EXISTS swarm_epoch(id INTEGER PRIMARY KEY, version INTEGER);
INSERT OR IGNORE INTO swarm_epoch VALUES(1,0);
CREATE TABLE IF NOT EXISTS swarm_profiles(
    agent TEXT PRIMARY KEY REFERENCES agents, task TEXT DEFAULT '', files TEXT DEFAULT '[]',
    dependencies TEXT DEFAULT '[]', generation INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS swarm_cutover(
    agent TEXT PRIMARY KEY REFERENCES agents, through INTEGER, role TEXT, tags TEXT
);
CREATE TABLE IF NOT EXISTS swarm_posts(
    message INTEGER PRIMARY KEY REFERENCES messages, files TEXT, dependencies TEXT, recent INTEGER
);
CREATE TABLE IF NOT EXISTS swarm_typed(
    message INTEGER PRIMARY KEY REFERENCES messages, outcome TEXT DEFAULT 'pending'
);
CREATE INDEX IF NOT EXISTS arrival_time ON messages(created);
CREATE TABLE IF NOT EXISTS swarm_jobs(
    id INTEGER PRIMARY KEY AUTOINCREMENT, message INTEGER, reader TEXT,
    attempts INTEGER DEFAULT 0, ready REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS seed_jobs ON swarm_jobs(reader);
CREATE TABLE IF NOT EXISTS swarm_attention(
    agent TEXT, message INTEGER, score REAL, generation INTEGER, received REAL,
    acked INTEGER DEFAULT 0, PRIMARY KEY(agent,message),
    FOREIGN KEY(agent,message) REFERENCES deliveries(agent,message)
);
CREATE INDEX IF NOT EXISTS unread_agent ON swarm_attention(agent,acked,message);
CREATE INDEX IF NOT EXISTS recent_agent ON swarm_attention(agent,received);
"""

POSTS = """SELECT m.*, p.author parent_author, COALESCE(s.files,'[]') files,
           COALESCE(s.dependencies,'[]') dependencies, COALESCE(s.recent,0) recent
           FROM messages m LEFT JOIN messages p ON m.reply_to=p.id
           LEFT JOIN swarm_posts s ON s.message=m.id"""
UNREAD = """ FROM swarm_attention a JOIN swarm_profiles c ON a.agent=c.agent
             JOIN deliveries d ON d.agent=a.agent AND d.message=a.message
             JOIN messages m ON m.id=a.message LEFT JOIN swarm_posts s ON s.message=m.id
             WHERE a.agent=? AND a.acked=0 AND (a.generation=-1 OR a.generation=c.generation)"""


def labels(files, dependencies):
    def path(value):
        value = string(value, "File", 512).replace("\\", "/")
        if ":" in value or any(part in ("", ".", "..") for part in value.split("/")):
            raise Invalid("Supply repository-relative paths without . or .. segments")
        return value

    return (items(files, path, 64),
            items(dependencies, lambda v: string(v, "Dependency", 128).casefold(), 64))


def epoch(db):
    return db.execute("SELECT version FROM swarm_epoch WHERE id=1").fetchone()[0]


def save(db, mid, hit, generation):
    # A direct receipt and a prior ack are permanent, including on catch-up.
    if hit.score == 1:
        generation = -1
    db.execute("""INSERT INTO deliveries VALUES(?,?,?,?)
                  ON CONFLICT(agent,message) DO UPDATE SET
                  urgency=excluded.urgency, reason=excluded.reason""",
               (hit.agent_id, mid, "urgent" if hit.urgent else "routine", hit.reason))
    db.execute("""INSERT INTO swarm_attention(agent,message,score,generation,received)
                  VALUES(?,?,?,?,?) ON CONFLICT(agent,message) DO UPDATE SET
                  score=excluded.score, generation=excluded.generation
                  WHERE swarm_attention.generation!=-1""",
               (hit.agent_id, mid, hit.score, generation, time.time()))


class Swarm:
    def __init__(self, store, scorer=None, model="verdict-1.4"):
        self.store = store
        self.scorer = scorer
        self.model = model
        with store.session() as db:
            db.executescript(SCHEMA)
        self.stop = Event()
        self.wake = Event()
        # On an upgrade, preserve preexisting swarm jobs. Imported legacy profiles
        # start at the board tail. Detect profile edits made while swarm was off.
        with store.session(True) as db:
            db.execute("""INSERT OR IGNORE INTO swarm_cutover
                          SELECT id,0,role,tags FROM agents JOIN swarm_profiles ON id=agent""")
            db.execute("""INSERT OR IGNORE INTO swarm_cutover
                          SELECT id,(SELECT coalesce(max(id),0) FROM messages),role,tags FROM agents""")
            db.execute("INSERT OR IGNORE INTO swarm_profiles(agent) SELECT id FROM agents")
            changed = db.execute("""SELECT a.id FROM agents a JOIN swarm_cutover c ON a.id=c.agent
                                    WHERE a.tags!=c.tags OR a.role!=c.role""").fetchall()
            for row in changed:
                self.refresh(db, row["id"])
        self.worker = Thread(target=self._run, name="swarm-routing", daemon=True)
        self.version = None
        self.index = None

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.worker.is_alive():
            self.worker.join(timeout=12)

    def refresh(self, db, agent, *, registration=False):
        db.execute("INSERT OR IGNORE INTO swarm_profiles(agent) VALUES(?)", (agent,))
        db.execute("UPDATE swarm_profiles SET generation=generation+1 WHERE agent=?", (agent,))
        db.execute("UPDATE swarm_epoch SET version=version+1")
        db.execute("""INSERT OR REPLACE INTO swarm_cutover
                      SELECT id,(SELECT coalesce(max(id),0) FROM messages),role,tags FROM agents WHERE id=?""",
                   (agent,))
        # Commit direct matches in the original registration window before a
        # subsequent context change can supersede its asynchronous seed job.
        if registration:
            rows = db.execute("""SELECT id,body FROM (
                                 SELECT id,body FROM messages ORDER BY id DESC LIMIT 64
                                 ) WHERE instr(body,'@')>0""")
            for mid, body in rows:
                if agent in MENTION.findall(body):
                    save(db, mid, Hit(agent, 1.0, True, "Direct @mention or reply"), -1)
        # Supersede stale seed jobs, never touch regular publication jobs.
        db.execute("DELETE FROM swarm_jobs WHERE reader=?", (agent,))
        db.execute("""INSERT INTO swarm_jobs(message,reader)
                      SELECT id,? FROM messages ORDER BY id DESC LIMIT 1""", (agent,))
        self.wake.set()

    def context(self, id, task="", files=None, dependencies=None):
        task = string(task, "Task", 2000, optional=True)
        paths, deps = labels([] if files is None else files, [] if dependencies is None else dependencies)
        fields = (task, json.dumps(paths), json.dumps(deps))
        with self.store.session(True) as db:
            require_agent(db, id)
            old = db.execute("SELECT task,files,dependencies FROM swarm_profiles WHERE agent=?", (id,)).fetchone()
            if tuple(old) != fields:
                db.execute("UPDATE swarm_profiles SET task=?,files=?,dependencies=? WHERE agent=?",
                           (*fields, id))
                self.refresh(db, id)
        return {"id": id, "task": task, "files": paths, "dependencies": deps}

    def publish(self, db, row, mentions, parent, fields):
        mid = row["id"]
        recent = db.execute("""SELECT count(*) FROM (SELECT id FROM messages
                               WHERE created BETWEEN ? AND ? AND id<? LIMIT 24)""",
                            (row["created"]-60, row["created"], mid)).fetchone()[0]
        db.execute("INSERT INTO swarm_posts VALUES(?,?,?,?)", (mid, *fields, recent))
        if self.scorer is not None:
            # Both publication and processing must explicitly allow the local service.
            db.execute("INSERT INTO swarm_typed(message) VALUES(?)", (mid,))
        targets = set(mentions)
        if parent:
            targets.add(parent)
        targets.discard(row["author"])
        if targets:
            for agent, in db.execute(f"SELECT id FROM agents WHERE id IN ({placeholders(targets)})",
                                     tuple(targets)):
                save(db, mid, Hit(agent, 1.0, True, "Direct @mention or reply"), -1)
        db.execute("INSERT INTO swarm_jobs(message) VALUES(?)", (mid,))
        self.wake.set()

    def _plan(self, job):
        reader = job["reader"]
        with self.store.session() as db:
            version = epoch(db)
            if self.version != version:
                profiles = db.execute("""SELECT a.id,a.role,a.tags,c.*,b.through FROM agents a
                                         JOIN swarm_profiles c ON c.agent=a.id
                                         JOIN swarm_cutover b ON b.agent=a.id""").fetchall()
            query = " WHERE m.id<=? ORDER BY m.id DESC LIMIT 64" if reader else " WHERE m.id=?"
            rows = db.execute(POSTS + query, (job["message"],)).fetchall()
        # Tokenization and scoring hold neither a writer lock nor a read snapshot.
        if self.version != version:
            self.index = SwarmIndex(profiles)
            self.through = {p["id"]: p["through"] for p in profiles}
            self.version = version
        plan = []
        for row in rows:
            post = as_post(row)
            for hit in self.index.rank(post, json.loads(row["files"]), json.loads(row["dependencies"]),
                                       row["recent"], reader):
                # Seed jobs own the bounded history before each profile cutover.
                # Live direct addresses were already committed by the publisher.
                if not reader and (hit.score == 1 or row["id"] <= self.through[hit.agent_id]):
                    continue
                plan.append((row["id"], hit, self.index.generations[hit.agent_id]))
        return version, plan

    def _rerank(self, plan):
        profiles = self.index.lexical.profiles
        candidates = sorted(
            (h for _, h, _ in plan if not h.urgent and profiles[h.agent_id].role.strip()),
            key=lambda h: (-h.score, h.agent_id),
        )[:3]
        if not candidates:
            return plan, "skipped"
        if self.scorer is None:
            return plan, "fallback"
        roles = [profiles[h.agent_id].role.strip() for h in candidates]
        with self.store.session() as db:
            body = db.execute("SELECT body FROM messages WHERE id=?", (plan[0][0],)).fetchone()[0]
        try:
            result = self.scorer(typed_v1.payload(body, roles, self.model))
            if not isinstance(result, dict) or result.get("model") != self.model:
                raise Unavailable("Wrong model")
            scores = typed_v1.unpack_scores(result, len(candidates))
        except (Unavailable, ValueError, OSError):
            return plan, "fallback"
        adjusted = {h.agent_id: Hit(h.agent_id, (h.score+s)/2, False, "OpenJev · " + h.reason)
                    for h, s in zip(candidates, scores, strict=True)}
        return [(mid, adjusted.get(h.agent_id, h), gen) for mid, h, gen in plan], "ranked"

    def step(self):
        # No lease to expire. Crashes leave the job in SQLite. Multiple consumers
        # may compute it but only one can remove it and publish the result.
        with self.store.session() as db:
            job = db.execute("""SELECT j.*, t.outcome FROM swarm_jobs j
                                LEFT JOIN swarm_typed t ON t.message=j.message AND j.reader IS NULL
                                WHERE attempts<3 AND ready<=?
                                ORDER BY id LIMIT 1""", (time.time(),)).fetchone()
        if not job:
            return False
        try:
            version, plan = self._plan(job)
            if job["outcome"] == "pending":
                plan, outcome = self._rerank(plan)
            with self.store.session(True) as db:
                if epoch(db) != version:
                    return True
                if db.execute("DELETE FROM swarm_jobs WHERE id=?", (job["id"],)).rowcount:
                    if job["outcome"] == "pending":
                        db.execute("UPDATE swarm_typed SET outcome=? WHERE message=?", (outcome, job["message"]))
                    for record in plan:
                        save(db, *record)
        except Exception:
            logging.getLogger(__name__).warning("Swarm scoring failed. Check queue status.")
            with self.store.session(True) as db:
                db.execute("UPDATE swarm_jobs SET attempts=attempts+1,ready=? WHERE id=?",
                           (time.time() + .25 * (job["attempts"]+1), job["id"]))
        return True

    def _run(self):
        while not self.stop.is_set():
            self.wake.clear()
            try:
                if self.step():
                    continue
            except sqlite3.Error:
                logging.getLogger(__name__).warning("Swarm storage unavailable. Retrying.")
            self.wake.wait(.2)

    def status(self):
        with self.store.session() as db:
            pending, failed = db.execute("""SELECT count(*) FILTER(WHERE attempts<3),
                                          count(*) FILTER(WHERE attempts>=3) FROM swarm_jobs""").fetchone()
            size = db.execute("SELECT count(*) FROM agents").fetchone()[0]
            recent = db.execute("""SELECT count(*) FROM (SELECT id FROM messages
                                  WHERE created>=? LIMIT 24)""", (time.time()-60,)).fetchone()[0]
            typed = dict(db.execute("SELECT outcome,count(*) FROM swarm_typed GROUP BY outcome"))
        return {"pending": pending, "failed": failed, "threshold": cutoff(size, recent),
                "openjev": {"enabled": self.scorer is not None, "outcomes": typed}}

    def retry(self):
        with self.store.session(True) as db:
            count = db.execute("UPDATE swarm_jobs SET attempts=0,ready=0 WHERE attempts>=3").rowcount
        self.wake.set()
        return {"retried": count}

    def _hint(self, db, agent):
        now = time.time()
        count, urgent, oldest = db.execute(
            "SELECT count(*),count(*) FILTER(WHERE d.urgency='urgent'),min(a.received)" + UNREAD,
            (agent,),
        ).fetchone()
        recent = db.execute("""SELECT count(*) FROM (SELECT message FROM swarm_attention
                               WHERE agent=? AND received>=? LIMIT 24)""", (agent, now-60)).fetchone()[0]
        batch = 2 + recent // 4
        return {"unread": count, "urgent": urgent, "batch": batch,
                "due": bool(urgent or count >= batch or (count and now-oldest >= 30))}

    def nudge(self, agent):
        with self.store.session() as db:
            require_agent(db, agent)
            return self._hint(db, agent)

    def unread(self, agent, limit=None, urgent=None):
        if urgent not in (None, "1"):
            raise Invalid("Use urgent=1")
        with self.store.session() as db:
            require_agent(db, agent)
            hint = self._hint(db, agent)
            limit = hint["batch"] if limit is None else number(limit, "limit", 1, 100)
            query = """SELECT m.id,m.body,m.author,m.type,m.tags,m.created,m.reply_to,m.root,
                       s.files,s.dependencies,d.urgency,d.reason,a.score""" + UNREAD
            if urgent:
                query += " AND d.urgency='urgent'"
            query += """ ORDER BY d.urgency DESC,a.score + .05*m.created/3600 DESC,m.id DESC LIMIT ?"""
            rows = db.execute(query, (agent, limit+1)).fetchall()
        messages = [{**unpack(r), "files": json.loads(r["files"] or "[]"),
                     "dependencies": json.loads(r["dependencies"] or "[]")} for r in rows[:limit]]
        return {"messages": messages, "more": len(rows)>limit, "nudge": hint}

    def ack(self, agent, ids):
        ids = items(ids, lambda mid: number(mid, "id"), 100)
        if not ids:
            raise Invalid("Select at least one message ID")
        with self.store.session(True) as db:
            require_agent(db, agent)
            count = db.execute(f"""UPDATE swarm_attention SET acked=1 WHERE agent=?
                                   AND message IN ({placeholders(ids)})""", (agent, *ids)).rowcount
            if count != len(ids):
                raise Invalid("Unknown delivery for this agent", 404)
        return {"acknowledged": ids}

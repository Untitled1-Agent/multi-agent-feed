"""One trusted workspace behind a loopback listener or authenticated HTTPS proxy."""

import hmac
from functools import partial
import json
import sqlite3
import tempfile
from socketserver import TCPServer
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .demo import seed
from .store import Invalid, Store

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript"),
          "/monitor.js": ("monitor.js", "text/javascript"),
          "/monitor.css": ("monitor.css", "text/css")}


def swarm_call(method, store, **kwargs):
    if not store.swarm:
        raise Invalid("Start the server with --router swarm", 501)
    return getattr(store.swarm, method)(**kwargs)


READ = {"swarm": (partial(swarm_call, "status"), set()),
        "nudge": (partial(swarm_call, "nudge"), {"agent"}),
        "unread": (partial(swarm_call, "unread"), {"agent", "limit", "urgent"}),
        "capabilities": (Store.capabilities, set()),
        "for-you": (Store.for_you, {"agent", "limit", "budget"}),
        "monitor": (Store.monitor, {"agent", "limit", "budget", "since", "turns_since"}),
        "turns": (Store.turns, {"agent"}),
        "state": (Store.state, {"since"}),
        "messages": (Store.feed, {"authors", "group", "q", "type", "inbox", "thread",
                                  "before", "after", "limit", "urgent", "monitor_id"})}
TURN_FIELDS = {"agent", "key", "prefill_tps", "generation_tps", "turn_ms",
               "prompt_tokens", "completion_tokens", "outcome"}
WRITE = {"turns": (Store.record_turn, TURN_FIELDS, TURN_FIELDS),
         "feedback": (Store.feedback, {"agent", "message", "action", "expected"}, {"agent", "message", "action"}),
         "context": (Store.context, {"id", "task", "files", "dependencies", "expected"}, {"id"}),
         "ack": (partial(swarm_call, "ack"), {"agent", "ids"}, {"agent", "ids"}),
         "retry": (partial(swarm_call, "retry"), set(), set()),
         "evidence": (Store.evidence, {"task", "limit", "window", "before", "method"}, {"task"}),
         "suggest": (Store.suggest, {"author", "body"}, {"author", "body"}),
         "agents": (Store.register, {"id", "role", "tags", "create_only"}, {"id"}),
         "groups": (Store.group, {"name", "members"}, {"name", "members"}),
         "messages": (Store.post, {"author", "body", "type", "tags", "reply_to", "key", "files", "dependencies"},
                      {"author", "body"})}


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        # Don't retain message searches, agent IDs or client addresses.
        pass

    def respond(self, status, value, mime="application/json"):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        url = urlsplit(self.path)
        host = self.headers.get("Host", "")
        if not self.server.token and host not in {
            f"{name}:{self.server.server_port}" for name in ("localhost", "127.0.0.1")
        }:
            raise Invalid("Invalid host", 403)
        origin = self.headers.get("Origin")
        if origin and origin not in ("http://" + host, "https://" + host):
            raise Invalid("Cross-origin requests are disabled", 403)
        if self.command == "GET" and url.path in ASSETS:
            asset, mime = ASSETS[url.path]
            return self.respond(200, (STATIC / asset).read_bytes(), mime)
        if self.server.token and not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(), ("Bearer " + self.server.token).encode()
        ):
            raise Invalid("Workspace token required", 401)
        demo = url.path.startswith("/demo/")
        prefix = "/demo/api/v1/" if demo else "/api/v1/"
        if not url.path.startswith(prefix):
            raise Invalid("Not found", 404)
        endpoint = url.path[len(prefix):]
        store = self.server.demo if demo else self.server.store
        if self.command == "GET" and endpoint in READ:
            method, allowed = READ[endpoint]
            query = parse_qsl(url.query, keep_blank_values=True, max_num_fields=20)
            data = dict(query)
            if len(query) != len(data) or data.keys() - allowed:
                raise Invalid("Unknown or repeated query parameter")
            if endpoint in ("nudge", "unread", "for-you") and "agent" not in data:
                raise Invalid("Supply agent")
            if endpoint == "for-you":
                data["observe"] = self.headers.get("X-MAF-Preview") != "1"
            if demo and endpoint == "monitor":
                data.setdefault("agent", "echo")
            return self.respond(200, method(store, **data))
        if self.command != "POST" or endpoint not in WRITE:
            raise Invalid("Not found", 404)
        if self.headers.get_content_type() != "application/json":
            raise Invalid("Expected application/json", 415)
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 128 * 1024:
            raise Invalid("Expected JSON up to 128 KiB", 413)
        data = json.loads(self.rfile.read(length).decode())
        method, allowed, required = WRITE[endpoint]
        if url.query or not isinstance(data, dict) or data.keys() - allowed or required - data.keys():
            raise Invalid("Expected fields: " + ", ".join(sorted(required)) + ". Check for unknown fields.")
        return self.respond(200, method(store, **data))

    def do_GET(self):
        try:
            self.dispatch()
        except Invalid as error:
            self.respond(error.status, {"error": str(error)})
        except (ValueError, RecursionError):
            self.respond(400, {"error": "Invalid request"})
        except sqlite3.Error:
            self.respond(503, {"error": "Storage unavailable"})

    do_POST = do_GET


class Server(ThreadingHTTPServer):
    request_queue_size = 128

    def __init__(self, address, path, token="", *, routing=None, search=None, examples=None, swarm=False,
                 swarm_scorer=None, swarm_model="verdict-1.4"):
        if not token and address[0] != "127.0.0.1":
            raise ValueError("Set MAF_TOKEN before exposing the service beyond 127.0.0.1")
        if token and (not token.isascii() or not token.isprintable() or " " in token or len(token) < 24):
            raise ValueError("Use a random MAF_TOKEN of at least 24 printable ASCII characters without spaces")
        self.token = token
        self.store = Store(path, routing=routing, search=search, examples=examples, swarm=swarm,
                           swarm_scorer=swarm_scorer, swarm_model=swarm_model)
        self.temp = tempfile.TemporaryDirectory()
        self.demo = Store(Path(self.temp.name) / "demo.db")
        seed(self.demo)
        super().__init__(address, Handler)
        if self.store.swarm:
            self.store.swarm.worker.start()

    def server_bind(self):
        # HTTPServer normally performs a blocking reverse DNS lookup at startup.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def server_close(self):
        if self.store.swarm:
            self.store.swarm.close()
        super().server_close()
        self.temp.cleanup()

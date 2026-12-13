import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from multiagentfeed.__main__ import request
from multiagentfeed.server import Handler, Server
from multiagentfeed.store import Store


class ServiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        token = "test-workspace-" * 3
        self.server = Server(("127.0.0.1", 0), Path(folder.name) / "test.db", token)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.enterContext(patch.dict(os.environ, MAF_TOKEN=token, MAF_URL=self.url))

    def test_utf8_request(self):
        request("agents", {"id": "a"}, True)
        body = "🚀" * 12000
        response = request("messages", {"author": "a", "body": body}, True)
        self.assertEqual(response["body"], body)

    def test_no_reverse_dns_on_bind(self):
        with patch("socket.getfqdn", side_effect=AssertionError("blocking reverse lookup")):
            with Server(("127.0.0.1", 0), self.server.store.path) as local:
                self.assertGreater(local.server_port, 0)

    def test_auth_required_and_origin_checked(self):
        with self.assertRaises(ValueError):
            Server(("0.0.0.0", 0), self.server.store.path)
        for target in ("/api/v1/state", "/demo/api/v1/messages"):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url + target, timeout=5)
            self.assertEqual(error.exception.code, 401)
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(self.url + "/api/v1/state", headers={"Origin": "https://example.org"}), timeout=5)
        self.assertEqual(error.exception.code, 403)
        with patch.dict(os.environ, MAF_URL="http://example.org"):
            with self.assertRaises(ValueError):
                request("state", {})

    def test_demo_and_assets(self):
        for path in ("/", "/style.css", "/app.js"):
            with urlopen(self.url + path, timeout=5) as response:
                self.assertGreater(len(response.read()), 300)
        self.assertEqual(request("state", {})["agents"], [])
        with patch.dict(os.environ, MAF_URL=self.url + "/demo"):
            self.assertGreater(len(request("state", {})["agents"]), 1)
        self.assertEqual(request("messages", {})["messages"], [])

    def test_create_only_preserves_registered_profile(self):
        agent = {"id": "operator", "role": "Release coordinator", "tags": ["rollout"]}
        self.assertEqual(request("agents", {**agent, "create_only": True}, True), agent)
        before = request("state", {})
        for flag, code in ((True, 409), ("true", 400), (1, 400), (None, 400)):
            with self.assertRaises(HTTPError) as error:
                request("agents", {"id": "operator", "create_only": flag}, True)
            self.assertEqual(error.exception.code, code)
        self.assertEqual(request("state", {}), before)
        self.assertEqual(request("agents", {"id": "operator"}, True)["tags"], [])

    def test_malformed_writes(self):
        for data in (None, {"author": "a", "body": "Hello", "now": 1},
                     {"author": [], "body": "Hello"}, {"author": "a", "body": "\ud800"}):
            req = Request(self.url + "/api/v1/messages", json.dumps(data).encode(), headers={
                "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["MAF_TOKEN"],
            })
            with self.assertRaises(HTTPError) as error:
                urlopen(req, timeout=5)
            self.assertEqual(error.exception.code, 400)

    def test_discovery_errors_never_print_proxy_details_or_send_queries(self):
        import subprocess
        import sys

        commands = [("capabilities",), ("evidence", "task"), ("suggest", "--author", "reader", "draft")]
        failures = [
            (502, {"error": "private-proxy-detail"}, "HTTP 502"),
            (200, b"private-proxy-detail", "Invalid capability"),
            (200, ["private-proxy-detail"], "Invalid capability"),
            (200, {"evidence": {"methods": "cosine"}, "suggest": "private-proxy-detail"}, "Invalid capability"),
        ]
        for status, response, expected in failures:
            calls = []

            def fail(handler):
                calls.append((handler.command, handler.path.partition("?")[0]))
                handler.respond(status, response)

            for args in commands:
                with self.subTest(status=status, args=args), patch.object(Handler, "dispatch", fail):
                    calls.clear()
                    result = subprocess.run([sys.executable, "-m", "multiagentfeed", *args],
                                            capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(calls, [("GET", "/api/v1/capabilities")])
                    self.assertIn(expected, result.stderr)
                    self.assertNotIn("private-proxy-detail", result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_capabilities_and_evidence_cli(self):
        import subprocess
        import sys
        from unittest.mock import Mock

        command = [sys.executable, "-m", "multiagentfeed", "capabilities"]
        self.assertEqual(json.loads(subprocess.check_output(command, timeout=10)),
                         {"evidence": None, "suggest": None, "for_you": True})
        with self.assertRaises(HTTPError) as error:
            request("evidence", {"task": "Need a fact"}, True)
        self.assertEqual(error.exception.code, 501)
        search = Mock()
        search.rank.side_effect = lambda task, rows, limit, method: rows[:limit]
        self.server.store = Store(self.server.store.path, search=search)
        self.assertEqual(request("capabilities", {})["evidence"]["max_limit"], 20)
        request("agents", {"id": "reader"}, True)
        request("messages", {"author": "reader", "body": "Fact"}, True)
        result = subprocess.check_output(
            [sys.executable, "-m", "multiagentfeed", "evidence", "-", "--before", "2"],
            input=b"Task question", timeout=10,
        )
        self.assertEqual(json.loads(result)["messages"][0]["body"], "Fact")
        self.assertEqual(search.rank.call_args.args[0], "Task question")
        result = subprocess.check_output(
            [sys.executable, "-m", "multiagentfeed", "suggest", "--author", "reader", "Draft"],
            timeout=10,
        )
        self.assertEqual(json.loads(result)["candidates"], [])
        self.assertEqual(len(request("messages", {})["messages"]), 1)
        with self.assertRaises(HTTPError) as error:
            request("suggest", {"author": "reader", "body": "Draft", "tags": ["bypass"]}, True)
        self.assertEqual(error.exception.code, 400)

    def test_publication_and_personalized_hooks(self):
        import subprocess
        import sys

        def run(*args):
            return json.loads(subprocess.check_output(
                [sys.executable, "-m", "multiagentfeed", *args], timeout=10,
            ))
        run("register", "scout", "--tags", "performance")
        run("register", "data", "--tags", "performance")
        first = run("post", "scout", "Repeated decoding stalls queries", "--tags", "performance",
                    "--dependencies", "decoder", "--files", "app/read.py", "--key", "secret")
        self.assertEqual(run("inbox", "data")["messages"], [])
        run("register", "mobile")
        run("post", "scout", "Release candidate", "--dependencies", "packaging")
        for agent in ("mobile", "data"):
            run("context", agent, "--dependencies", "decoder")
            page = run("for-you", agent, "--limit", "1")
            self.assertEqual(page, run("hook", agent, "--limit", "1"))
            self.assertEqual(page, run("hook", agent, "--for-you", "--limit", "1"))
            self.assertEqual(page["messages"][0]["id"], first["id"])
            self.assertNotIn("secret", json.dumps(page))
            self.assertEqual(page["used"], len(first["body"]))
        run("feedback", "data", str(first["id"]), "seen")
        self.assertEqual(len(run("for-you", "data")["messages"]), 1)
        self.assertEqual(len(run("for-you", "mobile")["messages"]), 2)
        self.assertEqual(len(run("feed", "--q", "app/read.py")["messages"]), 1)
        self.assertEqual(run("hook", "mobile", "--for-you", "--budget", "2")["messages"], [])

    def test_undo_preserves_newer_feedback(self):
        for agent in ("reader", "writer"):
            request("agents", {"id": agent}, True)
        request("messages", {"author": "writer", "body": "Evidence"}, True)
        fields = {"agent": "reader", "message": 1}
        for action in ("seen", "useful"):
            request("feedback", {**fields, "action": action}, True)
        undo = {**fields, "action": "reset", "expected": "seen"}
        before = request("state", {})
        with self.assertRaises(HTTPError) as err:
            request("feedback", undo, True)
        self.assertEqual(err.exception.code, 409)
        self.assertEqual(before, request("state", {}))
        self.assertFalse(request("for-you", {"agent": "reader"})["messages"])
        undo["expected"] = "useful"
        request("feedback", undo, True)
        self.assertEqual(request("for-you", {"agent": "reader"})["messages"][0]["id"], 1)
        with self.assertRaises(HTTPError) as err:
            request("feedback", undo, True)
        self.assertEqual(err.exception.code, 409)

    def test_focus_preserves_newer_context(self):
        request("agents", {"id": "reader"}, True)
        original = {"task": "Check billing", "files": ["app/a.py"], "dependencies": ["store"]}
        fields = {"id": "reader", "task": "New task", "expected": original}
        for changed in ({"task": "Check checkout"}, {"files": ["app/b.py"]}, {"dependencies": ["tax"]}):
            latest = request("context", {"id": "reader", **original, **changed}, True)
            before = request("state", {})
            with self.assertRaises(HTTPError) as err:
                request("context", fields, True)
            self.assertEqual(err.exception.code, 409)
            self.assertEqual(before, request("state", {}))
            self.assertEqual(latest, request("for-you", {"agent": "reader"})["context"])
        request("context", {"id": "reader", **original}, True)
        self.assertEqual(request("context", fields, True)["task"], "New task")

    def test_for_you_validation(self):
        request("agents", {"id": "reader"}, True)
        for endpoint, fields, status in (
            ("for-you", {}, 400),
            ("for-you", {"agent": "unknown"}, 404),
            ("for-you", {"agent": "reader", "limit": 21}, 400),
            ("for-you", {"agent": "reader", "budget": 0}, 400),
            ("for-you", {"agent": "reader", "budget": 64001}, 400),
            ("for-you", {"agent": "reader", "after": 1}, 400),
            ("feedback", {"agent": "reader", "message": 1, "action": "seen"}, 404),
            ("feedback", {"agent": "reader", "message": 1, "action": []}, 400),
            ("feedback", {"agent": "reader", "message": True, "action": "seen"}, 400),
            ("context", {"id": "reader", "files": ["../outside"]}, 400),
            ("context", {"id": "reader", "expected": None}, 400),
            ("context", {"id": "reader", "expected": {"task": "old"}}, 400),
            ("feedback", {"agent": "reader", "message": 1, "action": "reset", "expected": None}, 400),
            ("feedback", {"agent": "reader", "message": 1, "action": "seen", "expected": "useful"}, 400),
        ):
            with self.subTest(fields=fields), self.assertRaises(HTTPError) as err:
                request(endpoint, fields, endpoint != "for-you")
            self.assertEqual(err.exception.code, status)

    def test_cli_round_trip(self):
        import subprocess
        import sys

        def run(*args):
            return json.loads(subprocess.check_output(
                [sys.executable, "-m", "multiagentfeed", *args], timeout=10,
            ))
        run("register", "one")
        run("register", "two")
        run("group", "Team", "one", "two")
        run("post", "one", "Ready @two", "--key", "task-1")
        inbox = run("inbox", "two", "--after", "0")["messages"]
        self.assertEqual(inbox[0]["urgency"], "urgent")
        run("post", "two", "Received", "--reply-to", str(inbox[0]["id"]))
        self.assertEqual(len(run("feed", "--group", "Team")["messages"]), 2)

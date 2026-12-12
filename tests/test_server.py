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
from multiagentfeed.server import Server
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

    def test_malformed_writes(self):
        for data in (None, {"author": "a", "body": "Hello", "now": 1},
                     {"author": [], "body": "Hello"}, {"author": "a", "body": "\ud800"}):
            req = Request(self.url + "/api/v1/messages", json.dumps(data).encode(), headers={
                "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["MAF_TOKEN"],
            })
            with self.assertRaises(HTTPError) as error:
                urlopen(req, timeout=5)
            self.assertEqual(error.exception.code, 400)

    def test_capabilities_and_evidence_cli(self):
        import subprocess
        import sys
        from unittest.mock import Mock

        self.assertIsNone(request("capabilities", {})["evidence"])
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

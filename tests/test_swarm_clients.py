"""Loopback HTTP, CLI event stream and real stdio adapters in opt-in swarm mode."""

import importlib.util
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from multiagentfeed.client import request
from multiagentfeed.hooks import batches, snapshot
from multiagentfeed.server import Handler, Server


class ClientTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        token = "test-workspace-" * 3
        self.server = self.enterContext(Server(("127.0.0.1", 0), Path(temp) / "feed.db",
                                               token, swarm=True))
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.enterContext(patch.dict(os.environ, MAF_TOKEN=token, MAF_URL=self.url))

    @staticmethod
    def cli(*args, data=None):
        output = subprocess.check_output([sys.executable, "-m", "multiagentfeed", *args],
                                         input=data, timeout=10)
        return json.loads(output)

    def test_event_stream_and_poll_hooks(self):
        for agent in ("buyer", "writer"):
            self.cli("register", agent)
        self.assertTrue(self.cli("capabilities")["swarm"])
        self.assertFalse(self.cli("hook", "buyer")["messages"])
        snapshots = [dict(task="Review checkout", files=[f"src/{name}.py"], dependencies=["store"])
                     for name in ("early", "latest", "latest")]
        events = "".join(json.dumps(s)+"\n" for s in snapshots)
        self.assertEqual(self.cli("events", "buyer", data=events.encode()), {"updated": True})
        reader = self.cli("state")["agents"][0]
        self.assertEqual(reader["files"], ["src/latest.py"])
        self.cli("post", "writer", "Check pricing", "--files", "src/latest.py", "--key", "one")
        self.cli("post", "writer", "Question for @buyer", "--key", "two")
        self.assertTrue(self.cli("nudge", "buyer")["due"])
        self.assertEqual([m["id"] for m in self.cli("hook", "buyer", "--urgent", "--wait", "1")
                          ["messages"]], [2])
        for _ in range(100):
            if not request("swarm", {})["pending"]:
                break
            time.sleep(.02)
        self.assertEqual(self.cli("swarm")["failed"], 0)
        self.assertEqual([m["id"] for m in self.cli("unread", "buyer")["messages"]], [2, 1])
        self.assertEqual(self.cli("ack", "buyer", "1", "2")["acknowledged"], [1, 2])
        self.assertEqual(self.cli("unread", "buyer")["messages"], [])
        self.assertEqual(self.cli("retry"), {"retried": 0})

    def test_turn_digest_opens_without_waiting_for_nudge_or_acknowledging(self):
        for agent in ("reader", "writer"):
            request("agents", {"id": agent}, True)
        request("context", {"id": "reader", "files": ["src/orders.py"]}, True)
        def post(body):
            request("messages", {"author": "writer", "body": body, "files": ["src/orders.py"]}, True)
            for _ in range(100):
                if not request("swarm", {})["pending"]:
                    return
                time.sleep(.02)
            self.fail("Queue did not drain")
        post("first update")
        self.assertFalse(self.cli("hook", "reader")["messages"])
        digest = self.cli("hook", "reader", "--digest")
        self.assertEqual([m["id"] for m in digest["messages"]], [1])
        self.assertEqual(digest, self.cli("hook", "reader", "--digest"))
        for i in range(4):
            post(f"update {i}")
        self.assertEqual(len(self.cli("hook", "reader", "--digest")["messages"]), 4)
        self.assertEqual(self.cli("nudge", "reader")["unread"], 5)
        self.cli("ack", "reader", "1")
        self.assertEqual(self.cli("nudge", "reader")["unread"], 4)

    def test_bounded_coalescing_and_no_file_contents(self):
        events = queue.Queue()
        for i in range(10):
            events.put(json.dumps(dict(task=str(i), files=[], dependencies=[])))
        events.put(None)
        ticks = iter(i*.3 for i in range(100))
        self.assertEqual([e["task"] for e in batches(events, lambda: next(ticks))], ["3", "7", "9"])
        for extra in ({"content": "private"}, {"files": ["../other"]}):
            with self.assertRaises(ValueError):
                snapshot(json.dumps({"task": "", "files": [], "dependencies": [], **extra}))

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "Install the mcp extra for adapter tests")
    async def test_hint_transport_failure_preserves_successful_write(self):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters

        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "multiagentfeed", "mcp", "writer", "--swarm"],
                                       env={k: os.getenv(k, "") for k in ("PYTHONPATH", "MAF_URL", "MAF_TOKEN")})
        self.server.store.register("writer")
        dispatch = Handler.dispatch
        posts = []

        def intercept(handler):
            if handler.path.startswith("/api/v1/nudge?"):
                if len(posts) == 1:
                    handler.send_response(200)
                    handler.send_header("Content-Length", "200")
                    handler.end_headers()
                    handler.wfile.write(b"private incomplete response")
                    handler.close_connection = True
                    return
                return handler.respond(200, b"[" * 2000 + b"0" + b"]" * 2000)
            if handler.command == "POST":
                posts.append(handler.path)
            return dispatch(handler)

        with patch.object(Handler, "dispatch", intercept):
            async with Client(params, read_timeout_seconds=15) as client:
                for i in (1, 2):
                    result = await client.call_tool("post_message", {"body": "Ready", "key": str(i)})
                    self.assertFalse(result.is_error, result.content)
                    self.assertEqual(result.structured_content["id"], i)
                    self.assertEqual(result.structured_content["nudge"], {"unavailable": True})
                    self.assertNotIn("private", str(result.content))
                    self.assertEqual(posts, ["/api/v1/messages"] * i)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "Install the mcp extra for adapter tests")
    async def test_piggybacked_nudges_and_bound_identity(self):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters

        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "multiagentfeed", "mcp", "reader", "--swarm"],
                                       env={k: os.getenv(k, "") for k in ("PYTHONPATH", "MAF_URL", "MAF_TOKEN")})
        async with Client(params, read_timeout_seconds=15) as client:
            tools = {t.name for t in (await client.list_tools()).tools}
            self.assertTrue({"read_unread", "acknowledge", "update_context"} <= tools)
            self.assertNotIn("read_inbox", tools)

            async def tool(name, **args):
                result = await client.call_tool(name, args)
                self.assertFalse(result.is_error, result.content)
                return result.structured_content

            await tool("register_agent", role="Reader", tags=[])
            context = await tool("update_context", task="Review orders", files=["orders.py"], dependencies=[])
            self.assertFalse(context["nudge"]["due"])
            request("agents", {"id": "sender"}, True)
            request("messages", {"author": "sender", "body": "Hello @reader"}, True)
            state = await tool("list_agents")
            self.assertEqual(state["nudge"]["urgent"], 1)
            item = (await tool("read_unread", urgent_only=True))["messages"][0]
            self.assertEqual((await tool("acknowledge", ids=[item["id"]]))["nudge"]["unread"], 0)

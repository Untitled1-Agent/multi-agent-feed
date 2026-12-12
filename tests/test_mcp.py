"""Real MCP SDK clients, stdio subprocesses and authenticated loopback HTTP."""

import importlib.util
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from multiagentfeed.server import Server


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Install the mcp extra for adapter tests")
class BridgeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        token = "test-workspace-" * 3
        self.token_file = Path(folder.name) / "token"
        self.token_file.write_text(token + "\n")
        server = Server(("127.0.0.1", 0), Path(folder.name) / "test.db", token)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.server = server
        self.url = f"http://127.0.0.1:{server.server_port}"

    def client(self, agent, token_file=True, evidence=False):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters

        args = ["-m", "multiagentfeed", "mcp", agent, "--url", self.url]
        if evidence:
            args += ["--evidence", "--suggest"]
        if token_file:
            args += ["--token-file", str(self.token_file)]
        params = StdioServerParameters(
            command=sys.executable, args=args, env={"PYTHONPATH": os.getenv("PYTHONPATH", "")},
        )
        return Client(params, read_timeout_seconds=15)

    async def invoke(self, client, tool, **args):
        result = await client.call_tool(tool, args)
        self.assertFalse(result.is_error, result.content)
        return result.structured_content

    async def test_independent_agents_and_checkpoint(self):
        async with self.client("scout") as sender, self.client("builder") as reader:
            tools = await sender.list_tools()
            self.assertEqual({tool.name for tool in tools.tools}, {
                "list_agents", "register_agent", "post_message", "read_inbox", "search_messages",
                "read_for_you", "record_feedback", "update_context",
            })
            for client in (sender, reader):
                await self.invoke(client, "register_agent", role="Developer", tags=["api"])
            self.assertEqual((await self.invoke(reader, "list_agents"))["self"], "builder")
            payload = dict(body="@builder ready", key="start", tags=["api"])
            post = await self.invoke(sender, "post_message", **payload)
            self.assertEqual(await self.invoke(sender, "post_message", **payload), post)
            await self.invoke(sender, "post_message", body="Follow-up @builder", key="next")
            batch = await self.invoke(reader, "read_inbox", limit=1)
            self.assertTrue(batch["more"])
            self.assertEqual(batch["messages"][0]["urgency"], "urgent")
            checkpoint = batch["next_after"]
            self.assertEqual(checkpoint, post["id"])
            await self.invoke(reader, "post_message", body="OK", key="ack", reply_to=post["id"])
            reply = await self.invoke(sender, "read_inbox", urgent_only=True)
            self.assertEqual(reply["messages"][0]["author"], "builder")
            thread = await self.invoke(sender, "search_messages", thread=post["id"])
            self.assertEqual(len(thread["messages"]), 2)

        async with self.client("builder") as restarted:
            page = await self.invoke(restarted, "read_inbox", after=checkpoint)
            self.assertEqual([m["body"] for m in page["messages"]], ["Follow-up @builder"])
            empty = await self.invoke(restarted, "read_inbox", after=page["next_after"])
            self.assertEqual(empty, {"messages": [], "more": False, "next_after": page["next_after"]})

    async def test_personalized_feed_binds_context_and_actions_to_adapter(self):
        async with self.client("scout") as writer, self.client("ops") as reader:
            for client in (writer, reader):
                await self.invoke(client, "register_agent", role="Developer", tags=[])
            post = await self.invoke(writer, "post_message", body="A cache miss increases latency",
                                     dependencies=["cache"], key="cache-17", type="discovery")
            await self.invoke(writer, "post_message", body="A new report", key="notes-1")
            await self.invoke(reader, "update_context", task="Profile latency", files=[], dependencies=["cache"])
            page = await self.invoke(reader, "read_for_you", limit=1)
            self.assertEqual(page["agent"], "ops")
            self.assertEqual(page["messages"][0]["id"], post["id"])
            self.assertFalse((await self.invoke(reader, "read_inbox"))["messages"])
            event = await self.invoke(reader, "record_feedback", message=post["id"], action="useful")
            self.assertEqual(event["agent"], "ops")
            self.assertEqual(len((await self.invoke(reader, "read_for_you"))["messages"]), 1)
            self.assertEqual(len((await self.invoke(reader, "search_messages"))["messages"]), 2)

    async def test_opt_in_evidence_tool(self):
        from unittest.mock import Mock
        from multiagentfeed.store import Store

        search = Mock()
        search.rank.side_effect = lambda task, rows, limit, method: rows[:limit]
        self.server.store = Store(self.server.store.path, search=search)
        async with self.client("reader", evidence=True) as client:
            tools = await client.list_tools()
            self.assertIn("find_evidence", {t.name for t in tools.tools})
            self.assertIn("suggest_recipients", {t.name for t in tools.tools})
            await self.invoke(client, "register_agent", role="Reader", tags=[])
            await self.invoke(client, "post_message", body="First fact", key="one")
            result = await self.invoke(client, "find_evidence", task="Resolve this", limit=1)
            self.assertEqual(result["messages"][0]["body"], "First fact")
            self.assertEqual(search.rank.call_args.args[0], "Resolve this")
            # Verify adapter identity on a read-only request with no eligible roles.
            await self.invoke(client, "register_agent", role="", tags=[])
            preview = await self.invoke(client, "suggest_recipients", body="A draft")
            self.assertEqual(preview["candidates"], [])
            self.assertEqual(len(self.server.store.feed()["messages"]), 1)

    def test_sanitized_mcp_discovery_errors(self):
        import subprocess
        from unittest.mock import patch
        from multiagentfeed.server import Handler

        for status, response, expected in [
            (502, {"error": "private-proxy-detail"}, "HTTP 502"),
            (200, {"evidence": "private-proxy-detail", "suggest": None}, "Invalid capability"),
        ]:
            with self.subTest(status=status), patch.object(
                Handler, "dispatch", lambda handler: handler.respond(status, response)
            ):
                result = subprocess.run(
                    [sys.executable, "-m", "multiagentfeed", "mcp", "reader", "--url", self.url,
                     "--evidence", "--suggest"], capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("private-proxy-detail", result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    async def test_token_required(self):
        async with self.client("other", token_file=False) as client:
            error = await client.call_tool("list_agents", {})
            self.assertTrue(error.is_error)
            self.assertIn("401", error.content[0].text)

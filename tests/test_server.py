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

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multiagentfeed import bge


class FetchTest(unittest.TestCase):
    @patch("multiagentfeed.bge.build_opener")
    def test_explicit_download_checks_bytes_and_preserves_existing_files(self, opener):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        digest = hashlib.sha256(b"example").hexdigest()
        self.enterContext(patch.object(bge, "FILES", {"onnx/model.onnx": digest}))
        peer = opener.return_value
        peer.open.side_effect = [io.BytesIO(b"wrong"), io.BytesIO(b"example")]
        path = root / "onnx/model.onnx"
        with self.assertRaises(ValueError):
            bge.fetch(root)
        self.assertFalse(path.exists())
        bge.fetch(root)
        self.assertEqual(path.read_bytes(), b"example")
        bge.fetch(root)
        path.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            bge.fetch(root)
        self.assertEqual(path.read_bytes(), b"existing")
        self.assertEqual(peer.open.call_count, 2)
        self.assertEqual(peer.open.call_args.args[0],
                         f"https://huggingface.co/{bge.MODEL}/resolve/{bge.REVISION}/onnx/model.onnx")

    def test_unrelated_redirect_is_rejected(self):
        for url in ("http://huggingface.co/file", "https://example.org/file"):
            with self.assertRaises(ValueError):
                bge.ModelRedirect().redirect_request(None, None, 302, "", {}, url)

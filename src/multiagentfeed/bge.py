"""Explicit, digest-pinned download for the optional local embedding encoder."""

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
FILES = {
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "onnx/model.onnx": "828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35",
}


class ModelRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        host = url.hostname or ""
        if url.scheme != "https" or not (
            host == "huggingface.co" or host.endswith((".huggingface.co", ".hf.co"))
        ):
            raise ValueError("Unexpected model download redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verify(path, expected):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected BGE digest for {path.name}. Use an empty model directory.")


def fetch(directory):
    """Reuse verified files. Publish only verified downloads, without replacing user files."""
    root = Path(directory)
    opener = build_opener(ModelRedirect)
    for name, digest in FILES.items():
        path = root / name
        if path.exists():
            verify(path, digest)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
        with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
            staging = Path(scratch) / path.name
            with opener.open(url, timeout=60) as response, staging.open("xb") as target:
                while chunk := response.read(1024 * 1024):
                    target.write(chunk)
                    if target.tell() > 150_000_000:
                        raise ValueError(f"Unexpected download size for {name}")
            verify(staging, digest)
            os.link(staging, path)

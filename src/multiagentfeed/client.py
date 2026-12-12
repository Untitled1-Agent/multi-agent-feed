"""Shared HTTP transport for the CLI and optional MCP adapter."""

import json
import os
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(endpoint, params, write=False):
    base = os.getenv("MAF_URL", "http://127.0.0.1:8765").rstrip("/")
    url = urlsplit(base)
    if not url.hostname or url.username or url.query or url.fragment or not (
        url.scheme == "https" or (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"))
    ):
        raise ValueError("MAF_URL must be HTTPS or HTTP on localhost/127.0.0.1")
    address = f"{base}/api/v1/{endpoint}"
    headers = {"Content-Type": "application/json"}
    if token := os.getenv("MAF_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    data = None
    if write:
        data = json.dumps(params, ensure_ascii=False).encode()
    else:
        address += "?" + urlencode(params)
    with build_opener(NoRedirect).open(Request(address, data, headers), timeout=15) as result:
        return json.load(result)

"""Shared HTTP transport for the CLI and optional MCP adapter."""

import json
import os
from http.client import HTTPException
from urllib.error import HTTPError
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


def discover():
    """Never include proxy bodies, credentials or URLs in discovery failures."""
    try:
        data = request("capabilities", {})
    except HTTPError as error:
        error.close()
        raise ValueError(f"Capability discovery failed (HTTP {error.code})") from None
    except (HTTPException, OSError):
        raise ValueError("Capability discovery failed. Check the workspace connection.") from None
    except (ValueError, RecursionError):
        raise ValueError("Invalid capability response or workspace URL") from None

    invalid = ValueError("Invalid capability response from workspace")
    if not isinstance(data, dict) or not {"evidence", "suggest"} <= data.keys():
        raise invalid
    for name in ("evidence", "suggest"):
        item = data[name]
        if item is None:
            continue
        if not isinstance(item, dict) or not isinstance(item.get("model"), str) or not item["model"]:
            raise invalid
        limits = ("max_window", "max_limit") if name == "evidence" else ("limit", "max_profiles")
        if any(type(item.get(k)) is not int or item[k] < 1 for k in limits):
            raise invalid
    if data["evidence"] is not None:
        methods = data["evidence"].get("methods")
        if not isinstance(methods, list) or not methods or not all(isinstance(m, str) and m for m in methods):
            raise invalid
    if data["suggest"] is not None and data["suggest"].get("mode") not in ("roles", "examples"):
        raise invalid
    return data

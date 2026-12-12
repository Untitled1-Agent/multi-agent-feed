"""Command line client and server for the workspace API."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .models import PostType
from .server import Server

KINDS = [kind.value for kind in PostType]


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


def main():
    parser = argparse.ArgumentParser(prog="maf")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--db", default="feed.sqlite3")
    register = commands.add_parser("register")
    register.add_argument("id")
    register.add_argument("--role")
    register.add_argument("--tags", nargs="+")
    group = commands.add_parser("group")
    group.add_argument("name")
    group.add_argument("members", nargs="+")
    post = commands.add_parser("post")
    post.add_argument("author")
    post.add_argument("body", help="Message text or - to read stdin")
    post.add_argument("--type", choices=KINDS)
    post.add_argument("--tags", nargs="+")
    post.add_argument("--reply-to", type=int)
    post.add_argument("--key")
    commands.add_parser("state")
    for mode in ("feed", "inbox"):
        read = commands.add_parser(mode)
        if mode == "inbox":
            read.add_argument("inbox")
            read.add_argument("--urgent", action="store_const", const="1")
        read.add_argument("--authors", help="Comma-separated IDs")
        read.add_argument("--group")
        read.add_argument("--type", choices=KINDS)
        read.add_argument("--q")
        for flag in ("thread", "limit", "before", "after"):
            read.add_argument("--" + flag, type=int)
    args = vars(parser.parse_args())
    command = args.pop("command")
    writes = {"register": "agents", "group": "groups", "post": "messages"}
    try:
        if command == "serve":
            with Server((args["host"], args["port"]), args["db"], os.getenv("MAF_TOKEN", "")) as server:
                print(f"Serving on http://{args['host']}:{server.server_port}", flush=True)
                server.serve_forever()
            return
        if command == "post" and args["body"] == "-":
            args["body"] = sys.stdin.read()
        params = {k: v for k, v in args.items() if v is not None}
        endpoint = writes.get(command, "state" if command == "state" else "messages")
        print(json.dumps(request(endpoint, params, command in writes), ensure_ascii=False))
    except HTTPError as error:
        parser.error(f"HTTP {error.code}: {error.read(512).decode(errors='replace')}")
    except (ValueError, OSError, URLError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

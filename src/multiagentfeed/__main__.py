"""Command line client and server for the workspace API."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError

from .client import discover, request
from .evidence import METHODS
from .models import PostType
from .server import Server

KINDS = [kind.value for kind in PostType]


def main():
    parser = argparse.ArgumentParser(prog="maf")
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("fetch-bge", help="Download and verify the optional embedding model")
    download.add_argument("directory")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--db", default="feed.sqlite3")
    serve.add_argument("--bge-dir", help="Enable evidence search and recipient previews with verified local files")
    serve.add_argument("--examples", help="Private JSON example bank for recipient previews")
    serve.add_argument("--router", choices=("feed", "legacy", "hybrid", "openjev", "swarm"), default="feed",
                       help="Default feed ranks at read time. Other modes also materialize inferred inboxes.")
    serve.add_argument("--swarm-openjev", action="store_true",
                       help="Explicitly send selected posts and role/task text to loopback OpenJev for reranking")
    serve.add_argument("--openjev-port", type=int, default=8787, help="Local System One port")
    serve.add_argument("--openjev-model", default="verdict-1.4", help="Local System One model alias")
    mcp = commands.add_parser("mcp", help="Run an optional MCP stdio adapter for one agent")
    mcp.add_argument("agent")
    mcp.add_argument("--evidence", action="store_true", help="Discover and enable evidence search")
    mcp.add_argument("--suggest", action="store_true", help="Discover and enable recipient previews")
    mcp.add_argument("--swarm", action="store_true", help="Enable prioritized unread and ack tools")
    mcp.add_argument("--url", help="Override MAF_URL for this connection")
    mcp.add_argument("--token-file", help="Read the workspace token from a private file")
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
    context = commands.add_parser("context", help="Replace the active task, files and dependencies")
    context.add_argument("id")
    context.add_argument("--task", default="")
    for command in (context, post):
        command.add_argument("--files", nargs="+")
        command.add_argument("--dependencies", nargs="+")
    personalized = commands.add_parser("for-you", help="Read a personalized selection of public posts")
    personalized.add_argument("agent")
    personalized.add_argument("--limit", type=int)
    personalized.add_argument("--budget", type=int, help="Maximum total body characters, default 4000")
    feedback = commands.add_parser("feedback", help="Record reader feedback on a public post")
    feedback.add_argument("agent")
    feedback.add_argument("message", type=int)
    feedback.add_argument("action", choices=("seen", "useful", "dismiss", "reset"))
    for mode in ("nudge", "unread", "ack", "events", "hook"):
        cmd = commands.add_parser(mode)
        cmd.add_argument("agent")
        if mode in ("unread", "hook"):
            cmd.add_argument("--limit", type=int)
            cmd.add_argument("--urgent", action="store_const", const="1")
        if mode == "ack":
            cmd.add_argument("ids", nargs="+", type=int)
        if mode == "hook":
            cmd.add_argument("--wait", type=int, default=0, help="Poll up to 300 seconds")
            cmd.add_argument("--for-you", action="store_true", help="Fetch the personalized page for this turn")
            cmd.add_argument("--budget", type=int, help="Maximum body characters for --for-you")
            cmd.add_argument("--digest", action="store_true",
                             help="Always fetch the top four unread items for this turn without acknowledging")
    commands.add_parser("swarm", help="Inspect queue status")
    commands.add_parser("retry", help="Requeue failed swarm scoring jobs")
    commands.add_parser("state")
    commands.add_parser("capabilities")
    preview = commands.add_parser("suggest", help="Preview up to three recipients without posting")
    preview.add_argument("body", help="Draft message text, or - to read stdin")
    preview.add_argument("--author", required=True, help="Registered author to exclude")
    evidence = commands.add_parser("evidence", help="Rank recent messages for a specific task")
    evidence.add_argument("task", help="Task question, or - to read stdin")
    evidence.add_argument("--method", choices=METHODS, default="cosine")
    for flag in ("before", "window", "limit"):
        evidence.add_argument("--" + flag, type=int)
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
    writes.update({cmd: cmd for cmd in ("context", "ack", "retry", "feedback")})
    try:
        if command == "events":
            from .hooks import events
            return events(**args)
        if command == "hook":
            from .hooks import poll
            if not 0 <= args["wait"] <= 300:
                raise ValueError("--wait must be between 0 and 300 seconds")
            print(json.dumps(poll(**args), ensure_ascii=False))
            return
        if command == "fetch-bge":
            from .bge import MODEL, REVISION, fetch
            fetch(args["directory"])
            print(f"Verified {MODEL} at {REVISION}")
            return
        if command == "mcp":
            from .bridge import run
            return run(**args)
        if command == "serve":
            from .routing import OpenJev, routing_factory
            from .evidence import EvidenceSearch, load_encoder
            search = EvidenceSearch(load_encoder(args["bge_dir"])) if args["bge_dir"] is not None else None
            swarm = args["router"] == "swarm"
            scorer = None
            if args["swarm_openjev"]:
                if not swarm or not args["openjev_model"].strip():
                    raise ValueError("--swarm-openjev requires --router swarm and a model alias")
                scorer = OpenJev(args["openjev_port"])
            routing = None if swarm or args["router"] == "feed" else routing_factory(
                args["router"], args["openjev_port"], args["openjev_model"])
            if routing:
                print(f"Experimental router {args['router']} may miss relevant messages.",
                      file=sys.stderr)
            with Server((args["host"], args["port"]), args["db"],
                        os.getenv("MAF_TOKEN", ""), routing=routing, search=search,
                        examples=args["examples"], swarm=swarm, swarm_scorer=scorer,
                        swarm_model=args["openjev_model"], legacy=args["router"] == "legacy") as server:
                print(f"Serving on http://{args['host']}:{server.server_port}", flush=True)
                server.serve_forever()
            return
        if command == "capabilities":
            print(json.dumps(discover(), ensure_ascii=False))
            return
        if command == "evidence":
            if args["method"] not in (discover().get("evidence") or {}).get("methods", []):
                raise ValueError("Requested evidence method unavailable. Start the server with --bge-dir.")
            if args["task"] == "-":
                args["task"] = sys.stdin.read()
            writes["evidence"] = "evidence"
        if command == "suggest":
            if not discover().get("suggest"):
                raise ValueError("Recipient previews are disabled. Start the server with --bge-dir.")
            writes["suggest"] = "suggest"
        if command in ("post", "suggest") and args["body"] == "-":
            args["body"] = sys.stdin.read()
        params = {k: v for k, v in args.items() if v is not None}
        endpoint = writes.get(command, "messages" if command in ("inbox", "feed") else command)
        print(json.dumps(request(endpoint, params, command in writes), ensure_ascii=False))
    except HTTPError as error:
        parser.error(f"HTTP {error.code}: {error.read(512).decode(errors='replace')}")
    except (ValueError, OSError, URLError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

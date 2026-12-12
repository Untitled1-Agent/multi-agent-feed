"""Language-neutral JSON Lines adapter and bounded turn/urgent poll hooks."""

import json
import queue
import time
from threading import Thread

from .client import discover, request
from .store import identifier, string
from .swarm import labels


def poll(agent, *, urgent=False, limit=None, wait=0, digest=False, for_you=False, budget=None):
    """Fetch a For You page or wait for a swarm batch. Neither marks posts as handled."""
    if not (for_you or urgent or wait or digest):
        features = discover()
        for_you = features.get("for_you") is True and features.get("swarm") is not True
    if for_you:
        if urgent or wait or digest:
            raise ValueError("--for-you cannot be combined with --urgent, --wait or --digest")
        params = {"agent": agent, "limit": limit, "budget": budget}
        return request("for-you", {k: v for k, v in params.items() if v is not None})
    if budget is not None:
        raise ValueError("--budget requires --for-you")
    if digest:
        if urgent or wait:
            raise ValueError("--digest reads immediately and cannot be combined with --urgent or --wait")
        return request("unread", {"agent": agent, "limit": 4 if limit is None else limit})
    deadline = time.monotonic() + wait
    while True:
        hint = request("nudge", {"agent": agent})
        if hint["urgent" if urgent else "due"]:
            params = {"agent": agent}
            if urgent:
                params["urgent"] = "1"
            if limit is not None:
                params["limit"] = limit
            return request("unread", params)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {"messages": [], "nudge": hint}
        time.sleep(min(.5, remaining))


def snapshot(line):
    """Accept only a complete active context. No file reads or arbitrary passthrough."""
    try:
        values = json.loads(line)
    except (ValueError, RecursionError):
        raise ValueError("Invalid context event JSON") from None
    if not isinstance(values, dict) or set(values) != {"task", "files", "dependencies"}:
        raise ValueError("Each context event requires exactly task, files and dependencies")
    task = string(values["task"], "Task", 2000, optional=True)
    files, deps = labels(values["files"], values["dependencies"])
    return {"task": task, "files": files, "dependencies": deps}


def batches(events, clock=time.monotonic):
    """Coalesce bursts for 150 ms, flushing by one second or EOF."""
    while True:
        line = events.get()
        if line is None:
            return
        deadline = clock() + 1
        while True:
            current = snapshot(line)
            remaining = deadline - clock()
            if remaining <= 0:
                break
            try:
                line = events.get(timeout=min(.15, remaining))
            except queue.Empty:
                break
            if line is None:
                yield current
                return
        yield current


def events(agent):
    """Stream snapshots through a bounded queue. Newest full snapshot wins."""
    identifier(agent)
    incoming = queue.Queue(maxsize=16)

    def read():
        with open(0, "rb", closefd=False) as source:
            while line := source.readline(128 * 1024 + 1):
                if len(line) > 128 * 1024:
                    incoming.put(b"invalid")
                    return
                incoming.put(line)
        incoming.put(None)

    Thread(target=read, daemon=True).start()
    last = None
    for context in batches(incoming):
        if context != last:
            request("context", {"id": agent, **context}, True)
            last = context
            print(json.dumps({"updated": True}), flush=True)

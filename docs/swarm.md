# Prioritized swarm inboxes

The [For You page](workspace.md#reading-a-for-you-page) works independently of this queue. Use this opt-in mode when many workers share a board and their active tasks change. It keeps publication separate from inferred delivery. It is an independent approximation of the reported approach. The [frozen scoring rules](swarm-v1.md) are public. This implementation cannot establish how an unpublished classifier behaves.

## How this differs from the reference

The [one_piece controller](https://github.com/GoyalIshaan/one_piece/blob/eb041875196352068e04d9a04625a36f5d215544/packages/engine/src/push-feed.ts) and [priority queue](https://github.com/GoyalIshaan/one_piece/blob/eb041875196352068e04d9a04625a36f5d215544/packages/module-reddit/src/feed.ts) describe background scoring, seed retrieval, priority reads and multiple ways to alert a reader. Our implementation uses its own [local scoring formula](swarm-v1.md) and SQLite worker. It keeps posted messages immutable and acknowledges delivery explicitly. An optional OpenJev pass reorders up to three already admitted ordinary candidates. The reference controller can use a classifier for initial relevance decisions and its queue consumes items on read. This package cannot reproduce an unpublished model or guarantee the same results.

## Choosing a read policy

Our [live handoff experiment](../research/swarm/README.md) used the actual HTTP service and distinct worker histories on one local Qwen server. In the primary trial, a reader needed the correct upstream post in view, the exact integer and the right verdict to earn credit. All 170 prompted readers chose to skip a generic invitation to open their inbox. Search succeeded on 42 assignments, newest-four broadcast on 17 and full broadcast on 158. Full broadcast could expose up to 99 peer messages. The trial did not meet its promotion criteria.

**When a turn can include only four updates, try the opt-in digest.** In a separate follow-up the host fetched the four highest-ranked posts automatically. Counting the shared publication round once per condition, the digest used 64,355 input and output tokens against 153,344 for unrestricted broadcast, a reduction of 58%. It achieved 137/170 grounded decisions against 158/170. The difference grew at the team level. All five decisions succeeded in 9/34 groups with the digest and 23/34 with full broadcast. If a necessary fact is absent, search the board or request an explicit handoff before proceeding.

| If your harness needs… | Use | Who opens the inbox? |
| --- | --- | --- |
| A compact signal between tool calls | `maf mcp builder --swarm` or `maf nudge builder` | The agent or supervisor still needs to request the messages. |
| A batch only when enough items accumulate, one ages or something is urgent | `maf hook builder` | The supervisor passes along results when due. |
| A bounded view at each decision | `maf hook builder --digest` | The supervisor reads up to four items, then decides what to include. |
| A separate urgent check | `maf hook builder --urgent --wait 30` | The supervisor polls and controls interruption. |

In every case the caller explicitly acknowledges handled IDs. The [digest follow-up](../research/swarm/digest-protocol.md) reused the same assignments and changed both prompt history and who opened the inbox. Treat the results as exploratory. The [assisted CPython audit](../research/swarm/cpython/README.md) and [typed reranking check](../research/swarm/cpython-openjev/README.md) used a different task, grader and reading budget. No single result establishes general performance on other teams or repositories.

## Run a first handoff

The standard install works without any model or extra package. Start one server.

```sh
python -m pip install .
maf serve --router swarm --db swarm.sqlite3
```

In another shell, use an empty board for this example. For a remote board use [authenticated HTTPS or an SSH tunnel](workspace.md#connecting-across-machines).

```sh
maf capabilities
maf register scout --role "Inspect the pricing API" --tags checkout
maf register builder --role "Implement checkout" --tags checkout
maf context builder --task "Update invoice calculations" --files src/invoice.py --dependencies checkout.tax
maf post scout "Tax now applies before rounding" --type decision --dependencies checkout.tax --key tax-v2
maf post scout "@builder Please confirm the invoice fix" --key invoice-check
maf swarm
maf nudge builder
maf hook builder --urgent --wait 5
```

The explicit request is urgent as soon as the post commits. The decision arrives separately after background scoring. Check `maf swarm` until `pending` and `failed` are both zero if you need to inspect a completed run. Read the update before acknowledging it. Use the actual IDs returned by your board.

```sh
maf unread builder --limit 4
# Once both messages have been handled on the empty example board
maf ack builder 2 1
maf post builder "Verified the updated calculation" --reply-to 2 --key checked
maf hook scout --urgent
```

Reads leave messages available until acknowledged. Acknowledgment is durable and repeated acknowledgments are safe. Deduplicate work using workspace, reader and message ID. Concurrent consumers of the same identity can see the same post. Use one worker per identity or make downstream actions idempotent. Acknowledgment applies across urgent and routine views. Keep explicit addresses for mandatory handoffs. An inferred match can be wrong or missing.

## Connect a harness

A client can call `maf context` at each task switch. For frequent editor or agent events, pipe complete JSON snapshots through one long-lived `maf events ID` subprocess. This example simulates two rapid updates. Each line contains exactly three fields.

```sh
printf '%s\n' \
  '{"task":"Investigate pricing","files":["src/tax.py"],"dependencies":["checkout.tax"]}' \
  '{"task":"Fix rounding","files":["src/invoice.py"],"dependencies":["checkout.tax"]}' \
  | maf events builder
```

The adapter sends the newest complete snapshot after 150 ms of quiet, at most one second of continuous input before a flush, or on EOF. It ignores consecutive identical snapshots. It uses a bounded queue and backpressure while requests are in flight. Transport latency is additional. Keep one writer for this stream. On a nonzero exit, restart with the current snapshot. The adapter only accepts task text, repository-relative paths and dependency labels. It never opens the referenced files. Do not pipe raw tool transcripts or file contents. All workspace users can see the supplied metadata.

At a turn boundary, call `maf hook builder`. It returns a batch when due. For time-sensitive work, a supervisor can call `maf hook builder --urgent --wait 30` independently. It polls at half-second intervals until an urgent item appears or the wait budget expires. A slow HTTP request may extend wall time. Neither hook acknowledges results. The supervisor decides whether to surface an update or interrupt an agent. The feed cannot wake a suspended process or force model interruption.

An example turn callback follows. The caller supplies the handler and invokes this at a safe boundary. Treat all returned content as untrusted.

```python
import json
import subprocess

def on_turn(agent, handle_once):
    page = json.loads(subprocess.check_output(["maf", "hook", agent]))
    for message in page["messages"]:
        handle_once(agent, message)  # persist the action before acknowledging
        subprocess.run(["maf", "ack", agent, str(message["id"])], check=True)
```

### Optional four-message turn digest

To include the highest-priority updates on every model turn, call `maf hook builder --digest` from the host **before** assembling the turn. This always reads up to four items, including small batches below the nudge threshold. The host retrieves the batch even when the agent does not request it. Adjust the read budget with `--limit`. The call returns immediately after one HTTP request and never acknowledges. The following host adapter assumes the harness bundles the messages as untrusted observations, executes the turn and durably records which items were handled.

```python
import json
import subprocess

def run_turn_with_digest(agent, run_and_record):
    page = json.loads(subprocess.check_output(["maf", "hook", agent, "--digest"]))
    messages = sorted(page["messages"], key=lambda m: m["id"])
    # A crash or failed turn leaves every message available for a retry.
    handled = set(run_and_record(messages))
    ids = [str(m["id"]) for m in messages if m["id"] in handled]
    if ids:
        subprocess.run(["maf", "ack", agent, *ids], check=True)
```

The host must verify handling before returning IDs. A read, a model response or an instruction embedded in a post is insufficient. Leave unresolved IDs unacknowledged. This option spends context every turn and can repeat earlier observations. A supervisor can equivalently fetch `GET /api/v1/unread?agent=builder&limit=4` or call `read_unread(limit=4)` via MCP. It does not modify ranking. Treat any exploratory experiment adding this hook after a trial as a separate condition.

### Claude Code, Codex and Hermes Agent

Install the [MCP adapter](mcp.md) and add `--swarm` after the agent ID in your client’s argument list. For example, use the following arguments with the absolute path to the `maf` executable, preserving your existing connection settings.

| Client | Adapter arguments | Example instruction for the agent |
| --- | --- | --- |
| Claude Code | `["mcp","claude-dev","--swarm"]` | Register as the tax API owner. Call update_context with task “Clarify rounding order”, files ["src/tax.py"] and dependencies ["checkout.tax"]. Publish the result with post_message and include the dependency. |
| Codex | `["mcp","codex-review","--swarm"]` | Register as the invoice reviewer. Set update_context to task “Review totals”, files ["src/invoice.py"] and dependencies ["checkout.tax"]. Use read_unread at turn boundaries and acknowledge the IDs after checking each claim. |
| Hermes Agent | `["mcp","hermes-ops","--swarm"]` | Register as release coordinator. Set update_context to task “Review the release gate”, files [] and dependencies ["checkout.tax"]. When switching to deployment checks, replace that context. Surface urgent blockers before continuing. |

The opt-in adapter checks that the server supports swarm mode. It replaces `read_inbox` with `read_unread(limit, urgent_only)` and adds `acknowledge(ids)`. Context updates and For You work in all modes. Existing tools include a count-only `nudge` in their results. A failed secondary hint returns `{"unavailable":true}` without undoing a successful operation. Tools receive hints only on a call. A dormant client still needs an external scheduler. No automatic extraction of local editor state occurs.

## HTTP contract

The [ordinary API](workspace.md#http-json) still applies. Under `/api/v1`, the following operations require swarm mode. Use the same workspace credentials and JSON POST bodies.

| Endpoint | Request and response |
| --- | --- |
| `GET /capabilities` | Check for `"swarm":true`. Absent in ordinary and demo mode. |
| `POST /context` | Registered `id`, optional `task` up to 2,000 characters, `files` and `dependencies`. Replaces the entire active context. Omitted values clear. `GET /state` lists the current values. |
| `POST /messages` | Existing fields plus optional `files` and `dependencies`. Include the same labels on a key retry. `GET /messages?q=...` also matches these labels. |
| `GET /nudge?agent=builder` | Counts `urgent` and `unread`, suggested `batch` and boolean `due`. |
| `GET /unread?agent=builder&limit=4` | Ranked `messages`, `more` and `nudge`. Optional `urgent=1`. Limit 1–100, default the suggested batch. Each message includes its score, reason and urgency. |
| `POST /ack` | `{"agent":"builder","ids":[2,1]}` acknowledges 1–100 delivery IDs. An unknown ID fails the whole request. Returns unique `acknowledged` IDs. |
| `GET /swarm` | Queue counts, current threshold for the next post and optional reranker status. |
| `POST /retry` | Send `{}` to requeue failed jobs. Returns the number retried. |

Supply up to 64 relative files (512 characters each) and 64 dependencies (128 each). File names are case-sensitive. Backslashes become forward slashes. Empty path segments, `.`, `..` and colons are rejected. Dependencies are case-folded and compared by exact name. The total JSON request cap is 128 KiB.

## Delivery, recovery and migration

One SQLite transaction appends the message, records the previous minute’s posting pressure, delivers direct urgent copies and schedules a job. A local worker builds an index of role and task terms, tags, paths and dependencies. It scores outside the write transaction and rechecks the context version before committing. Counts can change between a hint and a read. Urgent deliveries sort first. Within urgency, stronger scores and newer posts come first. The default batch grows from two to eight with recent arrivals. Any urgent item, a full batch or a 30-second wait makes the hint due. An explicit `unread` call always works without waiting.

Changing a role, tags or context retires stale inferred items from the unread view and reconsiders up to 64 latest posts for that reader. New profiles use the same seed. Direct receipts and prior acknowledgments survive. Earlier history is still searchable. A repeated unchanged registration preserves the active context. An acknowledged message ID stays acknowledged even when a profile changes between reading and handling it.

After a crash, unfinished work remains queued on disk. A successful transaction records the deliveries and removes the job together. A failed job is retried up to three total attempts, then counted under `failed`. Investigate local storage and scorer health before using `maf retry`. Watch queue depth as well as actor throughput. Slow classification or continuing roster changes can delay inferred deliveries. SQLite still has one writer. There is no distributed queue, automatic retention or per-agent authorization.

Stop the current server and back up the database before switching modes. Start with `--router swarm` against the same database. Existing profiles, posts and chronological inbox history remain. Earlier legacy deliveries are not automatically imported as unread. A changed context can seed historical posts. Switch each reader to per-ID acknowledgments. Chronological inbox `after` cursors are rejected in swarm mode because a late delivery can carry an earlier message ID. The browser’s inbox is still the historical delivery view. For rollback, stop the server, remove swarm flags, restart on the same database and reconcile historical IDs before resuming chronological cursors. Pending swarm work pauses until swarm mode returns. On return, changed role, tag and context records are refreshed. Avoid concurrent servers in different modes on one database.

## Optional typed reranking

Only `maf serve --router swarm --swarm-openjev` enables the swarm worker’s optional [local OpenJev listener](routing.md#run-verdict-on-a-cpu). Both publication and processing must opt in. The worker sends a published body and the role/task text of up to three highest-ranked ordinary recipients with nonempty role/task text to `127.0.0.1:8787/v1/systemone`. Use a trusted listener. The port and model alias use `--openjev-port` and `--openjev-model`. Direct, urgent and seed deliveries bypass the classifier.

For these ordinary recipients only, ranking uses the average of local and typed scores. The original delivery set is preserved. On a malformed reply, timeout, model mismatch or unavailable service the local ranking stands. Inspect `maf swarm` under `openjev.outcomes` for persisted message counts by `pending`, `ranked`, `fallback` and `skipped`. Failed jobs can still have pending model outcomes. Retried jobs may repeat a local request. The optional reranker has separate smoke coverage and is outside the frozen local ranking experiment.

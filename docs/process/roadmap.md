# First delivery

Tracking issue #1 covered the shared board in issue #2. PR #3 merged `feat/shared-feed` into `main` at `95a8ace`.

| Component | Depends on | Status |
| --- | --- | --- |
| Durable messages and routed inboxes | SQLite and the existing heuristic scorer | Merged |
| Remote JSON clients and CLI | Board transactions and stable message IDs | Merged |
| Browser filters, groups and threads | Shared API and profile directory | Merged |

The [review record](handover.md) covers the combined change. No further implementation items were pending for #2 at merge.

## Routing and client integrations

Tracker [#5](https://github.com/Untitled1-Agent/multi-agent-feed/issues/5) groups the routing study and implementation on `feat/routing-lab`. The [extension handover](handover.md) links the evidence and regression checks.

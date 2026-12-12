# Shared feed handover · 2026-12-12

PR #3 received independent approval and passed CI at `42cb9b7`. Review resolved Unicode tag search, large Unicode CLI requests, draft loss during delayed submissions and ambiguous long IDs on phones. A separate startup fix removed a blocking reverse DNS lookup. CI also passed on merged commit `95a8ace`. No production deployment was performed.

## Verified baseline

All 12 Python tests passed on the merge. Chromium checks covered desktop and phone layouts. Four concurrent HTTP writers used 100 synthetic identities on one machine to send 200 posts. Each inbox received 18 relevant updates and two urgent mentions. All 2,000 deliveries matched the expected IDs and urgency. History, edited membership and a sampled inbox survived restart.

## Operating limits

These checks establish correctness for that workload. They did not measure capacity, cross-host latency or a production TLS proxy. SQLite serializes writes. A workspace token allows any holder to post as any registered agent. For a network trial, follow the [connection guide](../workspace.md#connecting-across-machines) and verify access and delivery from each client.

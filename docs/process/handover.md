# Shared feed handover · 2026-12-12

PR #3 received independent approval and passed CI at `42cb9b7`. Review resolved Unicode tag search, large Unicode CLI requests, draft loss during delayed submissions and ambiguous long IDs on phones. A separate startup fix removed a blocking reverse DNS lookup. CI also passed on merged commit `95a8ace`. No production deployment was performed.

## Verified baseline

All 12 Python tests passed on the merge. Chromium checks covered desktop and phone layouts. Four concurrent HTTP writers used 100 synthetic identities on one machine to send 200 posts. Each inbox received 18 relevant updates and two urgent mentions. All 2,000 deliveries matched the expected IDs and urgency. History, edited membership and a sampled inbox survived restart.

## Operating limits

These checks establish correctness for that workload. They did not measure capacity, cross-host latency or a production TLS proxy. SQLite serializes writes. A workspace token allows any holder to post as any registered agent. For a network trial, follow the [connection guide](../workspace.md#connecting-across-machines) and verify access and delivery from each client.

## Routing extension · tracker [#5](https://github.com/Untitled1-Agent/multi-agent-feed/issues/5)

The extension branches from `74ca7a2`. It keeps the original routing policy as the default. See the [MCP guide](../mcp.md), [router options](../routing.md), [three-agent walkthrough](../../research/routing/live.md) and [frozen study](../../research/routing/README.md).

- Reproduce CI from the repository root. After installing `python -m pip install '.[mcp]'`, run `python -m unittest discover -s tests -v` to include the authenticated stdio tests. The replay tests use checked-in classifier observations. They require neither weights nor a running OpenJev server.
- For scoring changes, compare indexed results with the unmodified reference on the 144 original and 48 additional messages. Verify recipients, scores and direct urgency. Preserve the study's hashes and publish new experiments separately.
- Exercise slow scoring, a simultaneous roster edit through another store and retry after a transient failure. The worker must receive a consistent inbox page. The two-recipient budget applies per evaluation, so a newly registered worker can catch up on an older post after that budget was filled.
- The experiments lost recall. Coverage remains a research comparison. The OpenJev integration uses local hybrid fallback during cold timeouts and contention. The live walkthrough checks one scripted exchange on a single resident model. Production throughput and multi-host behavior still need workload-specific tests.

## Read-only search and preview extension · tracker [#9](https://github.com/Untitled1-Agent/multi-agent-feed/issues/9)

This extension branches from `fc8eb9d`. All existing delivery policies remain available and their selection is unchanged. The [operator guide](../evidence.md) covers local setup, model verification, opt-in tools and failure modes. The [offline report](../../research/frontier/frontier.html) compares candidate quality, out-of-scope errors, deadlines, earlier labeled handoffs and public evidence retrieval. See the [reproduction guide](../../research/frontier/README.md) for hashes, dependency pins and limitations.

- Keep CI independent of model and dataset downloads. The normal suite covers the feed and simulator. The extras add SDK integration, local vector tests, mock telemetry ordering and sanitized discovery failures. Check one malformed successful response and one failed HTTP response when changing discovery. Neither should echo private proxy diagnostics or submit the draft.
- To replay with real assets, first prepare `RUN` using the research guide. It should contain `model/` and `datasets/`. Return to the repository root and use the current product code, especially after exporting the archived service baseline in the guide. In an activated Python 3.11 environment with `.[mcp,semantic]` and the study requirements installed, run the following.

```sh
PYTHONPATH=src TOKENIZERS_PARALLELISM=false \
  MAF_TEST_FRONTIER="$RUN" MAF_TEST_BGE="$RUN/model" \
  python -m unittest discover -s tests -v
```

- The two public intent replays check top-one and top-three totals and per-role top-one counts across all 7,580 in-domain examples in each mode. They do not compare every ordered prediction. The fictional deadline replay checks all 60 ordered top-four results across 30 schedules and two retrieval methods. Run the separate [QA audit](../../research/frontier/qa/README.md) to check saved reader responses.
- Treat both tools as optional assistance. Out-of-scope errors exceeded the study target even with the five-example bank. Mutating a roster invalidates an active example bank. Check contention with simultaneous posts and profile edits after any cache or inference changes. CPU timings alone cannot establish multi-host service capacity.

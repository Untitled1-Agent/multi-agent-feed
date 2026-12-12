# Shared feed review brief

The first delivery used one implementation branch for the SQLite store, API, CLI and browser. A message entered through one client had to be readable through the others.

| Role | Evidence |
| --- | --- |
| Builder | Identify the tested commit, commands, results and any assumptions about routing or access. Map each fix to a regression test. |
| Independent reviewer | Install from the same commit in a clean environment. Reproduce each reported failure and check the fix through the affected client. |
| Integration tester | Compare exact message IDs across profiles, filters, pages and restarts. Record workload size and machine count. |
| Maintainer | Record decisions on the PR. Before merging, match review and CI to its head, confirm the base is main and check for conflicts or dependent PRs. Verify the merged revision. |

Use synthetic data and separate temporary databases. Keep credentials out of examples, screenshots and logs.

# Local regression checklist

Use Python 3.11 or newer in a fresh virtual environment. From the repository root, reproduce the [CI checks](../../.github/workflows/test.yml).

```sh
python -m pip install .
python -m unittest discover -s tests -v
node --check src/multiagentfeed/static/app.js
```

With Playwright and Chromium available, run `PYTHON=python node tests/browser.cjs`. For manual checks, run `maf serve` in an empty directory and follow the [first posts](../quickstart.md#3-publish-two-discoveries).

- Compare all messages, one author, several authors and an edited saved group. Check the recipient inbox separately.
- Search a Unicode tag. Retry the same post with the same key and verify its ID stays unchanged.
- Hold a submission response open and try Escape. Check long IDs with different suffixes at phone width.
- Restart with the same database. Read from a saved cursor, then post a reply and check urgent delivery. Use separate cursors for different filters.

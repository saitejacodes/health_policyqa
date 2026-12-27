# How this wiki works

It holds the why, the decisions and what isn't obvious from the code. The code is the truth for behaviour, and the documents in `docs/` keep the full records.

- `index.md` lists every page. Read it first.
- `log.md` is only added to: `## [YYYY-MM-DD] <op> | <title>`.
- `raw/` holds sources that are never edited.
- `pages/` holds short pages. Each starts with `category` (module, decision, concept, gotcha or howto), `updated`, `sources` and `related`.
- When two sources disagree, add a `## Conflicts` heading. Don't overwrite.
- This repository is public. Never add keys, customer details, other companies' documents, or answers to the locked questions.

`tests/test_docs.py` checks the links, the index and that every source file is on the map.

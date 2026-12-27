---
category: concept
updated: 2026-12-27
sources: [policyqa/graph.py, docs/DESIGN.md, docs/DECISIONS.md]
related: [verdict-rules, system-map]
---
# How an answer is made

| Step | Done by | What it does |
|---|---|---|
| understand | model | Sorts the question and rewrites it in policy language. An unknown policy stops here |
| plan | code | One search each for benefit, wait, exclusion, limit and definition |
| retrieve | code | Searches each policy separately, by keyword and by meaning, and follows references |
| judge | model | Marks each checklist item found, absent or unclear. Unclear starts another search, 3 rounds at most. Code then adds clauses that lift a chosen exclusion, and early waits that may still be running |
| write | model | Drafts claims, each with a word-for-word quote. If the question has dates, code gives it the days between them. If the draft asks for a cover amount the question gives, code picks the outcome |
| verify | code | Rejects a wrong quote, number, clause or policy. If only time decides, `cover_time.py` settles the verdict. Between two printed waits it gives both outcomes. A yes that skips an early wait still running goes back |
| weigh_wait | both | Only when a clause can change a wait. The model reads the facts and code does the sums |
| second_reader | model | Compares each sentence with its quote |
| finalize | code | Adds missing exceptions, conditions and "Also see" lines, then builds the answer |

There is one rewrite in total, whichever check fails. The simple version for comparison (`--one-search`) skips understand and judge and keeps the checks.

**The idea behind it:** the model reads and writes, and code decides. Each time a rule was only in a prompt, a real answer broke it, so it moved into code. See
entries 7, 15, 19, 21, 49 and 53 to 59 in [DECISIONS.md](../../DECISIONS.md).

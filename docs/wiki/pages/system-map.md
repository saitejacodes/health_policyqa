---
category: module
updated: 2026-12-27
sources: [policyqa/, app.py, eval/]
related: [answer-flow, gotchas]
---
# System map

```mermaid
flowchart LR
  pdf[PDF] --> ingest --> index --> graph
  app[app.py] --> runs
  cli --> runs
  runs --> graph
  graph --> backends --> llm --> model[(Model provider)]
  graph --> checks[verify, verdict, exceptions, cover_time, waits]
  graph --> answer[Checked answer] --> proof
```

**Read a policy**

| File | Its one job |
|---|---|
| `ingest.py` | Turns a PDF into clauses with page, section and number |
| `planted.py` | Finds text a person can't see and orders aimed at an AI |
| `uploads.py` | Accepts files from the web page safely |
| `headings.py` | Our formula for finding clause headings from the way a policy counts, used when a PDF was read badly |
| `health.py` | Says how well an uploaded PDF was split into clauses |
| `linked.py` | Finds what goes with a clause: its table row, list line, definition and limit, and clauses that lift it |
| `index.py` | Keyword search, reference following and the checklist searches |

**Answer a question**

| File | Its one job |
|---|---|
| `runs.py` | One question from start to finish: limits, backup and record |
| `graph.py` | The LangGraph agent: steps, routes and the final answer |
| `backends.py` | The model's jobs. The only place that builds messages |
| `prompts.py` | The instructions for each job |
| `schemas.py` | The shape each model reply must have |
| `llm.py` | The only place that calls a model: saved replies, waits, allowance, errors |

**Check the answer, without a model**

| File | Its one job |
|---|---|
| `verify.py` | Quotes, numbers, clause and policy |
| `verdict.py` | Which verdict the customer may see |
| `exceptions.py` | Exceptions and conditions the model left out |
| `cover_time.py` | Compares how long the customer has been insured with how long the wait is |
| `dates.py` | Counts the days between the dates in a question |
| `waits.py` | The sums when a choice or earlier cover changes the wait. The model reads the facts |

**Show and measure**

| File | Its one job |
|---|---|
| `proof.py` | Highlights the quote on the PDF page |
| `steps.py` | Draws the steps a question used |
| `cli.py` | The commands |
| `evaluate.py` | Scores answers against the question sets |
| `attack.py` | Breaks correct claims on purpose and counts what is stopped |

`app.py` is the web page. It opens with `policies/ready/`, which `policies/make_ready.py` makes from the PDFs. `eval/hidden_instructions.py` runs the 14 planted-instruction attacks.

**If you change one of these, check the others too:** `verify.py` is used by exceptions, linked, cover_time, waits, proof, attack and graph. `index.py` is used by graph,
exceptions, runs, uploads and evaluate. Changing `prompts.py`, `schemas.py` or the model name means every saved reply is asked again.

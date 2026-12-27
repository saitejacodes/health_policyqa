# Design: Health Policy Q&A Assistant

Status: APPROVED on 25 December 2026, then corrected the same day (see "Correction" below).

**This is the plan as it was before the build.** What changed since: search by meaning is on (DECISIONS.md, entry 36), Gemini is the default model (entry 31), the
steps are drawn in the Streamlit page and React was not built (entry 30), and Saiteja dropped chat follow-ups. How it works today: [the wiki](wiki/index.md).

Date: 25 December 2026

## 1. Scope

We build on the existing code. The core (R1 to R6) comes first and is scored before any web work.
The existing Streamlit app stays as the web UI for now. React and a live graph are decided after the core is scored.

Evidence so far comes from one real policy, Bajaj My Health Care (44 pages). A second policy is still needed.

## 2. What the real PDF taught us

| Finding | Effect on the design |
|---|---|
| Coverage clauses 11 to 20 were swallowed by a nested "Excl01" item | Use the position of a line on the page, not only its text |
| Headings such as "19.Policy or Contract" have no space after the dot | Allow a missing space |
| The insurer's contact block is in 46 of 235 chunks | Remove repeated lines by position, not only the first and last 4 lines |
| The same waiting period appears in several places (pages 11, 12, 13, 17, 20) | Store the parent clause, so an OPD rule isn't cited as the general rule |
| Clauses say "as specified in the Policy Schedule", but the Table of Benefits on page 44 gives many of the values by plan | Read that table row by row, and link clauses to it |
| Some values depend on the plan or sum insured | "Depends on your policy schedule" must be a real verdict |
| The page-number filter deletes table values such as "30/60" and "3" (page 44) | Remove page numbers by position, never by pattern alone |

**Correction.** The README says Bajaj leaves its cataract waiting period to the schedule, and we first believed it.
That is wrong. Page 44 says 24 months for specific illnesses and 36 months for pre-existing disease, on all three plans.
The current code reads that table as loose lines and labels it "Annexure IV". The README must be fixed in slice 1.

## 3. Decisions to approve

### D1. PDF extraction
- **A. PyMuPDF with line positions.** Already used. Gives the left edge of each line. AGPL licence, so check before any use inside a product.
- **B. pdfplumber.** MIT licence and good table tools. Usually slower, and we would rewrite the reader and the highlight view.
- **Pick: A** for this project. Reading stays in one module so it can be swapped.
- **Tables:** PyMuPDF's table finder read the page 44 table correctly, row by row. Each row is stored with its column headers.

### D2. Finding clauses
- **A. Text patterns only (today).** Finds 137 of 159 numbered clauses in Bajaj sections B to E.
- **B. Numbering plus left edge.** A heading must continue the numbering and start within 8 points of the previous heading. A prototype finds 152 of 159, including all 20 coverage clauses. It misses 7 in Section E, which A finds.
- **Pick: B, with a gap check.** If a section's numbering stops early, look again for the next number, and list any remaining gap in the ingestion report.
- Risk: the 8-point limit was chosen on this one PDF. It must be tested on the second policy before we trust it.

### D3. Retrieval
- **A. Keyword search only (today).** Exact codes work. "Eye operation" did not bring up the cataract waiting period in the top 4.
- **B. Keyword plus a small local embedding model, merged by rank.** Handles different wording. Adds a model download.
- **Pick: B, only if it finds more expected clauses than A** on our questions. The merge code already exists.
- **Result: A stays.** Both find 24 of 30 expected quotes. See DECISIONS.md. Repeat this test on the second policy.

### D4. Checking the evidence
- **A. The LLM decides "sufficient: yes or no" (today).** When the answer is no and searches run out, the user is never told.
- **B. A checklist.** For a coverage question: benefit, exclusion, waiting period, limit, definition. The LLM marks each as found, searched but absent, or unclear. Code decides what happens next.
- **Pick: B.** Any item still unclear is shown to the user, and code blocks a plain "covered" verdict.

### D5. Checking citations
- **A. Drop bad claims and show the rest (today).** This can hide an exclusion: in a test it left "Yes, cataract surgery is covered".
- **B. Bad claims block the verdict.** One retry. If a condition still can't be verified, remove the verdict and headline, and list the item under "couldn't confirm".
- **Pick: B.** Also stop accepting "..." inside quotes, because it can hide the word "not".

### D6. Sending events to a UI
- **A. Server-sent events.** One direction, plain HTTP, enough for progress updates.
- **B. WebSocket.** Two directions, which we don't need.
- **Pick: A, but not yet.** Streamlit can use the Python events directly. We need this only if we build React.

## 4. Groq limits change the plan

Groq's published free limits for `openai/gpt-oss-120b` are 10 requests a minute, 100 requests a day,
8,000 tokens a minute and 200,000 tokens a day. Your account page may show different numbers.

One evidence prompt for the cataract question is about 5,200 tokens, and today it is sent at least twice per question.
That gives roughly one large call a minute. My estimate is 13,000 to 15,000 tokens a question, so about 13 questions a day.
Scoring 40 questions once would take about 3 days.

What we do:
- Send the writer only the clauses the judge marked as relevant, not all of them.
- Cap the evidence by tokens, not by number of clauses.
- Cache every response on disk. On a 429, wait for the `retry-after` time.
- Test retrieval without the LLM as much as possible.
- Use Groq's strict JSON mode. `langchain-groq` supports it for this model. Every schema field must be required, so the current schemas need a small change.

Groq's Developer plan has higher limits. At the listed $0.33 per million input tokens and $0.71 per million output tokens,
one full 40-question run should cost under $1.

## 5. The agent

```mermaid
flowchart TD
  start([Question]) --> understand[understand_question: LLM]
  understand -->|unrelated or unknown policy| notfound[not_found: Python]
  understand --> plan[plan_evidence: Python]
  plan --> retrieve[retrieve and follow references: RAG]
  retrieve --> judge[judge_evidence: LLM]
  judge -->|missing info| retrieve
  judge -->|enough, or limit reached with a stated gap| write[write_answer: LLM]
  judge -->|nothing relevant| notfound
  write --> verify[verify_citations: Python]
  verify -->|bad quote, one retry| write
  verify --> second[second_reader: LLM]
  verify -->|a clause can change the wait| weigh[weigh_wait: LLM reads facts, code does the sums]
  weigh --> second
  weigh -->|say what is paid after the wait| write
  second -->|meaning is wrong, same single retry| write
  second --> finish[finalize: Python]
  notfound --> done([Answer])
  finish --> done
```

Limits: 3 searches and 1 rewrite. A repeated search, or one that finds nothing new, ends the loop.

## 6. Data flow

```mermaid
flowchart LR
  pdf[PDF] --> check[Check it is really a PDF]
  check --> lines[Lines with page and position]
  lines --> clauses[Clauses with parent and references]
  clauses --> report[Ingestion report]
  clauses --> index[Keyword and vector index]
  index --> agent[Agent]
  agent --> answer[Checked answer]
  agent --> events[Trace events]
```

## 7. Data shapes

**State:** question, full question, history, target policies, question type, checklist, searches tried, evidence, round, draft, problems, retries, final answer.

**Checklist item:** policy, kind, status (found, absent, unclear), clause IDs, what is missing.

**Answer, one per policy:**

| Field | Meaning |
|---|---|
| `verdict` | covered, not covered, covered with conditions, depends on your policy schedule, not found, or empty |
| `summary` | One or two sentences that answer first |
| `conditions` | Waiting periods, limits, exceptions. Each has a citation |
| `citations` | Policy, clause, PDF page, printed page if there is one, exact quote |
| `unresolved` | What couldn't be confirmed |

**Trace event:** run ID, step, node, node type, visit, status, start time, duration, tokens, state changes, details.

**API routes, only if we build React:** `GET /policies`, `POST /policies`, `DELETE /policies/{id}`, `POST /runs`, `GET /runs/{id}/events`, `GET /graph`.

## 8. What can fail and what the user sees

| Failure | User sees |
|---|---|
| File isn't a PDF (HDFC's block page was indexed as a policy) | "This file isn't a PDF. Download it again from the insurer's site." |
| Scanned, locked, corrupt, too large or duplicate | A separate message for each, with what to do |
| Gaps in clause numbering | A warning in the ingestion report |
| Policy name not loaded (today it searches everything) | "I don't have that policy. Loaded: ..." |
| Policy is silent | "I couldn't find this in the policy", what was searched, and that this doesn't mean "not covered" |
| Evidence still incomplete | The answer with a "couldn't confirm" list and no plain "covered" |
| Rate limit | A wait message, then a clear stop after the limit |
| No key or no internet | What to set or check |

## 9. Changes from section 6 of the brief

- **Merge `follow_references` into `retrieve`.** They always run together. References still get their own trace entry.
- **Keep the second reader, which the brief doesn't have.** Code can't tell "excluded" from "covered" when the quote is real. We remove it if tests show it doesn't help.
- **Keep the current flat folders for now.** About ten small files don't need seven packages. We split a file when it gets a second job.
- **Delay FastAPI and React.** The mentor asked for a command line and marked the web UI as optional.

## 10. Build order after approval

Test questions (Phase 3) come before the agent changes. Each slice starts with a failing test and stops for review.

1. Clause splitting, benefit tables, header removal, real-PDF check and ingestion report.
2. Retrieval score: keyword, then hybrid.
3. Groq client with cache, retry and token log.
4. One-search baseline, scored.
5. Checklist, blocked verdicts, unknown policies and stated gaps.
6. Trace events, `--trace` and chat follow-ups.
7. Full scoring, baseline against agent.

## Sources

- Groq rate limits: https://console.groq.com/docs/rate-limits
- Groq structured outputs: https://console.groq.com/docs/structured-outputs
- Groq models and prices: https://console.groq.com/docs/models
- LangGraph streaming: https://docs.langchain.com/oss/python/langgraph/streaming

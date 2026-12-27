# Health Policy Q&A Assistant

Ask a plain-English question about a health insurance policy. You get a verdict, the exact clause, and the line highlighted on the real PDF page. If the policy doesn't answer it, the app says "I couldn't find this in the policy" instead of guessing.

**Try it: https://health-policy-assistant.streamlit.app**

It opens with three real policies: Bajaj My Health Care, ICICI Complete Health and Star Health Assure. You can upload your own PDF too. If the page is asleep, press the button on it to wake it.

![Are dental implants covered? Three policies side by side, each with its verdict, its exception and the line highlighted on the PDF page](docs/images/answer.jpg)

This is a working prototype. It explains the policy wording and doesn't decide claims.

## What it does

| The brief asked for | What you get |
|---|---|
| Plain-English answers, only from the documents | A one-line answer and a verdict for each policy, never mixed together |
| The policy name, and the clause or page | All of them, plus the quote highlighted on its page |
| "I couldn't find this in the policy" | Said for each policy, with a reminder that silence doesn't mean "not covered" |
| Notice when the first search isn't enough | A checklist of what an answer needs. Anything unclear is searched again, up to three rounds |
| LangChain or LangGraph, and a command line | A LangGraph graph, used by both the command line and the web page |
| Optional: upload PDFs, see the agent's working | Both are on the page |

Each point with its proof: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## How it works

```mermaid
flowchart LR
    U["Understand<br/>(model)"] --> P["Plan searches<br/>(code)"] --> R["Search policies<br/>(code)"] --> J{"Enough?<br/>(model)"}
    J -- "unclear, up to 3 rounds" --> R
    J -- nothing fits --> N["Couldn't find it<br/>(code)"]
    J -- enough --> W["Write<br/>(model)"] --> V["Check quotes<br/>and numbers (code)"] --> S["Second reader<br/>(model)"] --> F["Final answer<br/>(code)"]
    V -- "failed, one rewrite" --> W
    S -- "failed, one rewrite" --> W
```

This is the short version. The page draws the full graph from the code and marks the path each question took:

![The steps graph for one question, with the path it took in blue and a list of what each step found](docs/images/steps.jpg)

Three ideas do most of the work:

1. **Code checks the citations, not the model.** A claim is dropped if its quote isn't word for word in the policy, if it names the wrong policy or clause, or if it uses a number the quote doesn't have.
2. **It looks for what could change the answer.** Every coverage question also searches for the waiting period, exclusion, limit and definition. The exception is always shown next to the verdict.
3. **It asks when the answer depends on you.** If the verdict turns on something only the customer knows, it gives both outcomes, each with its clause.

![An answer that depends on the policy term, with both outcomes and the clause for each](docs/images/depends.jpg)

When the policy says nothing about it:

![The app says it couldn't find an answer in any of the three policies](docs/images/not-found.jpg)

## How well it works

New questions, each set asked once. "One search" is the simple version: one search, then an answer, with the same citation checks.

| New questions | This agent | One search |
|---|---|---|
| **12 by an AI that never saw the app, on today's version** | **9 right** | not run yet |
| 6 on Bajaj | 3 right | 1 right |
| 10 on Bajaj and ICICI | 8 right | 3 right |
| 10 by another such AI | 5 right | 3 right |
| **The 26 above asked both ways** | **16 right** | **7 right** |
| 10 on Star Health, an insurer it had not seen | 8 right | not run |

- **9 of 12 is the score of the version you see here.** Our target was 10. The other sets were run on the version of that day, and their mistakes were then fixed.
- None of the three misses promised a payment that the policy refuses. The worst one told a customer his father pays 10% of the bill, when he doesn't. It got his age at joining wrong.
- In the set of ten with 5 right, two wrong answers said "covered" when the policy says it isn't. That is the worst kind of mistake, so always read the highlighted clause.
- All 59 questions seen so far are marked right on today's version. That is practice, not a fair test. One of those answers still has a wrong detail: it says "60 or 90 days" before a hospital stay, where the policy says 60.

**Attack test.** `python -m policyqa ingest tests/fixtures`, then `python -m policyqa attack`, breaks correct claims about two made-up policies on purpose. Code stopped 120 of 120 wrong numbers, altered quotes, wrong policies and wrong clauses, and refused 0 of 35 correct claims. It stopped 0 of 17 flipped meanings ("excluded" to "covered"), which is why a second model reads every answer.

How each number was measured: [docs/EVALUATION.md](docs/EVALUATION.md).

## Run it yourself

You need Python 3.12 or newer and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/saitejacodes/health_policyqa.git && cd health_policyqa
python3.12 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                      # then put your key in .env
```

**Web page.** It opens with the three policies. The last part keeps it on your computer, because the app has no login.

```bash
streamlit run app.py --server.address localhost
```

**Command line.** It reads the PDFs in `policies/`, so copy them there first. Reading all three takes about a minute.

```bash
cp policies/ready/*.pdf policies/
python -m policyqa ingest policies/
python -m policyqa ask "Is cataract surgery covered in the first year?" --trace
```

| Command | What it does | Needs a key |
|---|---|---|
| `ingest <folder>` | Reads the PDFs and warns about places it may have read wrongly | No |
| `clauses` | Lists the clauses it found | No |
| `search "<words>"` | Shows matching clauses | No |
| `ask "<question>"` | Answers. `--trace` shows the working and `--proof <folder>` saves the highlighted pages | Yes |
| `chat` | Asks one question after another. Each stands alone | Yes |
| `runs` | Lists recent questions by time, cost and outcome. The questions are not recorded | No |
| `eval <file>` | Scores a question set. `--retrieval-only` needs no key | Yes |
| `attack` | Feeds it broken claims and counts how many get through | No |

Replies are saved in `.policyqa/llm-cache`, so asking the same question again costs nothing. The model is set in `.env`. The scores were measured on `gemini-3.5-flash-lite`.

**Tests.** They use a scripted model, so they need no key. GitHub runs them on every push, with a type check and a search for leaked keys.

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## What it can't do yet

- **It can be wrong.** Code proves that a quote is real. Whether the sentence means the same as the quote is judged by a model.
- **Three insurers only.** The rules for finding clauses were built on Bajaj, ICICI and Star. The page says how well it read a new PDF.
- **Each question stands alone.** "And in the second year?" is read as a new question.
- **No scanned PDFs.** They are skipped with a message.
- **Your question goes to the model provider.** Never upload a customer's own policy or type personal details.
- **One daily limit for everyone.** All visitors to the live page share one free Gemini key.

Before real customers use it, it needs a login, a paid model plan and a check by an insurance expert. The full list: [docs/LIMITS.md](docs/LIMITS.md).

## The policy documents

The PDFs belong to the insurers and are public on their websites. The copies in `policies/ready/` are there so the page can highlight each quote. Insurers replace these files, so check the UIN, the policy's official number, which is printed in the PDF. The scores need these versions.

| Policy | UIN | Pages | Source |
|---|---|---|---|
| Bajaj My Health Care Plan (Plan 6) | BAJHLIP26074V022526 | 44 | [Policy wording](https://www.bajajgeneralinsurance.com/download-documents/health-insurance/my-health-care-plan-(plan-6)/MY-HEALTH-CARE-PLAN-(PLAN-6)_PF_POLICY-WORDINGS.pdf) |
| ICICI Lombard Complete Health Insurance | ICIHLIP25035V082425 | 63 | [Policy wording](https://www.icicilombard.com/docs/default-source/apps/chirenewal/assets/pdf/chi_policy_wordings_new.pdf) |
| Star Health Assure | SHAHLIP26048V032526 | 47 | [Downloads page](https://www.starhealth.in/downloads/) |

After changing a PDF, or the way PDFs are read, run `python policies/make_ready.py`.

## Read more

| Page | What is in it |
|---|---|
| [REQUIREMENTS](docs/REQUIREMENTS.md) | What was asked for, with the proof |
| [EVALUATION](docs/EVALUATION.md) | Every test run, with the mistakes |
| [DECISIONS](docs/DECISIONS.md) | Each choice, why it was made and what it costs. [ADR-001](docs/ADR-001.md) is the main one |
| [RISKS](docs/RISKS.md) | What could go wrong and what stops it |
| [LIMITS](docs/LIMITS.md) | Everything it can't do yet |
| [RESEARCH](docs/RESEARCH.md) | How it reads a policy it has never seen |
| [Wiki](docs/wiki/index.md) | A map of every file |

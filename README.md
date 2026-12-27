# Health Policy Q&A Assistant

Ask plain-English questions about health insurance policy wordings. Each answer cites the policy, page and clause.
If the documents don't answer the question, it says "I couldn't find this in the policy."

## Quick start

Needs Python 3.12 or newer.

```bash
python3.12 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                      # then put your Gemini key in .env

python -m policyqa ingest policies/                       # after adding the PDFs, see below
python -m policyqa ask "Is cataract surgery covered in the first year?" --trace
```

The web page needs no `ingest`. It opens with three real policies: `streamlit run app.py --server.address localhost`.
To try the commands before you have real PDFs: `python -m policyqa ingest tests/fixtures` (two fictional policies).

## Add the policies

The commands read the PDFs in `policies/`. Copy the three from `policies/ready/`, or download them. `policies/policies.json` already maps the file names
to display names.

- `icici.pdf`: ICICI Lombard Complete Health Insurance policy wording, UIN ICIHLIP25035V082425, 63 pages, from [ICICI Lombard](https://www.icicilombard.com/docs/default-source/apps/chirenewal/assets/pdf/chi_policy_wordings_new.pdf)
- `bajaj.pdf`: https://www.bajajgeneralinsurance.com/download-documents/health-insurance/my-health-care-plan-(plan-6)/MY-HEALTH-CARE-PLAN-(PLAN-6)_PF_POLICY-WORDINGS.pdf
- `star.pdf`: Star Health Assure Insurance Policy wording, version V.12 / 2026, UIN SHAHLIP26048V032526, 47 pages, listed on [Star's downloads page](https://www.starhealth.in/downloads/)

The UIN is the policy's official number and is printed in the PDF. Insurers replace these files, so check that it matches. The tests and scores need these versions.
The documents belong to the insurers. The copies in `policies/ready/` are there so the page can highlight each quote on its page.

`policies/ready/` also holds the text and search vectors, read in advance. After changing a PDF or the way PDFs are read, run `python policies/make_ready.py`.

Bajaj is a good test of a second search. Its cataract clause (Excl02, page 17) gives no number of months.
The 24 months is in the Table of Benefits on page 44.

After ingesting, run `python -m policyqa clauses` and compare a few lines with the PDF. Citations are only as good as this split.
Lines marked `CHECK` during ingest point to places where the split may be wrong, such as a missing clause number.

## Commands

| Command | What it does | Needs a model |
|---|---|---|
| `ingest <folder>` | Reads the PDFs | No |
| `clauses` | Lists the clauses it detected | No |
| `search "<words>"` | Shows matching clauses | No |
| `ask "<question>" [--trace]` | Answers one question; `--trace` shows the working | Yes |
| `chat` | Interactive session. Each question stands alone, so ask it in full | Yes |
| `runs` | Lists recent questions: time, model calls, tokens and outcome. The questions are not recorded | No |
| `eval <file> [--retrieval-only]` | Scores a question set | Not with `--retrieval-only` |
| `attack [--with-model]` | Feeds it wrong claims and counts what gets through | Only with `--with-model` |

`ask --proof <folder>` saves each cited PDF page as an image with the quote highlighted.

Web page: `streamlit run app.py --server.address localhost` (the last part keeps it on this computer, because the page has no login; if it asks for an email, press Enter). It opens with the three policies above. You can upload up to five of your own, and questions then go to those first. It says how well each PDF was read, and warns you if it was read badly. It draws the agent's steps while it works and highlights each quote on its PDF page.
In the sidebar you can choose which policies to ask about and correct a policy's name.

## The model

The model, provider and key are set in `.env`. The default is `gemini-3.5-flash-lite`, the model our scores
were measured on.

- **Saved answers.** Every reply is kept in `.policyqa/llm-cache`, so repeating a question costs nothing and a stopped `eval`
  continues where it left off. Use `--no-cache` when measuring time.
- **Rate limits.** The program waits as long as the provider asks, up to 90 seconds, and tries 5 times. If the daily limit is used up,
  it stops and says when to come back.
- **Limits for one question.** 500 characters, 30 model calls and 180 seconds. If the model fails, you get the matching clauses, marked as not an answer.
- **Cost.** Each command ends with the number of model calls and tokens used.
- **Trying a few questions first.** `eval <file> --limit 5`.

## How it works

```
understand -> plan -> retrieve -> judge --(something unclear)--> retrieve again, max 3 rounds
                                    |
                                    +--(enough)--> write -> verify -> second reader -> final answer
                                                     ^        |            |
                                                     +--------+------------+  one rewrite in total
```

- **understand** (model) sorts the question and rewrites it in policy language. A policy we don't have stops here.
- **plan** (code) makes one search each for benefit, waiting period, exclusion, limit and definition, and looks in the benefits table.
- **retrieve** (code) searches each policy separately by keyword and by meaning, then follows references such as "subject to Annexure I".
  A clause ranks by its best place in either list.
- **judge** (model) marks each checklist item found, absent or unclear. Code treats a skipped item, or one marked found without a
  clause, as unclear. Unclear items get a new search, and are listed in the answer if they stay unclear.
- **verify** (code) rejects a claim if its quote isn't word for word in the policy, if it cites the wrong policy, or if it uses
  a number (in digits) the quote doesn't contain. If only time decides, it compares how long you have been insured with the waiting period.
- **second reader** (model) compares each sentence with its quote and rejects reversed meanings.
- If a condition still fails after the rewrite, the answer names the clause to read instead of hiding it.
- **Also see** (code): next to a waiting period or exclusion, code adds the table row, list line, definition or limit that goes with it.

`ask --one-search` runs the simple version (one search, no planning or judging) with the same citation checks, for comparison.

### A policy it has never seen

After an upload, code checks the reading: did the printed exclusion codes and the usual subjects each become a clause? If not, a second method looks for the
headings by the way the policy counts (1, 2, 3), whatever style the numbers are in. It is kept only if the check then scores higher.
If the reading is still poor, the page says so. The method and its tests are in [docs/RESEARCH.md](docs/RESEARCH.md).

## Attack test

`attack` breaks correct claims on purpose and counts how many are stopped. On the two fictional test policies:

| Attack | Stopped by code |
|---|---|
| Wrong number | 25/25 |
| Altered quote | 25/25 |
| Wrong policy | 35/35 |
| Wrong clause | 35/35 |
| Flipped meaning ("excluded" to "covered") | 0/17, so the second reader exists |
| Correct claims wrongly rejected | 0/35 |

Run `attack --with-model --per-kind 20` to measure the second reader with your model. We have not measured this yet.

The reasons behind this are in [docs/ADR-001.md](docs/ADR-001.md). What was asked for, with proof: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m policyqa ingest tests/fixtures && python -m policyqa eval eval/demo_questions.json
```

To score search on the real policy, without a model:

```bash
python -m policyqa ingest policies/
python -m policyqa eval eval/questions.json --retrieval-only
```

All 24 questions in that file have been seen, so their scores are practice. The held-out sets are `eval/held_out_2.json`, `eval/held_out_3.json` and
`eval/star_held_out.json`. `eval` leaves them out unless you add `--held-out`. They have been asked by now too, and the first results are in `eval/results/`.
The full answers and model replies are in `eval/saved-results.zip`. `unzip -qo eval/saved-results.zip` puts them back in `eval/results/`.

GitHub runs the tests, the type checker and a search for leaked keys on every push. It needs no key.

The unit tests use a scripted model, so they check the machinery and not a real model's judgement. The eval does that.
`eval/real_policies.json` has starter questions for Bajaj and ICICI. Check its expected answers against the PDFs first.

## Known limits

- **Unseen questions.** The last test on new questions gave **5 of 10** fully right. An AI that never saw the app wrote them. One search got 3.
  Two of the five misses told the customer they would be paid when the policy says they won't. Earlier versions got 8 of 10 on a new insurer (Star Health),
  8 of 10 on ten locked questions about Bajaj and ICICI, and 3 of 6 on the first set. See `docs/EVALUATION.md`.
  The causes were fixed after that. All 59 questions seen so far are right now, but that is practice. The version in this folder has no unseen score yet.
- **A second clause that changes the answer.** Code fetches a clause that lifts an exclusion only if the policy says so in words like "waived" or "will become payable".
- **Dates.** Code counts the days between two or three dates with month names ("1 August 2026"). If one has no year, it takes the same year. Other ways of writing a
  date, such as 01/08/2026, are left to the model.
- **Time in a question.** Code compares "I joined 5 months ago" with the waiting period. With a renewal, a break in cover or two dates in one question, the
  model decides, and it can be wrong.
- **"Depends".** If the question gives the cover amount ("my cover is 5 lakh"), code uses it. It can still ask about another fact that the question already gives.
- **Unusual wording.** Code reads dates, the cover amount and accidents from the question with word rules. What they don't know is left to the model, which can be wrong.
- **Comparing policies.** Each policy gets its own answer. Nothing says which one is better.
- **Each question stands alone.** "And in the second year?" is read as a new question.
- **Page numbers** are those of the PDF file. The number printed on the page can differ: in the Star policy it is one lower.
- **The working** shows each step and what it found. It doesn't show the time or tokens of each step, only the total.
- **The model varies.** The same question can cite different clauses on different runs. B11 was fully right in 3 of 6 runs with the same verdict each time.
- Code proves a quote is real and its numbers match. Whether the sentence means the same thing is judged by a model, which can be wrong.
- Tables with ruled lines are read row by row, with the plan name beside each value. Tables without ruled lines are read as plain lines.
- The rules for finding clauses were built on three real policies (Bajaj, ICICI and Star). No fourth insurer has been tried, so check each new one.
- Some PDFs join words ("includingLoyalty"). Quotes may differ from the page in spacing only. A quote that starts or ends in the middle of a joined
  word such as "Bonusof" is refused, because code can't tell it from half a word.
- Reading a 45-page PDF takes about 20 seconds, mostly to find tables and hidden text. On Streamlit's free hosting a 44-page PDF took 130 seconds.
- Scanned PDFs are skipped with a message.
- Search by meaning runs on your machine. The first run downloads its model file, so connect to the internet once before a demo.
  `POLICYQA_EMBEDDINGS=off` in `.env` turns it off.
- "Also see" lines are chosen by rules, so one can be beside the point.
- Two functions are long: `build_graph` (the agent) and `chunk_policy` (finding clauses). They are tested, but harder to read than the rest.
- The question and matching clauses are sent to your model provider. Don't use customers' personal documents without approval.

## Three-minute demo

1. If you upload a PDF, give it a readable name first. The page shows the file name.
2. Run `streamlit run app.py --server.address localhost` and ask "Are dental implants covered?". Watch the steps light up.
3. Show the three verdicts side by side, each with its exception highlighted on the PDF page.
4. Open "How I got this answer". Each step says "(model)" or "(code)", and each branch says when it is taken.
5. Ask something the policies don't answer. It says it couldn't find it, and that this doesn't mean "not covered".
6. Run `python -m policyqa attack` and show how many wrong claims are stopped.
7. Say what it still gets wrong, using the scores in `docs/EVALUATION.md`.

## Risks

[docs/RISKS.md](docs/RISKS.md) lists each risk, what stops it, the test that shows it and what is left. This is a prototype. Before real customers use it, it
needs a login, hosting, a paid model plan and a check by an insurance expert.

## Planted instructions

Text a person can't see in a PDF is skipped, and a file that gives orders to AI tools is refused. To test this with the real model:

```bash
python -m eval.hidden_instructions
```

A visible fake clause can't be detected. Use policies from the insurer's own site.

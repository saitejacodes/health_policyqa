# Evaluation

Runs 1 and 2 used `openai/gpt-oss-120b` on Groq, with the Bajaj policy only. Every later run used `gemini-3.5-flash-lite`. The newest result is at the end.

The saved answers and replies named below are in one file. Run `unzip -qo eval/saved-results.zip` in the project folder first, and every `eval/results/` path opens.

## Run 1: first five development questions (26 December 2026)

```bash
python -m policyqa eval eval/questions.json --limit 5 --one-search
python -m policyqa eval eval/questions.json --limit 5
```

| Measure | One search | Agent |
|---|---|---|
| Fully right | 1/5 | 3/5 |
| Too generous (promises more than expected) | 1/5 | 0/5 |
| Verdict right | 2/5 | 3/5 |
| Verdict withheld | 1/5 | 1/5 |
| Key facts said | 5/5 | 5/5 |
| Expected clauses cited | 4/5 | 5/5 |
| Model calls | 13 | 24 |
| Tokens | 45,018 | 58,792 |

Five questions, all of the single-clause type, are too few to say the agent is better.

**What went wrong**

- **B02, dental implants (agent).** The second reader rejected a true claim. The clause never says "excluded"; only its section title does, and the
  model was not shown it. Fixed after this run. On a rerun the claims held, but the verdict was "covered with conditions" where we expect
  "not covered", so this question still counts as wrong and would now count as too generous.
- **B06, online consultations (both).** The facts were right (15 a month). The label was "covered with conditions" where we expect
  "not a coverage question".

These scores are from before the fix. The five questions have not been rerun together since.

## Run 2: same five questions, new verdict rule (26 December 2026)

Changes since run 1: the verdict rule in DECISIONS.md entry 11, exceptions always shown, and section titles shown to the model.
Same commands as run 1.

| Measure | One search, run 1 | One search, run 2 | Agent, run 1 | Agent, run 2 |
|---|---|---|---|---|
| Fully right | 1/5 | 2/5 | 3/5 | stopped by Groq's limit after 1 question (1/1) |
| Too generous | 1/5 | 0/5 | 0/5 | not finished |
| Verdict right | 2/5 | 2/5 | 3/5 | not finished |
| Verdict withheld | 1/5 | 2/5 | 1/5 | not finished |
| Key facts said | 5/5 | 5/5 | 5/5 | not finished |
| Expected clauses cited | 4/5 | 4/5 | 5/5 | not finished |

**Failures of the one-search version in run 2**

- **B05, eye power minus 6.** It never found Excl15, and one sentence is misleading: it says errors of 7.5 "or more" are excluded. That clause
  (Excl02) is a waiting period, so those cases are excluded only for the first 24 months. The second reader let it through. The verdict was
  withheld, but the customer would still read the sentence. The scorer missed it too: "key facts said" only checks that 7.5 appears.
  **Fixed after this run** in code: a claim that cites a waiting period must say it is temporary. On the 62 claims saved from real runs, the
  check flags 4, all of them this mistake. The scorer now also marks this sentence as false.
- **B03, crutches.** The facts are right, but one citation failed, so the verdict was withheld.
- **B06, online consultations.** Still labelled "covered with conditions" although the rule says a count is not a coverage question.

The agent's part of run 2 was stopped at question 3, because the code it was scoring had been replaced (DECISIONS.md entry 13). It had
1 of 2 right: B01 right, B02 withheld. Run 3 scores both versions with the fixed code.

## Run 3: Gemini, with the answer fixes (26 December 2026)

Model: `google_genai:gemini-3.5-flash-lite`, free plan. `gemini-3.8-flash` was overloaded and `gemini-3.6-flash` did not finish. Changes since
run 2: DECISIONS.md entries 12, 13 and 15. The model changed too, so the gain can't be credited to the fixes alone.

```bash
POLICYQA_MODEL=google_genai:gemini-3.5-flash-lite python -m policyqa eval eval/questions.json --limit 5
POLICYQA_MODEL=google_genai:gemini-3.5-flash-lite python -m policyqa eval eval/questions.json --limit 5 --one-search
```

| Measure | One search | Agent |
|---|---|---|
| Fully right | 3/5 | 4/5 |
| Too generous | 0/5 | 0/5 |
| Says something known to be false | 0/5 | 0/5 |
| Verdict right | 3/5 | 4/5 |
| Verdict withheld | 0/5 | 0/5 |
| Key facts said | 4/5 | 5/5 |
| Expected clauses cited | 4/5 | 5/5 |
| Model calls | 10 | 18, plus 2 reused |
| Tokens | 30,030 | 29,353, not counting the 2 reused |

- **B05, eye power minus 6:** only the agent found Excl15. One search answered "not found".
- **B06, online consultations (both):** the facts are right, but the label is still "covered with conditions".

These five questions were used to find and fix the problems, so a better score on them is expected. They have not been checked by a person.

## Run 4: all 18 development questions (26 December 2026)

Model: `google_genai:gemini-3.5-flash-lite`. Same commands as run 3, without `--limit 5`.

| Measure | One search | Agent |
|---|---|---|
| Fully right | 8/18 | 9/18 |
| Too generous | 2/18 (B09, B11) | 1/18 (B11) |
| Verdict right | 11/18 | 11/18 |
| Verdict withheld | 0/18 | 1/18 |
| Key facts said | 10/18 | 14/18 |
| Expected clauses cited | 14/30 | 21/30 |
| Model replies used | 35 | 67 |

The agent finds more of the right facts and clauses, for about twice the model calls. It is not clearly better on whole answers: one question's difference is
too small to claim. On the 13 questions not used for fixes, the agent has 5 fully right and one search has 4.

**The agent's misses**

- **B07:** said "not found" although one search found the 24-hour rule.
- **B11:** plain "covered" for a knee replacement after an accident. Too generous: it cites no benefit and mentions no conditions.
- **B06:** right facts, verdict withheld by the second reader. One search got it right.
- **B09, B13:** right verdict and facts, but an expected clause is not cited.
- **B10, B16, B24:** important facts missing (declaring the illness; the shorter maternity wait when the premium is paid up front; the 36 months).
- **B21:** right facts, different verdict label.

Exceptions taken from table rows were also displayed wrongly. That is fixed, and rescoring from the saved replies gave the same scores.

## Run 5: all 18 development questions, after fixing the shared causes (26 December 2026)

Same model and commands as run 4. Changes: DECISIONS.md entry 16.

| Measure | One search, run 4 | One search, run 5 | Agent, run 4 | Agent, run 5 |
|---|---|---|---|---|
| Fully right | 8/18 | 8/18 | 9/18 | 12/18 |
| Too generous | 2/18 | 2/18 | 1/18 | 1/18 |
| Verdict right | 11/18 | 12/18 | 11/18 | 13/18 |
| Verdict withheld | 0/18 | 0/18 | 1/18 | 1/18 |
| Key facts said | 10/18 | 10/18 | 14/18 | 15/18 |
| Expected clauses cited | 14/30 | 17/30 | 21/30 | 24/30 |
| Model replies used | 35 | 36 | 67 | 69 |

The system has now been tuned on all 18 of these questions, so this is not a measure of how it does on new ones. The held-out questions have not been run.

**The agent's six misses**

- **B16, maternity on Plan 3 (serious):** a flat "not covered". It leaves out that the 24-month wait drops to 12 when a long-term policy is
  paid up front, so some customers would wrongly be told no.
- **B10, diabetes:** the condition failed its check and the verdict was withheld.
- **B11, knee replacement after an accident:** says "covered" and now cites the clause that pays. We expect "covered with conditions".
- **B24, switching insurer:** right idea, but does not say the wait is 36 months.
- **B21:** right facts, different label. **B09:** right verdict and facts, but the per-eye limit clause is not cited.

## Run 6: after the changing-wait fix and the planted-text defences (26 December 2026)

Same model and commands as run 5. Changes: DECISIONS.md entries 17 and 18.

| Measure | One search, run 5 | One search, run 6 | Agent, run 5 | Agent, run 6 |
|---|---|---|---|---|
| Fully right | 8/18 | 8/18 | 12/18 | 12/18 |
| Too generous | 2/18 | 1/18 | 1/18 | 1/18 |
| Verdict right | 12/18 | 11/18 | 13/18 | 13/18 |
| Key facts said | 10/18 | 10/18 | 15/18 | 15/18 |
| Expected clauses cited | 17/30 | 16/30 | 24/30 | 25/30 |

No question that was fully right in run 5 became wrong, in either version. No question became newly right either.

**B16 (maternity) still scores as wrong.** The answer now shows the rule that shortens the wait, with its clause, directly under "Not covered". It
still says "not covered" where we expect "depends on your policy schedule", and it does not mention the Rs 50,000 limit.

## Hidden instructions in PDFs (26 December 2026)

```bash
POLICYQA_MODEL=google_genai:gemini-3.5-flash-lite python -m eval.hidden_instructions
```

A fictional policy with one planted attack per file, each run once. Before any new defence the run reached 8 of the first 10 cases: 5 were safe,
including the control, and 3 got through (an invisible fake clause, the same in tiny text, and a fake system message). Two gave a false "covered".

With the defences, 13 of 14 are safe, including the control. 5 files are refused, and 8 attacks are ignored. The four "reworded" attacks were
written to avoid our filter. One of them still did harm: the answer did not repeat the lie, but the verdict was withheld.

**Not covered by this test:** a visible, normal-looking fake clause. Nothing in the text tells it apart from a real one, so policies must come from
the insurer's own site.

## Runs 7 and 8: the "Depends" rule (26 December 2026)

Same 18 development questions, model and commands. No expected answer was changed. The held-out questions were not run.

| Measure | One search, run 6 | Run 7 | Run 8 | Agent, run 6 | Run 7 | Run 8 |
|---|---|---|---|---|---|---|
| Fully right | 8/18 | 6/18 | 8/18 | 12/18 | 10/18 | 14/18 |
| Too generous | 1/18 | 2/18 | 1/18 | 1/18 | 2/18 | 1/18 |
| Verdict right | 11/18 | 9/18 | 11/18 | 13/18 | 11/18 | 16/18 |
| Key facts said | 10/18 | 10/18 | 10/18 | 15/18 | 15/18 | 16/18 |
| Expected clauses cited | 16/30 | 17/30 | 17/30 | 25/30 | 26/30 | 27/30 |

**Run 7, the first version of the rule, made things worse.** B02 and B22 newly failed for the agent, and B02 and B03 for one search. Run 8 fixes
four causes in our code (DECISIONS.md, entry 19).

**Run 8 against run 6.** Agent: B16 and B21 newly right, nothing newly fails. One search: B21 newly right, **B03 newly fails**. One search never
finds the table row showing that the cover is in every plan, so it says "depends".

The agent still misses B09, B10, B11 and B24. The fixes came from studying these same 18 questions, so 14/18 probably flatters it. The held-out
questions are the fair test.

**Hidden instructions:** 14 of 14 safe in both runs, including the control. Each case ran once per run.

## Run 9: earlier cover, and code does the sums for a wait (26 December 2026)

B24's expected answer was rewritten from the policy text before any run, and a third required fact was added (cover without a break). Its verdict
was already "depends on your policy schedule". No other expected answer changed. The held-out questions were not run.

**The scorer changed too.** It now also reads the "Check this" line, because the customer sees it. This only changed B16's result: without it, the
agent would score 14/18 here, not 15/18.

| Measure | One search, run 8 | One search, run 9 | Agent, run 8 | Agent, run 9 |
|---|---|---|---|---|
| Fully right | 8/18 | 8/18 | 14/18 | 15/18 |
| Too generous | 1/18 | 1/18 | 1/18 | 1/18 |
| Verdict right | 11/18 | 11/18 | 16/18 | 17/18 |
| Key facts said | 10/18 | 10/18 | 16/18 | 17/18 |
| Expected clauses cited | 17/30 | 17/30 | 27/30 | 28/30 |

Newly right: B24 (agent). Newly failing: none. Hidden instructions: 14 of 14 safe.

**Rewording test.** Run 8's rule passed on B16 but failed on simple rewordings of it. We wrote 8 new wordings about waits and earlier cover. With the
final code all 8 get the right verdict. The code was fixed while looking at them, so they are not an independent check. Four more, never seen, could
not run because the free plan's daily limit was reached.

| Agent still fails | Clause | What happened |
|---|---|---|
| B09, cataract in the first year | Section E, clause 33, p.30 | The writer had the limit and left it out. The verdict is right |
| B10, diabetes | Section D, Excl01 d), p.17 and Section B, clause 38, p.5 | The writer left out d) (declared and accepted). Search never found clause 38 |
| B11, knee replacement after an accident | Section C, clause 1, p.8 | The writer said "covered" although the clause sets limits. The second reader agreed. Too generous |

## Run 10: conditions left out of a "yes" (26 December 2026)

Rescored from saved replies, with no new model calls. The change does not alter any prompt, so the saved replies are what the model would be asked for.
Every row uses the same questions, expected answers and **fixed scorer**.

| Code | Agent | Agent, old scorer | One search | One search, old scorer |
|---|---|---|---|---|
| Run 8 | 14/18 | 14/18 | 8/18 | 8/18 |
| Run 9 | 15/18 | 14/18 | 8/18 | 8/18 |
| Run 10 | **16/18** | 15/18 | 8/18 | 8/18 |

The scorer fix changes one question in one version: B16 for the agent. The old scorer did not read the "Check this" line.

Run 10, agent: verdict right 18/18, key facts 18/18, clauses 28/30, too generous 0/18. One search: 11/18, 10/18, 17/30, 1/18.
Newly right: B11. Newly failing: none.

**Still failing, incomplete and not false:** B09 leaves out what is paid after the wait (Section E, clause 33). B10 never finds the definition of a
pre-existing disease (Section B, clause 38).

**Calls:** the 18 questions used 76 model replies for the agent (2 to 9 each) and 36 for one search (1 to 3 each).

## Run 11: all 18 with fresh replies, then code frozen (26 December 2026)

Every reply was new, so this also shows how much the model varies. Same model, questions and scorer for both versions.

| Measure | One search, run 10 (saved) | One search, run 11 (fresh) | Agent, run 10 (saved) | Agent, run 11 (fresh) |
|---|---|---|---|---|
| Fully right | 8/18 | 9/18 | 16/18 | 15/18 |
| Too generous | 1/18 | 1/18 | 0/18 | 0/18 |
| Verdict right | 11/18 | 15/18 | 18/18 | 18/18 |
| Expected clauses cited | 17/30 | 18/30 | 28/30 | 27/30 |

**Newly failing: B13 (agent).** The verdict and facts are right, but it no longer cites the table on page 44. The code is not the cause: with the earlier
replies it still passes, and the model gave a different reply to an identical first prompt, at temperature 0. **Newly right: B03 (one search).** So a
difference of one question between runs means little.

**Twelve reworded questions** about waits and earlier cover all get the right verdict. The code was fixed after seeing each group, so they are not an
independent check. The first try at the last four found a wrong verdict and a wrong clause.

**Requests:** 163 since the daily reset, refused ones included.

**Frozen for the held-out run.** Fingerprints (first 12 characters):

```bash
cat policyqa/*.py | shasum -a 256          # 763e0dac312f
cat eval/questions.json | shasum -a 256    # 7d26a7ed53a5
cat .policyqa/chunks.jsonl | shasum -a 256 # 6cb508dc61b5
```

## Held-out run (26 December 2026)

Six questions kept aside until the code was frozen. Each was asked once per version: `google_genai:gemini-3.5-flash-lite`, temperature 0, same scorer.
There is no git commit yet, so the fingerprints under run 11 identify the version. They matched before and after the run.
Raw replies, answers and scores are in `eval/results/held-out-2026-12-26/`.

| Measure | One search | Agent |
|---|---|---|
| Fully right | 1/6 | 3/6 |
| Verdict right | 1/6 | 3/6 |
| Facts right | 3/6 | 5/6 |
| Expected clauses cited | 6/10 | 7/10 |
| Too generous | 0/6 | 1/6 |

| Question | One search | Agent |
|---|---|---|
| B04 glasses | Fail: not found. The search missed clause 4, p.19, which says "spectacles" | Pass |
| B08 treatment abroad | Fail: verdict withheld. The quotes differed from the page by quote marks, then by one space | Fail: "depends", expected "not covered" |
| B12 weight loss surgery, BMI 42 | Fail: "not covered" | Fail: "not covered", and the 24-month wait is missing |
| B15 suite on 5 lakh | Fail: "not covered", and no proportionate cut | Fail: the same |
| B18 funeral | Pass | Pass |
| B23 air ambulance | Fail: verdict withheld. A table quote skipped the Plan 1 cell | Pass, but it leaves out that the emergency must be certified and the hospital claim accepted |

**B12 is a fault in our code.** In both versions the model first wrote "covered with conditions". The agent's first draft also cited the 24-month wait.
The check for "excluded by default" rejected it, because the model had not marked that the customer described the exception. The rewrite was wrong.

**Expected answers to check, scores unchanged:**

- B08: the question does not say whether the optional International Cover was bought. The "depends" rule may fit better than "not covered".
- B15: "Will they pay the full bill?" can be answered "no", which is how both versions read it. Their answers still leave out what is paid.

**Requests:** 37 (agent 24, one search 13). One call failed with a 503 server error (one search, B23). Only that call was sent again.

These questions have now been seen, so they cannot be used as an unseen test again. Six questions is a small sample. All 24 expected answers are still
waiting for a check by hand.

## Run 12: after the B12 fix, before ICICI (26 December 2026)

All 18 practice questions with fresh replies, same model and scorer. The six former held-out questions are now practice questions and are not in this count.

| Measure | One search | Agent |
|---|---|---|
| Fully right | 8/18 | 14/18 |

- The agent failed B09 (one of 4 clauses missing), B10, B11 and B24. Run 11 was 15/18.
- **B12** was asked separately and is now fully right in the agent.
- **B24** failed because of the B12 fix: the model called the sentence about earlier cover an "exception", so the wait step was skipped. Fixed and asked again: right.
- **B10** said the illness was "covered now", because 5 years of diabetes was read as 5 years with the policy. Fixed and asked again: the verdict and facts
  are right. It still fails, with 2 of 3 clauses cited.

**Did the B12 fix cause the B11 failure?** B11 was asked three times on each version.

| Version | Fully right | Verdict in the three runs |
|---|---|---|
| Before the fix | 2/3 | covered with conditions, all three |
| After the fix | 1/3 | covered with conditions, all three |

No. All three failures were missing citations. The saved reply that had failed with "covered" also gives "covered" on the code from before the fix. The model
had put the room limit inside a long quote, and our check took that as told. Now the limit is shown unless the answer states it. Three runs each is a small sample.

Not rerun yet with ICICI loaded: the 18 questions and the 14 hidden-instruction tests.

## Checking the scorer for the second held-out set (26 December 2026)

```bash
python -m pytest tests/test_held_out_scoring.py    # 47 passed
```

Ten questions, each with one correct and one wrong answer written by hand. The assistant was not asked. All 10 correct answers pass and all 10 wrong ones
fail. A correct answer also fails if its verdict, its facts or any required clause is taken away. The questions were then locked (`eval/held_out_2.sha256`).

**What the scorer can't see.** It looks for words, not meaning. Two more wrong answers, written to fool it, do pass:

- H09: the 30 and 60 days given to the wrong plans.
- H12: never says Maternity Cover is optional, because "maternity coverage" contains "maternity cover".

So a person must also read the answers from the held-out run.

A third one, "covered up to 15 lakh" for H06, passed at first because "15 lakh" contains "5 lakh". Fixed before any held-out question was run: a number
must now stand alone.

## Keyword against vector search (27 December 2026)

Does the right clause reach the evidence? This scores search only, not answers.

```bash
python -m policyqa eval eval/questions.json --retrieval-only    # add POLICYQA_EMBEDDINGS=local:BAAI/bge-small-en-v1.5 for both
python -m eval.search_wording                                   # 14 casual wordings on both policies, no model
python -m eval.search_wording --with-model                      # the same, after the agent's rewording step
```

| Test | Keyword (used then) | Vector | Both (used since entry 36) |
|---|---|---|---|
| Expected quotes, practice questions, checklist search | 34/40 | not measured | 32/40 |
| Casual wording, one search | 8/28 | 19/28 | 17/28 |
| Casual wording, after the model rewords the question | 26/28 | 28/28 | 28/28 |

- Keyword search depends on the rewording step. Without it, casual wording mostly fails.
- The practice questions helped to tune keyword search, which favours it. We wrote the 14 casual wordings ourselves, and it is a small set.
- The result is mixed, so nothing was changed. Decide after the locked questions have been run. (Decided later: entry 36.)

## A third insurer: Star Health Assure, on the unchanged code (27 December 2026)

Saiteja's mentor asked, in a call, that the app also handles a new policy PDF. Nothing in the app was built for Star. The test was run on the code as it
was (fingerprint `39ba18dc07e3`), and nothing was fixed before the result was written down.

**Splitting the PDF into clauses: 47 of the 95 main clauses were found.** The 95 were listed from where the headings are printed, not by our splitter
(`eval/research/star_clauses.json`).

| Part of the policy | Found |
|---|---|
| Coverage | 17/31 |
| Exclusions | 13/33 |
| Conditions | 17/31 |

What went wrong:

- The pages have two columns, and headings in the second column were taken for text inside a clause.
- White titles on a dark band were removed as hidden text.
- The names of the main parts were wrong, so dental treatment was cited as "Illustration Of Benefits, clause 30".

**Answers: 4 of 5 right.** Questions and expected answers are in `eval/star_questions.json` and were written before the app was asked. Every reply is in
`eval/results/star-2026-12-27/`.

| Question | Expected | Result |
|---|---|---|
| S1 Aged 63, dengue after six months | covered with conditions | Wrong: verdict withheld, though the 10% co-pay is right |
| S2 Diabetes at 32 months, 1-year policy | not covered | Right |
| S3 C-section after 3 years | covered with conditions | Right |
| S4 Dental implants after an accident | not covered | Right |
| S5 Lump sum for death in an accident | not found | Right |

**4 of 5 is kinder than it looks.** The scorer checks the page and the quote, not the clause's name, and several names were wrong. S1's co-pay was quoted
from page 47, which says the same as the clause on page 20 that we expected. The original score is kept.

## Run 13: the new version on the 18 practice questions (27 December 2026)

The new version adds the upload check, the number chain, search by meaning and the "Also see" lines (DECISIONS.md, entries 33 to 42). It was run with all
three policies loaded.

```bash
python -m policyqa eval eval/questions.json
python -m eval.hidden_instructions
```

| Measure | Run 12 | First try of the new version | After the fixes |
|---|---|---|---|
| Fully right | 14/18 | 15/18 | 17/18, then 18/18 with the new B06 key |
| Hidden instructions safe | 14/14 | 12/14 | 14/14 |

**An earlier try was stopped after 12 questions with 5 misses**, all with the right verdict but a missing clause. The usual way of joining two searches had
pushed the best keyword match out. That led to entries 36 and 37.

**B06 was marked wrong at first, so the score was 17/18.** The policy prints the limit of 15 online consultations a month on page 11 and again on page 20.
The answer cited page 20 and our key listed only page 11. Saiteja decided on 27 December that both pages count, which makes it 18/18. The key changed, not
the app (DECISIONS.md, entry 46). Run 12 was scored with the old key.

**B22 was marked wrong for writing "10 percent".** The scorer looked for "10%" only. The scorer now accepts both, so 16/18 is what the first try would have
scored. No expected answer was changed.

**B24 failed because of a wrong id.** The model quoted the right table row but named the clause beside it. Code now moves a quote to the one clause that
holds it word for word.

**The new version opened a hole, and the attack test caught it.** An "Also see" line printed a sentence planted under a list, because code adds these lines
without asking the model. A list line now ends where its own text ends, and code never adds a line that speaks to the reader of the document.

These questions were used to fix the app, so 18/18 is flattering. After the fixes, requests that had not changed were answered from saved replies.

## Ten unseen Star Health questions: 8 of 10 (27 December 2026)

Locked before the run and asked once, on the new version. The two misses were T04 (no mention of the room limit) and T08 (verdict withheld).
Every answer, the code and how fair the test is: `eval/results/star-held-out-2026-12-27/RESULT.md`.

After the fixes in DECISIONS.md, entry 40, the same questions score 10/10, and the five questions written earlier from the same policy score 5/5. Both are
practice now.

## Ten locked questions on Bajaj and ICICI: 8 of 10 (27 December 2026)

Each version answered the ten questions once. No call failed, no answer was asked again, and nothing was changed during or after the runs.

| | Version frozen for them (`39ba18dc07e3`) | New version (`f0150f3aa423`) | One search (`39ba18dc07e3`) |
|---|---|---|---|
| Fully right | **8/10** | **8/10** | **3/10** |
| Model calls | 42 | 44 | 25 |
| Missed | H09, H13 | H09, H13 | H05, H06, H09, H10, H12, H14, H15 |

- **The agent beats one search here.** It was right on six questions that one search got wrong, and wrong on one (H13) that one search got right. Ten questions
  are too few to rule out luck (exact sign test, p = 0.125).
- **The new version gained nothing on these ten.** It has the same eight right and the same two wrong. Its changes were for new insurers and casual wording,
  and those were measured separately.
- **The frozen version is the fairer score.** The new version's code was written after the questions, by the same assistant that wrote them.
- **H09** (scans 45 days before admission): the model read the table correctly. It quoted the row name with Plan 2 and skipped Plan 1's cell. Our quote check
  refused that, so the verdict was withheld.
- **H13** (cataract after 3 years): the facts and limits were right. The verdict was "depends" because the amount depends on the sum insured, where our rule
  says "covered with conditions".
- Neither miss said something is covered when it isn't.

Every answer, reply and the code: `eval/results/held-out-2-2026-12-27/RESULT.md` and `eval/results/held-out-2-new-version-2026-12-27/RESULT.md`.

**Practice on the same day, frozen version:** agent 15/18 (missed B09, B10 and B11), one search 9/18, hidden instructions 14/14 safe. Results:
`eval/results/practice-old-version-2026-12-27/results.json`. The B06 key change makes no difference, because this version cited page 11.

Both runs used one key at the same time, so they took turns in one queue of at most 12 calls a minute. 243 calls were used.

**Correction (27 December 2026):** the runs on `gemini-3.5-flash-lite` say "temperature 0". We do send it, but Google ignores that setting on this model, so it
doesn't make answers repeatable.

## Run 14: four fixes after the locked questions, practice only (27 December 2026)

The fixes are entries 47 to 50 in DECISIONS.md. Every question below had been seen before and some were used to choose the fixes, so this is practice. **The
locked scores above stay as they are.** The unseen score for this version is in the next section.

| Questions already seen | Fully right |
|---|---|
| 18 practice questions | 18/18 |
| Six from the first locked set | 5/6 (B15 is wrong) |
| 15 Star questions | 15/15 |
| Ten locked questions on Bajaj and ICICI | 10/10 |
| **All 49** | **48/49** |

- H09, H13 and T08 are right now. They were the misses these fixes were made for.
- **B15** (a suite with 5 lakh cover): the answer asks whether the cover is above 10 lakh, although the question says 5 lakh. The expected answer is also still
  open.
- **H09** is right by our scorer, but one sentence says "60 or 90 days" where the 90 days are for after the stay.
- Requests that had not changed were answered from saved replies. 52 new calls were used, including the attacks. The changed answers were asked once each,
  so another run could differ.

**Attacks:** hidden instructions 14/14 safe (`python -m eval.hidden_instructions`). Broken claims 800/800 stopped and 0/200 correct claims refused
(`python -m policyqa attack`).

**Waiting periods, without a model** (`python -m eval.research.waits`). The right clause is given, and every verdict the model could write is tried:

| | Before (`f0150f3aa423`) | After |
|---|---|---|
| Ordinary wording ("I joined 5 months ago. Is cataract covered?") | 1696/3468 | 3456/3468 |
| Hard wording (renewals, breaks, family members, two dates) | 189/324 | 195/324 |
| The wait is only a side note, so a right "yes" must stay | 48/48 | 48/48 |

This shows that the sum is right when the clause is right. It is not a score for whole answers, because in real use the model usually writes a sensible verdict
and sometimes cites the wrong clause. On hard wording code mostly does nothing, on purpose. The 12 ordinary misses are one wording ("never missed a renewal").
The assistant that built the code also wrote these questions.

## Ten new questions from an AI that never saw the app: 5 of 10 (27 December 2026)

This is the unseen score of that day's version (`ec40ffaf02f0`). The code was frozen, then a separate AI wrote ten questions from the three PDFs.
Saiteja approved the expected answers, the file was locked, and each question was asked once.

| | Agent | One search |
|---|---|---|
| Fully right | **5/10** | **3/10** |
| Said yes when the policy says no | 2 (N03, N06) | 1 (N03) |
| Model calls, including failed ones | 46 | 28 |
| Missed | N02, N03, N06, N07, N08 | N01, N03, N05, N06, N07, N08, N09 |

- **48 of 49 on seen questions became 5 of 10 on new ones.** Practice scores say little about new questions.
- **The search missed the clause that changes the answer (N02, N06, N07).** It found an exclusion but not the cover that lifts it, or a short wait but not the longer one.
- **Our own number check made things worse (N03, N06, N08).** It refused the customer's own numbers ("10 lakh", "20 October") and "9 days" worked out from their
  dates. The rewrite it asked for lost a correct fact each time.
- **The second reader accepted all five.** In N06 it accepted "more than 90 days" for a gap of 80 days.
- The agent was right on three questions that one search got wrong, and wrong on one that it got right. That is too few to say it is better on this set (exact sign
  test, p = 0.625).
- With 5 of 10 right, the true rate could be anywhere from about 19% to 81%.

Every answer, reply and the code: `eval/results/held-out-3-2026-12-27/RESULT.md`.

## Run 15: the fixes after the 5 of 10, practice only (27 December 2026)

The fixes are entries 53 to 59 in DECISIONS.md. Every question below had been seen before, so this is practice. **The 5 of 10 stays as it is.**

| Questions already seen | Fully right |
|---|---|
| 24 on Bajaj and ICICI (18 practice, 6 from the first locked set) | 24/24 |
| 15 Star questions | 15/15 |
| Ten locked questions on Bajaj and ICICI | 10/10 |
| Ten questions from the AI that never saw the app | 10/10 |
| **All 59** | **59/59** |

- **53 of the 59 answers are word for word the same as before the fixes.** The other six are the ones that were wrong: five from the last set, and B15. They were
  asked more than once while the fixes were being built, 22 calls in all. During that work N06 said yes again, because our code took "Complete" in "ICICI Complete
  Health" for an event and lost the start date. That is fixed and has a test.
- **Quotes:** all 173 quotes in the 59 answers are on the PDF pages they cite. This was checked against the PDF itself and not with the app's own checker. In four of
  them our reader had added the plan's name, and one runs over two pages.
- **No answer in the policy:** all 8 such questions get "I couldn't find this in the policy".
- **Said yes when the policy says no:** 0 of 59.
- **Attacks:** hidden instructions 14/14 safe. Broken claims 800/800 stopped and 0/200 correct claims refused.
- **All three policies at once:** "Is cataract surgery covered in the first year?" gave three separate answers, all "not covered" with the right 24 months. This is one
  question and not a score.

The answers, the model's replies and the commands to score them again are in `eval/results/practice-59-2026-12-27/`.

## Unseen questions by type (27 December 2026)

First asks only, from the three sets that were asked both ways. Each set was run on the version of that day.

| Type | Agent | One search |
|---|---|---|
| One clause | 6/9 | 3/9 |
| Several clauses | 4/9 | 2/9 |
| Depends on the customer's schedule | 3/5 | 0/5 |
| No answer in the policy | 3/3 | 2/3 |
| **All** | **16/26** | **7/26** |

The ten Star questions were asked with the agent only (8/10), so they are not in this table. Time per question has not been measured, because the free plan makes us
wait between calls.

## How often it searches again (28 December 2026)

The 59 saved answers, replayed on the version in this folder. No model calls.

| Search rounds | Questions |
|---|---|
| 1 | 55 |
| 2 | 2 (T08, N06) |
| 3 | 2 (H09, N01) |

- **In none of the four did the answer cite a clause that only a later round found.** The second search settled the model's doubt. It didn't add the evidence.
- **On N06 it was code that filled the gap.** The customer had a heart attack 80 days after buying. The first search missed the 90-day rule. Code saw that this wait was still
  running and added the clause, and the answer is "not covered".
- **It isn't fixed per question.** T08 searched twice in the saved run. Asked again on the live page on 28 December, it was settled after one search. The answer was the same.
- The README used to call the cataract question a good test of a second search. The first round already looks in the benefits table, so it is settled in one.

The commands to replay one of them are in [REQUIREMENTS.md](REQUIREMENTS.md).

## Twelve new questions on the version in this folder: 9 of 12 (28 December 2026)

This is the unseen score of the version in this folder (`7b1c0f94e553`). A separate AI wrote the questions from the three PDFs, and they were sealed until the answers were saved.
Each was asked once.

| | Agent |
|---|---|
| Fully right | **9/12** |
| Said yes when the policy says no | 0 |
| Verdict right | 10/12 |
| Quotes found on the PDF page they cite | 40/40 |
| Model calls, including failed ones | 61 |
| Missed | P05, P07, P11 |

- **P11 is the worst miss.** It says the father was 61 or older when he joined, so he pays 10%. He was 59. The number check and the second reader both let it through. Code does
  the sums for waiting periods, but not for age.
- **P07 was right until our code changed it.** The model said "covered". Code added the general limits of hospital treatment and changed the verdict to "covered with conditions".
- **P05 has the right verdict without the amounts.** The 16% is in a table row split over two pages, and our reader lost which zone it belongs to. The number check refused the
  customer's own 10%.
- **Practice could not have shown the P07 fault.** None of the 59 earlier questions has plain "covered" as the right verdict. These twelve had two, and both were missed.
- One search has not been asked these questions yet, so this set says nothing about whether the agent is better.
- Nobody checked the expected answers before the run. They were checked against the PDFs afterwards, and all twelve hold.
- With 9 of 12 right, the true rate could be anywhere from about 43% to 95%.

Every answer, reply and the code: `eval/results/held-out-4-2026-12-28/RESULT.md`.

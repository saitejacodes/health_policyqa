# Ten locked questions, version frozen for them: 27 December 2026

**The agent got 8 of 10 fully right. One search got 3 of 10.** This is final. Later runs of these questions are practice and are never written here.

- Model: `google_genai:gemini-3.5-flash-lite`, temperature 0. 67 calls (42 agent, 25 one search), none failed. Each question was asked once per version
- Code fingerprint: `39ba18dc07e3` (copy in `code_as_scored/`), frozen before the questions were asked
- Policies: Bajaj My Health Care and ICICI Complete Health. The questions were locked on 26 December (`e700cce47422`)
- Every raw reply is in `raw_replies.jsonl`. In `answers.json` the folder path in front of each PDF name was shortened after the run. Nothing else changed
- This run and the new version's run used the same key, so they shared one queue of at most 12 calls a minute (`shared_calls.py.txt`)
- Check that nothing changed, from this folder: `shasum -a 256 -c SHA256SUMS`

Before this, the same code got 15 of 18 practice questions right (one search: 9 of 18) and ignored all 14 hidden instructions.

## The agent, question by question

| Question | Verdict | Expected | Clause cited | Result |
|---|---|---|---|---|
| H03 Asthma treated at home | not covered | not covered | Section C, clause 11, p.14 | Right. Asthma is on the list this cover leaves out |
| H05 Rafting on holiday | covered with conditions | same | Excl09, p.18 and Section C, clause 1, p.8 | Right. Says the exclusion is only for professionals |
| H06 Diabetes after raising the cover | covered with conditions | same | Excl01, p.17 and Table of Benefits, p.44 | Right. Yes for the first 5 lakh, not yet for the extra 5 lakh |
| H09 Scans 45 days before admission | withheld | depends on your policy schedule | Section C, clause 2, p.9 and Table of Benefits, p.44 | **Wrong.** See below |
| H10 Lost salary | not found | not found | none | Right |
| H11 Ambulance paid by the customer | covered with conditions | same | Section d.A, clause 8, p.16 | Right. 1% of the sum insured, at most Rs 10,000 |
| H12 Delivery after 4 years | depends on your policy schedule | same | Section d.B, clause 9, p.39 and Excl18, p.46 | Right. Says the cover is optional, gives both outcomes, and that the 36-month wait is over |
| H13 Cataract after 3 years | depends on your policy schedule | covered with conditions | Excl02, p.43 | **Wrong.** The facts are right, the verdict is not. See below |
| H14 High blood pressure at 2 months | not covered | not covered | Section e.i, clause 3, p.43-44 | Right. Uses the 90-day wait, not the 30-day one |
| H15 Tests for a kidney donor | not covered | not covered | Section d.A, clause 10, p.17-18 | Right. Quotes the line on screening the donor |

**H09.** The model had it right: Plan 1 pays for 30 days, Plans 2 and 3 for 60. The table row is stored as `Plan 1: 30/60 | Plan 2: 60/90 | Plan 3: 60/90`.
The model quoted the row name with Plan 2 only. That skips a cell, so our quote check said it was not word for word. This happened twice, so the verdict was
withheld. The fault is in our check, not in the model's reading.

**H13.** It says the wait is over and gives 10% of the sum insured, at most Rs 1 lakh for each eye. All of that is right. It then says "depends" because the
amount depends on the sum insured. Our rule keeps "depends" for a fact that changes whether it is paid, so the expected answer stands.

Neither miss told a customer that something is covered when it isn't.

## One search

| Question | Verdict | Expected | Result |
|---|---|---|---|
| H03 | not covered | not covered | Right |
| H05 | not found | covered with conditions | **Wrong.** Found the sports exclusion, but its reading was refused |
| H06 | depends on your policy schedule | covered with conditions | **Wrong.** Never gives the 36 months |
| H09 | withheld | depends on your policy schedule | **Wrong.** The same quote problem as the agent |
| H10 | not covered | not found | **Wrong.** Takes silence as a no |
| H11 | covered with conditions | same | Right |
| H12 | depends on your policy schedule | same | **Wrong.** The verdict and facts are right, but it doesn't cite the exclusion. A person might pass this one. The score is kept |
| H13 | covered with conditions | same | Right, where the agent was wrong |
| H14 | not found | not covered | **Wrong.** Its reading of the 90-day wait was refused |
| H15 | not found | not covered | **Wrong.** The clause was not found |

The agent was right on six questions where one search was wrong, and one search was right on one where the agent was wrong. On ten questions a gap like that can
still be luck (exact sign test, p = 0.125).

## How fair is this?

- The questions were locked before the run, and this code was frozen before they were asked.
- The questions, the expected answers and the code were written by the same assistant. No insurance expert has checked the answers.
- The same assistant read all 20 answers after the scorer and found no mark to change.
- Ten questions is a small test. With 8 of 10 right, the true rate could be anywhere from about 44% to 97% (exact 95% interval).

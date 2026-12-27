# Ten locked questions, new version: 27 December 2026

**The new version got 8 of 10 fully right.** This is final. Later runs of these questions are practice and are never written here.

**This is a weaker test than the old version's.** The new version's code was written after these questions, by the same assistant that wrote the questions. It
was not run on them before, but the writer knew them. The version frozen before the run is in `eval/results/held-out-2-2026-12-27/`. It also got 8 of 10.

- Model: `google_genai:gemini-3.5-flash-lite`, temperature 0. 44 calls, none failed. Each question was asked once, agent only
- Code fingerprint: `f0150f3aa423` (copy in `code_as_scored/`)
- Policies: Bajaj My Health Care and ICICI Complete Health. The questions were locked on 26 December (`e700cce47422`)
- Every raw reply is in `raw_replies.jsonl`. In `answers.json` the folder path in front of each PDF name was shortened after the run. Nothing else changed
- This run and the old version's practice run used the same key, so they shared one queue of at most 12 calls a minute (`shared_calls.py.txt`)
- Check that nothing changed, from this folder: `shasum -a 256 -c SHA256SUMS`

| Question | Verdict | Expected | Clause cited | Result |
|---|---|---|---|---|
| H03 Asthma treated at home | not covered | not covered | Section C, clause 11, p.14 | Right. Asthma is on the list this cover leaves out |
| H05 Rafting on holiday | covered with conditions | same | Excl09, p.18 and Section C, clause 1, p.8 | Right. Says the exclusion is only for professionals |
| H06 Diabetes after raising the cover | covered with conditions | same | Excl01, p.17 and Table of Benefits, p.44 | Right. Yes for the first 5 lakh, not yet for the extra 5 lakh |
| H09 Scans 45 days before admission | withheld | depends on your policy schedule | Section C, clause 2, p.9 and Table of Benefits, p.44 | **Wrong.** See below |
| H10 Lost salary | not found | not found | none | Right |
| H11 Ambulance paid by the customer | covered with conditions | same | Section d.A, clause 8, p.16 | Right. 1% of the sum insured, at most Rs 10,000 |
| H12 Delivery after 4 years | depends on your policy schedule | same | Section d.B, clause 9, p.39 and Excl18, p.46 | Right. Says the cover is optional and gives both outcomes |
| H13 Cataract after 3 years | depends on your policy schedule | covered with conditions | Excl02, p.43 | **Wrong.** The facts are right, the verdict is not. See below |
| H14 High blood pressure at 2 months | not covered | not covered | Section e.i, clause 3, p.43-44 | Right. Uses the 90-day wait, not the 30-day one |
| H15 Tests for a kidney donor | not covered | not covered | Section d.A, clause 10, p.17-18 | Right, but its quote is the line on costs before admission. The line on screening is the next one in the same clause |

**H09.** The first draft had the right verdict and the right days: Plan 1 pays for 30, Plans 2 and 3 for 60. The table row is stored as
`Plan 1: 30/60 | Plan 2: 60/90 | Plan 3: 60/90`. The model quoted the row name with Plan 2 only. That skips a cell, so our quote check said it was not word for
word and asked for a new draft. The second draft was refused for the same reason, and also gave a wrong outcome for Plan 1. The verdict was withheld.

**H13.** It says the wait is over and gives 10% of the sum insured, at most Rs 1 lakh for each eye. All of that is right. It then says "depends" because the
amount depends on the sum insured. Code asked it to correct this once, and it gave the same verdict again. Our rule keeps "depends" for a fact that changes
whether it is paid, so the expected answer stands.

Neither miss told a customer that something is covered when it isn't.

**Compared with the old version:** the same eight right and the same two wrong. On these ten questions the changes made nothing better and nothing worse.

## How fair is this?

- The questions, the expected answers and the code were written by the same assistant. No insurance expert has checked the answers.
- The same assistant read all ten answers after the scorer and found no mark to change.
- Ten questions is a small test. With 8 of 10 right, the true rate could be anywhere from about 44% to 97% (exact 95% interval).

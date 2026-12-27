# Twelve new questions, asked once: 28 December 2026

**The agent got 9 of 12 fully right.** This is final. The target was 10. Later runs of these questions are practice and are never written here.

**None of the three misses promised a payment that the policy refuses.** The worst one is P11. It told a customer his father pays 10% of the bill, when he doesn't.

- Model: `google_genai:gemini-3.5-flash-lite`. We send temperature 0, but Google ignores that setting on this model
- Commit `21ed1fb`, code fingerprint `7b1c0f94e553` (copy in `code_as_scored/`). Nothing changed during or after the run
- Questions sealed on 27 December, before this code was finished, and opened only after the run (`b9f60187b2a8`). Four each on Bajaj, ICICI and Star
- Calls: 61. 13 of these failed because Google's server was busy (error 503). Only those calls were sent again
- One search has not been asked these questions yet. Its result will go in a folder of its own
- Every raw reply is in `raw_replies-agent.jsonl`
- Check that nothing changed, from this folder: `shasum -a 256 -c SHA256SUMS`

## The answers

| Question | Verdict | Expected | Clause cited | Result |
|---|---|---|---|---|
| P01 Train fare to a hospital 700 km away | covered with conditions | same | Section C, clause 15, p.15 and Table of Benefits, p.44 | Right. Up to Rs 25,000, and the doctor must certify it |
| P02 Bill for a yearly check-up | not covered | same | Section C, clause 10, p.13-14 | Right. Cashless at network centres only |
| P03 Clinic fee of Rs 400 | depends on your policy schedule | same | Table of Benefits, p.44 and Section C, clause 10, p.12 | Right. No on Plan 1, yes on Plans 2 and 3 |
| P04 Time to clear the final bill | no verdict needed | same | Section E, clause 30, p.28 | Right. 3 hours |
| P05 Patna customer treated in Delhi | covered with conditions | same | Section f, clause 17, p.51 and Section d.B, clause 11, p.39 | **Wrong.** The verdict and both co-payments are right. The amounts, 16% and 10%, are missing |
| P06 Fixed cash for each day in hospital | depends on your policy schedule | same | Section d.B, clause 1, p.28 | Right. Only with the optional cover |
| P07 Admitted before a late premium was paid | covered with conditions | covered | Section f, clause 13, p.49 | **Wrong.** The answer says yes and gives the 15 days. The label is wrong |
| P08 Paying the premium by UPI | not found | same | none | Right |
| P09 Rehab after a stroke | covered with conditions | same | Section B, clause 26, p.19 | Right. Up to 20%, at listed centres |
| P10 PRP injections in the knee | not covered | same | Section C, clause 27, p.32 | Right |
| P11 Father aged 62, joined at 59 | covered with conditions | covered | Section B, clause 29, p.20 | **Wrong.** Says he was 61 or older when he joined, so he pays 10%. He was 59 |
| P12 Loan against the policy | not found | same | none | Right |

All 40 quotes in these answers are on the PDF pages they cite. 28 match as one piece. The other 12 are table rows or run over a page, and every piece of them was found.

## Why the three went wrong

**P11: the model got a sum wrong and nothing caught it.** The question gives a date of birth and a joining date. The model wrote that he was 61 or older at entry. The number
check passed it, because 61 is in the clause. The second reader accepted it. Code does the sums for waiting periods, but not for age.

**P07: our own code changed a right answer.** The model's draft said "covered". Code then added the general limits of hospital treatment under the answer, and changed the
verdict to "covered with conditions" because of them. P11 would have been changed in the same way even with the right age.

**P05: the 16% was cut off, and our number check removed the 10%.** The 16% is in a table row that starts on page 51 and ends on page 52. Our reader split it, so the
percentages lost the name of their row. The model searched three times and never gave the 16%. Its first draft had the 10%. The check refused it, because the customer said it and the
clause doesn't, and the new draft left it out.

**Practice could not have shown the P07 fault.** None of the 59 questions seen before had plain "covered" as the right verdict. These twelve had two, and both were missed.

## How fair is this?

- The questions and expected answers were written by a separate AI that saw only the three PDFs, the verdict rules and a list of topics to avoid. It never saw the app.
- The AI that built the app chose the mix of questions and the topics to avoid. It did not open the questions until every answer was saved.
- **Nobody checked the expected answers before the run.** The AI that built the app checked them against the PDFs afterwards, and all twelve hold. It changed no expected
  answer and no mark. No insurance expert has checked them.
- P07 is the mark most open to argument, because hospital treatment does have limits. The mark stays.
- Twelve questions is a small test. With 9 of 12 right, the true rate could be anywhere from about 43% to 95% (exact 95% interval).

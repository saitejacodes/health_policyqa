# Ten new questions, asked once: 27 December 2026

**The agent got 5 of 10 fully right. One search got 3 of 10.** Both are final. Later runs of these questions are practice and are never written here.

**Two of the five misses are the serious kind.** N03 and N06 told the customer they would be paid when the policy says they won't.

- Model: `google_genai:gemini-3.5-flash-lite` for both. We send temperature 0, but Google ignores that setting on this model
- Code fingerprint: `ec40ffaf02f0` (copy in `code_as_scored/`). It was frozen before the questions were written, and nothing changed during or after the run
- Questions locked before the run (`dc5e175dfa6b`), four on Bajaj, three on ICICI, three on Star
- Calls: 46 for the agent and 28 for one search. 2 and 7 of these failed because Google's server was busy (error 503). Only those calls were sent again
- Every raw reply is in `raw_replies-agent.jsonl` and `raw_replies-one.jsonl`
- Check that nothing changed, from this folder: `shasum -a 256 -c SHA256SUMS`

## The agent

| Question | Verdict | Expected | Clause cited | Result |
|---|---|---|---|---|
| N01 Medicines 75 days after coming home | depends on your policy schedule | same | Section C, clause 3, p.9 and Table of Benefits, p.44 | Right. 60 days on Plan 1, 90 on Plans 2 and 3 |
| N02 CPAP machine for home | not covered | covered with conditions | Section D, clause 5, p.19 | **Wrong.** Missed the clause that pays up to Rs 10,000 |
| N03 Admitted again after 9 days | covered with conditions | not covered | Section C, clause 13, p.14 | **Wrong, says yes.** Gives the 15-day rule but doesn't apply it |
| N04 Premium and income tax | not found | not found | none | Right |
| N05 Liver damage from drinking | not covered | not covered | Excl12, p.45 | Right |
| N06 Heart attack on day 80 | covered with conditions | not covered | Critical Illness, p.29 | **Wrong, says yes.** Says day 80 is after the 90-day wait, and missed the 90-day wait on heart treatment |
| N07 Crepe bandages and cold packs | not covered | depends on your policy schedule | Section f, clause 28, p.54 | **Wrong.** Missed the Claim Protector option |
| N08 Back injection, joined at 63 | covered with conditions | same | Section B, clause 26, p.19 and Co-payment, p.47 | **Wrong.** The verdict and the 10% are right. The Rs 40,000 limit is missing |
| N09 HPV vaccine | not covered | not covered | Excl 31, p.32 | Right. Gives the exception for bites |
| N10 Days to send in the bills | no verdict needed | same | Section D, clause 2, p.34 | Right. 15 days |

## Why the five went wrong

**The search missed the clause that changes the answer: N02, N06 and N07.** Each time it found one clause and missed a second one in another
section: Bajaj's cover for medical aids (p.14), ICICI's list of illnesses with a 90-day wait (p.43) and ICICI's Claim Protector option (p.41). The step that
asks "is this enough?" said yes at once for N02 and N07. For N06 it searched again, but for limits.

**Our own number check made things worse: N03, N06 and N08.** It refuses any number that is not in the quoted policy text or, in a summary, in the question.
Here it refused the customer's own numbers and a number worked out from their dates. Then it asked for a new draft, and the new draft was worse.

- **N08:** the first draft had the right verdict, the Rs 40,000 and the 10%. The check refused it for saying "10 lakh", which is in the question.
- **N03:** the first draft said the gap was "only 9 days". The check refused the 9. The verdict was already wrong, but the new draft also dropped the fact that showed it.
- **N06:** the first draft said the critical illness money is not paid, which is right. The check refused the customer's dates. The new draft said both are paid.

The second reader accepted all five answers. In N06 it accepted "more than 90 days" for a gap of 80 days.

## One search

Right on N02, N04 and N10. Wrong on N03 (said yes), N05 and N09 (found nothing), N07 (same miss as the agent), N08 (no Rs 40,000), N01 (verdict withheld) and N06
(right verdict, one clause not cited).

The agent was right on three questions that one search got wrong (N01, N05, N09). One search was right on one that the agent got wrong (N02). That is too few to say
the agent is better on this set (exact sign test, p = 0.625).

## How fair is this?

- The questions and expected answers were written by a separate AI that saw only the three PDFs, the verdict rules and a list of topics to avoid. It never saw the app.
- The AI that built the app chose the mix of questions and the topics to avoid, checked every expected answer against the PDFs, and read all the answers after the
  scorer. It changed no expected answer and no mark.
- Saiteja approved the expected answers before the lock. No insurance expert has checked them.
- N02 is the expected answer most open to argument, because the PDF also lists CPAP equipment on p.42. The agent's answer didn't use that page.
- Ten questions is a small test. With 5 of 10 right, the true rate could be anywhere from about 19% to 81% (exact 95% interval).

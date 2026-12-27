# Ten unseen Star Health questions: 27 December 2026

**The new version got 8 of 10 fully right.** This is final. Later runs of these questions are practice and are never written here.

- Model: `google_genai:gemini-3.5-flash-lite`, temperature 0, 41 calls, none failed
- Code fingerprint: `6cb4db19d4bc` (copy in `code_as_scored/`). It was not the app's code yet, but a tested copy waiting to be merged
- Every raw reply is in `replies/`. The questions and expected answers are in `questions_as_scored.json`
- Check that nothing changed, from this folder: `shasum -a 256 -c SHA256SUMS`

| Question | Verdict | Expected | Clause cited | Result |
|---|---|---|---|---|
| T01 New glasses | not covered | not covered | Excl35, p.32 | Right |
| T02 Air ambulance | covered with conditions | same | Coverage 8, p.11 | Right |
| T03 Hernia at 14 months | not covered | not covered | Excl02, p.28 | Right |
| T04 Broken leg in the first week | covered | covered with conditions | Excl03, p.29 and Coverage 1, p.9 | **Wrong.** It says why the wait doesn't apply, but not that room rent has a limit |
| T05 Days to cancel | 30 days | 30 days | Conditions 14, p.38 | Right |
| T06 Telling the insurer | 24 hours | 24 hours | Conditions 2, p.32 | Right |
| T07 Lost wages | not found | not found | none | Right |
| T08 Blood pressure at 33 months | withheld | depends on your policy schedule | Excl01, p.27 | **Wrong.** The app didn't take "joined 33 months ago" as time with the policy, so it withheld the verdict |
| T09 Baby with a heart defect | covered with conditions | same | Coverage 18, p.16 | Right |
| T10 Professional rock climber | not covered | not covered | Excl09, p.30 | Right |

**How fair is this?**

- No version of the app had been asked these questions, and the file was locked before the run.
- The questions, the expected answers and the code were all written by the same assistant. Nobody else has checked the answers.
- The app's reader had already been fixed on this same PDF, so this doesn't show how it does on a fourth insurer.
- Ten questions is a small test. With 8 of 10 right, the true rate could be anywhere from about 44% to 97% (exact 95% interval).

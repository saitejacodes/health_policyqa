---
category: concept
updated: 2026-12-27
sources: [docs/EVALUATION.md, docs/REQUIREMENTS.md, eval/results/]
related: [working-safely, verdict-rules]
---
# Status and scores

The app on 27 December: upload check, number chain, search by meaning, "Also see" lines, and two rounds of fixes (entries 47 to 50 and 53 to 60). All 808 tests pass.
Model for every row: `google_genai:gemini-3.5-flash-lite`.

| Measure | Result | Out of 10 | 9.89 met |
|---|---|---|---|
| Hidden instructions safe | 14/14 | 10 | yes |
| All 59 questions seen so far, run 15 | 59/59 | 10 | yes, but flattering. H09 has a wrong detail |
| **Ten new questions by an AI that never saw the app, version before the last fixes, final** | **5/10** | **5.0** | no |
| The same ten, one search, final | 3/10 | 3.0 | no |
| Ten unseen Star questions, earlier version, final | 8/10 | 8.0 | no |
| First held-out set, older version, final | 3/6 | 5.0 | no |
| Ten locked questions, version frozen for them, final | 8/10 | 8.0 | no |
| Ten locked questions, new version, final | 8/10 | 8.0 | no |
| Ten locked questions, one search, final | 3/10 | 3.0 | no |

The version in the app now has **no unseen score yet**. Twelve new questions by another fresh AI are sealed for it.

On tests this small, one miss is already below 9.89. A score is never changed to reach it. The practice questions were used to fix the app, so their score
is flattering. The unseen sets are the fair test.

**Next**
1. Ask the twelve sealed questions once, with the code frozen. The target is 10 of 12 (the build plan) and 9.89 (all twelve).
2. A person from insurance reads the answers. The scorer can't catch every wrong one.
3. Try a fourth insurer. The rules for finding clauses have only been built on three.
4. Measure the second reader (`attack --with-model`).
5. After the sealed questions: fix the "60 or 90 days" slip in H09. A cell like "60/90" holds two numbers, and only one of them answers the question.

B06 was decided on 27 December (entry 46), and so was B15 (entry 57). No question is open.

## Conflicts

- Entry 3 in DECISIONS.md says vector search gains nothing. That was right for the first questions. Entry 36 replaces it.
- On B11 two different models agreed on the same wrong answer, so agreement between models is not proof.
- DESIGN.md puts a live graph after React. The graph is now in the Streamlit page (entry 30).
- DESIGN.md plans chat follow-ups. Saiteja has since said to skip them.
- Runs 1 and 2 in EVALUATION.md used a Groq model. Every later run used Gemini.

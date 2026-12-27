---
category: gotcha
updated: 2026-12-27
sources: [docs/DECISIONS.md, docs/EVALUATION.md, policyqa/llm.py]
related: [system-map, working-safely]
---
# Traps

- **Saved replies depend on the model name.** With another `POLICYQA_MODEL`, every saved reply misses and new calls are made.
- **The model varies between runs.** The same question can cite different clauses. A difference of one question between runs means little. We send
  temperature 0, but [Google ignores that setting](https://aistudio.google.com/docs/whats-new-gemini-3.6?generate-content=true) on Gemini 3.5 Flash-Lite.
- **The free plan resets at 13:30 India time.** One question uses 2 to 9 calls.
- **ICICI's PDF joins words**, such as "includingLoyalty". That is why quotes may differ in spacing.
- **The number of months is often in a table far from its clause.** For Bajaj it is on page 44.
- **The scorer looks for words, not meaning.** A wrong answer can pass, so read the answers too.
- **Clause rules fit three insurers** (Bajaj, ICICI, Star). For a fourth, run `python -m policyqa clauses` and compare with the PDF.
- **`test_held_out_scoring.py` is skipped on GitHub**, because nothing is ingested there. Run it locally after `ingest`.
- **`policies/ready/` goes stale.** After changing `ingest.py` or a PDF, run `python policies/make_ready.py`, or the page keeps showing the old clauses.
- **`.policyqa/chunks.jsonl` holds full folder paths.** Never publish it. `make_ready.py` keeps only the file name.
- **A question that searched twice may not do it again.** The model decides. T08 did in the saved run and didn't on the live page on 28 December. For a demo, replay the saved replies.
- **Streamlit's free hosting is slow at reading PDFs.** One took 130 seconds there. That is why three policies are read in advance (entry 63).
- **Search by meaning downloads its model file once.** Run one question online before a demo without internet.
- **Lines added by code skip the model.** The first version of "Also see" printed planted text. Run the attack test after changing `linked.py`.
- **A chat box pinned to the bottom makes Streamlit scroll past the verdict.** Ours sits inside a container.
- **The policy name on the web page is the file name.** Rename `icici.pdf` to something readable before a demo.
- **Check a summary's numbers against the quoted cells, not the whole table row.** The reader sees the whole row, and it holds other plans' numbers.
- **A cited wait may be only a side note.** The wait for old illnesses says nothing about dengue. Any new rule about waits must ask first if the wait applies.
- **The second reader needs each outcome introduced by its own words.** It refused a right "if no", because it was shown with the words for the "if yes".
- **Two runs on one key need one queue.** Each run waits between its own calls only, so two at once can pass the 15 calls a minute limit.
- **Asking for a rewrite can make an answer worse.** The number check refused "10 lakh" from the question, and the rewrite dropped a correct fact (N03, N06, N08).
  Where code can repair a claim safely, it does that and doesn't ask again (entries 53 and 57).
- **Test with the full policy names.** A rule that looks for the word "complete" also matches "ICICI Complete Health". That hid a start date, and N06 said yes again.
- **Two dates in a question are often not about the policy.** They can be a hospital stay. Only words such as "my policy started on" make the first one the start.
- **Star's PDF gives list titles after the lists.** So the text above "List I" is List I, and the text below it is List II.
- **Word lists have two ways to be wrong.** Adding "bitten" for a dog bite also let "bitten by a mosquito" through. Test each new word in both directions.
- **A date without a year needs today's date.** `dates.today` is fixed in the tests (conftest.py). From October 2027 the saved replies of N06 may no longer fit.
- **A replay can hide a crash.** A script that counts "needs a new call" must say so separately when the code itself fails.
- **"Everything settled" can be wrong.** The judge stops when it finds one clause that answers the question, even if another clause lifts it (N02, N07). Code now adds
  that clause, but only if the policy says so in words like "waived" or "will become payable".

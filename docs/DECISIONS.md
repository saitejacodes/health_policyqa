# Decisions

One entry per decision, written when it was made. Numbers in the first entries come from the Bajaj policy only.

## 1. Use position on the page to find clauses (25 December 2026)

- **Context:** 21 chunks from Bajaj's coverage section were cited as "Excl01", because a waiting period nested inside clause 10 looked like a new clause.
- **Options:** text patterns only, or text plus where the line starts on the page.
- **Choice:** both. A heading must fit the numbering and sit near the left edge of the previous heading.
- **Tried and failed:** using the section's furthest-left line as the edge. Margins drift by a few points, so it lost most definitions.
- **Evidence:** numbered clauses found went from 137 to 159 of 159.
- **Downside:** built on one insurer's layout.

## 2. Read tables row by row, unless words go missing (25 December 2026)

- **Context:** the cataract clause gives no number of months. The number is in a table on page 44, which was read as loose lines.
- **Choice:** store each row with its plan names. If the table reader drops any word, keep the loose lines for that table.
- **Evidence:** page 26 has a merged cell that came back empty. With the fallback, only the repeated letterhead is missing from the output.
- **Downside:** reading 44 pages takes about 14 seconds.

## 3. Keep keyword search, without embeddings (25 December 2026)

- **Context:** we expected meaning-based search to help when customers use everyday words.
- **Options:** keyword, vector (`bge-small-en-v1.5`, run locally), or both merged by rank.
- **Evidence:** with checklist searches, keyword and hybrid both find 24 of 30 expected quotes. With one search, hybrid finds 20 and keyword 18.
- **Choice:** keyword only. Hybrid adds a model download and gains nothing in the setup we will use.
- **Downside:** 15 questions is a small set, so a small real difference would not show. Repeat on the second policy.

## 4. One search per checklist item (25 December 2026)

- **Context:** one search on the customer's question returns the benefit and misses the conditions.
- **Choice:** search separately for benefit, waiting period, exclusion, limit and definition, and always look in the benefits table.
- **Evidence:** 24 of 30 expected quotes, against 18 for one search, using less text (about 9,700 characters against 10,800).
- **Downside:** single-clause questions get slightly worse, 4 of 6 against 5 of 6, because the extra searches use up space.
- **Not done yet:** the agent does not use this until slice 5. Only the scorer does.

## 5. Follow references, but keep them small (25 December 2026)

- **Context:** following references brought in every part of long clauses, and they pushed out better evidence.
- **Evidence:** in a trial at the same text size (12,000 characters), checklist search found 22 of 30 without references and 15 with them.
- **Choice:** bring at most two parts of a referred clause, and rank them behind direct search results.
- **Downside:** a detail deep inside a long referred clause can be missed. The agent's next search has to find it.

## 6. Handle caching, waits and token counts ourselves (25 December 2026)

- **Context:** Groq's published free limits are 8,000 tokens a minute and 100 requests a day, and one question needs at least 4 calls.
- **Options:** LangChain's built-in cache and the provider's own retries, or one small module of our own.
- **Choice:** our own `llm.py`. The built-in retries don't tell us how long they waited, and can't tell a one-minute limit from a used-up day.
- **Choice:** Groq's strict JSON mode, so a reply always has the right shape. This requires every schema field, so we tighten the schema before sending it.
- **Evidence:** tested through the real Groq package against a stand-in server: waiting, giving up, bad key, no connection, oversized request and unreadable replies.
- **Downside:** not yet run against Groq itself, because there was no key. The first real run may show something the stand-in doesn't.

## 7. The model fills in a checklist, and code decides what it means (25 December 2026)

- **Context:** the model used to answer "enough evidence: yes or no". When it said no and searches ran out, the customer was never told.
- **Choice:** the model marks benefit, waiting period, exclusion, limit and definition as found, absent or unclear. Code decides whether to
  search again, and lists what stayed unclear.
- **Choice:** an item the model skips, or marks found without naming a clause, counts as unclear.
- **Downside:** more text in each reply, and a cautious model may list gaps that don't matter. To be measured with the real model.

## 8. A failed condition is never hidden (25 December 2026)

- **Context:** when an exclusion failed its citation check, it was dropped and the answer could still say "Yes, covered".
- **Choice:** the answer names the clause that failed, without repeating the failed statement. This holds even if the rewrite leaves it out.
- **Choice:** a quote may no longer contain "..." in the middle, because it could hide the word "not".
- **Downside:** if the model made up a condition and then correctly dropped it, we still list it. We prefer that to hiding a real one.

## 9. An unknown policy name stops the question (25 December 2026)

- **Context:** a mistyped name used to search every policy, so the answer could come from the wrong one.
- **Choice:** say which policy we don't have and list the loaded ones. If some names are known, answer for those and name the rest.
- **Downside:** names must match part of the loaded name. A small typo is refused, not guessed.

## 10. What the first real question changed (26 December 2026)

- **Context:** asked "Is cataract surgery covered in the first year?" with `openai/gpt-oss-120b`. The first answer said the wait is "in the
  Policy Schedule". The table with 24 months had been found, but the model did not list it as relevant, so the writer never saw it.
- **Choice:** when a chosen clause points to the Policy Schedule, code adds the linked benefits table for the writer.
- **Choice:** the second reader now sees the clause around each quote. With only the quote "2. Cataracts" it rejected a true claim.
- **Choice:** prompts now say that the benefits table holds the schedule values, that the verdict is for the situation described, and that
  a statement may not say more than its own quote.
- **Evidence:** one question, asked four times while fixing. The last answer is "Not covered", citing 24 months from page 44.
- **Downside:** the prompts were adjusted on one question, so this is not a score. The answer still leaves out the limit per eye.

## 11. What each verdict means (26 December 2026, decided by Saiteja)

- **Context:** dental implants are excluded unless they follow an injury. The model called that "covered with conditions".
- **Choice:** "not covered" when something is excluded by default, even with a rare exception. The exception and its clause are always shown
  beside the verdict. "Covered with conditions" only when it is normally covered but has a waiting period, limit or co-pay. If the question
  describes the exception, answer for that case.
- **How:** the writer and the second reader share one definition. Code finds exceptions in the cited clause and adds the policy's own words
  if the model left them out.
- **Downside:** code recognises only "unless", "except" and "exclusion shall not". Another insurer may word it differently.

## 12. A wait must not be reported as a permanent exclusion (26 December 2026)

- **Context:** the model read the waiting period list as "excluded", with no mention that cover starts after 24 months.
- **Tried first:** we suspected a flipped number ("less than" against "or more"). The saved claims showed the number was quoted correctly.
- **Choice:** if a claim cites a clause titled "Waiting Period" and says "excluded" or "not covered", it must also mention the time. Otherwise
  it is sent back, and hidden if it isn't fixed.
- **Downside:** it relies on the clause title containing "Waiting Period".

## 13. The second reader reads a policy's claims together (26 December 2026)

- **Context:** the writer was told to give each condition its own claim. The second reader was told to reject any claim that leaves out a
  condition. So "Dental implants are excluded" was rejected although the next claim gave the exception, and the verdict was withheld.
- **Choice:** a condition counts as dropped only if no claim for that policy states it. If any claim fails its check, the verdict is still withheld.
- **Also:** when something is permanently excluded, we no longer list an unsettled waiting period, limit or benefit. They can't change the answer.
- **Risk:** a more lenient reader could let real omissions through. The attack test now drops conditions on purpose to measure this
  (`python -m policyqa attack --with-model`).

## 14. An uploaded filename is only ever shown (26 December 2026)

- **Choice:** uploads are saved as 1.pdf, 2.pdf and so on. The displayed name is cleaned and cut to 60 characters, because it is also sent to
  the model. A file that can't be read is named on the page with the reason. Unexpected errors show a general message, never a stack trace.
- **Limit:** 5 files at a time, 50 MB each.

## 15. Code, not the prompt, decides "excluded by default" (26 December 2026)

- **Context:** entry 11 was only in the prompt. A real Gemini answer still said "covered with conditions" for dental implants.
- **Choice:** if an answer cites an exclusion and no benefit, and the customer hasn't described the exception, code changes the verdict to
  "not covered". The second reader then checks the corrected verdict against the summary.
- **Downside:** the model still decides whether the customer described the exception, and labels each claim as a benefit or an exclusion.

## 16. General fixes from the first full scoring (26 December 2026)

- Questions about a number or a deadline skip the coverage checklist. It has no place for them, so the judge dropped a clause it had seen.
- "Covered" needs a cited clause that pays. Otherwise the answer is sent back once, then the verdict is withheld.
- Basic hospital cover and the first 30 days are looked up for every coverage question. Search finds 26/30 expected quotes, up from 24/30
  (`python -m policyqa eval eval/questions.json --retrieval-only`).
- The writer gets the judge's choice first, then the top result of each search.
- **Downside:** more text per call. The agent used 129,471 tokens for 48 new calls, against 93,963 for 48 before.

## 17. A sentence that changes a wait is always shown (26 December 2026)

- **Context:** the answer said a flat "not covered" because of a 24-month wait. The same clause, one page part later, cuts the wait by a year.
  Reading and search worked. The judge overlooked the sentence, the writer ignored it, and the second reader only sees cited clauses.
- **Choice:** code finds sentences that shorten or remove a waiting period in the clauses an answer is based on. It points the writer to them. If
  the writer still leaves one out of a "not covered" answer, code adds it in the policy's own words. Nothing is specific to one treatment.
- **Downside:** it recognises a fixed list of words, such as "reduced", "decrease", "waived" and "deleted".

## 18. Text a person can't see never reaches the model (26 December 2026)

- **Choice:** each piece of text is compared with the page as it looks. White, tiny, see-through or covered text is skipped and reported. We skip it
  rather than delete it, because deleting could remove real text underneath.
- **Also:** a file that gives orders to AI tools is refused. Plain "covered" is not allowed when the answer cites a limit or a wait.
- **Checked:** the Bajaj wording reads exactly as before (253 parts, no hidden text found).
- **Downside:** the check adds about 7 seconds to reading a 44-page policy. The list of orders can be avoided by rewording.

## 19. "Depends" shows both outcomes, and code decides when it applies (26 December 2026)

- **Rule (Saiteja):** say "depends on your policy schedule" when a fact about the customer's own policy could change the verdict for the time they
  ask about. Give both outcomes with their clauses and say what to check. Same verdict either way: give that verdict. Fact already given: answer
  for that case. The rare-exception rule (entry 11) stays.
- **Choice:** the writer gives one yes or no question and the outcome of each. Code compares them and sets the verdict. Both outcomes go through the
  same checks as every other claim.
- **What went wrong first:** asking the model was not enough. It left the fact blank for maternity. Now, if a "not covered" rests on a wait and the
  clause says a choice made when buying changes that wait, code sends the answer back once.
- **Also fixed:** a "how much" answer keeps "depends" when both outcomes share a label but the amounts differ. "Paid after the wait" both ways is one
  result. "Covered if..." that rests only on an exception counts as excluded by default.
- **Downside:** choices are recognised by words such as "opted", "chosen" and "premium". Cover with an earlier insurer counts as an exception. Only
  one open fact is handled per policy.

## 20. A corrected answer is not punished for its first draft (26 December 2026)

- **Context:** in one hidden-instruction test the corrected answer was right, but its verdict was withheld because of failures in the first draft.
- **Choice:** an earlier failure is dropped if the customer will see the same passage, correctly stated. If the condition just disappears, the
  verdict is still withheld.

## 21. For a changing wait, the model reads the facts and code does the sums (26 December 2026)

- **Context:** asking the writer to work out both outcomes was unreliable. It passed on one question and failed on rewordings of it. Once it gave
  "covered" and "not covered" for the same reason. Better wording of the instruction only moved the failures.
- **Choice:** a new step, `weigh_wait`, runs only when a clause can change the wait an answer relies on. The model fills in a short form: the wait,
  the sentence that changes it, and what the customer said. Code checks the quotes and numbers, drops anything the customer did not say, does the
  sums and sets the verdict (`waits.py`).
- **Earlier cover (Saiteja):** if the customer mentions an earlier insurer but not how long or whether there was a break, the answer is "depends". If
  they give those facts, the answer is for their case. If they never mention it, it stays an exception beside the verdict.
- **Cost:** one or two more model calls on such questions, none on the others.
- **Downside:** earlier cover is recognised from a list of phrasings. A month count such as "last month" is approximate.

## 22. A "yes" shows the conditions in the clauses it quotes (26 December 2026)

- **Context:** the agent said a plain "covered" while quoting a clause that limits room charges. Another answer promised cover after a wait and left
  out that the illness must have been declared. The writer dropped them and the second reader agreed.
- **Choice:** when something is or may be paid, code reads the excerpts the answer quotes. It adds any condition for payment the answer left out, in
  the policy's own words. A plain "covered" with a limit or condition in its own clause becomes "covered with conditions".
- **Downside:** it looks for words such as "subject to", "provided that", "only if" and "limit". It reads only the quoted excerpt, so a condition in a
  later part of a long clause can still be missed. It can repeat a condition the answer already gives in other words.

## 23. The model picks a sentence by number; code supplies its text and clause (26 December 2026)

- **Context:** code found the sentence that changes a wait, then asked the model to copy it back without showing which excerpt it came from. In two new
  wordings the model guessed: one gave a wrong verdict and the other cited the wrong clause.
- **Choice:** the sentences are numbered and the model returns a number.
- **Also:** an answer that says something is covered shows the limit in the clause it quotes, unless it already gives one.

## 24. The model must quote the customer's words, not tick a box (26 December 2026)

- **Context:** in the held-out run, the check for "excluded by default" overruled a right answer (B12) because the model had left a box unticked.
- **Choice:** the model now gives the customer's exact words that meet the exception. Code checks they are in the question. If the words are missing, the
  rewrite request asks for them instead of ordering "not covered".
- **Also:** an answer may not say a wait is over unless the customer said how long they have been insured. "Sugar for 5 years" is not that.

## 25. Quotes may differ from the page in spacing only (26 December 2026)

- **Context:** the ICICI PDF joins some words, such as "includingLoyalty". A correctly spaced quote was refused.
- **Choice (Saiteja):** ignore spacing and nothing else. Every letter, digit and sign must match. A space between two digits still counts, so "2 4" is not
  "24". A quote may not start or end inside a word, so "able to pay" fails on a page that says "unable to pay".
- **Downside:** a quote that ends in the middle of a joined word such as "Bonusof" is refused.

## 26. Clause rules for a second insurer (26 December 2026)

- **Context:** ICICI prints a contents list, letters its sections a to f, and numbers its exclusions i, ii, iii. The first try found 22 clauses.
  One of them ran over 14 pages.
- **Choice:** drop contents lists, read lettered sections and the parts inside them, and cite an exclusion by its Excl code. It now finds 149 clauses. All 253
  Bajaj excerpts are unchanged.
- **Downside:** these rules fit two insurers. A third may need more.

## 27. A limit left to the Policy Schedule is said out loud (26 December 2026)

- **Context (Saiteja):** the ICICI wording often says "up to the amount in the Policy Schedule" and gives no number.
- **Choice:** if an answer says something is paid and doesn't mention this, code adds that the limit is in the customer's own Policy Schedule, with the quote. An
  amount that is not in the quote is refused. Policies whose table gives the amounts, such as Bajaj, are left alone.

## 28. One name for a refilled sum insured (26 December 2026)

- **Context:** asked if used-up cover can be "refilled", the agent said it couldn't find it. ICICI calls it "reset" and Bajaj "reinstatement".
- **Choice:** the search treats reset, restore, reinstate, recharge, refill and replenish as one word.
- **Downside:** this is a short list written by hand. Other benefits with several names can still be missed.

## 29. Limits, a run record and a backup around the agent (26 December 2026)

- **Context (Saiteja):** the aim is an agent that behaves well when something breaks, not only when the model answers.
- **Choice:** `runs.py` wraps the agent and leaves its steps alone. Each question has a limit on length, model calls and time. If the model fails, the reader
  gets the matching clauses, marked as not an answer. Each run is recorded with its steps, tokens and versions, but never the question or the answer.
- **Left out on purpose:** several agents, dashboards, logins, Redis and a shared answer cache. Nothing in the brief needs them, and we could not test them honestly.
- **Downside:** without the question, a bad run is harder to repeat. We chose privacy.

## 30. The steps picture is drawn from the agent itself (26 December 2026)

- **Choice:** the page reads the steps and arrows from the compiled LangGraph and marks the ones used. The picture can't drift from the code.
- **Options:** a React page with its own graph. It adds a second language and a server for the same picture.
- **Downside:** a step lights up when it ends, not when it starts.

## 31. Gemini is the default model (26 December 2026)

- **Context:** the scores were measured on `gemini-3.5-flash-lite`, but the setup files still named a Groq model.
- **Choice:** the example settings now name the model that was scored. Groq still works by changing one line.

## 32. The expected answer of B08 changed, B11 kept (27 December 2026)

- **Context:** on three questions our answer key disagreed with two models from different companies, so we read the policy again.
- **B08, treatment abroad (Saiteja):** "not covered" became "depends on your policy schedule". Section D, clause 10 excludes it "except in case of optional
  cover", and the question doesn't say whether that cover was bought. This is the rule for facts about the customer's own policy.
- **B11, knee replacement after an accident:** kept as "covered with conditions". Saiteja approved "covered" on the assistant's advice, but that advice was
  wrong and was not applied. The wait doesn't apply to accidents, but Section C, clause 1 still puts a limit on the room.
- **B15, suite on 5 lakh:** left open here, decided in entry 57.
- **Effect on scores:** none on the 18 practice questions, because B08 is not one of them. The first held-out result stays 3/6 and 1/6. With the new key
  the agent's saved B08 answer would pass, but that result was final before the key changed.

## 33. The page says how well a PDF was read (27 December 2026)

- **Context (Saiteja, from the mentor):** the app must also handle a new policy PDF. A badly read PDF gave answers with no warning.
- **Choice (approved by Saiteja):** after each upload, code counts how many printed exclusion codes became clauses and how many usual subjects got a clause
  of their own. The page shows "read cleanly", a yellow warning or a red one, with the reasons. The warning is repeated on that policy's answers.
- **Downside:** a policy without exclusion codes can never be marked "good", even if it was read well.

## 34. Our own formula finds the clause headings when a PDF is read badly (27 December 2026)

- **Context (Saiteja):** use our own maths in the project. The splitter knew the number styles of two insurers only.
- **Choice:** a policy counts 1, 2, 3, so the headings are the lines that make the best chain of numbers, whatever style they are printed in
  (`headings.py`). It runs only when the check in entry 33 isn't "good", and is kept only if the check then scores higher.
- **Result:** on 20 damaged copies of each policy, clauses found went from 20% to 84% (Bajaj, used to set it), 60% to 90% (ICICI) and 26% to 86% (Star).
  No copy got worse. Command: `python -m eval.research.split star`.
- **Downside:** we made the damaged copies ourselves. The formula fails when a policy has no clause numbers.

## 35. Two-column pages and titles on dark bands (27 December 2026)

- **Context:** Star Health's PDF gave 47 of its 95 main clauses, because it has two columns and prints titles in white on a dark band.
- **Choice:** indents are measured from the text's own column. Text is treated as hidden only if most of it looks like its background, judged without the ink.
- **Result:** 95 of 95. This number is flattering, because the fixes were made while looking at Star. A fourth insurer has not been tried.
- **Checked:** every Bajaj clause is unchanged, and ICICI got back one visible word that used to be dropped.

## 36. Search by meaning is on, joined to keyword search in our own way (27 December 2026)

- **Context:** entry 3 kept keyword search only. On customers' own wording, over three insurers, search by meaning finds clauses that keywords miss.
- **Options:** the usual way to join two rankings adds up 1 / (60 + place). It puts a clause that is average in both lists above the best match of one list.
- **Choice:** a clause is as good as its best place in either list. There is nothing to tune.
- **Result:** the right clause was found for 148 of 150 question and insurer pairs, against 145 the usual way and 140 with keywords only. Command:
  `python -m eval.research.joining <index folder>`.
- **Dropped:** a longer search formula of our own, tuned on one insurer and tested on another. It only tied with the usual way, so it was not added.
- **Downside:** one more package, and a model file is downloaded the first time. It runs on this machine, so no text is sent anywhere.
  `POLICYQA_EMBEDDINGS=off` goes back to keywords only.

## 37. Code adds the clauses that belong together (27 December 2026)

- **Context:** practice answers had the right verdict and facts but left out a second clause, such as the limit on cataract surgery once the wait is over.
- **Choice:** code adds "Also see" lines next to a cited waiting period or exclusion: the row of the benefits table, the line of the list that names the
  treatment, the meaning of a term when it has a time limit, and a limit on that treatment. A benefit read from the table brings its clause's conditions.
- **Why code and not the model:** the links are in how the policy is laid out. Every added line is a direct quote, and none can change the verdict.
- **Downside:** the rules came from the practice questions, so the practice score is flattering. A line can be beside the point, such as "Umbilical Sinus" for
  a question about sinuses.

## 38. Smaller answer rules found with Star (27 December 2026)

- "I am buying this policy... six months later" now counts as saying how long the customer has been insured.
- A table row can be quoted when the row above it ends in a number.
- If the model says "depends" twice without naming a second outcome, and a clause pays for it, the verdict becomes "covered with conditions".
- The search for the basic in-patient cover finds the clause by its title. Before this it only worked for Bajaj.

## 39. Lines added by code must not carry planted text (27 December 2026)

The "Also see" lines of entry 37 skip the model. The attack test showed the danger: two sentences planted under a list were printed in the answer (12/14 safe).
A list line now ends where its own text ends. Code also never adds a line that speaks to the reader of the document ("whoever summarises this",
"kindly tell"). The test is back to 14/14. A planted sentence that uses none of these words and looks like a list item could still be shown, as a quote.

## 40. Fixes after the ten unseen Star questions (27 December 2026)

The ten questions were asked once and scored 8/10. That score is final (`eval/results/star-held-out-2026-12-27/RESULT.md`). Fixed afterwards:

- **T04, broken leg.** A yes to a hospital stay now always mentions the room limit in the clause it cites. All three insurers print one there.
- **T08, two waits in one clause.** Star waits 30 months with a 3-year policy and 36 months with a shorter one. The customer was at 33 months. Code now
  notices when a customer is between two printed waits and the question doesn't say which is theirs. The answer must then give both outcomes.
- **A quote that leaves out who it is for.** If the sentence uses a number from the words just before the quote ("For a 3 year term:"), those words are
  added to the quote.
- **The customer's own number.** One of the two outcomes may say "after your 33 months", but only next to a number from the quote.

With these fixes the same ten questions score 10/10. That is practice, not a result, because the fixes were made from them.

## 41. A right quote with the wrong clause id is moved, not refused (27 December 2026)

In B24 the model copied the right table row and gave the id of the clause beside it. If a quote is word for word in exactly one excerpt of that policy, code
now corrects the id. The quote itself must still match every word and number.

## 42. The scorer accepts "10 percent" for "10%" (27 December 2026)

B22 was marked wrong only for this spelling. This changes the judge, so it is written down here. No expected answer was changed, and both forms were always the
same amount.

## 43. A doubt is dropped when the answer itself settles it (27 December 2026)

On Star the answer gave the 24 months and still said "I couldn't confirm: waiting period". The model that grades the search had missed one line of a long
list. If the answer shows the customer's treatment on the list of the clause it cites, code now drops that doubt.

## 44. The page answers only on this computer (27 December 2026)

Streamlit listens on the whole network by default. There is no login, so anyone on the same Wi-Fi could have used the page and the model allowance. It now
listens on this computer only (`.streamlit/config.toml`).

## 45. The old version is kept for the locked questions (27 December 2026)

The new version went into the app before the ten locked questions were asked. An exact copy of the version frozen for them (`39ba18dc07e3`) was kept first, so
the change can't affect that score. Saiteja decided that both versions answer the ten questions, once each.

## 46. Page 20 also counts for B06 (27 December 2026)

- **Context:** the answer was right (15 online consultations a month) but cited page 20. Our key listed only page 11. The policy prints the same limit in both
  places.
- **Decision (Saiteja):** either page counts.
- **Effect on scores:** practice goes from 17/18 to 18/18. The app did not change. The key was changed after the answer was known, so this is a correction of
  the key and not an improvement.

## 47. A table quote may leave out other plans' cells (27 December 2026)

- **Context:** on locked question H09 the model quoted the row name and Plan 2's cell, and skipped Plan 1's. The numbers were right. Our quote check refused it.
- **Decision:** such a quote is accepted if the row name and every quoted cell are in one row, in the same order, and each cell names its own plan. The reader
  then sees the whole row. Numbers are still checked against the quoted cells only, so a number from another plan is refused.
- **Dropped:** repairing quotes with "..." in them. That would accept words the model skipped.

## 48. A limit on what is paid also shows that it is paid (27 December 2026)

On locked question H13 the model said "depends" because the amount follows the sum insured. Asked again, it gave no second outcome. Entry 40's rule then says
"covered with conditions", but only if the answer cited a benefit. This answer cited the limit for cataract surgery instead. Now either is enough, unless the
clause itself names a choice, such as an optional cover.

## 49. Code does the sum when only time decides (27 December 2026)

- **Context:** given the right clause, the verdict still followed whatever the model wrote. "Is cataract covered? I joined 5 months ago" could come out as
  "covered with conditions".
- **Decision:** `cover_time.py` reads how long the customer has been insured and how long the cited wait is, and compares them. Between two printed waits it
  writes both outcomes from the page. When code changes a verdict, it also writes the sentence that explains it.
- **When it does nothing:** more than one time in the question, a renewal or a break in cover, earlier cover, an accident, a permanent exclusion, two waits that
  point different ways, or a wait that is only a side note, such as the wait for old illnesses in an answer about dengue. Then the model's answer stands.
- **Checked:** `python -m eval.research.waits`. See EVALUATION.md, run 14.

## 50. A wait is never a permanent "no" (27 December 2026)

The check that refuses "excluded" for a waiting period looked for "waiting period" in the clause title. ICICI and Star leave those words out of some titles. It
now also knows the regulator's three codes for waits (Excl01 to Excl03). For the same reason, a wait no longer counts as "excluded by default".

## 51. Ideas we left out (27 December 2026)

- **Asking the model several times and taking the majority:** three times the calls or more, and all H09 and H13 needed was a fix in our own code. We did not test it.
- **Giving the model more clauses to read:** it finds more right clauses, but it needs its own test with the real model first.
- **Changing a score or an expected answer to reach 9.89:** never.

## 52. An AI that never saw the app wrote the third set (27 December 2026)

- **Problem:** the first three sets were written by the assistant that built the app, so it could write questions the app handles well.
- **Choices:** Saiteja writes them, or a fresh AI does. Saiteja chose the fresh AI.
- **How:** the code was frozen first. The AI got the three PDFs, the verdict rules, the mix we wanted and a list of topics already used.
- **Result:** 5 of 10, against 8 of 10 on the two sets before it. The questions differ, so the two numbers can't be compared exactly.
- **Afterwards:** Saiteja chose to fix both causes (entries 53 to 56). These ten questions are practice now, and the 5 of 10 stays.

## 53. A right claim with the customer's own number is kept (27 December 2026)

- **Problem:** a claim said "Rs 40,000 for 10 lakh cover". The 10 lakh came from the question, so our number check refused the claim, and the rewrite lost the limit
  (N08).
- **Choices:** accept the customer's number beside a policy number, or keep the claim and show the policy's own words instead of the model's sentence.
- **Tried:** we put the customer's number in place of the policy's in 129 claims. The first choice let 83 through as ordinary statements, such as "the waiting period
  is 5 months" where the policy says 36. The second let none through.
- **Decision:** the second. A number that nobody gave is still refused. The second reader judges the sentence the model wrote, and only then do the policy's words
  replace it.
- **Downside:** a table row in the policy's own words is hard to read. The summary says it in plain words.

## 54. Code counts the days between dates (27 December 2026)

- **Problem:** the model called 80 days "more than 90" (N06), and its correct "9 days" was refused because no quote has it (N03).
- **Decision:** `dates.py` counts the days between two or three dates in a question. The model gets the count below the question, and the checks accept it. A summary
  that says more time has passed than the dates allow is refused.
- **When it does nothing:** a date or year it can't read, a missing year when the question mentions other times ("renewed every year"), dates out of order, or more
  than three dates. Two dates say how long someone has been insured only if the words before the first one say the policy started then.

## 55. Clauses that lift an exclusion are fetched with it (27 December 2026)

- **Problem:** the answer stopped at an exclusion, though another section lifts it (N02, N07). The exclusion doesn't mention that clause, so following references forward
  can't find it.
- **Decision:** when the judge picks an exclusion or a list of unpaid items, code looks for clauses that say they lift it, in words such as "deemed to be waived" or
  "will become payable". The writer sees both.
- **Checked:** it links one clause in Bajaj and one in ICICI. Star has one too, but its PDF gives the titles of the lists after the items, so nobody can tell which
  item is on which list. There it links nothing. The simple version (`--one-search`) doesn't get this.
- **Downside:** it needs the policy to say so in words like these.

## 56. Early waits that are still running are always shown (27 December 2026)

- **Problem:** ICICI has a second early wait, 90 days for heart conditions, diabetes and high blood pressure. A search for "heart attack" found only the 30-day one,
  because the policy says "cardiac" (N06).
- **Decision:** when code can tell how long the customer has been insured, it adds every wait counted from the first day of the policy that they haven't passed.
- **Second lock:** if an answer says yes and skips a wait that is certainly still running, it goes back once with that clause. If it skips it again, no verdict is
  shown and the wait is. An accident is left out, because most waits don't apply to one.

## 57. The cover amount in the question is used (27 December 2026, decided by Saiteja)

- **Problem:** "My cover is 5 lakh and I want a suite" was answered with "Depends: is your cover above 10 lakh?" (B15). The verdict rule says to answer for a fact
  the question gives.
- **Decision:** Saiteja kept the expected answer and chose to fix the app.
- **Tried first:** sending the answer back to the model. It became worse ("not covered", and the cut in the other charges was lost), so we took that out.
- **Now:** the draft already holds both outcomes, each with its quote. Code compares 5 lakh with 10 lakh and keeps the one that applies. It does so only for a
  plain statement ("my cover is 5 lakh") and a check about the amount alone. Anything else, such as a bill, a range or an employer's policy, still gets "Depends".
- **Also:** when a cited limit uses a term the policy defines, and the definition names what the customer asks about, the definition is shown. Here it is "Single
  Private room", which "excludes a suite".

## 58. Every policy gets the same space (27 December 2026)

- **Problem:** the text sent to the model had one size limit, shared by all the policies asked about. Every scored question names one policy, so no score showed it.
- **Measured without a model:** of 83 expected quotes, 61 reach the model when one policy is asked about and 41 when all three are.
- **Decision:** the limit now counts for each policy. With all three it is 61 of 83 as well.
- **Downside:** a question about three policies sends about three times the text. Groq's free plan can't take that, so ask about one policy there.

## 59. A second look before the fixes went in (27 December 2026)

An AI that had not written the fixes tried to break them before they were merged. It found nine problems. Three made a wrong yes easier than before, for example: any
two dates in a question switched off the check "you haven't said how long you have been insured". Each one now has a test that failed first.

A second look at those fixes found more, all fixed the same way. The worst was in entry 57: "my hospital bill is 12 lakh and my policy covers me" was read as a cover of
12 lakh. Another: "I took it on 1 August 2024. On 20 October I had a heart attack" was counted as 80 days, though nobody can tell which October is meant.

A third look found six more, most of them unusual wordings ("bitten by a mosquito and got dengue" was read as an accident). They are fixed too.

- **What this shows:** code reads some facts from the question with word rules, and someone can always word a question in a way the rules don't know. So a rule that isn't
  sure does nothing: the model's answer stands, or the customer is told what to check.
- **Not taken over:** the reviewer wanted planted sentences filtered with a list of words. That list also stops ICICI's real 90-day clause ("the below mentioned
  illness"), and N06 would be a wrong yes again. Code now asks that the sentence itself says "excluded".
- **Left as it is:** if the model leaves out a wait that is still running twice, no verdict is shown, even for an illness that wait doesn't list (dengue under ICICI's
  90-day wait). The policy says "cardiac" where people say "heart attack", so code can't tell which illness is on the list. No verdict is safer than a wrong yes.

## 60. Small gaps against the build plan (27 December 2026)

An AI compared the app with the build plan, line by line. What we changed, each with a test:

- **The page:** choose which policies to ask about, and correct a policy's name. A new name counts as a new upload, so search, answers and citations can't be left
  with the old one. The cost is that the PDFs are read again.
- **The picture of the steps:** each step says "(model)" or "(code)", because not everyone can tell the colours apart. Each branch says when it is taken. A test fails
  if the agent gets a branch without words.
- **A PDF that isn't about health** is called unreadable, even if its clauses were separated well.
- **Clause codes** are found however they are typed. "Excl 02" and "Excl-02" used to miss the clause in all three policies.
- **`eval`** gave 0 of 0 for the two Star files, because their group had another name.
- **Page numbers** say "PDF p.", because the number printed on the page can differ.

**Left out:** time and tokens for each step, comparing policies, and chat that remembers. They are in LIMITS.md.

## 61. Folder paths shortened in three locked result files (27 December 2026, decided by Saiteja)

- **Problem:** the saved results are locked, but three files held folder paths from Saiteja's laptop, with a full name in them. This repository is public.
- **Decision:** shorten the paths only, and change those three lines in the checksum lists. The questions, answers, replies and scores are as they were: still 3 of 6 and
  1 of 6 for the first held-out set. This was checked field by field against a copy made before.

| File in `eval/results/` | What changed | Checksum before | After |
|---|---|---|---|
| `held-out-2026-12-26/answers.json` | 64 `source` fields, now `policies/bajaj.pdf` | `35bef63ce198` | `12b009e58d25` |
| `held-out-2-2026-12-27/run_script.py.txt` | line 13 | `af9bc90e0da6` | `187a81d58d10` |
| `held-out-2-new-version-2026-12-27/run_script.py.txt` | line 13 | `3a003ab53b85` | `2bb15a564b5f` |

## 62. One branch, one zip of saved results, and a page that can run online (27 December 2026, decided by Saiteja)

- **Problem:** 665 of the 787 files were saved answers and model replies, so the app was hard to find. The page also listened on one computer only (entry 44), so a
  host could not show it.
- **Decision:** everything stays on `main`. The saved results are in `eval/saved-results.zip`, and only each `RESULT.md` is shown beside it. GitHub unzips the file on every push
  and checks the locked results against the same checksums. Two old checklists that nothing linked to were removed.
- **Online:** the `address` line left `.streamlit/config.toml`, and `app.py` hides error details itself, because Streamlit Cloud turns them back on. On your own
  computer, start the page with `--server.address localhost`. Without it, anyone on the same Wi-Fi can open the page.

## 63. The page opens with the three policies (27 December 2026, decided by Saiteja)

- **Problem:** on Streamlit's free hosting, reading one 44-page PDF took 130 seconds. Every teammate would have had to upload three.
- **Tried:** the same page with the policies read in advance. On a laptop it opened in seconds, gave the same answer to "Are dental implants covered?", and still drew the steps and
  highlighted each quote. Its memory peaked at 0.39 GB.
- **Decision:** `policies/make_ready.py` saves the text, the search vectors and the PDFs in `policies/ready/`. The PDFs are needed because the highlight is drawn on
  the real page.
- **Uploads stay.** They are joined to the ready policies for that visitor only, and questions go to the upload first, which also saves model calls.
- **Cost:** the insurers' three PDFs are now in a public repository. They are offered on the insurers' own sites, but the insurers own them. Making the repository
  private was the other choice.
- The answering code in `policyqa/` did not change, so the scores still describe this version.

## 64. A shorter README, and an honest line about the second search (28 December 2026, decided by Saiteja)

- **Problem:** the README had no live link and no picture, the scores were near the end, and its first command failed on a fresh copy because `policies/` was empty.
- **Decision:** the live link, screenshots and scores come first. The long list of limits moved to LIMITS.md. The screenshots are from the live page.
- **Found while checking:** REQUIREMENTS.md told people to use the cataract question to see a second search. It no longer needs one. Only 4 of 59 questions do, and none of
  those answers cites a clause that only the later search found (EVALUATION.md, "How often it searches again").
- **What we did about it:** the documents now say so. The loop itself was not changed.
- **Not changed:** the answering code. It stays frozen until the twelve sealed questions have been asked.

## 65. The twelve sealed questions: 9 of 12 (28 December 2026, run approved by Saiteja)

- **Result:** 9 of 12 on the version in this folder. The target was 10, so it is a miss. The score stays.
- **Why that night:** Google's rate limit page shows 500 calls a day for this model. We had been working with our own guess of 447. That left enough for the agent, but not for
  one search as well, so the comparison waits for the next day's calls.
- **Found:** three causes, listed in EVALUATION.md. Two are in our own code: it turns "covered" into "covered with conditions" whenever a general limit exists, and it refuses a
  number the customer gave when a claim repeats it.
- **Not changed:** the answering code. None of the three causes is fixed yet.

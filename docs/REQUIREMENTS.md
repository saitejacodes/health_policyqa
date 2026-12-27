# What was asked for, and the proof

The brief for this project, point by point. Run the commands from the project folder after `python -m policyqa ingest policies/`.

| Asked for | Done? | See it | Shown by |
|---|---|---|---|
| Plain-English answers, only from the documents | Yes | `python -m policyqa ask "Is cataract surgery covered in the first year?"` | `test_a_changed_word_number_or_not_is_refused` |
| Policy name, page and clause with every answer | Yes | The `Sources:` list of any answer. `--proof <folder>` highlights each quote on its page | `test_claim_on_wrong_policy_rejected` |
| Say "I couldn't find this in the policy" and don't guess | Yes | `python -m policyqa ask "Will they pay me for the salary I lose while I am in hospital?"` | `test_silent_policy_says_what_was_searched_and_that_silence_is_not_a_no` |
| Notice when the first search isn't enough | Yes. 4 of the 59 questions seen so far searched again | Replay a saved one, with the commands below | `test_searching_stops_after_three_rounds` |
| Two or more real policies | Yes, three | Open the web page: all three are loaded | `test_the_three_policies_in_the_repository_open_without_being_read_or_embedded_again` |
| LangChain or LangGraph | Yes, LangGraph | `policyqa/graph.py` | `build_graph` returns the compiled graph that every answer uses |
| Command line | Yes | `python -m policyqa --help` | A check by hand: the commands in the README |
| Web page (optional) | Yes | `streamlit run app.py --server.address localhost` | `test_an_answer_shows_both_policies_the_steps_and_the_cost` |
| See how the agent worked (optional) | Yes | "How I got this answer" on the page, or `--trace` | `test_an_answer_shows_both_policies_the_steps_and_the_cost` |
| A new policy PDF (asked for later) | Yes, tested on one new insurer | Upload a PDF on the page. It says how well the PDF was read | `test_an_upload_says_how_well_each_policy_was_read` |

**To see it search again.** The model decides when to, so a fresh question may not. This replays saved replies and uses no model calls. `.env` still needs a key.

```bash
unzip -qo eval/saved-results.zip && mkdir -p .policyqa/llm-cache
cp eval/results/practice-59-2026-12-27/replies/* .policyqa/llm-cache/
python -m policyqa ask --policy "Star Health Assure" --trace "I told them about my high blood pressure when I joined 33 months ago, with no break since. Is treatment for it covered now?"
```

The working shows "something is unclear, searching again", then a second round, then "everything settled".

## How well it does each of these

The target is 9.89 out of 10 for every measure. It is met for the attacks and for questions already seen. Unseen questions, which are the fair test, are
well below it.

| Measure | Result | Out of 10 |
|---|---|---|
| Hidden instructions ignored | 14/14 | 10 |
| All 59 questions seen so far, version in this folder | 59/59 | 10, but not a fair test. One of them has a wrong detail ([LIMITS.md](LIMITS.md)) |
| **Twelve new questions by an AI that never saw the app, version in this folder** | **9/12** | **7.5** |
| Ten new questions by another such AI, version before the last fixes | 5/10 | 5.0 |
| The same ten, one search instead of the agent | 3/10 | 3.0 |
| Ten unseen questions on a new insurer (Star Health), earlier version | 8/10 | 8.0 |
| Ten locked questions on Bajaj and ICICI, version frozen for them | 8/10 | 8.0 |
| Those ten locked questions, next version (its code was written after them) | 8/10 | 8.0 |
| Those ten locked questions, one search instead of the agent | 3/10 | 3.0 |
| Six unseen questions, older version | 3/6 | 5.0 |

Two of the five misses on the ten new questions said yes when the policy says no. The causes were fixed after that (entries 53 to 59 in DECISIONS.md).
**None of the three misses on the twelve did that.** They are not fixed yet (entry 65).

On ten questions, one miss is already 9.0, so 9.89 needs all ten right. How each number was measured: [EVALUATION.md](EVALUATION.md).

## Targets we set before building

These come from our own build plan. A miss is written as a miss.

| Target | Met? | Real result |
|---|---|---|
| No made-up citations | Yes | All 173 quotes in the 59 answers are on the PDF pages they cite. So are all 40 in the twelve new ones |
| Questions with no answer in the policy get "I couldn't find this in the policy" | Yes | 8/8, and 2/2 on the twelve new questions |
| At least 10 of 12 unseen questions right | **No** | 9/12 on the version in this folder, one short. Earlier versions, first asks: 3/6, 8/10, 8/10 and 5/10 |
| The agent beats one search on questions that need several clauses | **Not shown** | First asks, all sets with both: agent 4/9, one search 2/9. On the newest set it was 0/3 against 1/3. Too few to be sure |
| A policy the app has never seen works from upload to cited answer | Yes, on one | Star Health Assure: 8/10 on first asks |

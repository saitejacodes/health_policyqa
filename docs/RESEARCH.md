# A policy numbers itself: reading an insurer the app has never seen

27 December 2026. Two results from here are now in the app: the number chain and the way two searches are joined.

## In short

- The weak point for a new insurer is **splitting the PDF into clauses**. Changing "1." to "(1)" in the Bajaj PDF text leaves the app's plain splitter
  with 10% of its clauses.
- **Our number chain** treats clause numbers as a chain and finds the best one, whatever style they are printed in. On 20 damaged copies of each policy,
  clauses found rose from 60% to 90% on ICICI and from 26% to 86% on Star. Neither was used to set it.
- **Our way to join two searches** takes a clause's best place in either list. It found the right clause for 148 of 150 pairs, against 145 for the usual way.
- A longer search formula of ours did **not** beat the usual way on the app's full path, so it was dropped.
- None of this proves 99.5% accuracy. That needs 598 unseen questions with no mistakes.

## 1. The method

Real clause numbers go 1, 2, 3. Numbers in lists, tables and sentences mostly don't. So the headings are the lines that form the best chain.
From all lines that start with a number, choose h1 < h2 < ... to maximise

    sum of  gain(change in number) - cost(change of style)

    next number +2 | start again at 1: -1.5 | skip k numbers: -3k | other punctuation or word: -3 | other boldness or indent: -1 each

Dynamic programming finds the best chain exactly under these rules, in time that grows with the square of the number of candidate lines.
The same step runs on section letters. The chosen lines are then rewritten in the one style our splitter knows, and the text itself is untouched.

An upload check then scores each reading of the PDF, and the best one is kept:

- **Codes:** how many of the exclusion codes printed in the PDF became clauses.
- **Subjects:** how many of 32 usual subjects (free look, portability, day care...) got a clause with that title.
- **Good** needs at least 90% of the codes and 85% of the subjects. With no codes in the PDF, the result is never Good.

If the app's normal reading is already Good, nothing is changed, so Bajaj and ICICI split exactly as before.

## 2. Does it work?

We damaged the text of each policy in 20 ways and compared the clauses with the undamaged split. "Repaired" is the app's own code.

```bash
python -m eval.research.split bajaj    # also: icici, star
```

| Average of 20 damaged copies | Clauses found, plain splitter | Found with the chain | Of those it labels, right before | Right with the chain |
|---|---|---|---|---|
| Bajaj (used in the design) | 20% | 84% | 40% | 95% |
| ICICI (not used in the design) | 60% | 90% | 100% | 100% |
| Star Health (not used in the design) | 26% | 86% | 95% | 99% |

- No copy got worse.
- It fails when the numbers are removed. That copy was not marked "good" on any policy.
- Many of the 20 styles test the same thing, so they are not 20 independent results.
- A larger version that tracks lists inside clauses was tried and dropped. On 13 new Bajaj styles both found 80%, but 94% of the
  simple version's clauses were right against 88%.

**On the real Star PDF the chain did not have to run.** What broke there was the two-column layout and the white titles, which were fixed in the reader
([DECISIONS.md](DECISIONS.md), entry 35).

## 3. Search: our formula against the standard ones

59 questions in a customer's words, written with their right clauses before any search was run: 105 question and policy pairs.
Our formula mixes title meaning, text meaning and keywords. It was tuned on one insurer and scored on the other.

```bash
python -m eval.research.search one-search
python -m eval.research.search full-path keyword    # also: both, ours
```

| Right clause found | Keyword (app today) | Keyword and vector, by rank | Ours |
|---|---|---|---|
| One search, customer's words, top 5 | 56/105 | 72/105 | **80/105** |
| App's path, without rewording | 53/105 | 69/105 | **83/105** |
| App's path, after Gemini rewords the question | 96/105 | **100/105** | 99/105 |

- "By rank" here is the usual way to join two lists.
- Ours helps only when the rewording step is missing. The app always runs it, so the added code isn't worth it.
- 96 against 100 could be luck: they disagree on 8 pairs, 6 to 2 (sign test, p = 0.29). An earlier test on the practice questions went the
  other way, 34/40 against 32/40 ([EVALUATION.md](EVALUATION.md)).
- We wrote the questions and the right clauses ourselves. Nobody else has checked them.
- Cutting the PDF into plain 1,000-character pieces found the right text for 51 of 105, against 74 with clauses and titles, using one
  fixed set of values. This was a one-off run and is not in the scripts.

## 4. What would prove 99.5%?

| To be 95% sure that accuracy is above | Unseen questions needed, all right |
|---|---|
| 95% | 59 |
| 98.9% | 271 |
| 99.5% | 598 (or 947 with one mistake) |

`python -c "print(next(n for n in range(1, 2000) if .995 ** n < .05))"` prints 598.

Published results are far from it. On an insurance claims benchmark the best model reached 82% [1]. Commercial legal research tools with
search answered 65% and 42% of questions accurately [2]. These are different tasks from ours, so they show the difficulty, not our score.

A more useful target is **precision when it answers**: give a verdict only when the checks pass, otherwise show the clause and say it needs
checking. Report both numbers, how often it answers and how often those answers are right. Refusing everything would score 100% and help nobody.

### Can the app tell when it is wrong?

That target only works if a warning sign marks the wrong verdicts. We tested two on our saved runs: a second answer from the simple version
(the same Gemini model), and one from another company's model, `openai/gpt-oss-120b` through Groq.

```bash
python -m eval.research.agreement
```

| Second answer from | Right when they agree | Right when they differ | Wrong verdicts caught |
|---|---|---|---|
| Same model, every saved run | 64/86 (74%) | 28/40 (70%) | 12/34 |
| Another company, every saved run | 65/75 (87%) | 25/44 (57%) | 19/29 |
| Another company, latest answers and unseen questions | 14/17 | 4/5 | 1/4 |

- The same model is almost no help, because it repeats its own mistakes. Another company's model is a better sign, but not good enough:
  it caught only 1 of the 4 wrong verdicts that are left.
- The three it missed are B08, B11 and B15. In all three, both models agree with each other against the answer key used then. Reading the
  policy again gave a different result for each: for B08 the key changed, for B11 both models had missed the room limit, and B15 is open
  ([DECISIONS.md](DECISIONS.md), 32). So two companies agreeing is not proof. The table uses the old key.
- B11's saved answer is from an older version of the agent. After a later fix it said "covered with conditions" in all three test runs.
- The runs repeat 24 questions, and the other model answered 22 of them before its free limit. Treat the percentages as rough.

## 5. What the reading changed

- **Exclusion codes can't be the only check.** The regulator's May 2024 circular replaced the 2020 standards circular that contained the
  standard exclusions [3, 4]. We did not find a current rule that requires the codes. Bajaj and ICICI still print them; a newer policy may not.
- **The Customer Information Sheet** has a set format with a column for the policy clause number [3]. If a user uploads it with the policy,
  it could be an independent check on our clause numbers. Not tried.
- **No vector database.** Published guidance treats plain exact search as fine for small collections [5]. We have about 500 pieces of text.
- **Clause titles matter.** Splitting on real headings beat fixed windows in a controlled study, though the effect was small [6].

## 6. Is it new?

The parts are not. Koreeda and Manning use numbering to recover the structure of legal PDFs, with a trained model [7]. ProSA damages pages
to see how parsers break [8]. Adaptive Chunking picks a splitter for each document without labels [9].

What we did not find in our searches is the combination: an untrained chain over clause numbers, with a check that picks the reading and
refuses to call a poor one Good. This was a short search, not a full review, so call it "our approach", not "a first".

### Joining the two lists: best place against adding up

The usual way gives a clause 1 / (60 + place) for each list and adds them. A clause that is 20th in both lists then beats one that is first in only one.
Ours takes the better of the two places, and a tie goes to the clause both lists like more. It has nothing to tune.

```bash
python -m eval.research.joining <folder with an index of all three insurers>
```

| Right clause found, app's path, 150 pairs | Keyword only | Both, added up | Both, best place |
|---|---|---|---|
| As the customer asked | 84 | 108 | **121** |
| After the model rewords it | 140 | 145 | **148** |

It was at least as good on each of the three insurers. 148 against 145 is a small gap and could be luck; 121 against 108 is clearer. We chose the rule after
seeing practice questions lose their clause, and then tested it on all 150 pairs. Taking the best place is a known idea (CombMAX uses the best score), so call it
"our rule", not "a first".

## 7. Next steps (not decided)

1. Try a fourth insurer that nobody has looked at. The Star fixes were made while looking at Star.
2. Ask someone else to write the questions and the right clauses.

## Sources

1. [InsLogicBench, ACL 2026](https://aclanthology.org/2026.acl-long.1035.pdf): 2,621 cases, 110 Chinese policies
2. [Hallucination-Free? Assessing legal research tools](https://arxiv.org/html/2405.20362v1)
3. [IRDAI Master Circular on Health Insurance Business, 29 May 2024, annexures](https://www.actuariesindia.org/sites/default/files/inline-files/6.%20Annexure%20to%20Master%20Circular%20on%20Health%20Insurance%20Business%2029052024.pdf): Annexures 1 and 6
4. [2020 standardisation circular](https://taxguru.in/corporate-law/master-circular-standardization-health-insurance-products.html)
5. [The Faiss library](https://arxiv.org/pdf/2401.08281) and [cuVS index guide](https://docs.rapids.ai/api/cuvs/stable/choosing_and_configuring_indexes), read as search summaries only
6. [Does Document Structure Help Dense Retrieval?](https://arxiv.org/pdf/2610.10170), abstract
7. [Koreeda and Manning, 2021](https://arxiv.org/abs/2105.00150), read as a search summary only
8. [How Do Document Parsers Break?](https://arxiv.org/abs/2605.19309), read as a search summary only
9. [Adaptive Chunking, LREC 2026](https://aclanthology.org/2026.lrec-1.903/), read as a search summary only

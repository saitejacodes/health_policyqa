# Known limits

What this prototype can't do, or can get wrong. The scores are in [EVALUATION.md](EVALUATION.md).

## Answers

- **The model judges meaning.** Code proves that a quote is real and its numbers match. Whether the sentence means the same thing is judged by a model, which can be wrong.
- **A right verdict can carry a wrong detail.** For scans before a hospital stay, one answer says Bajaj Plans 2 and 3 cover "60 or 90 days". The policy says 60 before and
  90 after. The table prints them together as "60/90", so the number check lets it through. Our scorer marks that answer right.
- **A second clause that changes the answer.** Code fetches a clause that lifts an exclusion only if the policy says so in words like "waived" or "will become payable".
- **Age is not worked out by code.** "Born in August 1964, joined in March 2024" is left to the model. In one new question it got the age at joining wrong, and said the customer pays 10%
  when he doesn't.
- **Plain "covered" is rare.** Hospital treatment nearly always has a general limit, so code changes "covered" to "covered with conditions", even when nothing in the question calls for it.
- **A table row that runs over two pages** can lose its first cell. In the ICICI policy the co-payment for a costlier zone (16%) is lost this way.
- **Searching again is rare.** 4 of the 59 questions seen so far needed it. The model decides, so the same question can search twice on one run and once on another.
- **The model varies.** The same question can cite different clauses on different runs. Question B11 was fully right in 3 of 6 runs, with the same verdict each time.
- **"Also see" lines** are chosen by rules, so one can be beside the point.
- **Comparing policies.** Each policy gets its own answer. Nothing says which one is better.

## Questions

- **Each question stands alone.** "And in the second year?" is read as a new question.
- **Dates.** Code counts the days between two or three dates with month names ("1 August 2026"). If one has no year, it takes the same year. Other ways of writing a date,
  such as 01/08/2026, are left to the model.
- **Time in a question.** Code compares "I joined 5 months ago" with the waiting period. With a renewal, a break in cover or two dates in one question, the model decides,
  and it can be wrong.
- **"Depends".** If the question gives the cover amount ("my cover is 5 lakh"), code uses it. It can still ask about another fact that the question already gives.
- **Unusual wording.** Code reads dates, the cover amount and accidents from the question with word rules. What they don't know is left to the model.
- **One question** can use 500 characters, 30 model calls and 180 seconds. If the model fails, you get the matching clauses, marked as not an answer.

## PDFs

- **Three insurers.** The rules for finding clauses were built on Bajaj, ICICI and Star. No fourth insurer has been tried, so check each new one.
- **Scanned PDFs** are skipped with a message.
- **Tables** with ruled lines are read row by row, with the plan name beside each value. Tables without ruled lines are read as plain lines.
- **Joined words.** Some PDFs join words ("includingLoyalty"). Quotes may differ from the page in spacing only. A quote that starts or ends in the middle of a joined word
  such as "Bonusof" is refused, because code can't tell it from half a word.
- **Page numbers** are those of the PDF file. The number printed on the page can differ. In the Star policy it is one lower.
- **Speed.** A 45-page PDF takes about 20 seconds on a laptop. On Streamlit's free hosting a 44-page PDF took 130 seconds.
- **Planted text.** Text a person can't see is skipped, and a file that gives orders to AI tools is refused. A visible fake clause can't be detected, so use policies from the
  insurer's own site. To test this with the real model: `python -m eval.hidden_instructions`.

## Running it

- **No login.** Anyone who can open the page can use it, and all visitors share one daily limit of model calls.
- **Privacy.** The question and the matching clauses are sent to the model provider. Never use a customer's own documents.
- **First run.** Search by meaning runs on your machine and downloads its model file once. `POLICYQA_EMBEDDINGS=off` in `.env` turns it off.
- **The working** shows each step and what it found. It shows the total tokens, not the time or tokens of each step.
- **Two long functions:** `build_graph` (the agent) and `chunk_policy` (finding clauses). They are tested, but harder to read than the rest.

# All 59 questions seen so far (27 December 2026): practice only

59 of 59 fully right, with `google_genai:gemini-3.5-flash-lite`. These questions were used to fix the app, so this shows that nothing broke. It doesn't show how
the app does on new questions: the last unseen test gave 5 of 10.

- `answers.json`: each answer with its citations and score.
- `replies/`: the 236 saved model replies behind them.

To score them again without calling the model, ingest the three PDFs, copy the replies and run the normal command. It needs a key in `.env` to start, but any
text will do, because every reply is already saved.

```bash
unzip -qo eval/saved-results.zip
mkdir -p .policyqa/llm-cache
cp eval/results/practice-59-2026-12-27/replies/*.json .policyqa/llm-cache/
python -m policyqa eval eval/questions.json
python -m policyqa eval eval/star_questions.json
python -m policyqa eval eval/star_held_out.json --held-out
python -m policyqa eval eval/held_out_2.json --held-out
python -m policyqa eval eval/held_out_3.json --held-out
```

Each command should end with "0 model calls". If the prompts, the PDFs or the way clauses are split have changed, the saved replies no longer fit.

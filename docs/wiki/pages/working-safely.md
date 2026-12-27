---
category: howto
updated: 2026-12-28
sources: [.github/workflows/checks.yml, eval/held_out_2.sha256]
related: [status, gotchas]
---
# Working safely

**Never change**
- `eval/saved-results.zip`: holds every saved result listed below. Add a new run with `zip -rqX eval/saved-results.zip eval/results`, and never replace an old one
- `eval/results/held-out-2026-12-26/`: the final result of the first held-out set
- `eval/results/star-held-out-2026-12-27/` and `eval/star_held_out.json`: the ten unseen Star questions, asked once
- `eval/held_out_2.json` and `docs/HELD_OUT_2_TO_CHECK.md`: the ten locked questions. Asked once on each version on 27 December. Asking them again is practice, never a new score
- `eval/held_out_3.json`, `docs/HELD_OUT_3_TO_CHECK.md` and `eval/results/held-out-3-2026-12-27/`: the ten questions from an AI that never saw the app, asked once
- `eval/held_out_4.json` and `eval/results/held-out-4-2026-12-28/`: the twelve sealed questions, asked once
- `eval/results/held-out-2-2026-12-27/` and `eval/results/held-out-2-new-version-2026-12-27/`: the final results of those ten

```bash
shasum -a 256 -c eval/held_out_2.sha256 eval/held_out_3.sha256 eval/held_out_4.sha256 eval/star_held_out.sha256
```

**Rules**
- Never change an expected answer to make a question pass. Set it from the policy text.
- Google allows 500 calls a day for our model, per Google project, counted from 1:30 pm in India. Read on its rate limit page on 28 December.
- Use one model for every score. Never rerun a question because its answer was wrong.
- Public policy wordings only. Never a real customer's policy.
- Saiteja makes the commits and the architecture decisions.

**Check a change**

```bash
pip install -r requirements-dev.txt
python -m pytest -q
mypy policyqa
ruff check --select F policyqa tests eval app.py
```

GitHub runs the same checks on every push, without a key. To see what recent questions cost: `python -m policyqa runs`.

---
category: decision
updated: 2026-12-27
sources: [docs/DECISIONS.md, policyqa/verdict.py, policyqa/prompts.py]
related: [answer-flow, status]
---
# Verdict rules

Set by Saiteja. They apply to every question.

| Verdict | When |
|---|---|
| Covered | A cited clause pays, and it has no wait, limit or condition |
| Covered with conditions | Normally covered, but with a wait, limit or co-pay |
| Not covered | Excluded by default, even if there is a rare exception. The exception is always shown beside it |
| Depends on your policy schedule | A fact about the customer's own policy could change the verdict. Both outcomes are shown, with what to check |
| Not found | The policy says nothing about it. This does not mean "not covered" |
| Withheld | A condition failed its check, so no verdict is shown |

- If the question gives the missing fact, or describes the exception, answer for that case.
- If both outcomes give the same verdict, give that verdict.
- If the policy leaves a limit to the Policy Schedule, say so and give no amount.
- Quotes may differ from the page in spacing only. A quote from a table row may also leave out other plans' cells.
- A waiting period is never "excluded by default". It only delays cover.

Reasons: entries 11, 19, 22, 24, 25, 27, 47 and 50 in [DECISIONS.md](../../DECISIONS.md).

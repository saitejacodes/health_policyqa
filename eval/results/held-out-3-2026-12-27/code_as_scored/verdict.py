"""Which verdict the customer may see, after the checks have run."""
from __future__ import annotations

import re

from .schemas import Outcome

WAITS = re.compile(r"\bwaiting periods?\b", re.I)
DEPENDS = "depends on your policy schedule"
ASKS_AN_AMOUNT = re.compile(r"\bhow much\b[^,.;?]*", re.I)
ASKS_A_NUMBER = re.compile(r"\bhow (many|soon|long|often)\b", re.I)
ASKS_IF_PAID = re.compile(r"\b(is|are|will|does|do)\b[^.?]*\b(cover\w*|pay|paid)\b", re.I)


def asks_for_a_number(question: str) -> bool:
    """A count or a deadline ("how many", "how soon"), and nothing about whether it is paid."""
    return bool(ASKS_A_NUMBER.search(question)) and not ASKS_IF_PAID.search(question)


def asks_only_an_amount(question: str) -> bool:
    """ "How much will I get?" can depend on the plan. "Is it covered, and up to how much?" is first a question about the verdict."""
    return bool(ASKS_AN_AMOUNT.search(question)) and not ASKS_IF_PAID.search(ASKS_AN_AMOUNT.sub("", question))


def default_verdict(verdict: str, kinds: list[str], exception_described: bool, question: str = "") -> str:
    """Excluded by default is "not covered", even with an exception, unless the customer says the exception happened to them.

    kinds: the kinds of claim in the answer. A "benefit" claim means it is normally covered, so its conditions stay conditions.
    """
    # "covered if it was an injury", resting on an exception alone, is an exclusion seen from the other side
    excluded = "exclusion" in kinds or ("exception" in kinds and verdict == "covered with conditions")
    if excluded and "benefit" not in kinds and not exception_described and verdict in ("covered", "covered with conditions"):
        return "not covered"
    if verdict == "covered" and {"limit", "waiting period"} & set(kinds):
        verdict = "covered with conditions"
    if verdict.startswith("covered") and asks_for_a_number(question):
        return "not a coverage question"  # "15 a month" is the whole answer; a verdict on top only confuses
    return verdict


def verdict_with_open_fact(written: str, if_yes: Outcome, if_no: Outcome, question: str) -> str:
    """Different results mean it depends. The same result either way is simply the answer."""
    if if_yes.verdict == if_no.verdict:
        # the same label can hide different amounts, so for "how much" the writer's own verdict stands
        return written if asks_only_an_amount(question) else if_yes.verdict
    if all(o.verdict != "not covered" and WAITS.search(f"{o.quote} {o.statement}") for o in (if_yes, if_no)):
        return "covered with conditions"  # paid after a wait, both ways
    return DEPENDS


def allowed_verdict(verdict: str, failed: list[str], unclear: list[str]) -> str:
    """Return the verdict to show, or "" to show none. When it is "", the summary is hidden too.

    failed: kinds of claim ("exclusion", "limit", ...) whose citation failed its check, even after a rewrite.
    unclear: kinds the search never settled.
    """
    if failed:  # the verdict may rest on the claim that failed
        return ""
    if unclear and verdict == "covered":  # "covered" promises there are no conditions, and we haven't ruled them out
        return ""
    return verdict

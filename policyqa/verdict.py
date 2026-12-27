"""Which verdict the customer may see, after the checks have run."""
from __future__ import annotations

import re

from .schemas import Outcome

WAITS = re.compile(r"\bwaiting periods?\b", re.I)
DEPENDS = "depends on your policy schedule"
ASKS_AN_AMOUNT = re.compile(r"\bhow much\b[^,.;?]*", re.I)
ASKS_A_NUMBER = re.compile(r"\bhow (many|soon|long|often)\b", re.I)
AMOUNT = r"(?<![\d.,])\d+(?:,\d+)*(?:\.\d+)? ?(?:lakhs?|lacs?|crores?|cr)\b"
RUPEES = r"(?:Rs\.? ?|INR ?)?"
COVER = r"(?:cover|sum insured|policy|plan)"
# Only a plain and complete statement counts. In "5 to 10 lakh cover", "a 12 lakh bill" or "12 lakh insurance on my car" nobody has said what the cover is
THE_END = r"(?= ?[.,;!]| ?$| and (?:I|we|my|want|need)\b)"
GIVES_THE_COVER = re.compile(rf"\bmy {COVER}(?: amount)? is (?:for |of )?{RUPEES}{AMOUNT}{THE_END}"
                             rf"|(?<!do )(?<!did )\b(?:I|we) have (?:an? |this )?(?:{RUPEES}{AMOUNT} (?:health )?{COVER}|{COVER} (?:of|for) {RUPEES}{AMOUNT}){THE_END}", re.I)
# With any of these the amount may be someone else's, another policy's or only part of the story. Asking is safer than guessing
WHICH_COVER = re.compile(r"\b(employer\w*|company|office|group|corporate|other|another|also|both|two|old|previous|earlier|term|left|remain\w*|used|bonus|top-?up|super|laps\w*|reduc\w*|claim\w*|shared|floater|"
                         r"but|thought|think|not sure|wife\w*|husband\w*|mother\w*|father\w*|mom|dad|parents?|son|daughter\w*|child\w*|brother\w*|sister\w*|uncle|aunt|grand\w*|his|hers?|their)\b", re.I)
SIDES = (("not more than|no more than|up ?to|at most", "<="), ("not less than|no less than|at least", ">="),
         ("above|more than|over|exceeds?|greater than|higher than", ">"), ("below|less than|under|lower than", "<"))
ASKS_THE_COVER = re.compile(rf"(?:is|does) your (?:(?:policy )?schedule (?:show|say|list|have) )?(?:an? |your )?{COVER}(?: amount)?(?: is| of)? "
                            rf"(?P<side>{'|'.join(words for words, _ in SIDES)}) {RUPEES}{AMOUNT} ?\?*", re.I)
KIND_FOR = {"covered": "benefit", "covered with conditions": "limit", "not covered": "exclusion"}
ASKS_IF_PAID = re.compile(r"\b(is|are|will|does|do)\b[^.?]*\b(cover\w*|pay|paid)\b", re.I)


def asks_for_a_number(question: str) -> bool:
    """A count or a deadline ("how many", "how soon"), and nothing about whether it is paid."""
    return bool(ASKS_A_NUMBER.search(question)) and not ASKS_IF_PAID.search(question)


def asks_only_an_amount(question: str) -> bool:
    """ "How much will I get?" can depend on the plan. "Is it covered, and up to how much?" is first a question about the verdict."""
    return bool(ASKS_AN_AMOUNT.search(question)) and not ASKS_IF_PAID.search(ASKS_AN_AMOUNT.sub("", question))


def settled_by_the_amount(check: str, question: str) -> tuple[str, bool] | None:
    """("5 lakh", False) when the check asks only "above 10 lakh?" and the question says "my cover is 5 lakh". None if either says anything else."""
    given, asked = re.findall(AMOUNT, question, re.I), ASKS_THE_COVER.fullmatch(check.strip())
    if len(given) != 1 or not asked or not GIVES_THE_COVER.search(question) or WHICH_COVER.search(question):
        return None
    cover, limit = _in_rupees(given[0]), _in_rupees(re.findall(AMOUNT, check, re.I)[0])
    side = next(sign for words, sign in SIDES if re.fullmatch(words, asked["side"], re.I))
    return given[0], {"<=": cover <= limit, ">=": cover >= limit, ">": cover > limit, "<": cover < limit}[side]


def _in_rupees(amount: str) -> float:
    number, unit = re.match(r"([\d,.]+) ?(\w+)", amount).groups()  # type: ignore[union-attr]  # AMOUNT always has both
    return float(number.replace(",", "").rstrip(".")) * (100_000 if unit.lower().startswith("la") else 10_000_000)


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

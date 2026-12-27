"""Work out whether a waiting period is over. The model reads the facts, and this code does the sums."""
from __future__ import annotations

from dataclasses import dataclass

from .schemas import WaitFacts
from .verify import norm, unsupported_numbers

PAID, NOT_YET = "covered with conditions", "not covered"  # paid after a wait is a condition by our own definition
EARLIER = "reduced by earlier cover"


@dataclass(frozen=True)
class Case:
    verdict: str
    statement: str
    rests_on_change: bool  # True: cite the sentence that changes the wait. False: cite the wait itself


@dataclass(frozen=True)
class Weighed:
    check: str  # empty when the question already settles it
    summary: str
    cases: list[Case]  # one if settled, otherwise [if yes, if no]


def trusted(facts: WaitFacts, question: str) -> WaitFacts:
    """Drop anything the model says the customer told us, unless those words are in the question."""
    said = norm(question)
    fixed: dict[str, None] = {}
    if not facts.held_words or norm(facts.held_words) not in said:
        fixed["held_months"] = None
    if not facts.earlier_words or norm(facts.earlier_words) not in said:
        fixed["earlier_months"] = None
    return facts.model_copy(update=fixed)


def misread(facts: WaitFacts) -> str | None:
    """What is wrong with the numbers, in words that help the model correct them."""
    if facts.wait_months <= 0:
        return "no wait length was given. Look for it in the benefits table"
    if unsupported_numbers(str(facts.wait_months), facts.wait_quote):
        return f"wait_quote does not contain {facts.wait_months}. Quote the passage or table row that states the number, from its own excerpt"
    if facts.change == "shorter by a fixed time" and (facts.shorter_by_months <= 0 or unsupported_numbers(str(facts.shorter_by_months), facts.change_quote)):
        return f"change_quote does not say the wait is shorter by {facts.shorter_by_months} months"
    return None


def working(facts: WaitFacts) -> str:
    """The customer's own words and the sum made from them, for the second reader."""
    parts = [f'the customer says "{words}", which is {months} months' for words, months in
             ((facts.earlier_words, facts.earlier_months), (facts.held_words, facts.held_months)) if months is not None]
    if facts.earlier_months is not None and facts.held_months is not None:
        parts.append(f"together {facts.earlier_months + facts.held_months} months")
    if facts.gap != "not said":
        parts.append(f"the customer says there was {'a' if facts.gap == 'break' else 'no'} break")
    return "; ".join(parts)


def weigh(facts: WaitFacts) -> Weighed | None:
    """The verdict for this customer, or both outcomes if a fact is missing. None if the wait can't be worked out."""
    if misread(facts):
        return None
    if facts.change == EARLIER:
        return _with_earlier_cover(facts)
    if facts.held_months is None:
        return None  # without a date there is nothing to compare the wait with
    return _with_a_choice(facts, facts.held_months)


def _with_earlier_cover(f: WaitFacts) -> Weighed:
    wait, held = f.wait_months, f.held_months or 0
    if held >= wait:
        return _settled(Case(PAID, f"The {wait} months wait is over.", False))
    paid = Case(PAID, f"Your cover without a break has used up the {wait} months wait.", True)
    waiting = Case(NOT_YET, f"You still wait for what is left of the {wait} months. If there was a break, your earlier cover does not count.", False)
    if f.gap == "break":
        return _settled(Case(NOT_YET, f"The {wait} months wait applies in full, because there was a break in your cover.", True))
    if f.earlier_months is not None:
        total = f.earlier_months + held
        if total < wait:
            return _settled(Case(NOT_YET, f"The wait is {wait} months. Your earlier cover reduces it, but you have only about {total} months so far.", True))
        if f.gap == "no break":
            return _settled(paid)
        return _open("Did you switch without any break in cover?", f"Your earlier cover reduces the {wait} months wait only if there was no break.", paid, waiting)
    return _open(f"Counting your earlier policy, have you been covered for {wait} months or more without any break?",
                 f"The wait is {wait} months, reduced by the time you were covered without a break before switching.", paid, waiting)


def _with_a_choice(f: WaitFacts, held: int) -> Weighed:
    wait = f.wait_months
    short = 0 if f.change == "removed" else max(wait - f.shorter_by_months, 0)
    now = f"you have had the policy for about {held} months"
    met = Case(PAID if held >= short else NOT_YET, f"The wait drops from {wait} to {short} months, and {now}." if short else f"The {wait} months wait does not apply to you.", True)
    unmet = Case(PAID if held >= wait else NOT_YET, f"The {wait} months wait applies in full, and {now}.", False)
    if f.condition_met != "not said":
        return _settled(met if f.condition_met == "yes" else unmet)
    if met.verdict == unmet.verdict:
        return _settled(Case(unmet.verdict, f"The wait is {wait} months, or {short} at best, and {now}.", True))
    return _open(f.condition, f"The {wait} months wait can be shorter, depending on how your policy was bought.", met, unmet)


def _settled(case: Case) -> Weighed:
    return Weighed("", case.statement, [case])


def _open(check: str, summary: str, yes: Case, no: Case) -> Weighed:
    return Weighed(check, summary, [yes, no])

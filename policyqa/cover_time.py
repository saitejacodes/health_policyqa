"""Settle a verdict that turns only on time: how long the customer has been insured, and how long the cited wait is.

Code reads both from the words and compares them. Whatever it can't read leaves the answer as the model wrote it.
Waits that a choice or earlier cover can change are left to waits.py, where the model reads the facts.
"""
from __future__ import annotations

import re

from .dates import days_between
from .exceptions import GIVES_THE_TERM, INSURED, LATER, UNTIL_EXPIRY, mentions_earlier_cover, open_facts_about_the_wait, wait_changes
from .index import BENEFITS, PolicyIndex, tokens
from .linked import passage, rare_words
from .verdict import DEPENDS, asks_for_a_number, asks_only_an_amount
from .verify import numbers_in, only_delays
from .waits import NOT_YET, PAID

IN_MONTHS = {"day": 1 / 30, "week": 7 / 30, "month": 1.0, "year": 12.0}
NUMBER = (r"(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|eighteen|twenty[- ]four|thirty(?:[- ]six)?|forty[- ]eight|\d+)")
TIME = rf"(?P<n>{NUMBER}) (?P<unit>day|week|month|year)s?(?P<half> and a half)?"
SPAN = re.compile(rf"\b{TIME}\b", re.I)
POLICY = r"(?:policy|plan|cover|insurance)"
FILL = r"(?: (?:in|this|the|my|our|a|an|it|health|with|you|insurance|policy|plan|cover|about|just|only))*"
SINCE_BUYING = [re.compile(x, re.I) for x in (
    rf"\b(?:bought|purchased|took|joined|enrolled|signed up|got insured){FILL} {TIME} (?:ago|back)\b",
    rf"\b{POLICY} (?:has )?(?:started|began) {TIME} (?:ago|back)\b",
    rf"\b{POLICY} is (?:now |only |just )?{TIME} old\b",
    rf"\b(?:had|have|held|hold) (?:this|the|my|our) (?:health )?{POLICY} for {TIME}",
    rf"\b(?:been (?:insured|covered|a customer|with you)(?: with you)? for|insured since) {TIME}",
    rf"\b{TIME} (?:after|since) (?:buying|purchasing|taking|joining|(?:I|we) (?:bought|purchased|took|joined|enrolled))\b")]
JUST_BOUGHT = re.compile(rf"\b(?:bought|purchased|took|joined|got){FILL} (?:yesterday|today|last (?P<unit>week|month|year))\b", re.I)
IN_THE_FIRST = re.compile(rf"\b(?:in|during|within) (?:the |my |its )?(?:first|1st) (?:(?P<n>{NUMBER}) )?(?P<unit>day|week|month|year)s?\b", re.I)
AGE_OR_TERM = re.compile(r"\s*(?:old|policy|plan|term)\b", re.I)  # "62 years old", "a 2 year policy"
# The time may count from one of these instead, or cover may have stopped or changed. Then code decides nothing
OTHER_EVENT = re.compile(r"\b(renew\w*|expir\w*|laps\w*|remain\w*|left|again|stopped|missed|grace|from now|added|turns?|(?-i:completes?)|chang\w*|rais\w*|increas\w*|"
                         r"doubl\w*|upgrad\w*|employer|(?:wife|husband|spouse|son|daughter|child|mother|father|parents?)\b.{0,20}\bjoined)\b", re.I)
NOT_THE_POLICY = re.compile(r"\b(?:have|has|had|having|suffer\w*|with)\b.{0,60}\bfor\b|\b(?:years?|months?) old\b|\bwithin\b|\bnext\b", re.I)
ON = r"(?: (?:on|from))? ?$"
ENDS = re.compile(r"\b(ends?|until|till|valid|due)\b", re.I)
RECENTLY = re.compile(r"\b(last (week|month|year)|yesterday|today)\b", re.I)

# Most waits don't apply to an accident. An illness named beside such a word decides: "bitten by a mosquito and got dengue" has to wait
AN_ACCIDENT = re.compile(r"\b(accident(?:s|al)?|injur\w*|crash\w*|(?:fell|fall|slipped) (?:off|from|down|over|on|in|while|at)|a fall(?! in\b)|fractur\w*|broke|hit by|knocked (?:down|over)|bitten|bit (?:me|us|him|her|them|my)|(?:dog|snake|monkey) bite|"
                         r"burn(?:t|ed))\b", re.I)
AN_ILLNESS = re.compile(r"\b(mosquito\w*|dengue|malaria|typhoid|vir(?:us|al)|covid|cancer|diabet\w*|heart attack|stroke|bitten by an? (?:tick|insect|bug)|(?:fell|fall) (?:\w+ )?(?:ill|sick|unwell)|broke (?:out|down)|"
                        r"(?:kidney|liver|lung) injury|injury to (?:the |my |his |her )?(?:kidney|liver|lung)s?|no accident|not (?:an )?accident)\b", re.I)
OLD_ILLNESS = re.compile(r"\b(pre-?existing|existing|declared|disclosed|told (you|them)|diagnos\w*|suffer\w*|(my|his|her|our|an) old)\b", re.I)
FIRST_DAYS = re.compile(r"\bwithin (\d+) (day)s? .{0,60}?\bfirst policy\b", re.I)  # the wait for every illness after buying
EARLY_WAIT = re.compile(FIRST_DAYS.pattern + r"[^.]{0,80}?\bexcluded\b", re.I)  # "Notices within 300 days of the first policy are valid" is not one
LONGEST_EARLY_WAIT = 366  # days; anything longer in such a sentence is a slip or planted text
PRINTED = (UNTIL_EXPIRY, re.compile(r"\bwaiting period of (?:up to )?([\w-]+) (day|month|year)s?\b", re.I), FIRST_DAYS)
IN_A_CELL = re.compile(r"\b(\d+) (day|month|year)s?\b", re.I)
DELAYS = re.compile(r"\b(excluded|until)\b", re.I)
LONGEST_NAME = 90  # characters before "Expenses related to..." that say who a wait is for


def _was_an_accident(question: str) -> bool:
    return bool(AN_ACCIDENT.search(question)) and not AN_ILLNESS.search(question)


def _months(number: str, unit: str) -> float:
    n = 1 if number.lower() in ("a", "an") else next((int(x) for x in numbers_in(number) if x.isdigit()), 0)
    return n * IN_MONTHS[unit.lower()]


def _in_words(months: float) -> str:
    return f"{months:g} months" if months > 1 else f"{round(months * 30)} days"


def months_insured(question: str) -> tuple[float, float] | None:
    """(least, most) at the time asked about. None unless the question gives one time only, in words that tie it to the start of the policy."""
    if mentions_earlier_cover(question) or OTHER_EVENT.search(question):
        return None
    if m := IN_THE_FIRST.search(question):
        return 0, _months(m["n"] or "one", m["unit"]) - .01
    bought = next((m for words in SINCE_BUYING if (m := words.search(question))), None)
    rest = question.replace(bought[0], " ") if bought else question
    others = [m for m in SPAN.finditer(rest) if not AGE_OR_TERM.match(rest, m.end())]
    if not bought and len(others) == 1 and LATER.search(question):  # "I am buying this policy... six months later"
        bought, others = others[0], []
    if others:
        return None
    if bought:
        months = _months(bought["n"], bought["unit"]) + (6 if bought["half"] and bought["unit"].lower() == "year" else 0)
        return months, months
    if just := JUST_BOUGHT.search(question):
        months = IN_MONTHS[just["unit"].lower()] if just["unit"] else 0
        return months, months
    return None


def days_insured(question: str, policies: list[str]) -> int | None:
    """Days from the start of the policy to the only other date. None unless the words right before the first date say it is the start."""
    pairs = days_between(question)
    if len(pairs) != 1 or mentions_earlier_cover(question) or OTHER_EVENT.search(question):
        return None
    first, second, days = pairs[0]
    before, _, after = question.partition(first)
    names = "|".join(re.escape(p) for p in policies)
    policy = rf"(?:{POLICY}|{names})" if names else POLICY
    start = re.compile(rf"\b(?:bought|purchased|took|joined){FILL} {policy}{ON}|\b{policy}(?: (?:that|which|was|has|it))*(?: (?:started|began|starts|bought|purchased|taken)){ON}", re.I)
    return days if start.search(before) and not ENDS.search(after.partition(second)[0]) else None


def _hints_at_a_time(question: str) -> bool:
    """A time that may be about the policy but could not be read."""
    parts = [p for p in re.split(r"[.;?!]", question) if SPAN.search(p)]
    return bool(OTHER_EVENT.search(question) or RECENTLY.search(question)) or any(INSURED.search(p) or not NOT_THE_POLICY.search(p) for p in parts)


def states_a_wait(kind: str, quote: str, clause: dict) -> bool:
    """The rule of a waiting period itself, whichever of three labels the model gives it. "Except accidents" in the same clause is not the rule."""
    if kind == "exception" and (wait_changes(quote) or not DELAYS.search(quote)):
        return False
    return kind in ("waiting period", "exclusion", "exception") and only_delays(clause)


def wait_lengths(index: PolicyIndex, claim: dict, question: str) -> set[float]:
    """The wait a claim cites, in months. More than one if the policy prints several and nothing says which is meant."""
    chunk = index.by_id[claim["chunk_id"]]
    if chunk["label"] == BENEFITS:
        plan = re.search(r"\bplan (\d+)\b", question, re.I)
        cells = claim["quote"].split(" | ")
        own = [c for c in cells if plan and c.lower().startswith(f"plan {plan[1]}:")] or cells
        return {_months(*found) for cell in own for found in IN_A_CELL.findall(cell)}
    clause = " ".join(" ".join(c["text"].split()) for c in index.chunks if c["group"] == chunk["group"])
    return {months for words in PRINTED for found in words.findall(clause) if (months := _months(*found))}


def days_held(question: str, policies: list[str]) -> tuple[float, float] | None:
    """(fewest, most) days the customer has been insured. They differ for "in the first year"."""
    if held := months_insured(question):
        return held[0] / IN_MONTHS["day"], held[1] / IN_MONTHS["day"]
    days = days_insured(question, policies)
    return None if days is None else (days, days)


def skipped_waits(index: PolicyIndex, policy: str, question: str, cited: list[dict]) -> list[dict]:
    """Early waits that are certainly still running and that an answer doesn't cite. Being past the 30-day wait says nothing about the 90-day one."""
    held, groups = days_held(question, [policy]), {c["group"] for c in cited}
    if held is None or _was_an_accident(question):
        return []
    return [c for c in _early_waits(index, [policy], held[1]) if c["group"] not in groups]


def wait_in_its_words(clause: dict) -> str:
    """The sentence with the wait, and the start of its list of illnesses."""
    text = " ".join(clause["text"].split())
    found = EARLY_WAIT.search(text)
    return passage(text, text.rfind(". ", 0, found.start()) + 2 if found and ". " in text[:found.start()] else 0)


def waits_still_running(index: PolicyIndex, policies: list[str], question: str) -> list[dict]:
    """Waits counted from the first day of the policy that this customer may not have passed yet. ICICI has two: 30 days for most illnesses, 90 for a few."""
    held = days_held(question, policies)
    return _early_waits(index, policies, held[0]) if held else []


def _early_waits(index: PolicyIndex, policies: list[str], days: float) -> list[dict]:
    return [c for c in index.chunks if c["policy"] in policies and any(days < int(n) <= LONGEST_EARLY_WAIT for n, _ in EARLY_WAIT.findall(" ".join(c["text"].split())))]


def _applies(index: PolicyIndex, clause: dict, quote: str, question: str) -> bool:
    """A wait can be cited as a side note, such as the one for old illnesses in an answer about dengue. Then it decides nothing."""
    if clause["label"].lower() == "excl01" or re.search(r"pre-?existing", quote, re.I):
        return bool(OLD_ILLNESS.search(question))
    if FIRST_DAYS.search(" ".join(clause["text"].split())):
        return True
    own = [c for c in index.chunks if c["policy"] == clause["policy"]]
    return bool(rare_words(question, own) & {w for c in own if only_delays(c) for w in tokens(c["text"])})


def settled_by_time(index: PolicyIndex, question: str, answer: dict, related: list[str]) -> tuple[str, str] | None:
    """(verdict, summary) when the cited waits alone decide the verdict and the model wrote another one. None leaves the answer as it is.

    The verdict is "" when the wait is over but no cited clause says what is paid.
    """
    claims, written = answer["claims"], answer["verdict"]
    if answer.get("check") or answer["exception_words"] or mentions_earlier_cover(question) or asks_for_a_number(question) or asks_only_an_amount(question):
        return None
    waits = [c for c in claims if states_a_wait(c["kind"], c["quote"], index.by_id[c["chunk_id"]])]
    if any(c["kind"] == "exclusion" and c not in waits for c in claims) or open_facts_about_the_wait(question, index, claims, related):
        return None  # something else decides: a permanent exclusion, or a fact that changes the wait
    lengths = [found for c in waits if (found := wait_lengths(index, c, question))]
    if not lengths or not all(_applies(index, index.by_id[c["chunk_id"]], c["quote"], question) for c in waits):
        return None
    pays = any(c["kind"] == "benefit" for c in claims)
    shortest, longest = min(map(min, lengths)), max(map(max, lengths))
    held = months_insured(question)
    if held is None:
        if pays and shortest == longest and written in (DEPENDS, NOT_YET) and not _hints_at_a_time(question):
            return PAID, f"It is paid once a wait of {_in_words(longest)} is over."
        return None
    least, most = held
    so_far = f"You have had the policy for about {_in_words(least)}" if least == most else "You ask about the start of the policy"
    if most < shortest and written in (DEPENDS, PAID, "covered") and not _was_an_accident(question):
        return NOT_YET, f"{so_far} and the wait is {_in_words(shortest)}, so it is still running."
    if least >= longest and written == NOT_YET:  # the only reason given for the "no" has ended
        return (PAID if pays else ""), f"{so_far}, so the wait of {_in_words(longest)} is over."
    return None


def both_waits(index: PolicyIndex, clause: dict, question: str) -> tuple[str, list[dict]] | None:
    """What to check and the two outcomes, for a customer insured longer than one wait the clause prints and shorter than the other."""
    held, page = months_insured(question), " ".join(clause["text"].split())
    if held is None or GIVES_THE_TERM.search(question) or not _applies(index, clause, "", question):
        return None
    found: dict[float, str] = {}
    for m in UNTIL_EXPIRY.finditer(page):
        start = max(page.rfind(end, 0, m.start()) + len(end) if end in page[:m.start()] else 0 for end in (". ", "; "))
        found.setdefault(_months(*m.groups()), page[start:m.end()])
    if len(found) != 2 or not min(found) <= held[0] < max(found):
        return None
    short, long = sorted(found)
    who = {months: words.partition(":")[0].strip() for months, words in found.items() if ":" in words[:LONGEST_NAME]}
    if len(who) != 2:
        return None  # the page doesn't say who each wait is for, so there is nothing to ask
    check = f"The policy gives a shorter wait to some customers, in these words: \"{who[short]}\". Does that describe your policy?"
    return check, [{"kind": kind, "policy": clause["policy"], "chunk_id": clause["id"], "quote": found[months], "condition": f"For a customer the policy describes as \"{who[months]}\": ",
                    "statement": f"{verdict.capitalize()}. The wait is {_in_words(months)}. You have had the policy for about {_in_words(held[0])}, so it is {state}.",
                    "clause": clause["clause"], "heading": clause["heading"], "text": clause["text"]}
                   for kind, months, verdict, state in (("if yes", short, PAID, "over"), ("if no", long, NOT_YET, "still running"))]

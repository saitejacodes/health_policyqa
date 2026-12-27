"""Count the days between dates in a question. The model gets such sums wrong: it called 80 days "more than 90".

Code gives the days to the model and to the checks. When a year or the order of the dates is unclear, it says nothing.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from itertools import combinations

from .verify import numbers_in

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
NAME = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
NAME_FIRST = NAME.replace("mar(?:ch)?", "(?-i:Mar(?:ch)?)").replace("may", "(?-i:May)")  # "I may 5 times" is not a date
DATE = re.compile(rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({NAME})|({NAME_FIRST}) (\d{{1,2}})(?:st|nd|rd|th)?)\b(?:,? (20\d\d)\b)?", re.I)
MOST_DATES = 3  # with more, nobody can tell which two matter
UNREAD = re.compile(r"\b\d{1,4}[/.-]\d{1,2}[/.-]\d{2,4}\b|\b(?:19|20)\d\d\b|'\d\d\b", re.I)  # a date or year in a form DATE can't read
RUNS_ON = re.compile(r"\s*,?\s*'?\d")  # "20 Oct 26", "4 July 1960"
OTHER_TIME = re.compile(r"\b(days?|weeks?|months?|years?|yearly|annual\w*|renew\w*|last|next|ago|since|later|previous)\b", re.I)
PARTS = re.compile(r"(?<=[.;])\s+|,?\s+(?=(?:because|since|so(?! long))\b)", re.I)  # a "not" before "because" says nothing about what comes after it
LONGER = re.compile(r"\b(?:more than|over|longer than|at least|(?:came|happened|occurred) after) (an?|\w+(?:-\w+)?) (day|week|month|year)s?\b", re.I)
A_CONDITION = re.compile(r"\b(wait(?:ing period)? (?:is|lasts|of)|long as|only|if|unless|provided|must|needs?|requires?|(?:have|has|had) to|until|once|not|no|never)\b|n't\b|\bwhen (?=more|over|longer|at least)", re.I)
STILL_A_CONDITION = re.compile(r"\b(must|need\w*|requir\w*|have to|has to)\b", re.I)  # "more than 90 days must pass"
HAPPENED = re.compile(r"\b(happened|occurred|came|was|were|(?:had|have|has) passed)\b", re.I)
AT_LEAST = {"day": 1, "week": 7, "month": 28, "year": 365}


def today() -> date:
    return date.today()


def _dates(found: list[re.Match], any_year: int) -> list[date] | None:
    """The dates in the order written. A date without a year takes the year of the one before it, or else the first year given."""
    year = next((int(m[5]) for m in found if m[5]), any_year)
    out = []
    for m in found:
        year = int(m[5] or year)
        try:
            out.append(date(year, MONTHS.index((m[2] or m[3])[:3].lower()) + 1, int(m[1] or m[4])))
        except ValueError:  # 31 June
            return None
    return out if out == sorted(out) else None  # out of order, so a year we filled in may be wrong


def days_between(question: str) -> list[tuple[str, str, int]]:
    """("1 August 2026", "20 October", 80) for each pair of dates in the question."""
    found = list(DATE.finditer(question))
    if not 2 <= len(found) <= MOST_DATES or UNREAD.search(DATE.sub(" ", question)):
        return []
    if any(not m[5] and (RUNS_ON.match(question, m.end()) or m[2] in ("may", "march")) for m in found):  # "2 may need surgery"
        return []
    if not all(m[5] for m in found) and OTHER_TIME.search(question):  # "renewed every year": the year we fill in may be wrong
        return []
    ordinary, leap = _dates(found, 2023), _dates(found, 2024)
    if not ordinary or not leap:
        return []
    # "I took it on 1 August 2024. On 20 October I fell ill": if that day has come round again since, nobody can tell which year is meant
    if any(m[5] for m in found) and any(not m[5] and day + timedelta(days=365) <= today() for m, day in zip(found, ordinary)):
        return []
    days = [[(b - a).days for a, b in combinations(dates, 2)] for dates in (ordinary, leap)]
    if days[0] != days[1]:  # no year was given, and 29 February would change the count
        return []
    return [(a[0], b[0], n) for (a, b), n in zip(combinations(found, 2), days[0])]


def with_days(question: str) -> str:
    """The question, and below it the days that code counted."""
    if not (pairs := days_between(question)):
        return question
    counted = ". ".join(f"{a} to {b} is {n} days" for a, b, n in pairs)
    years = [m[5] for m in DATE.finditer(question)]
    same_year = ", taking every date to be in the same year" if any(years) and not all(years) else ""
    return (f"{question}\n(Counted by code{same_year}: {counted}. If cover depends on a number of days, months or years, compare it with these. "
            "If the customer doesn't meet a condition for payment, it is not paid.)")


def says_too_long(text: str, question: str) -> bool:
    """ "More than 90 days later", when the dates in the question are at most 80 days apart. A condition ("only if more than 90 days") is fine."""
    pairs = days_between(question)
    if not pairs or OTHER_TIME.search(question):  # "I bought it 5 years ago" may be the time that is meant
        return False
    longest = max(n for *_, n in pairs)
    return any(_at_least(*m.groups()) > longest for sentence in PARTS.split(text) for m in LONGER.finditer(sentence)
               if not A_CONDITION.search(sentence[:m.end()]) and not STILL_A_CONDITION.search(sentence[m.end():]))


def _at_least(number: str, unit: str) -> int:
    count = 1 if number.lower() in ("a", "an") else max((int(n) for n in numbers_in(number) if n.isdigit()), default=0)
    return count * AT_LEAST[unit.lower()]


def claims_too_long(statement: str, question: str) -> bool:
    """A claim usually repeats a rule, so it counts only if it says what happened to this customer."""
    return bool(HAPPENED.search(statement)) and says_too_long(statement, question)

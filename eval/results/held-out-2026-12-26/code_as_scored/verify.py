"""Deterministic citation check: the part of the pipeline that is not an LLM.

A claim survives only if (1) it points at an excerpt that was really retrieved,
(2) the excerpt belongs to the policy the claim names, and (3) its quote appears
verbatim in that excerpt. This is what makes "cite for every answer" enforceable.
"""
from __future__ import annotations

import re

_TRANS = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u00a0": " ", "\u200b": ""})


def norm(s: str) -> str:
    s = s.translate(_TRANS)
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)  # hyphenated line breaks
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in_text(quote: str, text: str) -> bool:
    q, t = norm(quote), norm(text)
    if len(q) < 8:
        return False
    # no "..." in the middle: it could stand for the word "not"
    return q.strip(" .\u2026") in t


_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
_WORDS |= {"fifteen": "15", "eighteen": "18", "twenty four": "24", "twenty-four": "24", "thirty": "30", "thirty six": "36",
           "thirty-six": "36", "forty eight": "48", "forty-eight": "48", "sixty": "60", "ninety": "90"}


def _numbers(s: str) -> set[str]:
    s = norm(s)
    nums = {re.sub(r"\.0+$", "", n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s)}
    return {n.lstrip("0") or "0" for n in nums} | {d for w, d in _WORDS.items() if re.search(rf"\b{w}\b", s)}


def unsupported_numbers(statement: str, *sources: str) -> list[str]:
    """Digits in a statement that none of the sources contain. Wrong numbers are the costliest mistake here."""
    digits = {re.sub(r"\.0+$", "", n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", norm(statement))}
    have = set().union(*(_numbers(s) for s in sources))
    for h in list(have):  # allow "24 months" to be stated as "2 years"
        if h.isdigit() and int(h) % 12 == 0:
            have.add(str(int(h) // 12))
    for source in sources:  # and "1 year" as "12 months"
        have |= {str(int(n) * 12) for years in re.findall(r"([\w-]+) years?\b", norm(source)) for n in _numbers(years) if n.isdigit()}
    return sorted(d for d in digits if (d.lstrip("0") or "0") not in have)


NEVER = re.compile(r"\b(exclud\w*|not (?:be )?(?:covered|payable|paid)|(?:won't|will not|does not|doesn't) (?:be )?(?:cover|pay)\w*)\b")
FOR_A_TIME = re.compile(r"\b(wait\w*|until|first|months?|years?|days?|after|before)\b")


def hides_a_wait(statement: str, clause: dict) -> bool:
    """A waiting period only delays cover. Saying "excluded" without saying for how long turns it into a permanent no."""
    said = norm(statement)
    return "waiting period" in norm(clause["clause"]) and bool(NEVER.search(said)) and not FOR_A_TIME.search(said)


def claim_problem(c: dict, evidence: dict[str, dict]) -> str | None:
    """Why this citation can't be trusted, or None if it holds."""
    ev = evidence.get(c["chunk_id"])
    if ev is None:
        return f"chunk_id '{c['chunk_id']}' was not in the excerpts"
    if ev["policy"].lower() != c["policy"].lower():
        return f"chunk '{c['chunk_id']}' belongs to '{ev['policy']}', not '{c['policy']}'"
    if not quote_in_text(c["quote"], ev["text"]):
        return f"quote not found word for word in '{c['chunk_id']}': \"{c['quote'][:80]}\""
    if bad := unsupported_numbers(c["statement"], c["quote"], ev["clause"]):
        return f"statement for '{c['chunk_id']}' uses {', '.join(bad)}, which its quote does not contain. Quote the words with that number, or leave it to the claim that has it"
    if hides_a_wait(c["statement"], ev):
        return f"'{c['chunk_id']}' is a waiting period, so say it is excluded only until the wait ends, not that it is excluded"
    return None


def verify_claims(claims: list[dict], evidence: dict[str, dict]) -> tuple[list[dict], list[str]]:
    found = [(c, claim_problem(c, evidence)) for c in claims]
    return [c for c, problem in found if not problem], [problem for _, problem in found if problem]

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


def customer_said(words: str, question: str) -> bool:
    """The model may only rely on facts the customer gave, so the words must be in the question."""
    return bool(norm(words)) and norm(words) in norm(question)


def quote_in_text(quote: str, text: str) -> bool:
    """Is this passage on the page? PDFs join and split words, so spacing may differ. Every letter, digit and sign must match."""
    if len(norm(quote)) < 8:
        return False
    # no "..." in the middle: it could stand for the word "not"
    wanted, _ = _without_spaces(quote.strip(" .\u2026"))
    page, places = _without_spaces(text)
    pattern = re.compile(f"{LINE_HYPHEN}?".join(f"[-{LINE_HYPHEN}]" if c == "-" else re.escape(c) for c in wanted if c != LINE_HYPHEN))
    start = 0
    while m := pattern.search(page, start):
        if not _cuts_a_word(text, places[m.start()], places[m.end() - 1]):
            return True
        start = m.start() + 1
    return False


def whole_row(quote: str, text: str) -> str | None:
    """The full table row behind a quote that leaves out other cells of it, or None.

    Each quoted cell must name its own column ("Plan 2: 60/90"), or nobody could tell whose value it is.
    """
    name, *cells = [_without_spaces(cell.strip())[0] for cell in quote.split(" | ")]
    if not cells or not all(":" in cell for cell in cells):
        return None
    for row in text.splitlines():
        printed_name, *printed = [_without_spaces(cell.strip())[0] for cell in row.split(" | ")]
        rest = iter(printed)
        if name == printed_name and all(cell in rest for cell in cells):  # "in" moves along, so the order must match too
            return row.strip()
    return None


LINE_HYPHEN = "\x00"  # a hyphen at the end of a line may belong to the word or only to the line break, so either reading matches


def _without_spaces(s: str) -> tuple[str, list[int]]:
    """The text without spaces, and where each character came from. A space between two digits stays: "2 4 days" is not "24 days"."""
    out, places = "", []
    for m in re.finditer(r"-\s*\n\s*(?=\w)|\s+|\S", s):
        if m.group().isspace():
            if not (s[:m.start()][-1:].isdigit() and s[m.end():m.end() + 1].isdigit()):
                continue
            char = " "
        else:
            char = LINE_HYPHEN if len(m.group()) > 1 else m.group().translate(_TRANS).lower()
        out += char
        places += [m.start()] * len(char)
    return out, places


def _cuts_a_word(text: str, first: int, last: int) -> bool:
    """ "able to pay" must not pass on a page that says "unable to pay", nor "4 months" for "24 months"."""
    return _joined(text[max(first - 2, 0):first], text[first]) or _joined(text[last], text[last + 1:last + 3])


def _joined(left: str, right: str) -> bool:
    if re.search(r"\d[.,]?\Z", left) and re.match(r"[.,]?\d", right):
        return True  # inside one number, such as 10,000
    a, b = left[-1:], right[:1]
    return a.isalnum() and b.isalnum() and not (a.islower() and b.isupper())  # "includingLoyalty" is two words


_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
_WORDS |= {"fifteen": "15", "eighteen": "18", "twenty four": "24", "twenty-four": "24", "thirty": "30", "thirty six": "36",
           "thirty-six": "36", "forty eight": "48", "forty-eight": "48", "sixty": "60", "ninety": "90"}


def numbers_in(s: str) -> set[str]:
    s = norm(s)
    nums = {re.sub(r"\.0+$", "", n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s)}
    return {n.lstrip("0") or "0" for n in nums} | {d for w, d in _WORDS.items() if re.search(rf"\b{w}\b", s)}


def unsupported_numbers(statement: str, *sources: str) -> list[str]:
    """Digits in a statement that none of the sources contain. Wrong numbers are the costliest mistake here."""
    digits = {re.sub(r"\.0+$", "", n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", norm(statement))}
    have = set().union(*(numbers_in(s) for s in sources))
    for h in list(have):  # allow "24 months" to be stated as "2 years"
        if h.isdigit() and int(h) % 12 == 0:
            have.add(str(int(h) // 12))
    for source in sources:  # and "1 year" as "12 months"
        have |= {str(int(n) * 12) for years in re.findall(r"([\w-]+) years?\b", norm(source)) for n in numbers_in(years) if n.isdigit()}
    return sorted(d for d in digits if (d.lstrip("0") or "0") not in have)


WAIT_IS = re.compile(r"\bwait(?:ing period)?(?:(?: [^.;,\d]{1,40}?)? (?:is|lasts|was)| of) (?:only |just |for )?\d+|\b\d+[- ](?:day|month|year)s?[- ]wait", re.I)
MAX_LEAD_IN = 80  # characters; anything longer is a sentence of its own
NEVER = re.compile(r"\b(exclud\w*|not (?:be )?(?:covered|payable|paid)|(?:won't|will not|does not|doesn't) (?:be )?(?:cover|pay)\w*)\b")
FOR_A_TIME = re.compile(r"\b(wait\w*|until|first|months?|years?|days?|after|before)\b")


WAIT_CODES = {"excl01", "excl02", "excl03"}  # the regulator's codes for waits: existing illness, listed treatments, first 30 days


def only_delays(clause: dict) -> bool:
    """A waiting period. Not every insurer puts those words in the title, but all use the regulator's codes."""
    return clause["label"].lower() in WAIT_CODES or "waiting period" in norm(clause["clause"])


def hides_a_wait(statement: str, clause: dict) -> bool:
    """A waiting period only delays cover. Saying "excluded" without saying for how long turns it into a permanent no."""
    said = norm(statement)
    return only_delays(clause) and bool(NEVER.search(said)) and not FOR_A_TIME.search(said)


def holder_of(quote: str, chunk_id: str, policy: str, evidence: dict[str, dict]) -> str:
    """The excerpt this quote is really in. The model sometimes copies the words right and the id wrong. Unclear cases are left as they are."""
    holders = [i for i, e in evidence.items() if e["policy"] == policy and quote_in_text(quote, e["text"])]
    return holders[0] if len(holders) == 1 else chunk_id


def with_lead_in(quote: str, statement: str, text: str) -> str:
    """ "For a 3 year term: ... 30 months" quoted without its first words hides who it is for. Add them if the statement uses their number."""
    page, words = " ".join(text.split()), " ".join(quote.split())
    before = page[:max(page.find(words), 0)].rstrip()
    lead = re.split(r"(?<=[.;])\s+", before)[-1]
    helps = unsupported_numbers(statement, quote) != unsupported_numbers(statement, quote, lead)
    return f"{lead} {words}" if before.endswith(":") and len(lead) <= MAX_LEAD_IN and helps else quote


def _stray_numbers(c: dict, clause: str, question: str) -> list[str]:
    """Numbers the quote doesn't have. An outcome may also use the customer's own number, but only next to one from the quote."""
    stray = unsupported_numbers(c["statement"], c["quote"], clause)
    if c.get("kind") in ("if yes", "if no") and numbers_in(c["statement"]) & numbers_in(c["quote"]):
        return unsupported_numbers(c["statement"], c["quote"], clause, question)
    return stray


def wrong_wait(summary: str, quoted: str) -> list[str]:
    """Numbers given as the length of a wait that no quote has. The customer's own numbers and the counted days are allowed elsewhere, but not here."""
    return unsupported_numbers(" ".join(m[0] for m in WAIT_IS.finditer(summary)), quoted)


def in_own_words(quote: str) -> str:
    return f"in the policy's own words, \"{quote}\""


def only_adds_the_customers_number(c: dict, clause: str, question: str) -> bool:
    """The claim gives a number from its quote, and its only stray number is one the customer gave, such as "10 lakh cover".

    Accepting the customer's number would also accept it in the wrong place ("the wait is 5 months"), so such a claim is shown in the policy's words.
    """
    return (bool(_stray_numbers(c, clause, question)) and bool(numbers_in(c["statement"]) & numbers_in(c["quote"]))
            and not unsupported_numbers(c["statement"], c["quote"], clause, question))


def claim_problem(c: dict, evidence: dict[str, dict], question: str = "") -> str | None:
    """Why this citation can't be trusted, or None if it holds."""
    ev = evidence.get(c["chunk_id"])
    if ev is None:
        return f"chunk_id '{c['chunk_id']}' was not in the excerpts"
    if ev["policy"].lower() != c["policy"].lower():
        return f"chunk '{c['chunk_id']}' belongs to '{ev['policy']}', not '{c['policy']}'"
    if not quote_in_text(c["quote"], ev["text"]) and not whole_row(c["quote"], ev["text"]):
        return f"quote not found word for word in '{c['chunk_id']}': \"{c['quote'][:80]}\""
    if bad := _stray_numbers(c, ev["clause"], question):
        return f"statement for '{c['chunk_id']}' uses {', '.join(bad)}, which its quote does not contain. Quote the words with that number, or leave it to the claim that has it"
    if hides_a_wait(c["statement"], ev):
        return f"'{c['chunk_id']}' is a waiting period, so say it is excluded only until the wait ends, not that it is excluded"
    return None


def verify_claims(claims: list[dict], evidence: dict[str, dict]) -> tuple[list[dict], list[str]]:
    found = [(c, claim_problem(c, evidence)) for c in claims]
    return [c for c, problem in found if not problem], [problem for _, problem in found if problem]

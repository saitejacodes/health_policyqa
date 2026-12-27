"""Find exceptions and conditions in the policy's own words, so that they are shown even if the model leaves them out."""
from __future__ import annotations

import re

from .index import BENEFITS, PolicyIndex
from .verify import norm, numbers_in

# the end of a sentence, or the next item of a numbered list
BREAK = re.compile(r"(?<!\bRs)(?<=[A-Za-z)])\.\s+|;\s+|\s+(?=\d{1,2}\.\s)")
PART = re.compile(r"\b(unless|except)\b", re.I)
WHOLE_CLAUSE = re.compile(r"\bexclusion shall not\b", re.I)  # "This exclusion shall not be applicable for claims due to an Accident"


CHANGES_A_WAIT = re.compile(r"\bwaiting periods?\b.*\b(decreas|reduc|waiv|delet|shorten|not (be )?appl)", re.I)
# A choice made when buying, which the customer can look up. Accidents, renewals and earlier insurers are exceptions instead
CHOICE = re.compile(r"\b(opt(ed|ing|s)?|option\w*|chosen|chooses?|selected|bought|purchased|premium)\b", re.I)
PRIOR_COVER = re.compile(r"\b(prior|previous|earlier) (cover\w*|polic\w+|insur\w+)|\bportab", re.I)
COVER = r"(insurers?|insurance|polic(y|ies)|compan(y|ies)|cover(age)?|plans?)"
SWITCHED = re.compile(rf"\bport(ed|ing|ability)\b|\b(another|previous|earlier|prior|old|other|different|last) ((health|medical|insurance) )?{COVER}\b"
                      rf"|\b{COVER} (elsewhere|with someone else)\b", re.I)


def mentions_earlier_cover(question: str) -> bool:
    return bool(SWITCHED.search(question))


# "Sugar for 5 years" says nothing about the policy, so the time and the policy must be in the same part of a sentence
INSURED = re.compile(r"\b(bought|purchased|joined|enrolled|renewed|polic(y|ies)|plan|cover(age)?|insured|insurance|insurer|ported|switched)\b", re.I)
TIME = re.compile(r"\b(days?|weeks?|months?|years?|since|last)\b", re.I)
LATER = re.compile(r"\b(bought|buy|buying|purchas\w+|took|taking)\b.*\b(days?|weeks?|months?|years?) later\b", re.I | re.S)  # "I bought it... Six months later"
UNTIL_EXPIRY = re.compile(r"\bexpiry of (\w+) (?:consecutive |continuous )?(month|year)s?\b", re.I)  # the regulator's wording for a waiting period
HOW_LONG = re.compile(r"\b([\w-]+) (month|year)s?\b", re.I)
GIVES_THE_TERM = re.compile(r"\b[\w-]+[- ]year (policy|term|plan|cover)\b", re.I)
WAIT_OVER = re.compile(r"\balready (passed|over|completed|served|ended|finished)\b|\bcovered now\b|\bcompleted the wait\w*"
                       r"|\b(wait|period|months|years) (is|are|has|have)( now| already| been)* (over|passed|ended|completed|finished)\b", re.I)
NOT_YET_SAID = re.compile(r"\b(once|after|when|until|till|unless|if)\b", re.I)


def says_how_long_insured(question: str) -> bool:
    return bool(LATER.search(question)) or any(INSURED.search(part) and TIME.search(part) for part in re.split(r"[,.;?!]", question))


def between_two_waits(question: str, clause: str) -> tuple[int, int, int] | None:
    """(33, 30, 36) for a customer insured 33 months, when the clause prints a wait of 30 months for some and 36 for others."""
    if GIVES_THE_TERM.search(question):
        return None  # the question says which wait is theirs
    waits = sorted({_in_months(*found) for found in UNTIL_EXPIRY.findall(" ".join(clause.split()))})
    held = [_in_months(*found) for part in re.split(r"[,.;?!]", question) if INSURED.search(part) for found in HOW_LONG.findall(part)]
    if len(waits) > 1 and len(held) == 1 and waits[0] <= held[0] < waits[-1]:
        return held[0], waits[0], waits[-1]
    return None


def _in_months(number: str, unit: str) -> int:
    count = next((int(n) for n in numbers_in(number) if n.isdigit()), 0)
    return count * 12 if unit.lower() == "year" else count


def says_the_wait_is_over(text: str) -> bool:
    """ "The wait has passed", but not "covered once the wait has passed"."""
    return any((m := WAIT_OVER.search(s)) and not NOT_YET_SAID.search(s[:m.start()]) for s in _prose_sentences(text))


def turns_on_a_choice(sentence: str) -> bool:
    return bool(CHOICE.search(sentence))


def wait_changes(text: str) -> list[str]:
    """Sentences that shorten or remove a waiting period."""
    return [re.sub(r"^[a-z]\)\s*", "", s) for s in _sentences(text) if CHANGES_A_WAIT.search(s)]


def _sentences(text: str) -> list[str]:
    """Each table row stands alone, so one row never picks up another row's exception."""
    rows = [line for line in text.splitlines() if " | " in line]
    prose = "\n".join(line for line in text.splitlines() if " | " not in line)
    return _prose_sentences(prose) + rows


def _prose_sentences(text: str) -> list[str]:
    text, out, start = " ".join(text.split()), [], 0
    for m in BREAK.finditer(text):
        out.append(text[start:m.end()].strip())
        start = m.end()
    return [s for s in [*out, text[start:].strip()] if s]


def _exceptions_near(claim: dict, index: PolicyIndex) -> list[tuple[str, str]]:
    source = index.by_id[claim["chunk_id"]]
    quote = norm(claim["quote"])
    found = []
    for s in _sentences(source["text"]):
        part = PART.search(s)
        if part and (quote in norm(s) or norm(s) in quote):
            found.append((source["id"], s[part.start():].split(" | ")[0]))
    for c in index.chunks:
        if c["group"] == source["group"]:
            found += [(c["id"], re.sub(r"^[a-z]\)\s*", "", s)) for s in _sentences(c["text"]) if WHOLE_CLAUSE.search(s)]
    return found


def _changes_near(claims: list[dict], related: list[str], index: PolicyIndex) -> list[tuple[str, str]]:
    """Changes to a wait, in any part of the clauses this answer cites or was given."""
    cited = {index.by_id[c["chunk_id"]]["group"] for c in claims}
    groups = cited | {index.by_id[i]["group"] for i in related}
    policies = {index.by_id[c["chunk_id"]]["policy"] for c in claims}
    return [(c["id"], s) for c in index.chunks if c["group"] in groups and c["policy"] in policies for s in wait_changes(c["text"])
            if c["group"] in cited or not s.lower().startswith("this ")]  # "this waiting period" means its own clause's


def open_facts_about_the_wait(question: str, index: PolicyIndex, claims: list[dict], related: list[str]) -> dict[str, str]:
    """Sentences that change a wait this answer relies on, and turn on something the customer may not have told us: sentence -> excerpt id.

    Earlier cover counts only if they bring it up. Otherwise it is a rare exception, and is shown as one.
    """
    # the model may label the sentence that shortens a wait as an exception; the answer still relies on that wait
    if not any(c["kind"] == "waiting period" or CHANGES_A_WAIT.search(c["quote"]) for c in claims):
        return {}
    switched = mentions_earlier_cover(question)
    return {s: i for i, s in _changes_near(claims, related, index) if turns_on_a_choice(s) or (switched and PRIOR_COVER.search(s))}


def policy_exceptions(index: PolicyIndex, claims: list[dict], related: list[str] | None = None) -> list[dict]:
    """Exceptions to the exclusions and waiting periods cited in these claims that no claim mentions yet.

    related: ids of other excerpts the answer was based on, because a wait and the rule that shortens it can sit in different clauses.
    """
    given = [norm(c["quote"]) for c in claims if c["kind"] == "exception"]
    missing: dict[tuple[str, str], dict] = {}
    found = [e for claim in claims if claim["kind"] in ("exclusion", "waiting period") for e in _exceptions_near(claim, index)]
    if any(claim["kind"] == "waiting period" for claim in claims):
        found += _changes_near(claims, related or [], index)
    for chunk_id, words in found:
        if not any(g in norm(words) or norm(words) in g for g in given):
            missing[chunk_id, words] = {"kind": "exception", "chunk_id": chunk_id, "quote": words,
                                        "statement": f"in the policy's own words, \"{words}\""}
    return list(missing.values())


CONDITION = re.compile(r"\b(subject to(?! change)|provided (that|we|you|the)|only (if|when))\b", re.I)
TELLS_A_LIMIT = re.compile(r"\b(limit\w*|maximum|max|co-?pay\w*|up to)\b", re.I)
TO_THE_SCHEDULE = re.compile(r"\b(up to|limits?)\b.*\b(specified|mentioned|stated)\b.*\bschedule\b", re.I)
LIMIT = re.compile(r"\b(limits?|maximum|max|co-?pay\w*|sub-?limits?)\b", re.I)


ROOM_LIMIT = re.compile(r"^room\b.*(\blimits?\b|\bcategor|% of|\bup to\b)", re.I)
OPENS_A_LIST = re.compile(r"\b(provided that|following( conditions)?|if|when)\s*[:\u2013-]*$", re.I)
MAX_LIST = 500  # characters; a longer list is better read on the page


def _without_heading(text: str) -> str:
    first, _, rest = text.partition("\n")
    return rest if re.match(r"\d{1,3}\.", first) and len(first) < 90 and first.strip()[-1].isalnum() and rest[:1].isupper() else text


def _with_its_list(words: str, text: str) -> str:
    """ "We will pay provided that" says nothing without the list that follows it."""
    text = " ".join(text.split())
    passage = text[text.find(words):][:len(words) + MAX_LIST]
    return passage[:passage.rfind(".") + 1] if "." in passage[len(words) + 6:] else words


def missing_conditions(index: PolicyIndex, claims: list[dict]) -> list[dict]:
    """Conditions for payment in the excerpts these claims quote, which no claim mentions.

    A limit is added only if no statement tells the customer about one: a limit inside a long quote is easily missed.
    "Covered with conditions" must say which conditions.
    """
    given = [norm(c["quote"]) for c in claims]
    limit_told = any(c["kind"] == "limit" or TELLS_A_LIMIT.search(c["statement"]) for c in claims)
    schedule_told = any("schedule" in c["statement"].lower() for c in claims)
    has_table = {c["policy"] for c in index.chunks if c["label"] == BENEFITS}
    out: dict[str, dict] = {}
    for claim in claims:
        if claim["kind"] not in ("benefit", "waiting period", "if yes"):
            continue
        text = _without_heading(index.by_id[claim["chunk_id"]]["text"])
        for s in _sentences(text):
            words = re.sub(r"^([a-z]|[ivx]+)[).]\s*", "", s)
            words = re.sub(r"\s*[\u2013:-]?\s*\b[ivx]{1,4}\.?$", "", words)  # "provided that - i" ends where its list begins
            if (claim["kind"] == "benefit" and not schedule_told and TO_THE_SCHEDULE.search(words)
                    and index.by_id[claim["chunk_id"]]["policy"] not in has_table):
                out[words] = {"kind": "condition", "chunk_id": claim["chunk_id"], "quote": words,
                              "statement": "The policy wording leaves this limit to your own Policy Schedule. Check the amount there."}
                if not OPENS_A_LIST.search(words):
                    continue
            if OPENS_A_LIST.search(words) and CONDITION.search(words):
                if not any(norm(words) in g for g in given):
                    words = _with_its_list(words, text)
                    out[words] = {"kind": "condition", "chunk_id": claim["chunk_id"], "quote": words, "statement": f"in the policy's own words, \"{words}\""}
                continue
            limited = not limit_told and claim["kind"] == "benefit" and LIMIT.search(words)
            quoted = any(g in norm(words) or norm(words) in g for g in given)
            if " | " in words or not (limited or CONDITION.search(words) and not quoted):
                continue
            out[words] = {"kind": "condition", "chunk_id": claim["chunk_id"], "quote": words, "statement": f"in the policy's own words, \"{words}\""}
    if not any("room" in text.lower() for text in (*out, *(c["quote"] + c["statement"] for c in claims))):
        out |= _room_limits(index, claims)
    return list(out.values())


def _room_limits(index: PolicyIndex, claims: list[dict]) -> dict[str, dict]:
    """A dearer room can cut the whole hospital bill, so a yes to a hospital stay always says that the room has a limit."""
    out = {}
    for claim in claims:
        lines = [re.sub(r"^\w{1,4}[.)]\s*", "", line) for line in index.by_id[claim["chunk_id"]]["text"].splitlines()]
        for above, line in zip(["", *lines], lines):
            if claim["kind"] == "benefit" and ROOM_LIMIT.search(line):
                words = f"{above} {line}" if " | " in line and " | " in above else line  # a table row needs the row that names its columns
                out[words] = {"kind": "condition", "chunk_id": claim["chunk_id"], "quote": words, "statement": f"in the policy's own words, \"{words}\""}
                break
    return out

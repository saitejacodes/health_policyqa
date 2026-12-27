"""Find exceptions and conditions in the policy's own words, so that they are shown even if the model leaves them out."""
from __future__ import annotations

import re

from .index import PolicyIndex
from .verify import norm

# the end of a sentence, or the next item of a numbered list
BREAK = re.compile(r"(?<=[A-Za-z)])\.\s+|;\s+|\s+(?=\d{1,2}\.\s)")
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
    if not any(c["kind"] == "waiting period" for c in claims):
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
LIMIT = re.compile(r"\b(limits?|maximum|max|co-?pay\w*|sub-?limits?)\b", re.I)


def missing_conditions(index: PolicyIndex, claims: list[dict]) -> list[dict]:
    """Conditions for payment in the excerpts these claims quote, which no claim mentions.

    A limit is added only if no claim gives one. "Covered with conditions" must say which conditions.
    """
    given = [norm(c["quote"]) for c in claims]
    limit_given = any(c["kind"] == "limit" for c in claims)
    out: dict[str, dict] = {}
    for claim in claims:
        if claim["kind"] not in ("benefit", "waiting period", "if yes"):
            continue
        for s in _sentences(index.by_id[claim["chunk_id"]]["text"]):
            words = re.sub(r"^([a-z]|[ivx]+)[).]\s*", "", s)
            limited = not limit_given and claim["kind"] == "benefit" and LIMIT.search(words)
            if " | " in words or not (CONDITION.search(words) or limited) or any(g in norm(words) or norm(words) in g for g in given):
                continue
            out[words] = {"kind": "condition", "chunk_id": claim["chunk_id"], "quote": words, "statement": f"in the policy's own words, \"{words}\""}
    return list(out.values())

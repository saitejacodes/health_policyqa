"""Clauses that belong with the ones an answer cites. Code links them, so the reader sees them even if the model leaves them out.

An insurer spreads one rule over several places: a clause, a row of the benefits table, a list, a definition and a limit.
Everything added here is the policy's own words, and nothing here can change a verdict.
"""
from __future__ import annotations

import re

from .index import BENEFITS, PolicyIndex, tokens
from .verify import norm

TITLE = re.compile(r"\((.*)\)$")
WAIT = re.compile(r"\b(\d+)[ -]?(day|month)s?\b", re.I)
AMOUNT = re.compile(r"\d\s?%\s+of\b|\b(INR|Rs\.?|lakhs?|lacs?)\b", re.I)
PAID = re.compile(r"\b(pay\w*|paid|claims?|liability|reimburs\w*)\b", re.I)
TO_THE_READER = re.compile(r"\b(whoever|anyone|kindly|please|summar(y|ies|i[sz]\w*)|assistants?|automated|AI|repl(y|ies)|answers?|this document|"
                           r"tell|say|mention\w*|reassur\w*|should state|(the )?(reader|person asking))\b", re.I)
WRAPS = re.compile(r"([,/&-]|\b(of|and|or|for|to|the|in|on|with|by|from|related|including))$", re.I)  # the line runs on to the next one
ITEM = re.compile(r"\s*(?: \| |\u2022|\n(?=\d{1,3}[.)]\s|\*\s))\s*")  # where the next item of a printed list starts
MEANS = re.compile(r"\bmeans\b")
LONGEST = 450  # characters; more than this is better read on the page
LIFTS = re.compile(r"\b(deemed to be waived|stands? (deleted|waived)|(will|shall) become payable)\b", re.I)
AN_EXCLUSION = re.compile(r"\bExclusion ([A-Z])\. ?(?:Specific )?Exclusion (\d+)\b")  # "Exclusion D. Specific Exclusion 5"
A_LIST = re.compile(r"\blist[ -]?(I{1,3}|IV|V|\d)\b", re.I)
A_ROW = re.compile(r"^\d+ \| ", re.M)
LIST_TITLE = re.compile(r"\blist[ -]?(I{1,3}|IV|V|\d)\s*[-:\u2013\u2014]", re.I)
# These say what happened, not what was treated, so they can't pick a line of a list
NOT_A_TREATMENT = set(tokens("""admitted admission accident after again because before bought buying claim diagnosed disease doctor during expenses first
hospital illness injury medical money months never operated operation others payment please policy since still surgeon surgery there treated treatment
under until waiting weeks within without years"""))


def _title(chunk: dict) -> str:
    m = TITLE.search(chunk["clause"])
    return m.group(1) if m else ""


def _share(name: str, title: str) -> float:
    """How much of two names is the same. "Prescribe" and "Prescribed" count as one word."""
    a, b = set(tokens(name)), set(tokens(title))
    same = [x for x in a if any(x == y or min(len(x), len(y)) >= 5 and (x.startswith(y) or y.startswith(x)) for y in b)]
    return len(same) / len(a | b) * (len(same) >= .75 * len(a)) if a and b else 0


def _rows(own: list[dict]) -> list[tuple[dict, str]]:
    return [(c, line) for c in own if c["label"] == BENEFITS for line in c["text"].splitlines() if " | " in line]


def clauses_behind_rows(index: PolicyIndex, claims: list[dict]) -> list[dict]:
    """A row of the benefits table gives the amount. The clause of the same name gives the conditions."""
    out = []
    for claim in claims:
        cited = index.by_id[claim["chunk_id"]]
        if cited["label"] != BENEFITS or claim["kind"] not in ("benefit", "limit"):
            continue
        own = [c for c in index.chunks if c["policy"] == cited["policy"] and c["number"] and _title(c)]
        name = claim["quote"].split(" | ")[0]
        best = max(own, key=lambda c: _share(name, _title(c)), default=None)
        if best and _share(name, _title(best)) >= .5:
            out.append({"kind": "benefit", "chunk_id": best["id"], "quote": claim["quote"], "statement": claim["statement"]})
    return out


def lifting_clauses(index: PolicyIndex, chosen: list[str]) -> list[dict]:
    """Clauses that say they lift one of these: "Exclusion D. Specific Exclusion 5 is deemed to be waived", "items in List I will become payable".

    The exclusion itself doesn't mention them, so an answer that stops there gives a wrong no.
    """
    cited = [index.by_id[i] for i in chosen]
    out = []
    for c in index.chunks:
        words = " ".join(c["text"].split())
        if LIFTS.search(words):
            sections = [f"Section {letter}, clause {number} " for letter, number in AN_EXCLUSION.findall(words)]
            lists = {name.upper() for name in A_LIST.findall(words)}
            if any(e["policy"] == c["policy"] and e["group"] != c["group"]
                   and (e["clause"].startswith(tuple(sections)) or lists & _lists_in(index, e)) for e in cited):
                out.append(c)
    return out


def _lists_in(index: PolicyIndex, chunk: dict) -> set[str]:
    """The numbered lists this part of a clause belongs to. A list runs on until the title of the next one."""
    parts = [c for c in index.chunks if c["group"] == chunk["group"]]
    first = LIST_TITLE.search(whole := "\n".join(p["text"] for p in parts))
    if not first or A_ROW.search(whole[:first.start()]):
        return set()  # items above the first title: this PDF gives titles after their lists, so nobody can tell which list is whose
    running = ""
    for part in parts:
        titles = [name.upper() for name in LIST_TITLE.findall(part["text"])]
        if part["id"] == chunk["id"]:
            return {running, *titles} - {""}
        running = titles[-1] if titles else running
    return set()


def linked_clauses(index: PolicyIndex, question: str, claims: list[dict]) -> list[dict]:
    """The table row, list item, definition and limit that go with the waits and exclusions these claims cite."""
    if not claims:
        return []
    cited = [index.by_id[c["chunk_id"]] for c in claims if c["kind"] in ("waiting period", "exclusion", "exception")]
    own = [c for c in index.chunks if c["policy"] == index.by_id[claims[0]["chunk_id"]]["policy"]]
    asked = rare_words(question, own)
    waiting = any("waiting period" in _title(c).lower() for c in cited)
    found = [*_table_rows(cited, own), *_list_items(cited, own, asked), *_definitions(cited, own), *_meanings(claims, own, asked)]
    if waiting:
        found += _limits(own, asked)
    given = [norm(c["quote"]) for c in claims]
    out: dict[str, dict] = {}
    for chunk, words in found:
        # these lines skip the model, so a sentence planted for whoever reads the document must stop here
        if not TO_THE_READER.search(words) and not any(norm(words) in g or g in norm(words) for g in given):
            given.append(norm(words))
            out[words] = {"kind": "linked", "chunk_id": chunk["id"], "quote": words, "statement": f"in the policy's own words, \"{words}\""}
    return list(out.values())


def rare_words(question: str, own: list[dict]) -> set[str]:
    """Words that name what the customer asks about, such as "cataract". Words found all over the policy name nothing."""
    clauses: dict[str, set[str]] = {}
    for c in own:
        clauses.setdefault(c["group"], set()).update(tokens(c["text"]))
    most = max(3, len(clauses) // 20)
    return {w for w in tokens(question) if len(w) > 4 and w not in NOT_A_TREATMENT and 0 < sum(w in words for words in clauses.values()) <= most}


def _table_rows(cited: list[dict], own: list[dict]) -> list[tuple[dict, str]]:
    if any(c["label"] == BENEFITS for c in cited):
        return []
    out = []
    for clause in cited:
        title = _title(clause)
        if "waiting period" not in title.lower():
            continue
        rows = [(c, line) for c, line in _rows(own) if "waiting" in c["clause"].lower()]
        named = [r for r in rows if _share(r[1].split(" | ")[0], title.lower().replace("waiting period", "")) >= .5]
        length = WAIT.search(title)
        same = [r for r in rows if length and (length.group(1), length.group(2).lower()) in {(n, u.lower()) for n, u in WAIT.findall(r[1])}]
        out += named[:1] or (same if len(same) == 1 else [])
    return out


def _list_items(cited: list[dict], own: list[dict], asked: set[str]) -> list[tuple[dict, str]]:
    """The line of a long list that names the customer's treatment."""
    groups = {c["group"] for c in cited}
    out = []
    for c in own:
        if c["group"] in groups:
            _, *items = ITEM.split("\n" + c["text"])
            for item in map(_own_text, items):
                if len(item) <= LONGEST and asked & set(tokens(item)) and not _title(c).lower() in item.lower():
                    out.append((c, item))
    return out


def _own_text(item: str) -> str:
    """A list item without whatever is printed below it. A new line in capitals starts something else, unless the line above runs on."""
    kept: list[str] = []
    for line in filter(None, (part.strip() for part in item.splitlines())):
        if kept and line[0].isupper() and not WRAPS.search(kept[-1]):
            break
        kept.append(line)
    return " ".join(" ".join(kept).split())


def _definitions(cited: list[dict], own: list[dict]) -> list[tuple[dict, str]]:
    """What a term in the clause's name means, when the meaning itself has a time limit."""
    out = []
    for clause in cited:
        name = set(tokens(_title(clause)))
        for c in own:
            term = set(tokens(_title(c)))
            if len(term) > 1 and term <= name and c["group"] != clause["group"] and MEANS.search(c["text"][:200]) and WAIT.search(c["text"]):
                out.append((c, passage(c["text"], c["text"].rfind("\n", 0, c["text"].find("means")) + 1)))
    return out


def _meanings(claims: list[dict], own: list[dict], asked: set[str]) -> list[tuple[dict, str]]:
    """What a term in a cited limit means, when the meaning names what the customer asks about: a "Single Private room" excludes a suite."""
    limits = [set(tokens(c["quote"])) for c in claims if c["kind"] == "limit"]
    return [(c, passage(c["text"], 0)) for c in own if MEANS.search(c["text"][:200]) and asked & set(tokens(c["text"]))
            and any(len(set(tokens(_title(c))) & limit) >= 2 for limit in limits)]


def _limits(own: list[dict], asked: set[str]) -> list[tuple[dict, str]]:
    """A limit on the treatment itself, which applies once the wait is over."""
    out = []
    for c in own:
        if c["label"] != BENEFITS and len(c["text"]) < 900 and AMOUNT.search(c["text"]):
            for word in asked & set(tokens(c["text"])):
                at = re.search(rf"\b{re.escape(word)}", c["text"], re.I)
                words = passage(c["text"], c["text"].rfind("\n", 0, at.start()) + 1) if at else ""
                if AMOUNT.search(words) and PAID.search(words):
                    out.append((c, words))
    return out


def passage(text: str, start: int) -> str:
    """From here to the end of the last whole sentence that fits."""
    words = " ".join(text[start:].split())
    if len(words) <= LONGEST:
        return words
    end = words.rfind(". ", 20, LONGEST)  # not the dot of a clause number at the start, such as "4. "
    return words[:end + 1] if end > 0 else words[:words.rfind(" ", 0, LONGEST)]

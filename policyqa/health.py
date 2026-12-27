"""Was this PDF split into clauses properly? Ordinary code, so it costs nothing and can't be talked round.

A new insurer may number or lay out its clauses in a way the splitter doesn't know. The answer would still look confident, so the reader has to
be told. The limits were set in an experiment on damaged copies of two policies: see docs/RESEARCH.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .ingest import Chunk

# Subjects a retail health policy normally deals with. A good split gives each one that is mentioned a clause with that title
SUBJECTS = ["pre.?.?hospitali", "post.?.?hospitali", "day ?care", "ayush", "domiciliary", "pre.?existing", "investigation", "rest cure",
            "obesity|weight control", "gender", "cosmetic", "adventure", "breach of law", "excluded provider", "alcohol", "refractive",
            "unproven", "steril|infertil", "maternity", "disclosure", "multiple polic", "fraud", "cancellation", "migration", "portab",
            "renewal", "withdrawal", "moratorium", "revision of terms", "grievance", "free look", "nominat"]
# Fraud, renewal and cancellation are in every kind of policy. These are not
HEALTH_ONLY = r"hospitali[sz]ation|day ?care|ayush|pre.?existing disease"
CODE = re.compile(r"Excl\s*\.?\s*[-\u2013]?\s*(\d{1,2})\b", re.I)
GOOD_CODES, GOOD_SUBJECTS, HALF = .9, .85, .5


@dataclass(frozen=True)
class Health:
    verdict: Literal["good", "check", "unreadable"]
    reasons: list[str]  # empty when good
    score: float = 0.0  # 0 to 1, to compare two ways of splitting the same PDF


ADVICE = {
    "check": "Some clauses in this PDF may not have been separated correctly. Read the cited page before you rely on an answer.",
    "unreadable": "I couldn't read this PDF properly. Answers from it may be wrong or incomplete, so check the policy itself."}


def check_split(text: str, chunks: list[Chunk], problems: list[str]) -> Health:
    """Compare what is printed in the PDF with what became clauses. `problems` are the splitter's own warnings."""
    printed = set(CODE.findall(text))
    became = printed & set(CODE.findall(" ".join(c.label for c in chunks)))
    titles = " | ".join(dict.fromkeys(c.clause for c in chunks))
    mentioned = [s for s in SUBJECTS if re.search(s, text, re.I)]
    titled = [s for s in mentioned if re.search(s, titles, re.I)]
    codes = len(became) / len(printed) if printed else 0.0
    subjects = len(titled) / len(mentioned) if mentioned else 0.0

    reasons = []
    about_health = printed or re.search(HEALTH_ONLY, text, re.I)
    if not about_health:
        reasons.append("It doesn't mention hospital stays, day care or earlier illnesses, so it may not be a health policy")
    if not printed:
        reasons.append("The PDF has no standard exclusion codes, so there is less to check it against")
    elif codes < GOOD_CODES:
        reasons.append(f"{len(became)} of the {len(printed)} exclusion codes in the PDF became clauses")
    if not mentioned:
        reasons.append("None of the usual health policy subjects are in it. Is this a policy wording?")
    elif subjects < GOOD_SUBJECTS:
        reasons.append(f"{len(titled)} of the {len(mentioned)} usual subjects it mentions have a clause of their own")
    # a clause that runs over many pages is often just a long list, so on its own it is not a sign of trouble
    reasons += [p[0].upper() + p[1:] for p in problems if " runs over " not in p]

    if not about_health or (codes < HALF and subjects < HALF):
        return Health("unreadable", reasons, (codes + subjects) / 2)
    return Health("check" if reasons else "good", reasons, (codes + subjects) / 2)

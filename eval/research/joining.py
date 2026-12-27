"""Experiment: how should keyword search and search by meaning be joined into one list?

    python -m eval.research.joining <folder with an index of all three insurers>

150 pairs of a question and an insurer, on the app's full search path. The right clauses were written before any search was run.
"""
from __future__ import annotations

import functools
import json
import re
import sys
from pathlib import Path

from policyqa import index as search
from policyqa.backends import LocalEmbeddings
from policyqa.graph import find_evidence, ranked_evidence
from policyqa.index import PolicyIndex, checklist_searches

from .questions import QUESTIONS
from .star import STAR


def added_up(rankings: list[list[int]]) -> list[int]:
    """The usual way (reciprocal rank fusion), which the app used before."""
    score: dict[int, float] = {}
    for ranking in rankings:
        for place, item in enumerate(ranking):
            score[item] = score.get(item, 0) + 1 / (60 + place)
    return sorted(score, key=lambda i: -score[i])


WAYS = {"keyword only": lambda rankings: rankings[0], "both, added up": added_up, "both, best place (ours)": search.best_place}


def right_clause(insurer: str, n: int) -> str | None:
    """A pattern for the name of the clause that answers question n, or None if this insurer has no clear one."""
    return STAR.get(n + 1) if insurer == "Star" else QUESTIONS[n][1 if insurer == "Bajaj" else 2]


def reached(index: PolicyIndex, insurer: str, reworded: dict | None) -> list[bool]:
    policy = next(p for p in index.policies if p.startswith(insurer))
    names = [c["clause"] for c in index.chunks if c["policy"] == policy]
    out = []
    for n, (question, *_) in enumerate(QUESTIONS):
        title = right_clause(insurer, n)
        if not title or not any(re.search(title, name, re.I) for name in names):
            continue
        searches = checklist_searches(question)
        if reworded:
            if reworded[question]["kind"] != "coverage":
                searches = [{"policy": None, "facet": "question", "query": question, "k": 12}]
            searches = searches + [{"policy": None, **s} for s in reworded[question]["sub"]]
        shown = ranked_evidence(find_evidence(index, searches, [policy], {}, 4).evidence)
        out.append(any(re.search(title, c["clause"], re.I) for c in shown))
    return out


def main(data: Path) -> None:
    local = LocalEmbeddings("BAAI/bge-small-en-v1.5")
    local.embed_query = functools.lru_cache(None)(local.embed_query)  # type: ignore[method-assign]
    index = PolicyIndex.load(data, local)
    saved = json.loads(Path(__file__).with_name("reworded.json").read_text(encoding="utf-8"))
    for label, reworded in (("as the customer asked", None), ("after the model rewords it", saved)):
        for name, way in WAYS.items():
            search.best_place = way  # the app's own search, with only this step swapped
            found = {insurer: reached(index, insurer, reworded) for insurer in ("Bajaj", "ICICI", "Star")}
            each = ", ".join(f"{insurer} {sum(f)}/{len(f)}" for insurer, f in found.items())
            print(f"{label:<27} {name:<24} {sum(map(sum, found.values()))}/{sum(map(len, found.values()))}  ({each})")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

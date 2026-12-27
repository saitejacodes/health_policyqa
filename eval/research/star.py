"""Experiment: which way of searching finds the right clause in a third insurer that nothing was tuned on?

    python -m eval.research.star <folder with the Star index>

Right clauses were written from the policy text before any search was run. Questions Star has no clear clause for are left out.
"""
from __future__ import annotations

import functools
import json
import re
import sys
from pathlib import Path

import numpy as np

from policyqa.backends import LocalEmbeddings
from policyqa.graph import find_evidence, ranked_evidence
from policyqa.index import PolicyIndex, checklist_searches

from .questions import QUESTIONS
from .search import TUNED_ON, OurIndex, Scorer, by_rank, place

STAR = {1: "Cumulative Bonus", 2: "Automatic Restoration", 3: "Post-Hospitali", 4: "Non-medical Items", 5: "Modern Treatment", 6: "Day Care Treatment",
        7: "AYUSH", 8: "Compassionate Travel", 9: "Cost of spectacles", 12: "Free Look", 13: "Territorial Limit", 14: "Investigation", 15: "Rest Cure",
        16: "Breach of law", 17: "Excluded Providers|Excluded Hospitals", 18: "health hydros", 19: "Unproven|Unconventional", 20: "Sterility",
        21: "disease caused by or arising", 22: "Dental", 23: "Cost of spectacles", 24: "Inoculation",
        25: "Congenital External|expenses for treatment", 26: "Instalments", 27: "Multiple Policies", 28: "Claim Settlement", 29: "Withdrawal of policy",
        30: "Moratorium", 31: "Fraud", 32: "Nomination", 33: "Revision of Terms", 35: "Migration", 36: "Claim Settlement", 37: "Claim Settlement",
        38: "Preventive Health", 39: "Tele-Consultation", 42: "Wellness", 44: "Policy disputes", 46: "Notice and communication",
        49: "Co-payment|deductible", 50: "Reasonable and Customary", 57: "Intentional self", 58: "Circumcision", 59: "Obesity", 60: "Excl12"}


def main(data: Path) -> None:
    local = LocalEmbeddings("BAAI/bge-small-en-v1.5")
    local.embed_query = functools.lru_cache(None)(local.embed_query)  # type: ignore[method-assign]
    index = PolicyIndex.load(data, local)
    asked = [(QUESTIONS[n - 1][0], title) for n, title in STAR.items()]
    for question, title in asked:
        assert any(re.search(title, c["clause"], re.I) for c in index.chunks), title
    s = Scorer(index, index.policies[0], local)
    methods = {
        "keyword": lambda q: s.keywords(q, 1.5, .75, 2), "vector": lambda q: s.meaning(q, 0),
        "both, by rank": lambda q: by_rank(s.keywords(q, 1.5, .75, 2), s.meaning(q, 0)),
        "ours, tuned on Bajaj": lambda q: s.ours(q, TUNED_ON["Bajaj"]), "ours, tuned on ICICI": lambda q: s.ours(q, TUNED_ON["ICICI"])}
    for name, method in methods.items():
        places = [place(method(q), np.array([bool(re.search(t, c["clause"], re.I)) for c in s.chunks])) for q, t in asked]
        print(f"one search, {name:<22} right clause in the top 5: {sum(p <= 5 for p in places)}/{len(places)}")
    reworded = json.loads(Path(__file__).with_name("reworded.json").read_text(encoding="utf-8"))
    ways = {"keyword": PolicyIndex.load(data), "both": index, "ours": OurIndex.load(data, local).prepare(local)}  # type: ignore[attr-defined]
    for use_model in (False, True):
        for name, ix in ways.items():
            missed = []
            for q, title in asked:
                u = reworded[q]
                searches = checklist_searches(q) if u["kind"] == "coverage" or not use_model else [{"policy": None, "facet": "question", "query": q, "k": 12}]
                searches = searches + [{"policy": None, **x} for x in u["sub"]] if use_model else searches
                shown = ranked_evidence(find_evidence(ix, searches, ix.policies, {}, 4).evidence)
                if not any(re.search(title, c["clause"], re.I) for c in shown):
                    missed.append(q)
            print(f"full path, {'reworded' if use_model else 'not reworded'}, {name:<8} {len(asked) - len(missed)}/{len(asked)}", missed if use_model else "")
    for q in ("I am 63 and buying this policy for the first time. If I am admitted for dengue six months later, will they pay the full bill?",):
        for name, ix in ways.items():
            shown = ranked_evidence(find_evidence(ix, checklist_searches(q), ix.policies, {}, 4).evidence)
            print(name, "finds In-patient:", any("In-patient" in c["clause"] for c in shown), "| Co-payment:", any("Co-payment" in c["clause"] or "Co-payment" in c["text"] for c in shown), "|", len(shown))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

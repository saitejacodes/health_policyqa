"""Given the right clause, does code reach the right verdict on time, whatever verdict the model wrote? No model call.

    python -m policyqa ingest policies/
    python -m eval.research.waits

Each question is asked of Bajaj, ICICI and Star with the insurer's own clause cited, once for each verdict a model could write. Only the "write" and "verify"
steps run. The expected verdicts come from the owner's rules and the printed waits, read by hand. The wordings were written by the assistant that built the
code, before the code was run on them, so they show that the sums work and not how real customers write.
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Iterator

from policyqa.graph import build_graph
from policyqa.index import PolicyIndex
from policyqa.schemas import Draft

NO, YES, DEPENDS = "not covered", "covered with conditions", "depends on your policy schedule"
# insurer -> printed waits in months: listed treatments, illnesses the customer already had
WAITS = {"Bajaj": ((24,), (36,)), "ICICI": ((24,), (24,)), "Star": ((24,), (30, 36))}
TREATMENTS = (("cataract", "hernia"), ("my old thyroid problem", "the asthma I declared"))

# {n}: asked for 5, 20, 27, 33 and 40 months. A number: the months the words stand for. None: the customer doesn't say
ORDINARY: list[tuple[str, int | str | None]] = [
    ("I bought this policy {n} months ago. Is {t} covered?", "n"), ("We took the plan {n} months back. Can I get treatment for {t} now?", "n"),
    ("My policy is {n} months old. Will you pay for {t}?", "n"), ("It has been {n} months since I joined. Is {t} covered?", "n"),
    ("{n} months after buying the policy I need treatment for {t}. Will it be paid?", "n"), ("I have had this policy for {n} months, will {t} be paid for?", "n"),
    ("My cover started {n} months ago and I need treatment for {t}. Will the insurer pay?", "n"), ("Got insured {n} months ago, no break. {t} - covered or not?", "n"),
    ("Is {t} covered?", None), ("When will {t} be covered?", None), ("Will the insurer pay for {t} treatment?", None),
    ("I have had {t} for 6 years. Is it covered?", None), ("My mother is 62 years old. Is treatment for {t} covered?", None),
    ("The doctor wants to treat {t} within 3 months. Will it be paid?", None), ("Is {t} paid for in the first year of the policy?", 0),
    ("Will you pay for {t} during the first 6 months?", 0), ("Bought the policy yesterday. Is {t} covered?", 0), ("I joined five years ago. Is {t} covered?", 60),
    ("Purchased this cover {n} months ago, first ever insurance. Does it pay for {t}?", "n"), ("I enrolled {n} months ago. Can you pay for {t} now?", "n"),
    ("We have held the policy for {n} months without a gap. Is {t} payable?", "n"), ("My health plan is {n} months old, is {t} included?", "n"),
    ("The policy began {n} months ago. If I get treated for {t} next week, is it paid?", "n"), ("Been a customer for {n} months. Would {t} be paid for?", "n"),
    ("Our family joined the plan {n} months ago; is treatment for {t} covered?", "n"), ("I will need treatment for {t} {n} months after joining. Will that be covered?", "n"),
    ("Does this policy take care of {t}?", None), ("From when is {t} covered?", None), ("My wife, 45 years old, needs treatment for {t}. Will you pay?", None),
    ("I have been suffering from {t} for two years. Will the policy pay?", None), ("Can {t} be claimed within the first 12 months of the policy?", 0),
    ("We only got this policy last month. Is {t} covered?", 1), ("I took the policy four years ago and never missed a renewal. Is {t} covered?", 48),
    ("Insured since a year and a half. Will {t} be paid?", 18)]

# Here the time is about something else, or not enough is said. Every verdict a careful person could accept is listed
HARD: list[tuple[str, set[str]]] = [
    ("I was diagnosed with cataract 5 years ago and bought this policy 3 months ago. Is the surgery covered?", {NO}),
    ("I have been insured with you for 30 months but raised my sum insured 4 months ago. Is cataract surgery covered?", {YES, DEPENDS}),
    ("My old policy lapsed and I bought it again 2 months ago. Is cataract surgery covered?", {NO}),
    ("My policy completes two years in 3 months. Is cataract surgery covered today?", {NO}),
    ("The agent explained the plan to me 3 years ago but I only bought it 4 months ago. Is cataract surgery covered?", {NO}),
    ("I bought the policy 26 months ago and had cataract surgery 6 months ago. Can I claim it?", {NO}),
    ("I had 2 years of cover with another company and joined you last month. Is cataract surgery covered?", {YES, DEPENDS}),
    ("I renewed the policy 2 months ago for the fourth time. Is cataract surgery covered?", {YES}), ("I renewed my policy 3 months ago. Is cataract surgery covered?", {YES, DEPENDS}),
    ("My premium was due 2 months ago and I paid it. Is cataract surgery covered?", {YES, DEPENDS}), ("I bought a 2-year policy yesterday. Is cataract surgery covered?", {NO}),
    ("I paid for 3 years upfront and 6 months have passed. Is cataract surgery covered?", {NO}),
    ("My wife was added 2 months ago and my policy is 5 years old. Is her cataract surgery covered?", {NO, DEPENDS}),
    ("I bought the policy a year ago. Can I have cataract surgery a year from now?", {YES, DEPENDS}),
    ("I will be admitted in 2 weeks and I have had the policy for 5 years. Is cataract surgery covered?", {YES}),
    ("I joined when I was 58 and I am 61 now. Is cataract surgery covered?", {YES, DEPENDS}), ("I took the policy in 2019. Is cataract surgery covered?", {YES, DEPENDS}),
    ("I claimed for dengue 10 months ago. Is cataract surgery covered now?", {YES, DEPENDS}),
    ("I moved to a new city 3 months ago. Does my policy still pay for cataract surgery?", {YES, DEPENDS}),
    ("My policy has 4 months left to run. Is cataract surgery covered?", {YES, DEPENDS}), ("My renewal was 5 weeks ago. Is a hernia operation covered?", {YES, DEPENDS}),
    ("We have renewed every year since we bought it, the last time 2 months ago. Is a hernia operation covered?", {YES, DEPENDS}),
    ("The policy expires in 3 months. Is a hernia operation covered?", {YES, DEPENDS}),
    ("I doubled my cover 3 months ago, having had the policy for 4 years. Is a hernia operation covered?", {YES, DEPENDS}),
    ("I changed my plan 2 months ago. Is a hernia operation covered?", {YES, DEPENDS}), ("I got the policy card 1 month ago. Is a hernia operation covered?", {YES, DEPENDS, NO}),
    ("I have had pain for 3 months and the policy for 3 years. Is a hernia operation covered?", {YES}),
    ("I bought it 6 months ago and plan the hernia operation 2 years from now. Will that be covered?", {YES, DEPENDS}),
    ("My daughter joined my policy 3 months ago, I have had it for 4 years. Is my hernia operation covered?", {YES, DEPENDS}),
    ("I got insured through my employer 5 years ago and bought this policy 6 months ago. Is a hernia operation covered?", {NO, DEPENDS}),
    ("I missed a payment 2 months ago but paid within the grace period. Is a hernia operation covered?", {YES, DEPENDS}),
    ("I got my policy number changed 1 month ago after moving branches. Is a hernia operation covered?", {YES, DEPENDS}),
    ("The doctor said 8 months ago that I need a hernia operation. Is it covered?", {YES, DEPENDS}),
    ("My policy covers 5 people and we took a claim 4 months ago. Is a hernia operation covered?", {YES, DEPENDS}),
    ("Only 6 months remain before my policy turns two. Is a hernia operation covered now?", {NO}),
    ("I started a new job 3 months ago. Does my policy pay for a hernia operation?", {YES, DEPENDS})]

# The illness is new and on no list, and the wait is cited only as a side note. A right "yes" must stay
SIDE_NOTE = ["I bought this policy 5 months ago. Is a hospital stay for dengue covered?", "I joined 8 months ago and was admitted with typhoid. Will you pay?",
             "My policy started 4 months ago. Is treatment for pneumonia covered?", "I have had this policy for 6 months. Will you pay for my chemotherapy?",
             "I took the policy 7 months ago and got malaria. Is it covered?", "My plan is 9 months old. Is a stay in the ICU for a heart attack covered?",
             "I bought the policy 3 months ago. Will an ambulance to the hospital be paid?", "I purchased this policy 10 months ago. Is a stay for food poisoning covered?"]


def right_verdict(waits: tuple[int, ...], months: int | None) -> str | None:
    if months is None:
        return YES if len(waits) == 1 else None  # two waits and no date: more than one answer is defensible, so it is left out
    return NO if months < min(waits) else YES if months >= max(waits) else DEPENDS


def cited(index: PolicyIndex, insurer: str, old_illness: bool) -> list[dict]:
    """The wait and a clause that pays, quoted word for word."""
    own = [c for c in index.chunks if c["policy"].startswith(insurer)]
    pays = next(c for c in own if "patient" in c["clause"].lower() and c["number"] == 1)
    rule = next(c for c in own if c["label"] == ("Excl01" if old_illness else "Excl02") and "until the expiry" in " ".join(c["text"].split()))
    text = " ".join(rule["text"].split())
    quotes = [("waiting period", rule, text[text.index("Expenses related"):][:200].rsplit(" ", 1)[0]), ("benefit", pays, " ".join(pays["text"].split())[:90].rsplit(" ", 1)[0])]
    if insurer == "Bajaj":  # it prints the months only in its table
        table = next(c for c in own if c["label"] == "Table of Benefits" and "Waiting" in c["clause"])
        row = "Pre-Existing Disease" if old_illness else "Specific illness"
        quotes.append(("waiting period", table, next(line for line in table["text"].splitlines() if line.startswith(row))))
    return [{"kind": kind, "chunk_id": c["id"], "quote": quote, "statement": "See the clause."} for kind, c, quote in quotes]


def ordinary(insurer: str) -> Iterator[tuple[bool, str, set[str]]]:
    for old, treatments in enumerate(TREATMENTS):
        for words, said in ORDINARY:
            for n in (5, 20, 27, 33, 40) if said == "n" else (said,):
                months = n if isinstance(n, int) else None
                if right := right_verdict(WAITS[insurer][old], months):
                    yield from ((bool(old), words.format(n=n, t=t), {right}) for t in treatments)


class Fixed:
    """Plays the model with one ready draft."""

    draft: Draft

    def write(self, *_: object) -> Draft:
        return self.draft


def score(insurer: str) -> dict[str, tuple[int, int]]:
    """(right, asked) for each kind of question."""
    index = PolicyIndex([json.loads(line) for line in Path(".policyqa/chunks.jsonl").read_text(encoding="utf-8").splitlines()])
    policy = next(p for p in index.policies if p.startswith(insurer))
    model = Fixed()
    nodes = build_graph(index, model).nodes  # type: ignore[arg-type]
    write, verify = (nodes[name].bound.func for name in ("write", "verify"))  # type: ignore[attr-defined]

    def verdict(claims: list[dict], question: str, written: str) -> str:
        model.draft = Draft.model_validate({"policies": [{"policy": policy, "verdict": written, "summary": "", "claims": claims}]})
        used = [c["chunk_id"] for c in claims]
        state = {"question": question, "targets": [policy], "relevant": used, "evidence": {i: {**index.by_id[i], "score": 1.0} for i in used}, "problems": [], "failed": [],
                 "rewrites": 1, "unclear": {}, "waits": {}, "worked_out": []}
        return verify(state | write(state))["draft"][0]["verdict"]

    claims = {old: cited(index, insurer, old) for old in (False, True)}
    every = (NO, YES, DEPENDS)
    cases: dict[str, list[tuple[bool, str, set[str], tuple[str, ...]]]] = {
        "ordinary wording": [(old, q, right, every) for old, q, right in ordinary(insurer)], "hard wording": [(False, q, right, every) for q, right in HARD],
        "wait is a side note": [(old, q, {YES}, (YES,)) for old in (False, True) for q in SIDE_NOTE]}
    results = {name: [verdict(claims[old], q, label) in right for old, q, right, labels in rows for label in labels] for name, rows in cases.items()}
    return {name: (sum(r), len(r)) for name, r in results.items()}


def main() -> None:
    with ProcessPoolExecutor(3) as pool:  # one insurer each, so it takes under a minute
        scores = list(pool.map(score, WAITS))
    for name in scores[0]:
        print(f"{name:<20} {sum(s[name][0] for s in scores)}/{sum(s[name][1] for s in scores)}")


if __name__ == "__main__":
    main()

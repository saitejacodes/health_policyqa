"""How well does search cope with a customer's own words? Compares keyword search, vector search and both together.

    pip install fastembed
    python -m eval.search_wording                 # no model needed
    python -m eval.search_wording --with-model    # also uses the agent's rewording step, one model call per question

It only counts whether the right clause reaches the evidence. It does not score answers.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from policyqa.backends import LocalEmbeddings, get_backend
from policyqa.graph import find_evidence, ranked_evidence
from policyqa.index import PolicyIndex, checklist_searches

DATA = Path(".policyqa")
QUESTIONS = {  # the customer's words -> what the right clause's title says
    "nose job to look better": "cosmetic|plastic", "operation to lose fat": "obesity|weight control", "test tube baby": "steril|infertil",
    "sex change operation": "gender", "liver damage from drinking": "alcohol", "laser to get rid of my specs": "refractive",
    "vitamins and tonics from the chemist": "dietary|supplement", "he tried to kill himself": "self.?injur|suicid|self.?inflict",
    "I forgot to pay on time, is my policy dead": "grace|renewal", "take my policy to another company": "portab",
    "I want to give up the policy and get my money back": "cancel|free.?look", "who do I complain to": "grievance|ombudsman|redress",
    "ayurvedic hospital stay": "ayush", "I hid an old illness when I bought it": "disclosure|misrep|fraud|moratorium"}


class NoKeywords:
    """Switches keyword search off, so that vector search is measured alone."""

    def __init__(self, size: int):
        self.size = size

    def get_scores(self, _words: list[str]) -> list[float]:
        return [0.0] * self.size


def right_clauses(index: PolicyIndex, policy: str, title: str) -> set[str]:
    """Clauses whose title matches. If no title does, any clause that uses the words."""
    own = [c for c in index.chunks if c["policy"] == policy]
    titled = {c["id"] for c in own if re.search(title, f"{c['heading']} {c['clause']}", re.I)}
    return titled or {c["id"] for c in own if re.search(title, c["text"], re.I)}


def main() -> None:
    load_dotenv()
    embeddings = LocalEmbeddings("BAAI/bge-small-en-v1.5")
    indexes = {"keyword": PolicyIndex.load(DATA), "vector": PolicyIndex.load(DATA, embeddings), "both": PolicyIndex.load(DATA, embeddings)}
    indexes["vector"]._bm25 = NoKeywords(len(indexes["vector"].chunks))
    policies = indexes["keyword"].policies
    backend = get_backend(cache_dir=DATA / "llm-cache") if "--with-model" in sys.argv else None
    found = dict.fromkeys(indexes, 0)
    for question, title in QUESTIONS.items():
        searches: list[dict] = []
        if backend:
            started = time.monotonic()
            u = backend.understand(question, policies)
            first = checklist_searches(question) if u.kind == "coverage" else [{"policy": None, "facet": "question", "query": question, "k": 12}]
            searches = first + [{"policy": None, **s.model_dump()} for s in u.sub_queries[:3]]
            if not backend.llm.take_calls()[-1].cached:
                time.sleep(max(0.0, 4.2 - (time.monotonic() - started)))  # the free plan allows 15 requests a minute
        for policy in policies:
            right = right_clauses(indexes["keyword"], policy, title)
            for name, index in indexes.items():
                hits = ranked_evidence(find_evidence(index, searches, [policy], {}, 4).evidence) if backend else [
                    c for c, _ in index.search(question, k=5, policy=policy)]
                found[name] += bool(right & {c["id"] for c in hits})
    for name, n in found.items():
        print(f"{name:<8} {n}/{len(QUESTIONS) * len(policies)}")


if __name__ == "__main__":
    main()

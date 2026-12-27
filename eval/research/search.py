"""Experiment: does our own way of mixing keyword and vector scores beat the standard ones on an insurer it wasn't tuned on?

    pip install fastembed
    python -m eval.research.search one-search            # the customer's words, one search, no model
    python -m eval.research.search full-path keyword     # the app's path up to the evidence. Also: both, ours

full-path uses Gemini's rewordings saved in reworded.json, so it needs no model calls. It counts whether the right clause reaches the model.
It does not score answers. Not used by the app.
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
from policyqa.index import PolicyIndex, checklist_searches, tokens

from .questions import QUESTIONS

DATA = Path(".policyqa")
INSURERS = ("Bajaj", "ICICI")
Config = tuple[float, float, int, float, float]  # k1, b, weight of the title's words, share of the title's meaning, share of meaning
TUNED_ON = {"Bajaj": (1.2, .5, 1, .2, .9), "ICICI": (1.5, .75, 1, .5, .8)}  # best first-place score on that insurer, printed by one-search


def unit(rows) -> np.ndarray:
    a = np.array(rows, dtype="float32")
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def scaled(s: np.ndarray) -> np.ndarray:
    return (s - s.min()) / (s.max() - s.min() + 1e-9)


class Scorer:
    """Keyword and meaning scores for the clauses of one policy."""

    def __init__(self, index: PolicyIndex, policy: str, embeddings: LocalEmbeddings):
        self.at = [i for i, c in enumerate(index.chunks) if c["policy"] == policy]
        self.chunks = [index.chunks[i] for i in self.at]
        self.embeddings = embeddings
        self.titles = [tokens(f"{c['heading']} {c['clause']}", False) for c in self.chunks]
        self.bodies = [tokens(c["text"], False) for c in self.chunks]
        assert index.vecs is not None
        self.body_vectors = index.vecs[self.at]
        self.title_vectors = unit(embeddings.embed_documents([re.sub(r"^.*?\(|\)$", "", c["clause"]) or c["clause"] for c in self.chunks]))

    @functools.lru_cache(None)
    def counts(self, query: str) -> tuple[np.ndarray, np.ndarray]:
        words = tokens(query)
        return tuple(np.array([[d.count(w) for w in words] for d in docs], float).reshape(len(docs), -1)  # type: ignore[return-value]
                     for docs in (self.titles, self.bodies))

    @functools.lru_cache(None)
    def meaning(self, query: str, title_share: float) -> np.ndarray:
        q = unit(self.embeddings.embed_query(query))
        return (1 - title_share) * (self.body_vectors @ q) + title_share * (self.title_vectors @ q)

    @functools.lru_cache(None)
    def keywords(self, query: str, k1: float, b: float, title_weight: int) -> np.ndarray:
        title, body = self.counts(query)
        found = ((title + body) > 0).sum(0)
        rarity = np.log(1 + (len(self.at) - found + .5) / (found + .5))
        length = np.array([title_weight * len(t) + len(x) for t, x in zip(self.titles, self.bodies)], float)
        n = title_weight * title + body
        return (rarity * n * (k1 + 1) / (n + k1 * (1 - b + b * length / length.mean())[:, None])).sum(1)

    def ours(self, query: str, config: Config) -> np.ndarray:
        k1, b, title_weight, title_share, share = config
        return share * scaled(self.meaning(query, title_share)) + (1 - share) * scaled(self.keywords(query, k1, b, title_weight))


class OurIndex(PolicyIndex):
    """The app's index with our score. Each insurer is searched with the values tuned on the other one."""

    def prepare(self, embeddings: LocalEmbeddings) -> "OurIndex":
        self.scorers = {p: Scorer(self, p, embeddings) for p in self.policies}
        return self

    def search(self, query, k=4, policy=None, label=None):
        if not tokens(query):
            return []
        s, other = self.scorers[policy], INSURERS[policy.startswith(INSURERS[0])]
        score = s.ours(query, TUNED_ON[other])
        return [(s.chunks[j], float(score[j])) for j in np.argsort(-score, kind="stable") if label in (None, s.chunks[j]["label"])][:k]


def cases(chunks: list[dict], n: int) -> list[tuple[str, np.ndarray]]:
    """Each question with a mark on the clauses that answer it, for one insurer."""
    out = []
    for q in QUESTIONS:
        title = q[1 + n]
        right = np.array([bool(title and re.search(title, c["clause"], re.I)) for c in chunks])
        if right.any():
            out.append((q[0], right))
    return out


def place(score: np.ndarray, right: np.ndarray) -> int:
    return int(np.argmax(right[np.argsort(-score, kind="stable")])) + 1


def by_rank(*scores: np.ndarray) -> np.ndarray:
    """Reciprocal rank fusion, as in the app."""
    out = np.zeros(len(scores[0]))
    for s in scores:
        for r, j in enumerate(np.argsort(-s, kind="stable")[:30]):
            out[j] += (s[j] > 0) / (60 + r)
    return out


def first_place(places: list[int]) -> float:
    return sum(1 / p for p in places if p <= 10) / len(places)


def one_search(embeddings: LocalEmbeddings) -> None:
    index = PolicyIndex.load(DATA, embeddings)
    scorers = {n: Scorer(index, next(p for p in index.policies if p.startswith(n)), embeddings) for n in INSURERS}
    asked = {n: cases(scorers[n].chunks, i) for i, n in enumerate(INSURERS)}
    configs = [(k1, b, w, t, a) for k1 in (.6, 1.2, 1.5, 2) for b in (.1, .3, .5, .75) for w in (1, 2, 4)
               for t in (0, .2, .35, .5, .7) for a in (.3, .4, .5, .6, .7, .8, .9)]
    best = {n: max(configs, key=lambda c: first_place([place(scorers[n].ours(q, c), right) for q, right in asked[n]])) for n in INSURERS}
    print("tuned on each insurer:", best)
    other = dict(zip(INSURERS, reversed(INSURERS)))
    methods = {
        "keyword": lambda s, q, n: s.keywords(q, 1.5, .75, 2), "vector": lambda s, q, n: s.meaning(q, 0),
        "both, by rank": lambda s, q, n: by_rank(s.keywords(q, 1.5, .75, 2), s.meaning(q, 0)),
        "both, by score, half each": lambda s, q, n: s.ours(q, (1.5, .75, 2, 0, .5)),
        "ours, tuned on the other insurer": lambda s, q, n: s.ours(q, best[other[n]])}
    for name, method in methods.items():
        places = [place(method(scorers[n], q, n), right) for n in INSURERS for q, right in asked[n]]
        print(f"{name:<34} right clause in the top 5: {sum(p <= 5 for p in places)}/{len(places)}, mean reciprocal rank {first_place(places):.3f}")


def full_path(which: str, embeddings: LocalEmbeddings) -> None:
    index = (PolicyIndex.load(DATA) if which == "keyword" else PolicyIndex.load(DATA, embeddings) if which == "both"
             else OurIndex.load(DATA, embeddings).prepare(embeddings))  # type: ignore[attr-defined]
    reworded = json.loads(Path(__file__).with_name("reworded.json").read_text(encoding="utf-8"))
    for use_model in (False, True):
        reached, missed = 0, []
        for q in QUESTIONS:
            u = reworded[q[0]]
            searches = checklist_searches(q[0]) if u["kind"] == "coverage" or not use_model else [
                {"policy": None, "facet": "question", "query": q[0], "k": 12}]
            if use_model:
                searches = searches + [{"policy": None, **s} for s in u["sub"]]
            shown = ranked_evidence(find_evidence(index, searches, index.policies, {}, 4).evidence)
            for n, title in zip(INSURERS, q[1:]):
                if not title or not any(c["policy"].startswith(n) and re.search(title, c["clause"], re.I) for c in index.chunks):
                    continue
                ok = any(c["policy"].startswith(n) and re.search(title, c["clause"], re.I) for c in shown)
                reached += ok
                missed += [] if ok else [f"{n}: {q[0]}"]
        print(f"{which}, {'reworded by the model' if use_model else 'not reworded'}: {reached}/{reached + len(missed)}")
    print("missed after rewording:", missed)


if __name__ == "__main__":
    local = LocalEmbeddings("BAAI/bge-small-en-v1.5")
    local.embed_query = functools.lru_cache(None)(local.embed_query)  # type: ignore[method-assign]
    if sys.argv[1] == "one-search":
        one_search(local)
    else:
        full_path(sys.argv[2], local)

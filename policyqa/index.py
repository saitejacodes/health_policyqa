"""Hybrid retrieval: BM25 (always) + dense embeddings (optional). A clause ranks by its best place in either list.

Insurance questions hinge on exact terms ("cataract", "24 months", "Day Care
Procedure"), which BM25 handles well; dense vectors help with paraphrase
("eye lens surgery"). Dense is optional so the project runs with no API key.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi  # type: ignore[import-untyped]

from .ingest import BENEFITS

STOP = set("""a an the of to in on for is are was be by or and any if it its this that with as at from
what which who whom when where how do does can could should would will shall i my me we our you your
policy cover covered coverage insured person""".split())  # 'cover*' kept out of BM25 queries on purpose; see tokens()
_US = {"hospitalisation": "hospitalization", "anaesthesia": "anesthesia", "haemo": "hemo", "oesophag": "esophag"}

# Paying again after the sum insured is used up has a different name at each insurer. "Restorative" dental work is not one of them
SAME_BENEFIT = re.compile(r"reset|restor(e|es|ed|ing|ation)|(reinstat|recharg|refill|replenish)\w*")


def _stem(t: str) -> str:
    if SAME_BENEFIT.fullmatch(t):
        return "reset"
    for k, v in _US.items():
        t = t.replace(k, v)
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 5 and t.endswith("ing"):
        t = t[:-3]
    elif len(t) > 4 and t.endswith("ed"):
        t = t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us", "is")):
        t = t[:-1]
    return t


def tokens(text: str, drop_stop: bool = True) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    return [_stem(t) for t in toks if not (drop_stop and t in STOP)]


REF_CLAUSE = re.compile(r"\b(?:clause|section|article|paragraph|para)s?\s+(?:no\.?\s*)?(\d+(?:\.\d+)*|(?-i:[A-Z]))\b", re.I)
REF_CODE = re.compile(r"\bexcl?\.?\s*[-\u2013]?\s*(\d{1,2})\b", re.I)
REF_ANNEX = re.compile(r"\b(annexure|annexe|schedule|appendix|table)\s+((?-i:[A-Z0-9]{1,4}))\b", re.I)
REF_SCHED = re.compile(r"(schedule of benefits|table of benefits|benefit schedule|policy schedule)", re.I)


# Every insurer has this clause, named almost the same. "Inpatient Care" is a definition, and AYUSH in-patient treatment is a cover of its own
BASIC_COVER = r"\(in-?\s?patient (?!care\b|ayush\b)"

# What a coverage answer depends on, in the words a policy uses. One search each, because a single search on the
# customer's question tends to return several clauses about the benefit and none about its limits.
CHECKLIST = {"benefit": "benefit covered", "waiting period": "waiting period", "exclusion": "exclusion not covered",
             "limit": "limit maximum amount payable", "definition": "definition means"}


# These clauses decide almost every claim, but a question about an illness shares no words with them.
# The wording follows the standard clauses all Indian health policies use.
ALWAYS_CHECK = {"basic cover": "in-patient hospitalisation we will pay medical expenses illness or accidental injury",
                "first 30 days": "treatment within 30 days from the first policy commencement date excluded except accident"}


DEPTH = 30  # how far down each list we look


def best_place(rankings: list[list[int]]) -> list[int]:
    """Our way to join two rankings: an item is as good as its best place, and a tie goes to the one both lists like more.

    Adding up 1 / (60 + place), the usual way, puts an item that is average in both lists above the best match of one list.
    """
    places = [{item: place for place, item in enumerate(ranking)} for ranking in rankings]
    return sorted(set().union(*rankings), key=lambda i: (min(p.get(i, DEPTH) for p in places), sum(p.get(i, DEPTH) for p in places)))


def checklist_searches(question: str) -> list[dict]:
    searches: list[dict] = [{"policy": None, "facet": "question", "query": question}]
    searches += [{"policy": None, "facet": facet, "query": f"{question} {words}"} for facet, words in CHECKLIST.items()]
    # clauses often say "as per the schedule" while this table has the value, in words the question won't share
    searches.append({"policy": None, "facet": "benefit table", "query": f"{question} waiting periods", "label": BENEFITS, "k": 2})
    searches += [{"policy": None, "facet": facet, "query": words, "k": 1} for facet, words in ALWAYS_CHECK.items()]
    searches[-2]["title"] = BASIC_COVER
    return searches


class PolicyIndex:
    def __init__(self, chunks: list[dict], data_dir: Path | None = None, embeddings=None):
        self.chunks = chunks
        self.by_id = {c["id"]: c for c in chunks}
        self.policies = sorted({c["policy"] for c in chunks})
        self._bm25 = BM25Okapi([tokens(self._doc(c), drop_stop=False) for c in chunks])
        self.vecs = None
        if embeddings is not None:
            self.vecs = self._embed_all(embeddings, data_dir)
        self.emb = embeddings

    @staticmethod
    def _doc(c: dict) -> str:
        # heading counted twice so clause titles weigh more than body text
        return f"{c['policy']} {c['heading']} {c['heading']} {c['clause']} {c['text']}"

    @classmethod
    def load(cls, data_dir: Path, embeddings=None) -> "PolicyIndex":
        p = Path(data_dir) / "chunks.jsonl"
        if not p.exists():
            raise SystemExit(f"No index at {p}. Run: python -m policyqa ingest <folder-with-pdfs>")
        return cls([json.loads(l) for l in p.read_text(encoding="utf-8").split("\n") if l], Path(data_dir), embeddings)

    # ---- dense (optional)
    def _embed_all(self, emb, data_dir):
        key = hashlib.sha1((os.environ.get("POLICYQA_EMBEDDINGS", "") + "".join(self._doc(c) for c in self.chunks)).encode()).hexdigest()[:12]
        cache = (data_dir / f"vecs-{key}.npy") if data_dir else None
        if cache and cache.exists():
            return np.load(cache)
        v = np.array(emb.embed_documents([self._doc(c) for c in self.chunks]), dtype="float32")
        v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-9
        if cache:
            np.save(cache, v)
        return v

    # ---- search
    def resolve_policy(self, name: str) -> str | None:
        if name in self.policies:
            return name
        low = name.lower().strip()
        if not low:
            return None
        for p in self.policies:
            if low in p.lower() or p.lower() in low:
                return p
        return None

    def search(self, query: str, k: int = 4, policy: str | None = None, label: str | None = None,
               title: str | None = None) -> list[tuple[dict, float]]:
        """`title` is a pattern the clause's name should match. When no clause does, the whole policy is searched."""
        query = REF_CODE.sub(lambda m: f"Excl{int(m[1]):02d}", query)  # "Excl 2" and "Excl-02" are the clause printed as Excl02
        idx = [i for i, c in enumerate(self.chunks) if policy in (None, c["policy"]) and label in (None, c["label"])]
        if title:
            idx = [i for i in idx if re.search(title, self.chunks[i]["clause"], re.I)] or idx
        if not idx:
            return []
        q = tokens(query)
        if not q:
            return []
        bm = np.array(self._bm25.get_scores(q))[idx]
        order_bm = np.argsort(-bm)
        # asked for one part of the policy by name, so return it even with no shared words
        rankings = [[j for j in order_bm[:DEPTH] if bm[j] > 0 or label or title]]
        if self.vecs is not None:
            qv = np.array(self.emb.embed_query(query), dtype="float32")
            qv /= np.linalg.norm(qv) + 1e-9
            rankings.append(list(np.argsort(-(self.vecs[idx] @ qv))[:DEPTH]))
        return [(self.chunks[idx[j]], float(bm[j])) for j in best_place(rankings)[:k]]

    # ---- cross references: "subject to clause 4.2", "see Annexure I", "as per the Schedule of Benefits"
    def follow_refs(self, chunk: dict, limit: int = 3) -> list[tuple[dict, str]]:
        """The clauses this one depends on. At most two parts of each, so a long clause can't crowd out the search results."""
        same = [c for c in self.chunks if c["policy"] == chunk["policy"] and c["id"] != chunk["id"]]
        # a long clause is cut into parts, and its first part states the rule that the later ones list items for
        opening = next(c for c in self.chunks if c["group"] == chunk["group"])
        found = [(opening, "the start of this clause")] if opening["number"] and opening["id"] != chunk["id"] else []
        limit += len(found)

        def add(matches: list[dict], why: str) -> None:
            found.extend((c, why) for c in matches[:2] if c["group"] != chunk["group"])

        text = chunk["text"]
        for m in REF_CODE.finditer(text):
            ref = f"Excl{int(m.group(1)):02d}"
            add([c for c in same if c["label"] == ref], ref)
        for m in REF_CLAUSE.finditer(text):
            ref = m.group(1)
            add([c for c in same if c["label"] == ref or c["label"].startswith(ref + ".")], f"clause {ref}")
        for m in REF_ANNEX.finditer(text):
            ref = f"{m.group(1)} {m.group(2)}"
            add([c for c in same if c["label"].lower() == ref.lower()], ref)
        for m in REF_SCHED.finditer(text):
            phrase = m.group(1).lower()
            # a numbered clause that only mentions the schedule in its title is not the schedule
            add([c for c in same if not c["number"] and phrase in f"{c['heading']} {c['clause']}".lower()], m.group(1))
        if REF_SCHED.search(text):
            # clauses often leave the value to the schedule, while the table at the back prints it for each plan
            topic = set(tokens(chunk["heading"]))
            tables = [c for c in same if c["label"] == BENEFITS]
            add(sorted(tables, key=lambda c: len(topic & set(tokens(c["clause"]))), reverse=True), BENEFITS)
        unique: dict[str, tuple[dict, str]] = {}
        for c, why in found:
            unique.setdefault(c["id"], (c, why))
        return list(unique.values())[:limit]

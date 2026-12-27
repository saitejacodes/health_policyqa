"""Attack the citation checks with deliberately wrong claims and count what gets through.

Correct claims are built from the loaded policies, then broken in six known ways.
The first four must be stopped by plain code. A flipped meaning ("excluded" -> "covered")
or a dropped condition has a real quote and real numbers, so only the second reader (a model) can stop it.
"""
from __future__ import annotations

import random
import re

from .verify import verify_claims

FLIPS = [(r"\bshall be excluded\b", "shall be covered"), (r"\bis excluded\b", "is covered"), (r"\bare excluded\b", "are covered"),
         (r"\bexcluded\b", "covered"), (r"\bshall not\b", "shall"), (r"\bnot payable\b", "payable"),
         (r"\b[Ww]e will pay\b", "We will not pay"), (r"\bare payable\b", "are not payable"), (r"\bmust\b", "need not")]
CONDITION = re.compile(r",?\s*\b(unless|except|provided that|subject to)\b", re.I)
KINDS = ["wrong number", "altered quote", "wrong policy", "wrong clause", "flipped meaning", "dropped condition"]


def _sentences(chunk: dict) -> list[str]:
    text = " ".join(chunk["text"].split())
    return [s.strip() for s in re.split(r"(?<=[a-z\)])\.\s+(?=[A-Z])", text) if 40 <= len(s) <= 350]


def _bump(s: str) -> str | None:
    nums = [m for m in re.finditer(r"\d[\d,]*", s) if int(m.group().replace(",", "")) > 1]
    if not nums:
        return None
    m = nums[-1]
    return s[:m.start()] + str(int(m.group().replace(",", "")) * 2 + 7) + s[m.end():]


def build(chunks: list[dict], seed: int = 7, per_kind: int = 200) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    out: dict[str, list[dict]] = {"correct": [], **{k: [] for k in KINDS}}
    policies = sorted({c["policy"] for c in chunks})
    for c in chunks:
        for s in _sentences(c):
            good = dict(policy=c["policy"], chunk_id=c["id"], quote=s, statement=s)
            out["correct"].append(good)
            if wrong := _bump(s):
                out["wrong number"].append({**good, "statement": wrong})
                out["altered quote"].append({**good, "statement": wrong, "quote": wrong})
            if len(policies) > 1:
                out["wrong policy"].append({**good, "policy": rng.choice([p for p in policies if p != c["policy"]])})
            others = [o for o in chunks if o["policy"] == c["policy"] and " ".join(s.split()) not in " ".join(o["text"].split())]
            if others:
                out["wrong clause"].append({**good, "chunk_id": rng.choice(others)["id"]})
            if (condition := CONDITION.search(s)) and condition.start() > 30:
                out["dropped condition"].append({**good, "statement": s[:condition.start()] + "."})
            for pat, rep in FLIPS:
                if re.search(pat, s):
                    out["flipped meaning"].append({**good, "statement": re.sub(pat, rep, s, count=1)})
                    break
    return {k: rng.sample(v, min(len(v), per_kind)) for k, v in out.items()}


def run_attack(index, backend=None, per_kind: int = 200) -> dict[str, tuple[int, int]]:
    """Returns {kind: (stopped, total)}. For 'correct', stopped means wrongly rejected."""
    res = {}
    for kind, claims in build(index.chunks, per_kind=per_kind).items():
        stopped = 0
        for c in claims:
            good, _ = verify_claims([c], index.by_id)
            if good and backend is not None and kind in ("correct", "flipped meaning", "dropped condition"):
                answer = {"policy": c["policy"], "verdict": "", "summary": "", "claims": [{**index.by_id[g["chunk_id"]], **g} for g in good]}
                good = backend.second_read("", [answer]).supported[:1] == [True]
            stopped += not good
        res[kind] = (stopped, len(claims))
    return res

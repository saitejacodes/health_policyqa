"""Score the assistant on questions whose answers you looked up by hand.

questions.json: [{"q": ..., "expect": "answer" | "abstain", "policy": optional filter,
                  "gold": [{"policy": ..., "label": "4.2"}],   # clauses a correct answer must cite
                  "must_say": ["24 months"]}]                 # strings expected in the answer
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .graph import find_evidence, ranked_evidence, run
from .index import checklist_searches
from .llm import LLMError


def _hit(gold: dict, c: dict) -> bool:
    return gold["policy"].lower() in c["policy"].lower() and c["label"].lower() == gold["label"].lower()


def run_retrieval_eval(index, path: Path, k: int = 4) -> int:
    """Is each gold clause found by ONE search on the raw question? No LLM, so this is the floor."""
    hits = total = 0
    for item in json.loads(path.read_text(encoding="utf-8")):
        for g in item.get("gold", []):
            pol = index.resolve_policy(g["policy"])
            ok = any(_hit(g, c) for c, _ in index.search(item["q"], k=k, policy=pol)) if pol else False
            total += 1
            hits += ok
            print(("found  " if ok else "MISSED ") + f"{g['policy']} {g['label']:<12} {item['q']}")
    print(f"\n{hits}/{total} gold clauses found in the top {k} of a single search")
    return 0


def _norm(text: str) -> str:
    return " ".join(text.replace("\u2019", "'").split()).lower()


def _holds(chunk: dict, expected: dict) -> bool:
    """Is the expected quote in this chunk? The parts of a table quote ("Maternity | 24 months") must share one row.

    "or" lists other quotes that prove the same thing, for a rule the policy states in two places.
    """
    if any(_holds(chunk, other) for other in expected.get("or", [])):
        return True
    if chunk["policy"] != expected["policy"] or not chunk["page_start"] <= expected["pdf_page"] <= chunk["page_end"]:
        return False
    parts = [_norm(p) for p in expected["quote"].split("|")]
    places = chunk["text"].splitlines() if len(parts) > 1 else [chunk["text"]]
    return any(all(p in _norm(place) for p in parts) for place in places)


def questions_in(path: Path, held_out: bool) -> list[dict]:
    """Practice questions, or the held-out ones. Held-out questions are asked only on request, and it says so when it leaves them out."""
    every = json.loads(path.read_text(encoding="utf-8"))
    items = [q for q in every if ("held_out" in q["set"]) == held_out]
    if not held_out and len(items) < len(every):
        print(f"{len(every) - len(items)} held-out questions left out. Add --held-out to ask them")
    return items


def run_evidence_eval(index, path: Path, held_out: bool = False) -> int:
    """How many expected quotes reach the evidence a model would be shown? No model is called."""
    items = [q for q in questions_in(path, held_out) if q["evidence"]]
    print(f"{len(items)} questions{' from the held-out set' if held_out else ''}, "
          f"{sum(q['status'] == 'unchecked' for q in items)} not yet checked by a person")
    methods = {"one search": lambda q: [{"policy": None, "facet": "question", "query": q, "k": 12}], "checklist": checklist_searches}
    for name, searches in methods.items():
        found: dict[str, list[bool]] = {}
        missing, chars = [], 0
        for q in items:
            targets = [p for p in q["policies"] if p in index.policies]
            shown = ranked_evidence(find_evidence(index, searches(q["question"]), targets, {}, k=4).evidence)
            chars += sum(len(c["text"]) for c in shown)
            for e in q["evidence"]:
                ok = any(_holds(c, e) for c in shown)
                found.setdefault(q["type"], []).append(ok)
                if not ok:
                    missing.append(f"{q['id']} {e['clause']}: \"{e['quote'][:60]}\"")
        every = [ok for oks in found.values() for ok in oks]
        by_type = ", ".join(f"{t} {sum(oks)}/{len(oks)}" for t, oks in found.items())
        print(f"\n{name}: {sum(every)}/{len(every)} expected quotes found ({by_type}), {chars // max(1, len(items))} characters per question")
        for line in missing:
            print(f"  missed {line}")
    return 0


# How much each verdict promises the customer. Saying more than the policy does is the costly mistake.
PROMISE = {"not found": 0, "not covered": 0, "depends on your policy schedule": 1, "covered with conditions": 1, "covered": 2}


@dataclass
class Score:
    id: str
    type: str
    expected_verdict: str
    verdict: str
    too_generous: bool
    says_facts: bool
    says_false: bool
    cited: int
    to_cite: int
    right: bool


def _plain(text: str) -> str:
    text = re.sub(r"(?<=\d) ?per ?cent\b", "%", text, flags=re.I)
    return " ".join(re.sub(r"[-\u2010-\u2015]", " ", text).split()).lower()


def _says(option: str, said: str) -> bool:
    """Is this in the answer? A number must stand alone: "15 lakh" does not say "5 lakh"."""
    words = re.escape(_plain(option))
    before = r"(?<!\d)(?<!\d[.,])" if option[:1].isdigit() else ""
    after = r"(?![.,]?\d)" if option[-1:].isdigit() else ""
    return bool(re.search(before + words + after, said))


def score_answer(item: dict, final: dict, index) -> Score:
    """Compare one answer with what a person expects. Ordinary code, so the score can't be talked round."""
    want = item["expected_verdict"] or "not a coverage question"
    got = final["policies"][0]["verdict"] if final["policies"] else "not found"
    # only what the answer says in its own words: a number sitting in the quote hasn't been explained to anyone
    said = _plain(" ".join([a["summary"] + " " + a.get("check", "") for a in final["policies"]] + [c["statement"] for c in final["citations"]]))
    facts = all(any(_says(option, said) for option in fact.split("|")) for fact in item["must_say"])
    false = any(re.search(pattern, said) for pattern in item.get("wrong_if", []))
    chunks = [index.by_id[c["chunk_id"]] for c in final["citations"]]
    cited = sum(any(_holds(c, e) for c in chunks) for e in item["evidence"])
    generous = want in PROMISE and PROMISE.get(got, 0) > PROMISE[want]
    return Score(item["id"], item["type"], want, got, generous, facts, false, cited, len(item["evidence"]),
                 got == want and facts and not false and cited == len(item["evidence"]))


def run_answer_eval(index, graph, path: Path, save_to: Path, held_out: bool = False, limit: int | None = None) -> int:
    items = questions_in(path, held_out)[:limit]
    scores, saved, stopped = [], [], ""
    for q in items:
        try:
            r = run(graph, q["question"], q["policies"])
        except LLMError as e:
            stopped = f"\nStopped at {q['id']}: {e}"
            break
        s = score_answer(q, r["final"], index)
        scores.append(s)
        saved.append({**asdict(s), "question": q["question"], "answer": r["final"]["text"],
                      "searches": sum(t["node"] == "retrieve" for t in r["trace"]), "rewrites": sum(t["node"] == "write" for t in r["trace"]) - 1})
        note = ("  TOO GENEROUS" if s.too_generous else "") + ("  SAYS SOMETHING FALSE" if s.says_false else "")
        print(f"{'right' if s.right else 'WRONG':<6}{s.id}  {s.verdict or '(withheld)'} (expected {s.expected_verdict}), "
              f"facts {'yes' if s.says_facts else 'NO'}, clauses {s.cited}/{s.to_cite}{note}", flush=True)
    save_to.parent.mkdir(parents=True, exist_ok=True)
    save_to.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
    n = len(scores)
    print(f"\n{sum(s.right for s in scores)}/{n} fully right")
    print(f"  too generous: {sum(s.too_generous for s in scores)}/{n}")
    print(f"  says something known to be false: {sum(s.says_false for s in scores)}/{n}")
    print(f"  verdict right: {sum(s.verdict == s.expected_verdict for s in scores)}/{n}, withheld: {sum(not s.verdict for s in scores)}/{n}")
    print(f"  key facts said: {sum(s.says_facts for s in scores)}/{n}")
    print(f"  expected clauses cited: {sum(s.cited for s in scores)}/{sum(s.to_cite for s in scores)}")
    print(f"  not yet checked by a person: {sum(q['status'] == 'unchecked' for q in items[:n])}/{n}{stopped}")
    return 1 if stopped else 0


def run_eval(index, graph, path: Path, verbose=False, limit: int | None = None) -> int:
    rows, fails = [], 0
    for item in json.loads(path.read_text(encoding="utf-8"))[:limit]:
        r = run(graph, item["q"], [item["policy"]] if item.get("policy") else None)
        final, ev = r["final"], list(r["evidence"].values())
        cited = [index.by_id[c["chunk_id"]] for c in final["citations"]]
        gold = item.get("gold", [])
        checks = {"right call": final["found"] == (item["expect"] == "answer")}
        if gold:
            checks["gold retrieved"] = all(any(_hit(g, e) for e in ev) for g in gold)
            checks["gold cited"] = all(any(_hit(g, c) for c in cited) for g in gold)
        if item.get("must_say") and item["expect"] == "answer":
            checks["facts present"] = all(s.lower() in final["text"].lower() for s in item["must_say"])
        rounds = sum(t["node"] == "retrieve" for t in r["trace"])
        ok = all(checks.values())
        fails += not ok
        rows.append((item, checks, rounds))
        print(("PASS " if ok else "FAIL ") + item["q"])
        if not ok or verbose:
            print("      " + ", ".join(f"{k}: {'yes' if v else 'NO'}" for k, v in checks.items()) + f", rounds: {rounds}")
            if not ok:
                print("      got: " + final["text"].replace("\n", "\n           ")[:600])
    n = len(rows)
    print(f"\n{n - fails}/{n} questions fully right")
    for key in ("right call", "gold retrieved", "gold cited", "facts present"):
        vals = [c[key] for _, c, _ in rows if key in c]
        if vals:
            print(f"  {key:<15} {sum(vals)}/{len(vals)}")
    print(f"  needed a second search: {sum(r > 1 for _, _, r in rows)}/{n}")
    return 1 if fails else 0

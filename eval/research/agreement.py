"""Experiment: does disagreement between two readers show when the agent's verdict is wrong?

    python -m eval.research.agreement

agreement.json holds the verdicts from our saved runs: the agent, the simple version (same Gemini model), and openai/gpt-oss-120b through Groq,
asked once per question with its own search and the same written rules. The runs repeat 24 questions, so the rows are not independent.
"""
from __future__ import annotations

import json
from pathlib import Path


def compare(rows: list[dict], reader: str) -> str:
    rows = [r for r in rows if r[reader] is not None]
    agree = [r for r in rows if r["agent"] == r[reader]]
    differ = [r for r in rows if r["agent"] != r[reader]]
    right = [sum(r["agent"] == r["expected"] for r in part) for part in (agree, differ)]
    wrong = len(rows) - sum(right)
    return f"agree {right[0]}/{len(agree)} right, differ {right[1]}/{len(differ)} right, wrong verdicts caught {len(differ) - right[1]}/{wrong}"


if __name__ == "__main__":
    saved = json.loads(Path(__file__).with_name("agreement.json").read_text(encoding="utf-8"))
    groups = {"every saved run": saved, "latest and unseen": [r for r in saved if r["run"] in ("latest", "unseen")],
              "unseen only": [r for r in saved if r["run"] == "unseen"]}
    for name, rows in groups.items():
        for reader in ("simple", "other_company"):
            print(f"{name:<18} {reader:<14} {compare(rows, reader)}")
    for r in groups["latest and unseen"]:
        if r["agent"] == r["other_company"] != r["expected"]:
            print(f"both companies' models disagree with the answer key: {r['id']}, they say {r['agent']}, the key says {r['expected']}")

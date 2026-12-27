"""How many of Star's 95 main clauses did the splitter find?

    python -m eval.research.clauses <folder with the Star index>

star_clauses.json was listed from the PDF by where each numbered heading is printed, not by our splitter.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def key(words: str) -> str:
    return re.sub(r"\W+", "", re.sub(r"^\s*\d{1,2}[.)]\s*", "", words)).lower()


def found(clause: dict, chunks: list[dict]) -> bool:
    """A clause counts only if a clause of ours starts on the same page with the same words."""
    start = key(clause["title"])[:18]
    return any(c["page_start"] == clause["page"] and key(c["text"]).startswith(start) for c in chunks)


def main(folder: Path) -> None:
    clauses = json.loads(Path(__file__).with_name("star_clauses.json").read_text(encoding="utf-8"))
    chunks = [json.loads(line) for line in (folder / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    starts: dict[str, dict] = {}
    for c in chunks:
        if c["policy"].startswith("Star"):
            starts.setdefault(c["group"], c)
    for section in dict.fromkeys(c["section"] for c in clauses):
        own = [c for c in clauses if c["section"] == section]
        lost = [c["number"] for c in own if not found(c, list(starts.values()))]
        print(f"{section}: {len(own) - len(lost)}/{len(own)}" + (f", lost {lost}" if lost else ""))
    print(f"Total: {sum(found(c, list(starts.values())) for c in clauses)}/{len(clauses)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

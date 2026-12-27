"""Experiment: can the app read an insurer whose clause numbers look different, and does it notice when it can't?

    python -m eval.research.split bajaj
    python -m eval.research.split icici
    python -m eval.research.split star

"Today" is the app's splitter alone. "Repaired" adds the number chain in policyqa/headings.py, exactly as the app runs it.
The damaged copies are made up by us. The chain's values were set on Bajaj, and never changed for ICICI or Star.
"""
from __future__ import annotations

import collections
import re
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from policyqa.headings import repaired
from policyqa.health import check_split
from policyqa.ingest import Chunk, Line, chunk_policy, find_problems, read_lines

NUMBER = re.compile(r"^(\d{1,3})[\.\)]\s*")
SECTION = re.compile(r"^(Section|SECTION|Part|PART)\b")
CODE = re.compile(r"\(?\s*(Code\s*[-\u2013:]*\s*)?Excl\s*\.?\s*[-\u2013]?\s*\d{1,2}\s*\)?", re.I)


def number_as(style: str) -> Callable[[str], str]:
    return lambda text: NUMBER.sub(lambda m: style.replace("1", m[1]) + " ", text)


def edited(lines: list[Line], change: Callable[[str], str], **other: bool) -> list[Line]:
    return [replace(line, text=change(line.text), **other) for line in lines]  # type: ignore[arg-type]


def damaged(lines: list[Line]) -> dict[str, list[Line]]:
    own_line = []
    for line in lines:
        m = None if line.row else NUMBER.match(line.text)
        own_line += [replace(line, text=m[0].strip()), replace(line, text=line.text[m.end():], x=line.x + 20)] if m else [line]
    out = {f"numbers as {s}": edited(lines, number_as(s)) for s in ("(1)", "1:", "[1]", "1 -", "Clause No 1 -", "Article 1.", "No 1:", "1.-", "Cl. 1)", "{1}")}
    out |= {"number on its own line": own_line,
            "numbers removed": edited(lines, lambda t: NUMBER.sub("", t)),
            "no bold": edited(lines, str, bold=False),
            "(1) and no bold": edited(lines, number_as("(1)"), bold=False),
            "Clause 1: and no bold": edited(lines, number_as("Clause 1:"), bold=False),
            "Chapter for Section": edited(lines, lambda t: SECTION.sub("Chapter", t)),
            "Part for Section": edited(lines, lambda t: SECTION.sub("Part", t)),
            "(1) and Chapter": edited(lines, lambda t: re.sub(r"^(Section|SECTION)\b", "Chapter", number_as("(1)")(t))),
            "1: and no Excl codes": edited(lines, lambda t: number_as("1:")(CODE.sub("", t))),
            "1: and jumbled indents": [replace(line, text=number_as("1:")(line.text), x=line.x + (n * 7919 % 3) * 8) for n, line in enumerate(lines)]}
    return out


def clause_starts(chunks: list[Chunk]) -> set[str]:
    """How each labelled clause begins, without its number, so that copies with different numbering can be compared."""
    first: dict[str, Chunk] = {}
    for c in chunks:
        first.setdefault(c.group, c)
    plain = (re.sub(r"\W+", "", c.text).lower()[:70] for c in first.values() if c.label)
    return {re.sub(r"^((clause|cl|no|article|point|chapter|part|section)*[a-z]?)?\d+", "", p)[:30] for p in plain}


def main(policy: str) -> None:
    lines, pages = read_lines(Path("policies") / f"{policy}.pdf")

    def split(version: list[Line]) -> list[Chunk]:
        return chunk_policy(policy, version)

    def problems(version: list[Line], chunks: list[Chunk]) -> list[str]:
        return find_problems(version, chunks, pages)
    right = clause_starts(split(lines))
    totals: dict[str, list[float]] = collections.defaultdict(list)
    for name, copy in damaged(lines).items():
        plain = split(copy)
        today = plain, check_split(" ".join(line.text for line in copy), plain, problems(copy, plain))
        shown = []
        for label, (chunks, health) in (("today", today), ("repaired", repaired(copy, split, problems)[:2])):
            got = clause_starts(chunks)
            found, correct = 100 * len(right & got) / len(right), 100 * len(right & got) / max(1, len(got))
            totals[f"{label} found"].append(found)
            totals[f"{label} right"].append(correct)
            shown.append(f"{label} {found:3.0f}% found, {correct:3.0f}% right, {health.verdict:<10}")
        print(f"{name:<24} " + " | ".join(shown))
    print(f"{policy}, average of {len(totals['today found'])}: " + ", ".join(f"{k} {sum(v) / len(v):.0f}%" for k, v in totals.items()))


if __name__ == "__main__":
    main(sys.argv[1])

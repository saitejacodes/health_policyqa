"""Find clause headings by the way a policy counts, for insurers whose numbers are written in a style the splitter doesn't know.

A policy numbers its clauses 1, 2, 3, so the real headings are the lines that make the best chain of numbers, whatever they look like. Choose lines
h1 < h2 < ... to get the highest sum, over neighbours, of gain(change in number) - cost(change of style). Trying every pair once finds the best
chain for certain. It is used only when the upload check isn't "good", and kept only if the check then scores higher. See docs/RESEARCH.md.
"""
from __future__ import annotations

import collections
import re
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from .health import Health, check_split

if TYPE_CHECKING:
    from .ingest import Chunk, Line

NEXT, RESTART, SKIP, STYLE = 2.0, -1.5, -3.0, -3.0  # set once on Bajaj, before any other style or policy was tried
MARK = re.compile(r"^(?P<pre>(?:[A-Za-z]{2,12}\.?\s+){0,2})(?P<open>[\(\[\{]?)(?P<value>\d{1,3}|[A-Z])(?P<close>\s?[\)\]\}\.:\-\u2013]{0,3})"
                  r"(?=\s|$|[A-Z])\s*(?P<title>.*)$")
Marker = tuple[int, int, str, str]  # line, value, style, title


def _marker(text: str, letters: bool) -> tuple[int, str, str] | None:
    m = MARK.match(text)
    if not m or m["value"].isdigit() == letters:
        return None
    before = m["pre"].strip().lower()
    if not before and not m["open"] and not m["close"].strip():
        return None  # "24 months" is not a heading
    if m["title"] and not re.match(r"[\(\"\u201c']?[A-Z]", m["title"]):
        return None
    value = ord(m["value"]) - 64 if letters else int(m["value"])
    return value, f"{before}{m['open']}#{m['close'].strip()}", m["title"]


def _markers(lines: list[Line], letters: bool) -> list[Marker]:
    return [(i, *m) for i, line in enumerate(lines) if not line.row and (m := _marker(line.text, letters)) and 0 < m[0] < 200]


def best_chain(lines: list[Line], letters: bool) -> list[Marker]:
    """The run of numbers (or letters) that counts up best while keeping one style, weight and indent."""
    found = _markers(lines, letters)
    if not found:
        return []
    look = [(style, lines[i].bold, round(lines[i].x / 6)) for i, _, style, _ in found]
    score, back = [0.0] * len(found), [-1] * len(found)
    for j, (_, value, _, _) in enumerate(found):
        score[j] = 0.0 if value == 1 else SKIP * (value - 1)
        for i in range(j):
            step = value - found[i][1]
            if step == 1:
                gain = NEXT
            elif value == 1:
                gain = RESTART
            elif 1 < step <= 3:
                gain = SKIP * (step - 1)
            else:
                continue
            a, b = look[i], look[j]
            gain += STYLE * (a[0] != b[0]) + STYLE / 3 * (a[1] != b[1]) + STYLE / 3 * (abs(a[2] - b[2]) > 1)
            if score[i] + gain > score[j]:
                score[j], back[j] = score[i] + gain, i
    j, chain = max(range(len(found)), key=lambda k: score[k]), []
    while j >= 0:
        chain.append(found[j])
        j = back[j]
    return chain[::-1]


def _section_headings(lines: list[Line]) -> list[Marker]:
    """The lettered chain, plus headings written the same way: Bajaj prints "Section B" twice, for two kinds of definition."""
    chain = best_chain(lines, letters=True)
    if len(chain) < 3:
        return []
    style = collections.Counter(m[2] for m in chain).most_common(1)[0][0]
    if not style.split("#")[0].strip("([{"):
        return chain  # a bare "A." is too common in lists to trust outside the chain
    last = max(m[1] for m in chain)
    return [m for m in _markers(lines, letters=True) if m[2] == style and m[1] <= last]


def _join_split(lines: list[Line]) -> list[Line]:
    """Put a number that sits on its own line back beside its title."""
    out: list[Line] = []
    k = 0
    while k < len(lines):
        line, after = lines[k], lines[k + 1] if k + 1 < len(lines) else None
        if (after and not line.row and not after.row and re.fullmatch(r"\W?\d{1,3}\W{0,2}", line.text.strip())
                and after.page == line.page and abs(after.y - line.y) < 4):
            out.append(replace(line, text=f"{line.text.strip()} {after.text}", bold=line.bold or after.bold, end=after.end))
            k += 2
        else:
            out.append(line)
            k += 1
    return out


def _in_known_style(lines: list[Line], sections: bool) -> list[Line]:
    """The same document with its headings written the one way the splitter knows. The printed words are kept for quoting."""
    out = _join_split(lines)

    def write(i: int, text: str) -> None:
        if text != out[i].text:
            out[i] = replace(out[i], text=text, printed=out[i].printed or out[i].text)
    if sections:
        for i, value, _, title in _section_headings(out):
            write(i, f"SECTION {chr(64 + value)}) {title}")
    for i, value, _, title in best_chain(out, letters=False):
        write(i, f"{value}. {title}")
    return out


def repaired(lines: list[Line], split: Callable[[list[Line]], list[Chunk]],
             problems: Callable[[list[Line], list[Chunk]], list[str]]) -> tuple[list[Chunk], Health, bool]:
    """Split the policy. If that doesn't look good, try again with the headings the count points to. True when the second try was better."""
    def read(version: list[Line]) -> tuple[list[Chunk], Health]:
        chunks = split(version)
        return chunks, check_split(" ".join(line.text for line in version), chunks, problems(version, chunks))
    first = read(lines)
    if first[1].verdict == "good":
        return *first, False
    best = max((first, *(read(_in_known_style(lines, sections)) for sections in (False, True))), key=lambda r: r[1].score)
    return *best, best is not first

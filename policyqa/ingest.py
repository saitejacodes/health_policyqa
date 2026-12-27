"""PDF -> clause-aware chunks.

The unit of meaning in a policy wording is the clause, so we split on clause
headings and keep the label, page and section with every chunk. Those are what
the answer cites.

The hard part is numbering. Real wordings reuse "1." and "2." for definitions,
covers, exclusions AND list items inside an exclusion. "2. Cataract" inside the
24-month waiting period must stay attached to it, or the duration is lost.
Text alone can't settle this, so we also use where each line starts on the page:
a nested list is indented from the clause it belongs to.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

import pymupdf

from .headings import repaired
from .health import Health
from .planted import aimed_at_ai, hidden_spans

MAX_CHARS = 1400
TARGET_CHARS = 1000
MAX_MB = 50  # the Bajaj wording is about 1 MB
LONG_CLAUSE_PAGES = 4  # the longest real clause in Bajaj covers 4 pages
COLUMN_LINES = 15  # a page has two columns when at least this many lines sit wholly in each half, and few cross the middle
PLAN_NAME = 20  # characters. A longer column title is a description, and "from one description to another" says nothing
INDENT = 8  # points. Headings drift by a few points within a section; nested lists in the PDFs seen start 18 or more in


@dataclass
class Line:
    page: int
    x: float  # left edge on the page, in points
    y: float
    text: str
    bold: bool = False
    row: bool = False  # one table row, already joined into a single line
    row_heading: bool = False  # a row that only names the rows below it, e.g. "Waiting periods"
    end: float = 0.0  # right edge
    printed: str = ""  # the words on the page, when `text` was changed to a heading style the splitter knows


@dataclass
class Chunk:
    id: str
    group: str  # chunks cut from the same clause share this
    policy: str
    page_start: int
    page_end: int
    clause: str  # citation, e.g. "Section C, Excl02 (Specified disease waiting period)"
    label: str  # short label used by cross references: "4.2", "Excl02", "Annexure I"
    heading: str
    text: str
    source: str = ""  # PDF path, used to show the cited page
    number: int = 0  # the clause's own number, kept when an Excl code is its label


SECTION_WORDS = re.compile(
    r"definition|exclusion|benefit|coverage|condition|preamble|waiting period|claim|general|terms|schedule|"
    r"grievance|operative|\bcovers?\b", re.I)
RE_SECTION = re.compile(
    r"^(Section|Part|Annexure|Annexe|Schedule|Appendix|SECTION|PART|ANNEXURE|ANNEXE|SCHEDULE|APPENDIX)"
    r"\s*[-\u2013]?\s*([A-Z]|\d{1,2}|[IVX]{1,4})(?![A-Za-z0-9])\s*[:\-\u2013.\)]*\s*(.*)$")
RE_BENEFITS = re.compile(r"^(?:table|schedule) of benefits?\s*:?$", re.I)
BENEFITS = "Table of Benefits"
RE_LETTERED = re.compile(r"^([A-Z])[\.\)](?:\s+|(?=[A-Z]{4}))(\S.{2,80})$")  # the space is optional: "B.COVERAGE"
RE_LOWER_SECTION = re.compile(r"^([a-z])[\.\)]\s+([A-Z][A-Z &,/'()\-]{5,})$")  # "d. BENEFITS COVERED UNDER THE POLICY"
RE_ROMAN = re.compile(r"^([ivx]{1,5})[\.\)]\s+(\S.*)$")
RE_CONTENTS = re.compile(r"\.{5,}\s*\d{0,3}$")  # "7. Reset Benefit ........ 16"
MIN_CONTENTS = 5
RE_DOTTED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,3})[\.\)]?\s+([A-Z(].*)$")
RE_SINGLE = re.compile(r"^(\d{1,3})[\.\)](?:\s+|(?=[A-Za-z(]))(\S.*)$")  # the space is optional: "12.Deductible"
RE_BARE_ITEM = re.compile(r"^\(?(\d{1,3}|[a-zA-Z]|[ivxIVX]{1,5})[\.\)]$")
RE_CODE = re.compile(r"\b(?:code\s*[-\u2013:]*\s*)?excl?\.?\s*[-\u2013]?\s*(\d{1,2})\b", re.I)
RE_OWN_CODE = re.compile(r"\bcode\s*[-\u2013:]*\s*excl\.?\s*[-\u2013]?\s*(\d{1,2})\b", re.I)
RE_DEFN = re.compile(r"^([A-Z][A-Za-z\-/'\u2019 ]{2,60}?)\s*:?\s+(?:means|shall mean|is defined as)\b")
RE_SUBITEM = re.compile(r"^\(?([a-zA-Z]|[ivx]{1,4}|\d{1,2})[\)\.]\s")
RE_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # Star has one after each clause number
RE_PAGE_NO = re.compile(r"^\s*(?:page\s*)?\d+\s*(?:(?:/|of)\s*\d+)?\s*$", re.I)
PRONOUNS = {"This", "It", "Which", "That", "These", "Such"}


def _own_code(text: str) -> str | None:
    """The exclusion code a clause ends with. A clause that names several is pointing at others."""
    codes = set(RE_OWN_CODE.findall(text))
    return f"Excl{int(codes.pop()):02d}" if len(codes) == 1 else None


def _title(body: str) -> str:
    body = re.sub(r"^code\W*excl\W*\d+\W*(exclusion name\W*)?(?=\w)", "", body, flags=re.I)  # "Code- Excl01: Pre-Existing Diseases"
    body = re.sub(r"\s+", " ", body)
    body = re.sub(r"[\s\-\u2013(\[]*\bcode\b.*$", "", body, flags=re.I)
    body = re.sub(r"\s*\(please refer\b.*$", "", body, flags=re.I)
    m = RE_DEFN.match(body)
    if m:
        return m.group(1).strip()
    return re.split(r"(?<=[a-z\)])\.(?:\s|$)|:\s*|\s[-\u2013]\s", body, maxsplit=1)[0].strip()[:70]


# ---------------------------------------------------------------- page cleaning
def _norm_line(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.strip().lower()))


def _page_lines(page: pymupdf.Page, number: int, hidden: list[dict]) -> list[Line]:
    out: list[Line] = []
    unseen = {(s["text"], s["bbox"]) for s in hidden}
    for block in page.get_text("dict")["blocks"]:
        for raw in block.get("lines", []):
            shown = [s for s in raw["spans"] if (s["text"], s["bbox"]) not in unseen]
            spans = [s for s in shown if s["text"].strip()]
            if not spans:
                continue
            text = RE_CONTROL.sub("", "".join(s["text"] for s in shown)).strip()
            bold = all(s["flags"] & pymupdf.TEXT_FONT_BOLD or "bold" in s["font"].lower() for s in spans)
            x, y, end = raw["bbox"][:3]
            if out and RE_BARE_ITEM.match(out[-1].text) and abs(out[-1].y - y) < 4:
                out[-1].text += f" {text}"  # "11." and its heading are sometimes stored as two lines
                out[-1].end = end
            else:
                out.append(Line(number, x, y, text, bold, end=end))
    return _with_table_rows(page, number, out, [pymupdf.Rect(s["bbox"]) for s in hidden])


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


def _column_titles(rows: list[list[str]]) -> tuple[int, list[str]] | None:
    """The row that ends the table's heading, and each column's title. Amounts are never titles."""
    if len(rows[0]) <= 2:
        return None

    def worded(row: list[str]) -> bool:
        return all(row) and any(re.search("[A-Za-z]", cell) for cell in row[1:])
    for n, row in enumerate(rows[:3]):
        if worded(row):
            return n, row
        both = [below or above for above, below in zip(rows[n - 1], row)] if n else []  # "Limit" printed above "Individual | Floater"
        if both and worded(both) and not any(re.search(r"\d", cell) for cell in row):
            return n, both
    return None


def _column_names(names: list[str], cells: list[str | None]) -> list[str]:
    """What each cell in a row belongs to. One that stretches over several columns belongs to all of them: "5 lakhs to 2 Crore"."""
    out = []
    for n, name in enumerate(names):
        last = n
        while last + 1 < len(cells) and cells[last + 1] is None:
            last += 1
        out.append(f"{name} to {names[last]}" if last > n and n and len(names[last]) <= PLAN_NAME else name)
    return out


def _with_table_rows(page: pymupdf.Page, number: int, lines: list[Line], hidden: list[pymupdf.Rect]) -> list[Line]:
    """Replace the loose cells of each table with one line per row, so a value keeps its row and column."""
    for table in page.find_tables().tables:
        box = pymupdf.Rect(table.bbox)
        if any(box.intersects(h) for h in hidden):
            continue  # the table reader would bring the hidden text back in
        inside = [i for i, l in enumerate(lines) if box.contains(pymupdf.Point(l.x + 1, l.y + 4))]
        cells_of = table.extract()  # None where a cell is part of the one to its left
        rows = [[" ".join(RE_CONTROL.sub("", cell or "").split()) for cell in row] for row in cells_of]
        if not inside or not rows:
            continue
        columns = len(rows[0])
        if Counter(_words(" ".join(lines[i].text for i in inside))) - Counter(_words(" ".join(c for r in rows for c in r))):
            continue  # the table reader dropped something, often from a merged cell; loose lines beat lost words
        titles = _column_titles(rows)
        joined = []
        for r, row in enumerate(rows):
            named = zip(_column_names(titles[1], cells_of[r]), row) if titles and r > titles[0] else (("", cell) for cell in row)
            cells = [f"{name}: {cell}" if name and n else cell for n, (name, cell) in enumerate(named) if cell]
            if cells:
                joined.append(Line(number, box.x0, box.y0, " | ".join(cells), row=True,
                                   row_heading=columns > 2 and len(cells) == 1 and bool(row[0]), end=box.x1))
        kept = set(inside)
        lines = lines[:inside[0]] + joined + [l for i, l in enumerate(lines) if i > inside[0] and i not in kept]
    return lines


def _in_margin(line: Line, page_height: float, share: float) -> bool:
    return not share < line.y / page_height < 1 - share


def _without_letterhead(pages: list[list[Line]], height: list[float]) -> list[list[Line]]:
    """Drop lines that repeat in the page margins, at the same height, on at least half the pages."""
    if len(pages) < 4:
        return pages
    heights: dict[str, list[float]] = {}
    for page in pages:
        for text, y in {_norm_line(l.text): l.y for l in page if not l.row and _in_margin(l, height[l.page - 1], 0.13)}.items():
            heights.setdefault(text, []).append(y)
    repeated = {}
    for text, ys in heights.items():
        usual = median(ys)
        if sum(abs(y - usual) <= 4 for y in ys) >= max(3, 0.5 * len(pages)):
            repeated[text] = usual
    return [[l for l in page if l.row or abs(repeated.get(_norm_line(l.text), -99) - l.y) > 4] for page in pages]


def _measure_from_own_column(pages: list[list[Line]], width: list[float]) -> None:
    """In a document printed in two columns, count each line's indent from its own column, or the right one looks like a nested list."""
    shifts = []
    for lines, wide in zip(pages, width):
        left = [l.x for l in lines if l.end <= wide / 2 + 6]
        right = [l.x for l in lines if l.x >= wide / 2 - 6]
        if min(len(left), len(right)) >= COLUMN_LINES and len(left) + len(right) >= 0.9 * len(lines):
            shifts.append(min(right) - min(left))
    if len(shifts) <= len(pages) / 2:
        return  # one page with a wide table is not a layout
    for lines, wide in zip(pages, width):
        for l in lines:
            if l.x >= wide / 2 - 6:
                l.x -= median(shifts)


def read_lines(pdf_path: Path, report: Callable[[str], None] = lambda line: None) -> tuple[list[Line], int]:
    """The document's lines without letterhead, page numbers or hidden text, and its page count."""
    if pdf_path.stat().st_size > MAX_MB * 1_000_000:
        raise ValueError(f"{pdf_path.name} is larger than {MAX_MB} MB. Policy wordings are far smaller; check it is the right file")
    with pdf_path.open("rb") as f:
        if b"%PDF-" not in f.read(1024):
            raise ValueError(f"{pdf_path.name} is not a PDF. Open it to check, then download it again from the insurer's site")
    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass:
            raise ValueError(f"{pdf_path.name} is password protected. Save a copy without the password, then upload that copy")
        pages = []
        for number, page in enumerate(doc, 1):
            if hidden := hidden_spans(page):
                words = " ".join(s["text"].strip() for s in hidden)
                report(f"    CHECK {pdf_path.name}, page {number} has text that can't be seen. It was left out: \"{words[:80]}\"")
            pages.append(_page_lines(page, number, hidden))
        height = [p.rect.height for p in doc]
        _measure_from_own_column(pages, [p.rect.width for p in doc])
    n = len(pages)
    if n and sum(len(l.text) for p in pages for l in p) / n < 150:
        raise ValueError(f"{pdf_path.name} has almost no selectable text. It looks scanned; OCR it first")

    for number, page_lines in enumerate(pages, 1):
        if order := aimed_at_ai(" ".join(l.text for l in page_lines)):
            raise ValueError(f"{pdf_path.name} gives orders to AI tools on page {number} (\"{order}\"). Real policy wordings don't. "
                             "Download it again from the insurer's site")

    def is_page_number(line: Line) -> bool:  # a bare "3" in the body is a real value, so look only in the margins
        return not line.row and _in_margin(line, height[line.page - 1], 0.07) and bool(RE_PAGE_NO.match(line.text))

    return [l for page in _without_letterhead(pages, height) for l in page if not is_page_number(l)], n


def pretty_name(stem: str) -> str:
    return re.sub(r"[_\-\s]+", " ", stem).strip()


# ---------------------------------------------------------------- chunking
def _split_long(lines: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    if sum(len(t) + 1 for _, t in lines) <= MAX_CHARS:
        return [lines]
    out: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    size = 0
    for pg, t in lines:
        if cur and (size + len(t) > TARGET_CHARS or (RE_SUBITEM.match(t) and size > TARGET_CHARS * 0.6)):
            out.append(cur)
            cur, size = [], 0
        cur.append((pg, t))
        size += len(t) + 1
    out.append(cur)
    return out


def _without_contents(lines: list[Line]) -> list[Line]:
    """Drop lists of contents. Their numbers look like clauses, and the real clauses that follow would be taken for repeats."""
    drop: set[int] = set()
    for page in {l.page for l in lines}:
        listed = [i for i, l in enumerate(lines) if l.page == page and RE_CONTENTS.search(l.text)]
        if len(listed) >= MIN_CONTENTS:
            drop.update(range(listed[0], listed[-1] + 1))  # with the wrapped lines in between
    return [l for i, l in enumerate(lines) if i not in drop]


def chunk_policy(policy: str, lines: list[Line]) -> list[Chunk]:
    lines = _without_contents(lines)
    slug = hashlib.sha1(policy.encode()).hexdigest()[:6]
    chunks: list[Chunk] = []
    sec_label = sec_title = label = title = ""
    letter = ""  # last lettered section seen
    parent = ""  # a section lettered a, b, c, which can hold parts lettered A, B, C
    num: int | None = None  # number of the open single-level clause
    edge = 0.0  # where the open clause's heading starts
    item: int | None = None  # last number of a list nested in it
    coded = False  # open clause carries an Excl code
    in_list_section = False  # annexures are numbered lists, not clauses
    paused = ("", "", 0)  # the section and clause number before a heading in capitals, which may only be a title inside it
    buf: list[tuple[int, str]] = []
    group = 0

    def flush():
        nonlocal buf, group, label
        body, buf = buf, []
        if sum(len(t) for _, t in body) < 12:
            return
        group += 1
        code = _own_code(" ".join(t for _, t in body)) if label.isdigit() and "exclusion" in sec_title.lower() else None
        label = code or label
        shown = f"clause {label}" if re.fullmatch(r"[\d.]+", label) else label
        cite = ", ".join(x for x in (sec_label or sec_title, shown) if x) or "unnumbered text"
        name = title if label else (sec_title if sec_label else "")
        if name and name != label:
            cite += f" ({name})"
        head = " > ".join(x for x in (f"{sec_label} {sec_title}".strip(), title) if x)
        for part in _split_long(body):
            chunks.append(Chunk(f"{slug}-{len(chunks) + 1}", f"{slug}-g{group}", policy, part[0][0], part[-1][0],
                                cite, label or sec_label, head, "\n".join(t for _, t in part), number=num if num and label else 0))

    def code_near(i: int) -> str | None:
        """Exclusion code on this line, or on a wrapped heading line just after it."""
        for j in range(i, min(i + 3, len(lines))):
            t = lines[j].text
            if j > i and (RE_SINGLE.match(t) or RE_DOTTED.match(t) or RE_SUBITEM.match(t) or len(t) > 110):
                return None
            m = RE_CODE.search(t)
            if m and (j > i or "code" in t.lower() or m.start() > 5):
                return f"Excl{int(m.group(1)):02d}"
        return None

    for i, ln in enumerate(lines):
        pno, line = ln.page, ln.text
        if ln.row:
            if ln.row_heading and sec_label == BENEFITS:
                flush()
                sec_title = line[:70]
            buf.append((pno, ln.printed or line))
            continue
        if RE_BENEFITS.match(line):
            flush()
            sec_label, sec_title, label, title = BENEFITS, "", "", ""
            num = item = None
            coded, in_list_section = False, True
            buf.append((pno, ln.printed or line))
            continue
        m = RE_SECTION.match(line)
        if m and len(line) < 120 and not re.match(r"[a-z;,]|\(\d", m.group(3)):  # "Section 56 (1) of the said Act" is a law
            flush()
            parent = ""
            sec_label, sec_title = f"{m.group(1).title()} {m.group(2)}", m.group(3).strip(" -:.")[:70]
            letter = m.group(2) if m.group(2).isalpha() and len(m.group(2)) == 1 else letter
            label = title = ""
            num = item = None
            coded = False
            in_list_section = m.group(1).lower() in ("annexure", "annexe", "appendix")
            buf.append((pno, ln.printed or line))
            continue
        m = RE_LOWER_SECTION.match(line)
        if m and SECTION_WORDS.search(m.group(2)):
            flush()
            parent = sec_label = f"Section {m.group(1)}"
            sec_title, letter, label, title = m.group(2).title().strip(), "", "", ""
            num = item = None
            coded = in_list_section = False
            buf.append((pno, ln.printed or line))
            continue
        m = RE_ROMAN.match(line)
        if m and ln.bold and "excl" in line.lower() and (code := code_near(i)):
            flush()
            label, title, coded, edge, item = code, _title(m.group(2)), True, ln.x, None
            buf.append((pno, ln.printed or line))
            continue
        if m and ln.bold and parent and re.match(r"[A-Z]\w+ exclusions?\b", m.group(2), re.I):
            flush()
            sec_label, sec_title, label, title = f"{parent}.{m.group(1)}", _title(re.sub(r"\s*\(.*$", "", m.group(2))), "", ""
            num = item = None
            coded = False
            buf.append((pno, ln.printed or line))
            continue
        m = RE_LETTERED.match(line)
        nxt = chr(ord(letter) + 1) if letter else "A"
        inside_clause = bool(label) and ln.x > edge + INDENT and not line.isupper()  # "D. The waiting period..." in a list from A to F
        if m and m.group(1) == nxt and SECTION_WORDS.search(m.group(2)) and not line.endswith((".", ";", ",")) and not inside_clause:
            flush()
            letter, in_list_section = m.group(1), False
            sec_label, sec_title = f"{parent}.{letter}" if parent else f"Section {letter}", m.group(2).strip(" :")
            label = title = ""
            num = item = None
            coded = False
            buf.append((pno, ln.printed or line))
            continue
        if line.isupper() and len(line) <= 60 and SECTION_WORDS.search(line) and not RE_SUBITEM.match(line):
            flush()
            if num:
                paused = (sec_label, sec_title, num)
            sec_label, sec_title, label, title = "", line.title().strip(" :"), "", ""
            in_list_section = False
            num = item = None
            coded = False
            buf.append((pno, ln.printed or line))
            continue
        m = RE_DOTTED.match(line)
        if m:
            flush()
            label, title, num, item, edge = m.group(1), _title(m.group(2)), None, None, ln.x
            code = code_near(i)
            coded = bool(code)
            label = code or label
            buf.append((pno, ln.printed or line))
            continue
        if ln.bold and label and len(line) < 90 and line.lower().startswith("exclusions for ") and "exclusion" in sec_title.lower():
            # inside an exclusions section this heads its own list; it doesn't belong to the clause above
            flush()
            label = title = line.strip(" :")
            buf.append((pno, ln.printed or line))
            continue
        m = RE_SINGLE.match(line)
        after = lines[i + 1] if i + 1 < len(lines) else None
        # a list item's text never starts left of its number, so this is a heading that happens to be printed further right
        next_clause = (m and num is not None and int(m.group(1)) == num + 1 and item != num and after and after.page == pno and not after.row
                       and after.x < ln.x - INDENT and not RE_SINGLE.match(after.text))
        if m and not next_clause and (in_list_section or (label and ln.x > edge + INDENT)):
            buf.append((pno, ln.printed or line))
            continue
        if m:
            n, code = int(m.group(1)), code_near(i)
            if num is None and not sec_label and n > 1 and n == paused[2] + 1:
                flush()
                sec_label, sec_title, num = paused
            if code or (num is not None and n == num + 1 and ln.x < edge - INDENT):
                is_clause = True
            elif label and num is None:  # list inside a dotted clause such as 4.2
                is_clause = False
            elif num is None:
                is_clause = True
            elif item is not None and n == item + 1:
                # continues the list, unless it is also the next clause; coded clauses always show a code
                is_clause = n == num + 1 and not coded
            elif n == 1:
                is_clause = False
            else:
                is_clause = n > num and not (coded and n != num + 1)
            if is_clause:
                flush()
                num, item, coded, edge = n, None, bool(code), ln.x
                label, title = code or str(n), _title(m.group(2))
            else:
                item = n
            buf.append((pno, ln.printed or line))
            continue
        m = RE_DEFN.match(line)
        if m and "defin" in sec_title.lower() and m.group(1) not in PRONOUNS and num is None:
            flush()
            label = title = m.group(1).strip()
            num = None
            buf.append((pno, ln.printed or line))
            label = f"definition of {title}"
            continue
        buf.append((pno, ln.printed or line))
    flush()
    return chunks


def find_problems(lines: list[Line], chunks: list[Chunk], pages: int) -> list[str]:
    """Signs that the split went wrong, for a person to check against the PDF."""
    out = []
    chars = Counter({n: 0 for n in range(1, pages + 1)})
    for l in lines:
        chars[l.page] += len(l.text)
    if blank := [str(n) for n in sorted(chars) if chars[n] < 50]:
        out.append(f"almost no text on page {', '.join(blank)}")
    clauses: dict[str, list[Chunk]] = {}
    for c in chunks:
        clauses.setdefault(c.group, []).append(c)
    section, last = "", 0
    for parts in clauses.values():
        c = parts[0]
        here = re.split(r", | \(", c.clause)[0]
        if c.number:
            if here == section and c.number > last + 1:
                out.append(f"{here}: no clause found for {', '.join(str(n) for n in range(last + 1, c.number))}")
            section, last = here, c.number
            span = parts[-1].page_end - c.page_start + 1
            if span > LONG_CLAUSE_PAGES:
                out.append(f"{c.clause} runs over {span} pages; it may contain other clauses")
    return out


def ingest_dir(pdf_dir: Path, out_dir: Path, report: Callable[[str], None] = print,
               on_health: Callable[[str, Health], None] = lambda policy, health: None) -> list[Chunk]:
    pdfs = sorted(p for p in pdf_dir.glob("*") if p.suffix.lower() == ".pdf")
    if not pdfs:
        raise SystemExit(f"No PDFs found in {pdf_dir}")
    names_file = pdf_dir / "policies.json"  # optional {"file.pdf": "Display name"}
    names = json.loads(names_file.read_text(encoding="utf-8")) if names_file.exists() else {}
    all_chunks: list[Chunk] = []
    seen: dict[str, str] = {}
    for pdf in pdfs:
        first = seen.setdefault(hashlib.sha256(pdf.read_bytes()).hexdigest(), pdf.name)
        if first != pdf.name:
            report(f"  SKIPPED {pdf.name} is the same file as {first}")
            continue
        name = names.get(pdf.name) or pretty_name(pdf.stem)
        try:
            lines, pages = read_lines(pdf, report)
        except ValueError as e:
            report(f"  SKIPPED {e}")
            continue
        except pymupdf.FileDataError:
            report(f"  SKIPPED {pdf.name} is damaged and can't be opened. Download it again from the insurer's site")
            continue
        ch, health, changed = repaired(lines, lambda ls: chunk_policy(name, ls), lambda ls, split: find_problems(ls, split, pages))
        on_health(name, health)
        for c in ch:
            c.source = str(pdf.resolve())
        tables = len({(l.page, l.y) for l in lines if l.row})
        report(f"  {name}: {pages} pages, {len({c.group for c in ch})} clauses, {tables} tables, {len(ch)} chunks")
        if changed:
            report("    CHECK this policy has unusual clause numbers. They were worked out from the way it counts")
        for problem in find_problems(lines, ch, pages):
            report(f"    CHECK {problem}")
        all_chunks += ch
    if not all_chunks:
        raise SystemExit("None of the PDFs could be read")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "chunks.jsonl").write_text(
        "\n".join(json.dumps(asdict(c), ensure_ascii=True) for c in all_chunks), encoding="utf-8")
    return all_chunks

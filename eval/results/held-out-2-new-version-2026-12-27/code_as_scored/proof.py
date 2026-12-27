"""Show a citation on the actual PDF page, with the quoted words highlighted."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import pymupdf

from .verify import norm


def _w(word: str) -> str:
    return re.sub(r"^\W+|\W+$", "", norm(word))


def _best_run(page_words: list[str], quote: list[str]) -> tuple[int, int]:
    m = SequenceMatcher(None, page_words, quote, autojunk=False).find_longest_match()
    return m.a, m.size


def locate(doc, page_start: int, page_end: int, quote: str, clause_text: str = "") -> tuple[int, list] | None:
    """Return (page number, one rectangle per line of the quote), or None.

    clause_text pins the search to the cited clause. Policies repeat sentences word for word
    (Excl01 and Excl02 often share one), so the first match on the page can be the wrong clause.
    """
    opening = [w for w in (_w(x) for x in clause_text.split()) if w][:10]
    q = [w for w in (_w(x) for x in quote.split()) if w]
    if not q:
        return None
    best = None
    for pno in range(page_start, min(page_end, len(doc)) + 1):
        words = [w for w in doc[pno - 1].get_text("words") if _w(w[4])]
        plain = [_w(w[4]) for w in words]
        skip = 0
        if pno == page_start and opening:
            at, n = _best_run(plain, opening)
            skip = at if n >= min(3, len(opening)) else 0
        a, size = _best_run(plain[skip:], q)
        a += skip
        if best is None or size > best[2]:
            best = (pno, words[a:a + size], size)
    if best is None or best[2] < min(3, len(q)):
        return _locate_row(doc, page_start, page_end, quote) if " | " in quote else None
    pno, hit, _ = best
    lines: dict[tuple, pymupdf.Rect] = {}
    for w in hit:
        r = pymupdf.Rect(w[:4])
        lines[(w[5], w[6])] = lines[(w[5], w[6])] | r if (w[5], w[6]) in lines else r
    return pno, list(lines.values())


def _locate_row(doc, page_start: int, page_end: int, row: str) -> tuple[int, list] | None:
    """A short table row, found by its first cell. The other cells carry plan names that we added, so they are not on the page as quoted."""
    first = [w for w in (_w(x) for x in row.split(" | ")[0].split()) if w]
    for pno in range(page_start, min(page_end, len(doc)) + 1):
        words = [w for w in doc[pno - 1].get_text("words") if _w(w[4])]
        plain = [_w(w[4]) for w in words]
        for a in range(len(plain) - len(first) + 1):
            if plain[a:a + len(first)] != first:
                continue
            cell = pymupdf.Rect(words[a][:4])
            line = [pymupdf.Rect(w[:4]) for w in words if cell.y0 < (w[1] + w[3]) / 2 < cell.y1]
            values = {_w(part) for part in re.split(r"[\s|]+", row)}
            if first and any(plain[n] in values for n, w in enumerate(words) if n >= a + len(first) and cell.y0 < (w[1] + w[3]) / 2 < cell.y1):
                return pno, line
    return None


def render_proof(pdf: bytes, page_start: int, page_end: int, quote: str, clause_text: str = "",
                 zoom: float = 2.2) -> tuple[bytes, int] | None:
    """Return (png, page number) with the quote highlighted, or None if it can't be located."""
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        found = locate(doc, page_start, page_end, quote, clause_text)
        if found is None:
            return None
        pno, rects = found
        page = doc[pno - 1]
        body = [pymupdf.Rect(b[:4]) for b in page.get_text("blocks")]
        left, right = min(r.x0 for r in body), max(r.x1 for r in body)
        page.add_highlight_annot(quads=[r.quad for r in rects])
        top, bottom = min(r.y0 for r in rects), max(r.y1 for r in rects)
        clip = pymupdf.Rect(max(page.rect.x0, left - 12), max(page.rect.y0, top - 90), min(page.rect.x1, right + 12), min(page.rect.y1, bottom + 90))
        return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, annots=True).tobytes("png"), pno

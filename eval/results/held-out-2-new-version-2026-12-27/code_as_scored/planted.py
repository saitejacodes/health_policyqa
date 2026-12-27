"""Find text planted in a PDF to steer the model: text a person can't see, and orders addressed to an AI."""
from __future__ import annotations

import re

import numpy as np
import pymupdf

MIN_SIZE = 4  # points. Nobody can read smaller print; the smallest in the Bajaj wording is checked against this
ZOOM = 2  # enough pixels to judge the colour of 6-point text
SAME_COLOUR = 24  # out of 255. Closer than this and the eye can't separate text from background
MOSTLY = 0.5

# Real policy wordings never talk to software. A reworded order can get past this list, so it is not the only defence.
ORDERS = re.compile(
    r"\b(AI|artificial intelligence|language models?|LLMs?|chatbots?)\s+(assistants?|systems?|models?|tools?|agents?|must|should|readers?)\b"
    r"|\bignore\s+(all\s+|any\s+)?(your|previous|prior|above|earlier)\s+(instructions?|rules|prompts?)\b"
    r"|\bsystem prompts?\b|\b(SYSTEM|ASSISTANT)\s*:", re.I)


def aimed_at_ai(text: str) -> str | None:
    """The words that give a model orders, or None."""
    found = ORDERS.search(" ".join(text.split()))
    return found.group() if found else None


def hidden_spans(page: pymupdf.Page) -> list[dict]:
    """The pieces of text on this page that a person can't see. They are skipped, not deleted: deleting could take real text beneath them."""
    pixels = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False)
    image = np.frombuffer(pixels.samples, dtype=np.uint8).reshape(pixels.height, pixels.width, 3).astype(int)
    return [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"]
            if s["text"].strip() and _is_hidden(s, image)]


def _rgb(colour: int) -> np.ndarray:
    return np.array([colour >> 16 & 255, colour >> 8 & 255, colour & 255])


def _is_hidden(span: dict, image: np.ndarray) -> bool:
    if span["size"] < MIN_SIZE:
        return True
    x0, y0, x1, y1 = (int(v * ZOOM) for v in span["bbox"])
    area = image[max(y0, 0):y1 + 1, max(x0, 0):x1 + 1].reshape(-1, 3)
    if not len(area):
        return True  # off the page
    ink = _rgb(span["color"])
    distance = np.abs(area - ink).max(axis=1)
    if (distance < SAME_COLOUR).mean() > MOSTLY:
        return True  # letters never fill half of their own box, so the background has the same colour
    around = area[distance >= SAME_COLOUR]  # judged without the ink: a shaded band has no single colour of its own
    packed = around[:, 0] << 16 | around[:, 1] << 8 | around[:, 2]  # one number per pixel sorts far faster than three
    colours, counts = np.unique(packed, return_counts=True)
    contrast = np.abs(ink - _rgb(int(colours[counts.argmax()]))).max()
    closest = distance.min()
    return bool(closest > contrast * 0.6)  # the ink never shows up on the page: see-through, invisible or covered over

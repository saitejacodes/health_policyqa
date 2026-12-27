"""Turn files from the web page into a searchable index. Uploads are untrusted, so a name is only ever shown, never used as a path."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .health import Health
from .index import PolicyIndex
from .ingest import ingest_dir, pretty_name

MAX_FILES = 5  # a side-by-side comparison is unreadable beyond this, and each policy adds to every question's cost
MAX_NAME = 60  # the name is sent to the model, so there is no room for hidden instructions


class UploadError(ValueError):
    """The upload can't be used. The message says what to do next."""


def _clean(name: str) -> str:
    return pretty_name(re.sub(r"[^\w\s\-&()]", " ", name))[:MAX_NAME - 3].strip()


def display_name(filename: str, taken: set[str], typed: str = "") -> str:
    """The name the user typed, or else the file's. A typed name is cleaned too, because it is sent to the model as well."""
    stem = re.split(r"[/\\]", filename)[-1].rsplit(".", 1)[0]
    base = _clean(typed) or _clean(stem) or "Policy"
    name, n = base, 2
    while name in taken:
        name, n = f"{base} {n}", n + 1
    taken.add(name)
    return name


def read_uploads(files: list[tuple[str, bytes]], folder: Path, embed=None) -> tuple[PolicyIndex, list[str], dict[str, Health]]:
    """Return the index, notes for the user (files left out and why, hidden text that was ignored), and how well each policy was read."""
    if len(files) > MAX_FILES:
        raise UploadError(f"You can upload up to {MAX_FILES} policies at a time. Remove some and try again")
    names: dict[str, str] = {}
    taken: set[str] = set()
    for n, (filename, content) in enumerate(files, 1):
        ours = f"{n}.pdf"
        (folder / ours).write_bytes(content)
        names[ours] = display_name(filename, taken)
    (folder / "policies.json").write_text(json.dumps(names), encoding="utf-8")

    notes: list[str] = []

    def keep_note(line: str) -> None:
        if "SKIPPED" in line or "can't be seen" in line:
            note = re.split("SKIPPED|CHECK", line, maxsplit=1)[1].strip()
            notes.append(re.sub(r"\b\d+\.pdf\b", lambda m: names.get(m.group(), m.group()), note))
    health: dict[str, Health] = {}
    try:
        ingest_dir(folder, folder / "data", report=keep_note, on_health=health.__setitem__)
    except SystemExit:
        raise UploadError("None of these files could be read: " + "; ".join(notes)) from None
    return PolicyIndex.load(folder / "data", embed), notes, health

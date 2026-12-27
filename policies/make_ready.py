"""Read the PDFs in policies/ once and save the result in policies/ready, so the web page can open with them.

Run: python policies/make_ready.py   (again after changing a PDF or the way PDFs are read)
"""
import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from policyqa.backends import get_embeddings  # noqa: E402
from policyqa.health import Health  # noqa: E402
from policyqa.index import PolicyIndex  # noqa: E402
from policyqa.ingest import ingest_dir  # noqa: E402


def make_ready(folder: Path) -> Path:
    ready = folder / "ready"
    shutil.rmtree(ready, ignore_errors=True)  # made only by this script, so nothing else can be in it
    health: dict[str, Health] = {}
    chunks = [asdict(c) for c in ingest_dir(folder, ready, on_health=health.__setitem__)]
    for c in chunks:
        pdf = Path(c["source"])
        c["source"] = pdf.name  # a full path would show whose computer this ran on
        if not (ready / pdf.name).exists():
            shutil.copy2(pdf, ready)
    (ready / "chunks.jsonl").write_text("\n".join(json.dumps(c) for c in chunks), encoding="utf-8")
    (ready / "health.json").write_text(json.dumps({name: asdict(h) for name, h in health.items()}, indent=2) + "\n", encoding="utf-8")
    PolicyIndex.load(ready, get_embeddings())  # saves the search vectors beside the text
    return ready


if __name__ == "__main__":
    print(f"Saved to {make_ready(HERE)}")

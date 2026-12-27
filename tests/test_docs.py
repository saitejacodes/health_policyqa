"""The documents must not name tests, files or pages that don't exist."""
import re
from pathlib import Path

WIKI = Path("docs/wiki")


def test_every_test_named_as_proof_exists():
    named = {t for page in ("RISKS", "REQUIREMENTS") for t in re.findall(r"`(test_\w+)`", Path(f"docs/{page}.md").read_text(encoding="utf-8"))}
    defined = {t for f in Path("tests").glob("test_*.py") for t in re.findall(r"^def (test_\w+)", f.read_text(), re.M)}
    assert len(named) > 10 and named <= defined, named - defined


def test_wiki_links_work_and_every_page_is_in_the_index():
    pages = [p for p in WIKI.rglob("*.md") if "raw" not in p.parts]
    for page in pages:
        for target in re.findall(r"\]\(([^)#]+)[^)]*\)", page.read_text()):
            assert target.startswith("http") or (page.parent / target).exists(), f"{page}: {target}"
    index = (WIKI / "index.md").read_text()
    assert all(f"pages/{p.name}" in index for p in (WIKI / "pages").glob("*.md"))


def test_every_source_file_is_on_the_wiki_map():
    on_map = (WIKI / "pages/system-map.md").read_text()
    missing = [f.name for f in Path("policyqa").glob("*.py") if not f.name.startswith("__") and f"`{f.name}`" not in on_map]
    assert not missing


def test_readme_links_and_pictures_exist():
    targets = [t for t in re.findall(r"\]\(([^)#\s]+)", Path("README.md").read_text(encoding="utf-8")) if not t.startswith("http")]
    assert len(targets) > 10 and not [t for t in targets if not Path(t).exists()]

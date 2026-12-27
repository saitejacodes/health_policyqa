"""Does the app notice when it has read a PDF badly? A bad split must never be called good."""
from dataclasses import replace
from pathlib import Path

import pytest

from policyqa.health import check_split
from policyqa.ingest import Chunk, chunk_policy, find_problems
from policyqa.uploads import read_uploads
from tests.conftest import bajaj_lines

BAJAJ = Path("policies/bajaj.pdf")
SUBJECTS = ["Free Look Period", "Portability", "Day Care Treatment", "Moratorium Period", "Grievance Redressal", "Renewal of Policy"]


def clause(title, label="1"):
    return Chunk(id=title, group=title, policy="P", page_start=1, page_end=1, clause=f"Section A, {label} ({title})", label=label, heading=title, text=title)


def split(codes=3, labelled=3, titled=6, problems=()):
    text = " ".join([f"Code-Excl{n:02d}" for n in range(1, codes + 1)] + SUBJECTS)
    chunks = [clause("An exclusion " + str(n), f"Excl{n:02d}") for n in range(1, labelled + 1)] + [clause(s) for s in SUBJECTS[:titled]]
    return check_split(text, chunks, list(problems))


def test_a_clean_split_is_good_and_needs_no_explaining():
    assert split().verdict == "good" and split().reasons == []


def test_exclusion_codes_that_did_not_become_clauses_are_pointed_out():
    health = split(codes=10, labelled=6)
    assert health.verdict == "check" and any("6 of the 10 exclusion codes" in r for r in health.reasons)


def test_a_pdf_without_exclusion_codes_is_never_called_good():
    health = split(codes=0, labelled=0)
    assert health.verdict == "check" and any("no standard exclusion codes" in r for r in health.reasons)


def test_good_codes_do_not_hide_badly_split_benefits():
    assert split(titled=4).verdict == "check"


def test_when_almost_nothing_was_separated_it_is_unreadable():
    assert split(codes=10, labelled=0, titled=1).verdict == "unreadable"


def test_a_policy_that_is_not_about_health_is_called_unreadable_and_says_why():
    """A motor policy has clauses on fraud and renewal too, so well separated clauses say nothing about its subject."""
    titles = ["Cancellation", "Renewal of Policy", "Fraud", "Grievance Redressal", "Own damage to the vehicle"]
    read = check_split("Private car package policy. " + ". ".join(titles), [clause(t) for t in titles], [])
    assert read.verdict == "unreadable" and any("may not be a health policy" in r for r in read.reasons)


def test_a_page_without_text_or_a_missing_clause_number_needs_a_check_but_a_long_clause_does_not():
    assert split(problems=["almost no text on page 7"]).verdict == "check"
    assert split(problems=["Section C: no clause found for 4, 5"]).verdict == "check"
    assert split(problems=["Section F, clause 28 (Non Payables) runs over 6 pages; it may contain other clauses"]).verdict == "good"


@pytest.mark.skipif(not BAJAJ.exists(), reason="needs the Bajaj PDF")
def test_the_same_policy_with_other_clause_numbers_is_not_called_good():
    import re
    lines, pages = bajaj_lines()
    assert _health(lines, pages).verdict == "good"
    changed = [replace(line, text=re.sub(r"^(\d{1,3})[\.\)]\s*", r"(\1) ", line.text)) for line in lines]
    assert _health(changed, pages).verdict == "unreadable"


def _health(lines, pages):
    chunks = chunk_policy("P", lines)
    return check_split(" ".join(line.text for line in lines), chunks, find_problems(lines, chunks, pages))


def test_an_upload_says_how_well_each_policy_was_read(tmp_path):
    files = [(f"{n}.pdf", Path(f"tests/fixtures/{n}.pdf").read_bytes()) for n in ("Alpha Demo Health", "Beta Demo Care")]
    _, _, health = read_uploads(files, tmp_path)
    assert set(health) == {"Alpha Demo Health", "Beta Demo Care"} and all(h.verdict in ("good", "check", "unreadable") for h in health.values())

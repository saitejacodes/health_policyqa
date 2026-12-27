"""Clause numbers written in a style the splitter doesn't know, found because a policy counts 1, 2, 3."""
import re
from dataclasses import replace
from pathlib import Path

import pytest

from policyqa.headings import best_chain, repaired
from policyqa.ingest import Line, chunk_policy, find_problems, ingest_dir
from tests.conftest import bajaj_lines
from tests.test_ingest_layout import EDGE, NESTED, containing, write_pdf

BAJAJ = Path("policies/bajaj.pdf")


def lines(*texts, x=40):
    return [Line(1, x, 20 * n, text) for n, text in enumerate(texts)]


def test_the_chain_follows_the_count_and_not_a_list_inside_a_clause():
    page = lines("(1) Day Care", "We pay for short treatment.", "(2) Dental", "We pay after an accident:")
    page += [Line(1, 90, 100, "1 - Fillings"), Line(1, 90, 120, "2 - Crowns")] + lines("(3) Ambulance", "(4) Fraud")
    assert [value for _, value, _, _ in best_chain(page, letters=False)] == [1, 2, 3, 4]


def test_a_number_with_no_punctuation_is_a_quantity_not_a_heading():
    assert best_chain(lines("24 Months is the wait", "30 Days is the first wait"), letters=False) == []


def write_bracketed(path):
    wording = [(EDGE, "SECTION A) EXCLUSIONS"), (EDGE, "(1) Rest Cure (Code-Excl05)"), (NESTED, "Bed rest alone is not paid."),
               (EDGE, "(2) Weight Control (Code-Excl06)"), (NESTED, "Surgery for weight has conditions."),
               (EDGE, "(3) Cosmetic Surgery (Code-Excl08)"), (NESTED, "Changing how you look is not paid."),
               (EDGE, "(4) Adventure Sports (Code-Excl09)"), (NESTED, "Professional diving is not paid.")]
    write_pdf(path, [wording])


def test_bracketed_clause_numbers_are_repaired_and_quotes_stay_as_printed(tmp_path):
    write_bracketed(tmp_path / "policy.pdf")
    chunks = ingest_dir(tmp_path, tmp_path / "data", report=lambda line: None)
    found = containing(chunks, "how you look")
    assert found.clause == "Section A, Excl08 (Cosmetic Surgery)" and found.number == 3
    assert found.text.startswith("(3) Cosmetic Surgery")  # the reader has to find these words on the page


def test_the_report_says_when_a_policy_was_repaired(tmp_path):
    write_bracketed(tmp_path / "policy.pdf")
    report = []
    ingest_dir(tmp_path, tmp_path / "data", report=report.append)
    assert any("unusual clause numbers" in line for line in report)


@pytest.mark.skipif(not BAJAJ.exists(), reason="needs the Bajaj PDF")
def test_a_policy_that_was_read_well_is_left_alone_and_a_renumbered_one_gets_better():
    page_lines, pages = bajaj_lines()

    def read(copy):
        return repaired(copy, lambda ls: chunk_policy("P", ls), lambda ls, ch: find_problems(ls, ch, pages))
    chunks, health, changed = read(page_lines)
    assert health.verdict == "good" and not changed and chunks == chunk_policy("P", page_lines)
    renumbered = [replace(line, text=re.sub(r"^(\d{1,3})[\.\)]\s*", r"[\1] ", line.text)) for line in page_lines]
    _, after, changed = read(renumbered)
    assert changed and after.score > .8

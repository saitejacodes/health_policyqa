"""Layout problems found in real policy PDFs, rebuilt as small PDFs so the tests run offline."""
import pymupdf

from policyqa.index import PolicyIndex
from policyqa.ingest import ingest_dir

EDGE, NESTED = 40, 75
OPENING = ["This wording sets out the terms agreed between the policyholder and the insurer named below.",
           "Please read it together with the proposal form and any endorsement issued to the policyholder."]


def write_pdf(path, pages):
    """Each page is a list of (x, text) or (x, text, 'bold'). One line every 16 points."""
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        for n, text in enumerate(OPENING):
            page.insert_text((EDGE, 60 + 14 * n), text, fontsize=10)
        for n, (x, text, *style) in enumerate(lines):
            page.insert_text((x, 120 + 16 * n), text, fontsize=10, fontname="hebo" if style else "helv")
    doc.save(path)


def ingest(tmp_path, pages):
    write_pdf(tmp_path / "policy.pdf", pages)
    return ingest_dir(tmp_path, tmp_path / "data")


def containing(chunks, text):
    return next(c for c in chunks if text in c.text)


def test_clause_after_an_indented_waiting_period_keeps_its_own_number(tmp_path):
    """Bajaj coverage clauses 11 to 20 were all cited as Excl01."""
    chunks = ingest(tmp_path, [[
        (EDGE, "SECTION C) COVERAGE"),
        (EDGE, "9. Maternity Expenses"), (EDGE, "We pay for the delivery of a baby."),
        (EDGE, "10. Out-patient Treatment"), (EDGE, "We pay for doctor consultations."),
        (NESTED, "5. An initial 30 days waiting period applies."),
        (NESTED, "6. Pre-Existing Diseases Waiting Period (Code-Excl01)"), (NESTED, "Excluded for the months specified."),
        (EDGE, "11. Domiciliary Hospitalization"), (EDGE, "We pay for treatment taken at home."),
        (EDGE, "12. External Medical Aid"), (EDGE, "We pay for prescribed aids."),
    ]])
    assert containing(chunks, "treatment taken at home").clause == "Section C, clause 11 (Domiciliary Hospitalization)"
    assert containing(chunks, "prescribed aids").label == "12"
    assert containing(chunks, "months specified").label == "10"


def test_heading_without_a_space_after_its_number_is_found(tmp_path):
    chunks = ingest(tmp_path, [[
        (EDGE, "SECTION B) DEFINITIONS"),
        (EDGE, "11. Day Care Treatment"), (EDGE, "Treatment completed in less than 24 hours."),
        (EDGE, "12.Deductible"), (EDGE, "An amount the insurer will not be liable for."),
    ]])
    assert containing(chunks, "will not be liable").label == "12"


def test_heading_printed_further_left_than_the_last_one_is_found(tmp_path):
    chunks = ingest(tmp_path, [[
        (EDGE, "SECTION E) GENERAL TERMS"),
        (EDGE + 15, "30. Claims Procedure"), (EDGE + 15, "Tell us within 24 hours of admission."),
        (EDGE, "31. Paying a Claim"), (EDGE, "We pay after the documents are complete."),
    ]])
    assert containing(chunks, "documents are complete").label == "31"


def test_exclusions_for_one_cover_are_not_cited_as_the_clause_above_them(tmp_path):
    """Bajaj lists the OPD exclusions straight after clause 11, which is about circumcision."""
    chunks = ingest(tmp_path, [[
        (EDGE, "SECTION D) EXCLUSIONS - SPECIFIC EXCLUSIONS"),
        (EDGE, "11. Circumcision unless required for treatment of an illness."),
        (NESTED, "Exclusions for Tele Consultation Cover", "bold"),
        (NESTED, "1. Reimbursement of teleconsultation is not permitted."),
        (NESTED, "2. Pre-Existing Diseases Waiting Period (Code-Excl01)"), (NESTED, "Applies to teleconsultation as well."),
        (EDGE, "12. Experimental treatment is not covered."),
    ]])
    for text in ("not permitted", "Applies to teleconsultation"):
        assert containing(chunks, text).clause == "Section D, Exclusions for Tele Consultation Cover"
    assert containing(chunks, "Experimental").label == "12"


def test_document_list_printed_left_of_its_clause_does_not_become_clauses(tmp_path):
    chunks = ingest(tmp_path, [[
        (EDGE, "SECTION E) GENERAL TERMS"),
        (EDGE + 20, "30. Claims Procedure"), (EDGE + 20, "Send us these documents:"),
        (EDGE, "1. Original hospital bill"), (EDGE, "2. Discharge summary"),
        (EDGE, "31. Paying a Claim"), (EDGE, "We pay after the documents are complete."),
    ]])
    assert containing(chunks, "Discharge summary").label == "30"
    assert containing(chunks, "documents are complete").label == "31"


def test_items_in_an_annexure_list_stay_in_the_annexure(tmp_path):
    chunks = ingest(tmp_path, [[
        (EDGE, "Annexure I: List of Day Care Procedures"),
        (EDGE, "1. Stapedotomy"), (EDGE, "2. Myringoplasty"), (EDGE, "3. X-ray"),
    ]])
    for item in ("Stapedotomy", "Myringoplasty", "X-ray"):
        assert containing(chunks, item).label == "Annexure I"


def draw_table(page, top, widths, rows):
    """A ruled table, the way insurers print a Table of Benefits. A one-cell row spans the full width."""
    height, left = 20, EDGE
    for r, row in enumerate(rows):
        y, x = top + r * height, left
        cells = [(sum(widths), row[0])] if len(row) == 1 else list(zip(widths, row))
        for width, text in cells:
            page.draw_rect(pymupdf.Rect(x, y, x + width, y + height))
            page.insert_text((x + 4, y + 13), text, fontsize=9)
            x += width


def benefits_policy(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    for n, text in enumerate([*OPENING, "SECTION D) EXCLUSIONS", "2. Specified disease Waiting Period (Code-Excl02)",
                              "Cataract is excluded for the waiting period specified on the Policy Schedule."]):
        page.insert_text((EDGE, 60 + 14 * n), text, fontsize=10)
    page = doc.new_page()
    for n, text in enumerate([*OPENING, "Table of Benefit:"]):
        page.insert_text((EDGE, 60 + 14 * n), text, fontsize=10)
    draw_table(page, 110, [150, 110, 110], [
        ["Sub-Plan Name", "Plan 1", "Plan 2"],
        ["Pre/Post Hospitalization", "30/60", "60/90"],
        ["Reinstatements", "3", "5"],
        ["Waiting periods"],
        ["Specific illness", "24 months", "36 months"],
    ])
    doc.save(tmp_path / "policy.pdf")
    return ingest_dir(tmp_path, tmp_path / "data")


def test_each_benefit_is_read_with_the_plan_it_belongs_to(tmp_path):
    chunks = benefits_policy(tmp_path)
    assert "Specific illness | Plan 1: 24 months | Plan 2: 36 months" in containing(chunks, "24 months").text


def test_table_numbers_are_not_mistaken_for_page_numbers(tmp_path):
    text = "\n".join(c.text for c in benefits_policy(tmp_path))
    assert "Pre/Post Hospitalization | Plan 1: 30/60 | Plan 2: 60/90" in text
    assert "Reinstatements | Plan 1: 3 | Plan 2: 5" in text


def test_benefit_table_is_cited_by_name_and_part(tmp_path):
    assert containing(benefits_policy(tmp_path), "24 months").clause == "Table of Benefits (Waiting periods)"


def test_clause_that_defers_to_the_policy_schedule_leads_to_the_benefit_table(tmp_path):
    chunks = [c.__dict__ for c in benefits_policy(tmp_path)]
    clause = next(c for c in chunks if c["label"] == "Excl02")
    first, _ = PolicyIndex(chunks).follow_refs(clause)[0]
    assert "24 months" in first["text"]


def test_letterhead_and_page_numbers_are_removed_from_every_page(tmp_path):
    """Bajaj's letterhead is 8 lines tall; only the first 4 were removed."""
    doc = pymupdf.open()
    for n in range(1, 6):
        page = doc.new_page()
        for i in range(8):
            page.insert_text((EDGE, 20 + 11 * i), f"Example Insurer contact line {'abcdefgh'[i]}", fontsize=8)
        page.insert_text((EDGE, 130), f"{n}. Clause number {n}", fontsize=10)
        for i in range(3):
            page.insert_text((EDGE, 146 + 14 * i), f"Terms that apply to clause {n}, sentence {i}, in enough words to look real.", fontsize=10)
        page.insert_text((300, 825), str(n), fontsize=8)
    doc.save(tmp_path / "policy.pdf")
    chunks = ingest_dir(tmp_path, tmp_path / "data")
    assert not any("contact line" in c.text for c in chunks)
    assert all(not line.isdigit() for c in chunks for line in c.text.splitlines())
    assert len(chunks) == 5


def test_table_title_is_not_attributed_to_the_first_plan(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    for n, text in enumerate([*OPENING, "Table of Benefits"]):
        page.insert_text((EDGE, 60 + 14 * n), text, fontsize=10)
    draw_table(page, 110, [150, 110, 110], [
        ["Plan Name", "Example Care", ""], ["Sub-Plan Name", "Plan 1", "Plan 2"], ["Ambulance", "Rs 2,000", "Rs 3,000"]])
    doc.save(tmp_path / "policy.pdf")
    chunks = ingest_dir(tmp_path, tmp_path / "data")
    assert "Plan Name | Example Care\n" in containing(chunks, "Example Care").text


def test_a_web_page_saved_as_pdf_is_refused(tmp_path, capsys):
    """An insurer's 'request blocked' page was indexed as a policy."""
    write_pdf(tmp_path / "good.pdf", [[(EDGE, "1. Ambulance"), (EDGE, "We pay for road ambulance.")]])
    (tmp_path / "blocked.pdf").write_text("<!DOCTYPE html><html><body>406 Not Acceptable" + " blocked" * 50 + "</body></html>")
    chunks = ingest_dir(tmp_path, tmp_path / "data")
    assert {c.policy for c in chunks} == {"good"}
    assert "blocked.pdf is not a PDF" in capsys.readouterr().out


def test_a_damaged_pdf_is_reported_and_the_others_still_load(tmp_path, capsys):
    write_pdf(tmp_path / "good.pdf", [[(EDGE, "1. Ambulance"), (EDGE, "We pay for road ambulance.")]])
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.7\nnothing useful follows")
    chunks = ingest_dir(tmp_path, tmp_path / "data")
    assert {c.policy for c in chunks} == {"good"}
    assert "broken.pdf" in capsys.readouterr().out


def test_the_same_file_twice_is_loaded_once(tmp_path, capsys):
    write_pdf(tmp_path / "a.pdf", [[(EDGE, "1. Ambulance"), (EDGE, "We pay for road ambulance.")]])
    (tmp_path / "b.pdf").write_bytes((tmp_path / "a.pdf").read_bytes())
    chunks = ingest_dir(tmp_path, tmp_path / "data")
    assert {c.policy for c in chunks} == {"a"}
    assert "b.pdf is the same file as a.pdf" in capsys.readouterr().out


def test_report_warns_about_a_missing_clause_number(tmp_path, capsys):
    ingest(tmp_path, [[
        (EDGE, "SECTION C) COVERAGE"), (EDGE, "1. Ambulance"), (EDGE, "We pay for road ambulance."),
        (EDGE, "2. Day Care"), (EDGE, "We pay for day care."), (EDGE, "5. Organ Donor"), (EDGE, "We pay for the donor."),
    ]])
    assert "Section C: no clause found for 3, 4" in capsys.readouterr().out


def test_report_warns_when_one_clause_swallows_many_pages(tmp_path, capsys):
    """This is how the Excl01 mistake looked: one 'clause' running over six pages."""
    ingest(tmp_path, [[(EDGE, "1. Ambulance"), (EDGE, "We pay for road ambulance.")]] + [[(EDGE, f"More text on sheet {w}.")] for w in ("a", "b", "c", "d", "e")])
    assert "clause 1 (Ambulance) runs over 6 pages" in capsys.readouterr().out


def test_report_names_pages_that_have_no_text(tmp_path, capsys):
    ingest(tmp_path, [[(EDGE, "1. Ambulance"), *[(EDGE, "We pay for a road ambulance to the nearest hospital.")] * 4]])
    with pymupdf.open(tmp_path / "policy.pdf") as doc:
        doc.new_page()
        doc.save(tmp_path / "policy2.pdf")
    (tmp_path / "policy.pdf").unlink()
    ingest_dir(tmp_path, tmp_path / "data")
    assert "almost no text on page 2" in capsys.readouterr().out


def test_an_oversized_file_is_refused(tmp_path, capsys, monkeypatch):
    write_pdf(tmp_path / "good.pdf", [[(EDGE, "1. Ambulance"), (EDGE, "We pay for road ambulance.")]])
    (tmp_path / "huge.pdf").write_bytes(b"%PDF-1.7" + b"0" * 200_000)
    monkeypatch.setattr("policyqa.ingest.MAX_MB", 0.1)
    assert {c.policy for c in ingest_dir(tmp_path, tmp_path / "data")} == {"good"}
    assert "huge.pdf is larger than" in capsys.readouterr().out


def test_words_the_table_reader_misses_are_kept(tmp_path, monkeypatch):
    """On Bajaj page 26 a merged cell came back empty and its words were lost."""
    monkeypatch.setattr(pymupdf.table.Table, "extract", lambda self, **_: [["Sub-Plan Name", "Plan 1", "Plan 2"], ["Waiting", None, None]])
    assert "36 months" in "\n".join(c.text for c in benefits_policy(tmp_path))


def test_policy_schedule_does_not_lead_to_a_definition_that_mentions_it(tmp_path):
    chunks = [c.__dict__ for c in ingest(tmp_path, [[
        (EDGE, "SECTION B) DEFINITIONS"), (EDGE, "26. Your Family named in the Policy Schedule means the insured members."),
        (EDGE, "SECTION C) COVERAGE"), (EDGE, "1. Room Rent"), (EDGE, "We pay up to the limit in the Policy Schedule."),
    ]])]
    room = next(c for c in chunks if "Room Rent" in c["heading"])
    assert PolicyIndex(chunks).follow_refs(room) == []


# ---------------------------------------------------------------- ICICI: a contents list, and sections lettered a., b., c.
CONTENTS = [(EDGE, "Contents")] + [(EDGE, f"{n}. {name} ...................................... {p}") for n, name, p in
                                   [(1, "Hospital Treatment", 2), (2, "Home Treatment", 2), (3, "Day Care", 2), (4, "Eye Tests", 3), (6, "Refill", 3)]]
CONTENTS.insert(5, (EDGE, "5. A long heading that runs on to"))
CONTENTS.insert(6, (EDGE, "a second line"))


def lettered_policy(tmp_path):
    return ingest(tmp_path, [CONTENTS, [
        (EDGE, "d. BENEFITS COVERED UNDER THE POLICY"), (EDGE, "Cover differs between plans."), (EDGE, "A. Basic Cover"),
        (EDGE, "1. Hospital Treatment", "bold"), (EDGE, "We pay for treatment in a hospital."),
        (EDGE, "2. Herbal Hospital Care", "bold"), (EDGE, "We pay for herbal care up to the amount in the Policy Schedule provided that"),
        (NESTED, "i. The person stays in a herbal hospital."), (NESTED, "ii. Cover is on a reimbursement basis."),
        (EDGE, "3. Refill", "bold"), (EDGE, "We refill the sum insured subject to these conditions:"),
        (NESTED, "i. Earlier claims used it up."), (NESTED, "ii. It is not used for the first claim."), (NESTED, "Annexure I;Surgical appliances are paid for."),
    ], [
        (NESTED, "iii. Nothing is carried to the next year."),
        (EDGE, "B. Optional Covers"), (EDGE, "1. Daily Cash", "bold"), (EDGE, "We pay a fixed sum for each day."),
        (EDGE, "e. EXCLUSIONS UNDER THE POLICY"), (NESTED, "1. Code- Excl03: 30-day waiting period", "bold"), (NESTED, "Illness in the first 30 days is excluded."),
        (NESTED, "2. Permanent Exclusions", "bold"), (NESTED, "i. Code- Excl08: Cosmetic Surgery", "bold"), (NESTED, "Surgery to change appearance is excluded."),
        (NESTED, "ii. Code- Excl09: Adventure Sports", "bold"), (NESTED, "Professionals are excluded."),
        (NESTED, "ii. Specific Exclusion (other than those above)", "bold"), (NESTED, "a. Crutches are excluded."),
    ]])


def test_a_contents_list_does_not_use_up_the_clause_numbers(tmp_path):
    chunks = lettered_policy(tmp_path)
    assert containing(chunks, "treatment in a hospital").clause == "Section d.A, clause 1 (Hospital Treatment)"
    assert not any("....." in c.text or "a second line" in c.text for c in chunks)


def test_roman_conditions_stay_in_their_own_clause_with_the_right_pages(tmp_path):
    chunks = lettered_policy(tmp_path)
    herbal, refill = containing(chunks, "herbal care up to"), containing(chunks, "refill the sum")
    assert herbal.label == "2" and "ii. Cover is on" in herbal.text and "Earlier claims" not in herbal.text and (herbal.page_start, herbal.page_end) == (2, 2)
    assert refill.label == "3" and "iii. Nothing is carried" in refill.text and "Daily Cash" not in refill.text and (refill.page_start, refill.page_end) == (2, 3)


def test_the_same_number_under_basic_and_optional_covers_is_cited_differently(tmp_path):
    assert containing(lettered_policy(tmp_path), "fixed sum for each day").clause == "Section d.B, clause 1 (Daily Cash)"


def test_an_annexure_named_inside_a_sentence_is_not_a_heading(tmp_path):
    assert containing(lettered_policy(tmp_path), "Surgical appliances").label == "3"


def test_exclusions_numbered_in_roman_are_cited_by_their_code(tmp_path):
    chunks = lettered_policy(tmp_path)
    assert containing(chunks, "change appearance").label == "Excl08" and containing(chunks, "Professionals").label == "Excl09"
    assert containing(chunks, "Crutches").clause == "Section e.ii (Specific Exclusion)"


def test_a_heading_indented_further_than_its_own_text_is_still_the_next_clause(tmp_path):
    """ICICI's clause 14 is printed further right than the clauses around it."""
    chunks = ingest(tmp_path, [[
        (EDGE, "SECTION C) COVERAGE"), (EDGE, "13. Wellness", "bold"), (EDGE, "We reward healthy habits such as:"),
        (NESTED, "1. walking each day"), (NESTED, "2. sleeping well"),
        (NESTED + 40, "14. Loyalty Bonus"), (NESTED, "We add a bonus at each renewal."), (EDGE, "15. Check-up", "bold"), (EDGE, "We pay for one check-up."),
    ]])
    assert containing(chunks, "bonus at each renewal").clause == "Section C, clause 14 (Loyalty Bonus)" and containing(chunks, "sleeping well").label == "13"


def two_columns(path, pages):
    """Each page is a (left, right) pair of columns. Star Health prints its wording this way."""
    doc = pymupdf.open()
    for columns in pages:
        page = doc.new_page()
        for start, lines in zip((40, 310), columns):
            for n, (indent, text) in enumerate(lines):
                page.insert_text((start + indent, 100 + 16 * n), text, fontsize=10)
    doc.save(path)


def test_clauses_at_the_top_of_a_right_hand_column_are_found(tmp_path):
    """Star lost 48 of its 95 clauses: the right-hand column looked like a list nested in the left one."""
    fill = [(20, f"Further wording that belongs to the clause, line {n}.") for n in range(14)]
    left = [(0, "A. EXCLUSIONS"), (0, "1. Rest Cure"), (20, "Bed rest alone is not paid."), *fill]
    right = [(0, "2. Weight Control"), (20, "Surgery for weight has conditions."), (20, "1. a listed operation"), *fill]
    more = [(0, "3. Cosmetic Surgery"), (20, "Changing how you look is not paid."), *fill]
    last = [(0, "4. Adventure Sports"), (20, "Professional diving is not paid."), *fill]
    two_columns(tmp_path / "policy.pdf", [(left, right), (more, last)])
    chunks = ingest_dir(tmp_path, tmp_path / "data")
    assert containing(chunks, "Surgery for weight").clause == "Section A, clause 2 (Weight Control)"
    assert containing(chunks, "a listed operation").label == "2"
    assert containing(chunks, "how you look").label == "3" and containing(chunks, "Professional diving").label == "4"


def test_a_law_quoted_at_the_start_of_a_line_is_not_a_section(tmp_path):
    chunks = ingest(tmp_path, [[
        (EDGE, "A. DEFINITIONS"), (EDGE, "Hospital means an institution registered under the schedule of"),
        (EDGE, "Section 56 (1) of the said Act or complies with the minimum criteria below."),
        (EDGE, "B.COVERAGE"), (EDGE, "1. Day Care Treatment"), (EDGE, "We pay for treatment that needs less than a day."),
    ]])
    assert not any("Section 56" in c.clause for c in chunks)
    assert containing(chunks, "less than a day").clause == "Section B, clause 1 (Day Care Treatment)"


def test_a_lettered_point_inside_a_clause_is_not_the_next_section(tmp_path):
    """Star's Excl02 has points A to F, and "D. The waiting period..." was taken for Section D."""
    chunks = ingest(tmp_path, [[
        (EDGE, "A. COVERAGE"), (EDGE, "1. Day Care Treatment"), (EDGE, "We pay for short treatment."),
        (EDGE, "B. EXCLUSIONS"), (EDGE, "1. Specified disease waiting period - Code Excl 02"),
        (NESTED, "A. Listed treatment is excluded for 24 months."), (NESTED, "B. A higher sum insured starts it afresh."),
        (NESTED, "C. The waiting period applies even if the illness is declared"),
        (EDGE, "2. Investigation - Code Excl 04"), (EDGE, "Admission only for tests is not paid."),
        (200, "C. CONDITIONS"), (EDGE, "1. Fraud"), (EDGE, "A false claim ends the policy."),
    ]])
    assert containing(chunks, "even if the illness").clause == "Section B, Excl02 (Specified disease waiting period)"
    assert containing(chunks, "only for tests").clause == "Section B, Excl04 (Investigation)"
    assert containing(chunks, "false claim").clause == "Section C, clause 1 (Fraud)"


def test_an_exclusion_code_printed_after_the_clause_is_its_label(tmp_path):
    chunks = ingest(tmp_path, [[
        (EDGE, "A. EXCLUSIONS"), (EDGE, "1. Therapies that are not proven, in any of the forms named here,"),
        (EDGE, "whether they are given as an in-patient or at home,"), (EDGE, "including any similar therapy that is offered,"),
        (EDGE, "and any course that follows - Code - Excl 26."),
        (EDGE, "2. Dental treatment, see also Code Excl 08 and Code Excl 09,"), (EDGE, "and all other work on teeth or gums of any kind,"),
        (EDGE, "whether or not a dentist"), (EDGE, "advises it, is not payable."),
    ]])
    assert containing(chunks, "not proven").label == "Excl26" and containing(chunks, "not proven").number == 1


def test_a_heading_in_capitals_does_not_break_a_run_of_clause_numbers(tmp_path):
    """Star prints ILLUSTRATION OF BENEFITS between clauses 30 and 31, and clause 31 lost its section."""
    chunks = ingest(tmp_path, [[
        (EDGE, "A. COVERAGE"), (EDGE, "1. Wellness Program"), (EDGE, "Points are earned by walking."),
        (EDGE, "ILLUSTRATION OF BENEFITS"), (EDGE, "Suresh walks each day and earns a discount."),
        (EDGE, "2. Optional Deductible"), (EDGE, "The premium is lower with a deductible."),
    ]])
    assert containing(chunks, "Suresh").clause == "Illustration Of Benefits"
    assert containing(chunks, "premium is lower").clause == "Section A, clause 2 (Optional Deductible)"


def test_a_value_shared_by_several_plans_names_them_all(tmp_path):
    """Star's 10% co-payment applies to every sum insured, but was read as "5 lakhs: Co-payment of 10%"."""
    doc = pymupdf.open()
    page = doc.new_page()
    for n, text in enumerate([*OPENING, "Table of Benefit:"]):
        page.insert_text((EDGE, 60 + 14 * n), text, fontsize=10)
    widths = [150, 100, 100, 100]
    draw_table(page, 110, widths, [["Benefit", "Plan 1", "Plan 2", "Plan 3"], ["Reinstatements", "3", "5", "7"], ["Check-ups", "1", "2", "3"]])
    boxes = page.find_tables().tables[0].rows
    top, height = boxes[-1].bbox[3], boxes[-1].bbox[3] - boxes[-1].bbox[1]
    left = boxes[0].bbox[0]
    page.draw_rect(pymupdf.Rect(left, top, left + 150, top + height))
    page.draw_rect(pymupdf.Rect(left + 150, top, left + 450, top + height))
    page.insert_text((left + 5, top + height - 6), "Co-payment", fontsize=10)
    page.insert_text((left + 155, top + height - 6), "10% of each claim", fontsize=10)
    doc.save(tmp_path / "policy.pdf")
    text = "\n".join(c.text for c in ingest_dir(tmp_path, tmp_path / "data"))
    assert "Co-payment | Plan 1 to Plan 3: 10% of each claim" in text and "Reinstatements | Plan 1: 3 | Plan 2: 5" in text


def test_amounts_are_never_taken_for_column_titles():
    """Star's check-up table has its titles on two rows, and its limits were read as "1,500: 5,000"."""
    from policyqa.ingest import _column_titles
    split = [["Sum Insured (Rs.)", "Limit Up to (Rs.)", ""], ["", "Individual", "Floater"], ["5,00,000", "1,500", "2,500"], ["7,50,000", "1,500", "2,500"]]
    assert _column_titles(split) == (1, ["Sum Insured (Rs.)", "Individual", "Floater"])
    assert _column_titles([["Schedule", "", ""], ["S.No", "Benefit", "5 lakhs"], ["1", "Room", "Actuals"]]) == (1, ["S.No", "Benefit", "5 lakhs"])
    assert _column_titles([["5,00,000", "1,500", "2,500"], ["7,50,000", "1,500", "2,500"]]) is None

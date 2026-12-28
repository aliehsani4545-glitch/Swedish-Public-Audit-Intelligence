"""Tests for the analysis. The report is a small PDF created by the tests, with the layout of a real report."""

import pymupdf
import pytest

from audit_intelligence.analysis import AMOUNT, CONCLUSION, PROBLEM, RECOMMENDATION, RISK, analyse, main
from audit_intelligence.pdf_reader import read_pdf

CHAPTER, SECTION, BODY, NOTE = 18, 14, 11, 8.5


def make_report(path, pages):
    """Create a PDF. Each page is a list of (text size, text); every item becomes its own block."""
    document = pymupdf.open()
    for items in pages:
        page = document.new_page()
        y = 60
        for size, text in items:
            page.insert_text((60, y), text, fontsize=size)
            y += 40 + 14 * text.count("\n")
    document.set_page_labels([{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 11}])
    document.save(path)
    document.close()
    return path


@pytest.fixture
def report_path(tmp_path):
    return make_report(
        tmp_path / "report.pdf",
        [
            [
                (CHAPTER, "Sammanfattning"),
                (BODY, "Riksrevisionen bedömer att arbetet fungerar. Rutinerna är kända."),
                (SECTION, "Rekommendationer"),
                (BODY, "\x95 Inför gemensamma\nrutiner."),
            ],
            [
                (CHAPTER, "1 Bakgrund"),
                (BODY, "Flera myndigheter saknar en plan, se bl.a. Statens Servicecenter. Allt annat är i ordning."),
                (BODY, "Det finns en risk för att arbetet"),
                (NOTE, "Kostnaden beräknas till 40 miljarder kronor."),
            ],
            [
                (BODY, "avstannar helt. Nästa steg är planerat."),
                (BODY, "Ett historiskt och teoretiskt perspektiv räcker inte."),
                (CHAPTER, "2 Slutsatser och rekommendationer"),
                (SECTION, "2.1 Rekommendationer"),
                (12.5, "Till regeringen"),
                (BODY, "\x95 Inför gemensamma\nrutiner."),
            ],
            [
                (CHAPTER, "Referenslista"),
                (BODY, "Brister och risker i staten, 2020."),
            ],
        ],
    )


@pytest.fixture
def findings(report_path):
    return analyse(read_pdf(report_path))


def by_category(findings, category):
    return [finding for finding in findings if finding.category == category]


def test_repeated_recommendation_is_one_finding_with_both_pages(findings):
    (finding,) = by_category(findings, RECOMMENDATION)
    assert finding.text == "Inför gemensamma rutiner."
    assert finding.pages == (1, 3)
    assert finding.is_key


def test_conclusion_is_only_the_sentence_where_the_auditor_speaks(findings):
    (finding,) = by_category(findings, CONCLUSION)
    assert finding.text == "Riksrevisionen bedömer att arbetet fungerar."
    assert finding.section == "Sammanfattning"
    assert finding.is_key


def test_abbreviation_does_not_end_the_sentence_and_reference_list_is_skipped(findings):
    (finding,) = by_category(findings, PROBLEM)
    assert finding.text == "Flera myndigheter saknar en plan, se bl.a. Statens Servicecenter."
    assert finding.pages == (2,)
    assert finding.section == "1 Bakgrund"
    assert not finding.is_key


def test_sentence_across_a_page_break_is_joined_and_cites_both_pages(findings):
    (finding,) = by_category(findings, RISK)
    assert finding.text == "Det finns en risk för att arbetet avstannar helt."
    assert finding.pages == (2, 3)


def test_amount_in_small_text_is_found(findings):
    (finding,) = by_category(findings, AMOUNT)
    assert finding.text == "Kostnaden beräknas till 40 miljarder kronor."


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Det kostade 95 000 kronor per person.", 1),
        ("Det kostade 1,5 miljoner kronor.", 1),
        ("Det kostade 12 mnkr.", 1),
        ("Det var 95 000 personer.", 0),
        ("Andelen var 9 procent.", 0),
    ],
)
def test_amounts_need_a_currency(tmp_path, text, expected):
    report = read_pdf(make_report(tmp_path / "r.pdf", [[(BODY, text)]]))
    assert len(by_category(analyse(report), AMOUNT)) == expected


def test_footnote_markers_are_removed_but_other_numbers_are_kept(tmp_path):
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 60), "Riksrevisionen bedömer att 25 myndigheter", fontsize=11)
    page.insert_text((282, 56), "12", fontsize=6)
    page.insert_text((290, 60), "saknar planer.", fontsize=11)
    document.save(tmp_path / "r.pdf")
    (finding,) = by_category(analyse(read_pdf(tmp_path / "r.pdf")), CONCLUSION)
    assert "25 myndigheter" in finding.text
    assert "12" not in finding.text


def test_citation_shows_page_label_and_pdf_page(report_path, tmp_path):
    assert read_pdf(report_path).cite((2, 3)) == "p. 12, 13 (PDF page 2, 3)"
    unlabelled = read_pdf(make_report(tmp_path / "r.pdf", [[(BODY, "Text.")]]))
    assert unlabelled.cite((1,)).endswith("(PDF page 1)")


def test_command_line_hides_other_chapters_unless_asked(report_path, capsys):
    assert main([str(report_path), "--category", PROBLEM]) == 0
    assert "0 of 1 shown" in capsys.readouterr().out
    assert main([str(report_path), "--category", PROBLEM, "--all"]) == 0
    output = capsys.readouterr().out
    assert "Flera myndigheter saknar en plan" in output
    assert "[p. 12 (PDF page 2); 1 Bakgrund]" in output


def test_command_line_error(tmp_path, capsys):
    assert main([str(tmp_path / "missing.pdf")]) == 1
    assert capsys.readouterr().err.startswith("Error:")

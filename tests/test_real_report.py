"""Checks against the real report RiR 2026:29. They are skipped if the PDF has not been downloaded."""

from pathlib import Path

import pytest

from audit_intelligence.analysis import AMOUNT, RECOMMENDATION, analyse
from audit_intelligence.pdf_reader import read_pdf
from audit_intelligence.search import SearchIndex
from evaluation.evaluate import QUESTIONS, finds_page, is_verbatim

PDF = Path(__file__).parent.parent / "data" / "reports" / QUESTIONS["report"]
pytestmark = pytest.mark.skipif(not PDF.exists(), reason=f"{PDF.name} has not been downloaded")


@pytest.fixture(scope="module")
def report():
    return read_pdf(PDF)


def test_every_page_is_read(report):
    assert len(report.pages) == 74
    assert report.empty_pages == [4]
    assert not report.repaired


def test_page_labels_match_the_printed_numbers(report):
    checked = 0
    for page in report.pages:
        header = page.text.split("\n")[0]
        if "Riksrevisionen" in header and any(character.isdigit() for character in header):
            assert page.label == "".join(character for character in header if character.isdigit())
            checked += 1
    assert checked > 60


def test_all_recommendations_are_found_with_both_places(report):
    recommendations = [finding for finding in analyse(report) if finding.category == RECOMMENDATION]
    assert [finding.text.split()[0] for finding in recommendations] == ["Ställ", "Identifiera", "Överväg"]
    assert all(finding.pages == (7, 67) for finding in recommendations)


def test_main_amount_is_found(report):
    amounts = [finding for finding in analyse(report) if finding.category == AMOUNT]
    assert any("40–60 miljarder kronor" in finding.text and finding.pages == (17,) for finding in amounts)


def test_every_quote_is_on_its_page(report):
    assert [finding for finding in analyse(report) if not is_verbatim(report, finding)] == []


def test_search_finds_most_answers(report):
    index = SearchIndex(report)
    hits = [finds_page(index, question) for question in QUESTIONS["answerable"]]
    assert sum(hits) >= 0.8 * len(hits)

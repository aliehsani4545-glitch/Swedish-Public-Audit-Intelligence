"""Tests for the measurements in the evaluation."""

import pytest

from audit_intelligence.analysis import RISK, Finding
from audit_intelligence.assistant import Answer, Statement
from audit_intelligence.pdf_reader import Page, Report
from audit_intelligence.search import Sentence
from evaluation.evaluate import QUESTIONS, cites_page, has_facts, is_verbatim

QUESTION = {"question": "?", "pages": [5], "facts": [["40"], ["kostnad", "utgift"]]}


def answer(text, page=5):
    return Answer((Statement(text, (Sentence("Citat.", (page,)),)),), removed=0)


@pytest.mark.parametrize(
    ("text", "expected"), [("En Kostnad på 40.", True), ("En utgift på 40.", True), ("Kostnad.", False), ("40.", False)]
)
def test_every_fact_is_needed_in_one_of_its_wordings(text, expected):
    assert has_facts(answer(text), QUESTION) is expected


def test_citation_must_be_a_page_with_the_answer():
    assert cites_page(answer("x", page=5), QUESTION)
    assert not cites_page(answer("x", page=6), QUESTION)
    assert not cites_page(Answer((), 0), QUESTION)


@pytest.mark.parametrize(
    ("text", "pages", "expected"),
    [
        ("En risk finns.", (1,), True),
        ("En risk finns.", (2,), False),
        ("Risken är stor i år.", (1, 2), True),  # Divided between the pages.
        ("Risken är liten i år.", (1, 2), False),
    ],
)
def test_quote_must_be_on_its_pages(text, pages, expected):
    texts = ["En risk\nfinns.1 Risken är stor", "i år. Slut."]
    report = Report("r.pdf", "", tuple(Page(i, "", t) for i, t in enumerate(texts, start=1)), (), False)
    assert is_verbatim(report, Finding(RISK, text, pages, "", True)) is expected


def test_questions_are_complete():
    for question in QUESTIONS["answerable"]:
        assert question["pages"]
        assert question["facts"]
        assert all(question["facts"])

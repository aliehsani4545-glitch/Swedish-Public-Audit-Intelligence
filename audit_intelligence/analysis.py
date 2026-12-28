"""Find problems, risks, conclusions, amounts and recommendations in a report.

Every finding is a sentence or list item quoted from the report, with its pages. Nothing is rewritten or
interpreted. Fixed word rules choose the sentences, so a finding means "the report uses this wording here".

    python -m audit_intelligence.analysis data/reports/rir-2026-29.pdf
    python -m audit_intelligence.analysis data/reports/rir-2026-29.pdf --category risk --all
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, replace

from audit_intelligence.pdf_reader import BODY, HEADING, Paragraph, PdfReadError, Report, read_pdf

RECOMMENDATION = "recommendation"
CONCLUSION = "conclusion"
PROBLEM = "problem"
RISK = "risk"
AMOUNT = "amount"
CATEGORIES = (RECOMMENDATION, CONCLUSION, PROBLEM, RISK, AMOUNT)

_RULES = {
    # The auditor speaks in its own name.
    CONCLUSION: re.compile(
        r"\b(?:Riksrevisionen (?:bedömer|konstaterar|anser|gör bedömningen|drar slutsatsen)"
        r"|Riksrevisionens (?:samlade |övergripande )?(?:bedömning|slutsats)"
        r"|[Gg]ranskning(?:en)? (?:visar|har visat|har identifierat)"
        r"|[Vv]år (?:samlade |övergripande )?(?:bedömning|slutsats)"
        r"|[Vv]i (?:bedömer|drar slutsatsen))\b"
    ),
    PROBLEM: re.compile(
        r"\b(?:brist(?:en|er|erna|ande|fällig\w*)?|\w+brist(?:en|er)?|saknar|saknas|svårt|svårare"
        r"|svårighet(?:er|erna)?|otillräcklig\w*|försvårar?|försvåras|försämrar|hämmas"
        r"|inte (?:\w+ )?tillräcklig\w*|i (?:låg|begränsad) utsträckning)\b",
        re.IGNORECASE,
    ),
    RISK: re.compile(r"\b(?:\w+s)?risk(?:en|er|erna|era|erar)?\b", re.IGNORECASE),
    AMOUNT: re.compile(
        r"\d[\d\s,.–-]*(?:(?:tusen|miljon(?:er)?|miljard(?:er)?)(?: svenska)? kronor|kronor|kr|tkr|mnkr|mdkr)\b",
        re.IGNORECASE,
    ),
}

_KEY_CHAPTERS = re.compile(r"sammanfattning|slutsats", re.IGNORECASE)
_SKIPPED_CHAPTERS = re.compile(r"^(?:innehåll|ordlista|referens|käll)", re.IGNORECASE)
_BULLET = re.compile(r"^[•▪●‣–]\s*")

# A full stop after these does not end a sentence.
_ABBREVIATIONS = re.compile(
    r"(?:\b(?:bl\.a|t\.ex|m\.m|m\.fl|s\.k|d\.v\.s|dvs|osv|etc|ca|jfr|kap|nr|prop|bet|skr|rskr|dnr|utg\.omr|resp|s)"
    r"|\b[A-ZÅÄÖ])\.$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Finding:
    """A quote from the report that matches a category."""

    category: str
    text: str  # Quoted from the report, without line breaks and footnote markers.
    pages: tuple[int, ...]  # Every PDF page the quote is on, starting at 1.
    section: str  # The nearest heading above the quote.
    is_key: bool  # True in the summary or the conclusions, where the auditor states its results.


@dataclass(frozen=True)
class _Passage:
    """Text that belongs together, and where in it each page starts."""

    text: str
    page_starts: tuple[tuple[int, int], ...]  # (position in text, page)
    headings: tuple[str, ...]  # From chapter down to the nearest heading.
    kind: str

    def pages(self, start: int, end: int) -> tuple[int, ...]:
        result = []
        for index, (position, page) in enumerate(self.page_starts):
            next_position = self.page_starts[index + 1][0] if index + 1 < len(self.page_starts) else len(self.text)
            if position < end and next_position > start and page not in result:
                result.append(page)
        return tuple(result)


def _passages(report: Report) -> list[_Passage]:
    """Combine paragraphs that were split, for example by a page break, and note the headings above them."""
    passages: list[_Passage] = []
    headings: list[tuple[float, str]] = []
    open_body: int | None = None  # Index of the body passage that the next paragraph may continue.

    for paragraph in report.paragraphs:
        if paragraph.kind == HEADING:
            headings = [item for item in headings if item[0] > paragraph.size]
            headings.append((paragraph.size, paragraph.text))
            open_body = None
        elif paragraph.kind == BODY:
            previous = passages[open_body] if open_body is not None else None
            if previous and paragraph.text[0].islower() and not re.search(r"[.!?:]$", previous.text):
                start = len(previous.text) + 1
                passages[open_body] = replace(
                    previous,
                    text=f"{previous.text} {paragraph.text}",
                    page_starts=(*previous.page_starts, (start, paragraph.page)),
                )
                continue
            open_body = len(passages)
            passages.append(_passage(paragraph, headings))
        else:
            passages.append(_passage(paragraph, headings))
    return passages


def _passage(paragraph: Paragraph, headings: list[tuple[float, str]]) -> _Passage:
    titles = tuple(title for _, title in headings)
    return _Passage(paragraph.text, ((0, paragraph.page),), titles, paragraph.kind)


def _sentences(text: str) -> Iterator[tuple[int, int]]:
    """Yield the start and end position of each sentence."""
    start = 0
    for match in re.finditer(r"[.!?][\"”)]?(?=\s+[\"”(]?[A-ZÅÄÖ0-9])", text):
        if text[match.start()] == "." and _ABBREVIATIONS.search(text[start : match.start() + 1]):
            continue
        yield start, match.end()
        start = match.end() + 1
    if start < len(text):
        yield start, len(text)


def analyse(report: Report) -> list[Finding]:
    """Return all findings in the order they appear. A quote that is repeated gives one finding with all pages."""
    findings: dict[tuple[str, str], Finding] = {}

    def add(category: str, text: str, pages: tuple[int, ...], passage: _Passage) -> None:
        section = passage.headings[-1] if passage.headings else ""
        is_key = any(_KEY_CHAPTERS.search(title) for title in passage.headings)
        known = findings.get((category, text))
        if known:
            pages = tuple(sorted({*known.pages, *pages}))
            if is_key and not known.is_key:
                known = replace(known, section=section, is_key=True)
            findings[category, text] = replace(known, pages=pages)
        else:
            findings[category, text] = Finding(category, text, pages, section, is_key)

    for passage in _passages(report):
        if any(_SKIPPED_CHAPTERS.search(title) for title in passage.headings):
            continue

        bullet = _BULLET.match(passage.text)
        # The heading may have a subheading for the recipient, such as "Till regeringen".
        in_recommendations = any("rekommendation" in title.lower() for title in passage.headings[-2:])
        if bullet and passage.kind == BODY and in_recommendations:
            add(RECOMMENDATION, passage.text[bullet.end() :], passage.pages(0, len(passage.text)), passage)
            continue

        for start, end in _sentences(passage.text):
            sentence = passage.text[start:end].strip()
            for category, rule in _RULES.items():
                # Notes, captions and tables are only searched for amounts, and only in full sentences.
                if passage.kind != BODY and (category != AMOUNT or sentence[-1] not in ".!?"):
                    continue
                if rule.search(sentence):
                    add(category, sentence, passage.pages(start, end), passage)
    return list(findings.values())


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find problems, risks, conclusions, amounts and recommendations.")
    parser.add_argument("pdf", help="path to the PDF file")
    parser.add_argument("--category", choices=CATEGORIES, help="show only this category")
    parser.add_argument(
        "--all", action="store_true", help="include all chapters, not only the summary and the conclusions"
    )
    options = parser.parse_args(arguments)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    try:
        report = read_pdf(options.pdf)
    except PdfReadError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    findings = analyse(report)
    for category in [options.category] if options.category else CATEGORIES:
        matches = [finding for finding in findings if finding.category == category]
        # Amounts are few and mostly outside the conclusions, so they are always shown.
        shown = [f for f in matches if f.is_key or options.all or category == AMOUNT]
        print(f"\n=== {category.upper()}: {len(shown)} of {len(matches)} shown ===")
        for finding in shown:
            print(f"\n- {finding.text}\n  [{report.cite(finding.pages)}; {finding.section}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())

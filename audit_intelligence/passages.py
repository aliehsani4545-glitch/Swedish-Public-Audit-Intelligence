"""Divide a report into passages and sentences that remember their pages."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace

from audit_intelligence.pdf_reader import BODY, HEADING, Paragraph, Report

_SKIPPED_CHAPTERS = re.compile(r"^(?:innehåll|ordlista|referens|käll)", re.IGNORECASE)

# A full stop after these does not end a sentence.
_ABBREVIATIONS = re.compile(
    r"(?:\b(?:bl\.a|t\.ex|m\.m|m\.fl|s\.k|d\.v\.s|dvs|osv|etc|ca|jfr|kap|nr|prop|bet|skr|rskr|dnr|utg\.omr|resp|s)"
    r"|\b[A-ZÅÄÖ])\.$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Passage:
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


def find_passages(report: Report) -> list[Passage]:
    """Combine paragraphs that were split, for example by a page break, and note the headings above them.

    The table of contents, glossary and reference list are left out.
    """
    passages: list[Passage] = []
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
    return [p for p in passages if not any(_SKIPPED_CHAPTERS.search(title) for title in p.headings)]


def _passage(paragraph: Paragraph, headings: list[tuple[float, str]]) -> Passage:
    titles = tuple(title for _, title in headings)
    return Passage(paragraph.text, ((0, paragraph.page),), titles, paragraph.kind)


def find_sentences(text: str) -> Iterator[tuple[int, int]]:
    """Yield the start and end position of each sentence."""
    start = 0
    for match in re.finditer(r"[.!?][\"”)]?(?=\s+[\"”(]?[A-ZÅÄÖ0-9])", text):
        if text[match.start()] == "." and _ABBREVIATIONS.search(text[start : match.start() + 1]):
            continue
        yield start, match.end()
        start = match.end() + 1
    if start < len(text):
        yield start, len(text)

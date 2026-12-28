"""Read a PDF report and keep track of which page every piece of text comes from.

Show a summary, or the text of one page, from the project root:

    python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf
    python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf --page 4
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

# Split ligatures such as "ﬁ" into normal letters so that words can be searched.
_TEXT_FLAGS = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES

# Kinds of paragraphs, decided by how the text size compares with the size most of the report is set in.
BODY = "body"
HEADING = "heading"
NOTE = "note"  # Footnotes
OTHER = "other"  # Tables, captions, page headers and similar

# Problems are reported through PdfReadError and Report.repaired instead of MuPDF's own console messages.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class PdfReadError(Exception):
    """The file cannot be used as a report. The message is written for the user."""


@dataclass(frozen=True)
class Page:
    """One page of a report."""

    number: int  # Position in the PDF file, starting at 1. This is what page references use.
    label: str  # Page label stored in the PDF, or "" if there is none.
    text: str

    @property
    def is_empty(self) -> bool:
        """True if the page has no text, for example a page that is only an image."""
        return not self.text


@dataclass(frozen=True)
class Paragraph:
    """A block of text on one page, without line breaks and footnote markers."""

    page: int  # Position in the PDF file, starting at 1.
    kind: str  # BODY, HEADING, NOTE or OTHER
    size: float  # Text size in points. A larger heading is a higher level.
    text: str


@dataclass(frozen=True)
class Report:
    """The text of a report, page by page."""

    file_name: str
    title: str  # From the PDF metadata, or "" if there is none.
    pages: tuple[Page, ...]
    paragraphs: tuple[Paragraph, ...]  # The same text in reading order, divided by kind.
    repaired: bool  # True if the file was damaged and had to be repaired: content may be missing.

    @property
    def empty_pages(self) -> list[int]:
        """Numbers of the pages without text. Nothing on them can be analysed."""
        return [page.number for page in self.pages if page.is_empty]

    def page(self, number: int) -> Page:
        """Return a page by its number in the PDF, starting at 1."""
        if not 1 <= number <= len(self.pages):
            raise ValueError(f"Page {number} does not exist. The report has {len(self.pages)} pages.")
        return self.pages[number - 1]

    def cite(self, numbers: tuple[int, ...]) -> str:
        """Page reference with the page label first: "p. 4 (PDF page 6)"."""
        pdf = ", ".join(map(str, numbers))
        labels = [self.page(number).label for number in numbers]
        if not all(labels) or labels == [str(number) for number in numbers]:
            return f"PDF page {pdf}"
        return f"p. {', '.join(labels)} (PDF page {pdf})"


def _read_blocks(page: pymupdf.Page) -> list[tuple[float, bool, str]]:
    """Return (text size, starts with a note number, text) for each text block on a page."""
    blocks = []
    for block in page.get_text("dict", flags=_TEXT_FLAGS)["blocks"]:
        spans = [span for line in block.get("lines", []) for span in line["spans"] if span["text"].strip()]
        if not spans:
            continue
        sizes: Counter[float] = Counter()
        for span in spans:
            sizes[round(span["size"], 1)] += len(span["text"].strip())
        size = sizes.most_common(1)[0][0]

        def is_marker(span: dict) -> bool:
            return span["text"].strip().isdigit() and span["size"] < 0.8 * size

        text = ""
        for line in block["lines"]:
            line_text = "".join(span["text"] for span in line["spans"] if not is_marker(span))
            # A line that ends in "it-" continues the word. A line that ends in "informations- " does not.
            text += line_text if line_text.endswith("-") else line_text + " "
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            blocks.append((size, is_marker(spans[0]), text))
    return blocks


def _classify(pages: list[list[tuple[float, bool, str]]]) -> tuple[Paragraph, ...]:
    """Decide the kind of every block. The most common text size in the report is the body text."""
    sizes: Counter[float] = Counter()
    for blocks in pages:
        for size, _, text in blocks:
            sizes[size] += len(text)
    if not sizes:
        return ()
    body_size = sizes.most_common(1)[0][0]

    paragraphs = []
    for number, blocks in enumerate(pages, start=1):
        for size, starts_with_marker, text in blocks:
            if body_size - 0.6 <= size < body_size + 1:  # Fact boxes are often set slightly smaller.
                kind = BODY
            elif size >= body_size + 1:
                kind = HEADING
            elif starts_with_marker:
                kind = NOTE
            else:
                kind = OTHER
            paragraphs.append(Paragraph(page=number, kind=kind, size=size, text=text))
    return tuple(paragraphs)


def read_pdf(path: str | Path) -> Report:
    """Read every page of a PDF. Raises PdfReadError if the file cannot be used."""
    path = Path(path)
    if not path.is_file():
        raise PdfReadError(f"File not found: {path}")

    try:
        with path.open("rb") as file:
            is_pdf = b"%PDF-" in file.read(1024)
    except OSError as error:
        raise PdfReadError(f"The file could not be opened: {path.name}") from error
    if not is_pdf:
        raise PdfReadError(f"The file is not a PDF: {path.name}")

    try:
        with pymupdf.open(path, filetype="pdf") as document:
            if document.needs_pass:
                raise PdfReadError(f"The PDF is password-protected: {path.name}")
            pages = tuple(
                Page(
                    number=index,
                    label=page.get_label() or "",
                    text=page.get_text("text", flags=_TEXT_FLAGS).strip(),
                )
                for index, page in enumerate(document, start=1)
            )
            paragraphs = _classify([_read_blocks(page) for page in document])
            title = (document.metadata or {}).get("title") or ""
            repaired = bool(document.is_repaired)
    except PdfReadError:
        raise
    except Exception as error:  # MuPDF raises several unrelated types for damaged files.
        raise PdfReadError(f"The PDF is damaged and could not be read: {path.name}") from error

    if not pages:
        raise PdfReadError(f"The PDF has no pages: {path.name}")
    if all(page.is_empty for page in pages):
        raise PdfReadError(f"The PDF has no readable text. It may be a scanned document: {path.name}")

    return Report(file_name=path.name, title=title.strip(), pages=pages, paragraphs=paragraphs, repaired=repaired)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read a PDF report and show what was extracted.")
    parser.add_argument("pdf", help="path to the PDF file")
    parser.add_argument("--page", type=int, help="show the text of this page (position in the PDF, from 1)")
    options = parser.parse_args(arguments)

    # A Windows console may not support every character in a report.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    try:
        report = read_pdf(options.pdf)
        page = report.page(options.page) if options.page is not None else None
    except (PdfReadError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if page is not None:
        label = f" (label {page.label})" if page.label else ""
        print(f"--- PDF page {page.number}{label} ---")
        print(page.text or "[no text on this page]")
        return 0

    print(f"File:               {report.file_name}")
    print(f"Title:              {report.title or '(none in the PDF)'}")
    print(f"Pages:              {len(report.pages)}")
    print(f"Characters:         {sum(len(p.text) for p in report.pages)}")
    print(f"Pages without text: {', '.join(map(str, report.empty_pages)) or 'none'}")
    if report.repaired:
        print("Warning: the PDF was damaged and has been repaired. Content may be missing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

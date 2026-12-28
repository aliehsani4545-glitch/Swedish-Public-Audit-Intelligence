"""Read a PDF report and keep track of which page every piece of text comes from.

Show a summary, or the text of one page, from the project root:

    python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf
    python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf --page 4
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pymupdf

# Split ligatures such as "ﬁ" into normal letters so that words can be searched.
_TEXT_FLAGS = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES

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
class Report:
    """The text of a report, page by page."""

    file_name: str
    title: str  # From the PDF metadata, or "" if there is none.
    pages: tuple[Page, ...]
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

    return Report(file_name=path.name, title=title.strip(), pages=pages, repaired=repaired)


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

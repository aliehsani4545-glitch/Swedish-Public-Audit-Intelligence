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
from dataclasses import dataclass, replace

from audit_intelligence.passages import Passage, find_passages, find_sentences
from audit_intelligence.pdf_reader import BODY, PdfReadError, Report, read_pdf

RECOMMENDATION = "recommendation"
CONCLUSION = "conclusion"
PROBLEM = "problem"
RISK = "risk"
AMOUNT = "amount"
CATEGORIES = {  # Category and the name shown to the user
    RECOMMENDATION: "Rekommendationer",
    CONCLUSION: "Slutsatser",
    PROBLEM: "Problem",
    RISK: "Risker",
    AMOUNT: "Belopp",
}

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
_BULLET = re.compile(r"^[•▪●‣–]\s*")


@dataclass(frozen=True)
class Finding:
    """A quote from the report that matches a category."""

    category: str
    text: str  # Quoted from the report, without line breaks and footnote markers.
    pages: tuple[int, ...]  # Every PDF page the quote is on, starting at 1.
    section: str  # The nearest heading above the quote.
    is_key: bool  # True in the summary or the conclusions, where the auditor states its results.


def analyse(report: Report) -> list[Finding]:
    """Return all findings in the order they appear. A quote that is repeated gives one finding with all pages."""
    findings: dict[tuple[str, str], Finding] = {}

    def add(category: str, text: str, pages: tuple[int, ...], passage: Passage) -> None:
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

    for passage in find_passages(report):
        bullet = _BULLET.match(passage.text)
        # The heading may have a subheading for the recipient, such as "Till regeringen".
        in_recommendations = any("rekommendation" in title.lower() for title in passage.headings[-2:])
        if bullet and passage.kind == BODY and in_recommendations:
            add(RECOMMENDATION, passage.text[bullet.end() :], passage.pages(0, len(passage.text)), passage)
            continue

        for start, end in find_sentences(passage.text):
            sentence = passage.text[start:end].strip()
            for category, rule in _RULES.items():
                # Notes, captions and tables are only searched for amounts, and only in full sentences.
                if passage.kind != BODY and (category != AMOUNT or sentence[-1] not in ".!?"):
                    continue
                if rule.search(sentence):
                    add(category, sentence, passage.pages(start, end), passage)
    return list(findings.values())


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hitta problem, risker, slutsatser, belopp och rekommendationer.")
    parser.add_argument("pdf", help="sökväg till PDF-filen")
    parser.add_argument("--category", choices=CATEGORIES, help="visa bara den här kategorin")
    parser.add_argument(
        "--all", action="store_true", help="ta med alla kapitel, inte bara sammanfattningen och slutsatserna"
    )
    options = parser.parse_args(arguments)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    try:
        report = read_pdf(options.pdf)
    except PdfReadError as error:
        print(f"Fel: {error}", file=sys.stderr)
        return 1

    findings = analyse(report)
    for category in [options.category] if options.category else CATEGORIES:
        matches = [finding for finding in findings if finding.category == category]
        # Amounts are few and mostly outside the conclusions, so they are always shown.
        shown = [f for f in matches if f.is_key or options.all or category == AMOUNT]
        print(f"\n=== {CATEGORIES[category].upper()}: visar {len(shown)} av {len(matches)} ===")
        for finding in shown:
            print(f"\n- {finding.text}\n  [{report.cite(finding.pages)}; {finding.section}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())

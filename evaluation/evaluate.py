"""Measure the quality of quotes, search and AI answers against questions with known answers.

    python -m evaluation.evaluate data/reports/rir-2026-29.pdf

The result, with every answer, is saved in evaluation/results.md. With --search-only the language model is not used.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import statistics
import sys
import time
from datetime import date
from pathlib import Path

from audit_intelligence.analysis import Finding, analyse
from audit_intelligence.assistant import DEFAULT_MODEL, Answer, answer_question
from audit_intelligence.ollama_client import ModelError
from audit_intelligence.pdf_reader import PdfReadError, Report, read_pdf
from audit_intelligence.search import SearchIndex

FOLDER = Path(__file__).parent
QUESTIONS = json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))
RESULTS = FOLDER / "results.md"


def is_verbatim(report: Report, finding: Finding) -> bool:
    """True if the quote is on its pages, apart from line breaks and footnote markers.

    A quote is either complete on every page (a repetition) or divided between two pages.
    """

    def simplify(text: str) -> str:
        return re.sub(r"[\s\d]+", "", text)

    quote = simplify(finding.text)
    pages = [simplify(report.page(number).text) for number in finding.pages]
    if all(quote in page for page in pages):
        return True
    return len(pages) == 2 and any(quote[:i] in pages[0] and quote[i:] in pages[1] for i in range(1, len(quote)))


def finds_page(index: SearchIndex, question: dict) -> bool:
    """True if the search gives the model at least one page that holds the answer."""
    found = {page for result in index.search(question["question"]) for s in result.sentences for page in s.pages}
    return bool(found & set(question["pages"]))


def has_facts(answer: Answer, question: dict) -> bool:
    """True if the AI's own text has every fact. Each fact is a list of accepted wordings."""
    text = " ".join(statement.text for statement in answer.statements).lower()
    return all(any(wording.lower() in text for wording in fact) for fact in question["facts"])


def cites_page(answer: Answer, question: dict) -> bool:
    """True if at least one quote is from a page that holds the answer."""
    cited = {page for statement in answer.statements for source in statement.sources for page in source.pages}
    return bool(cited & set(question["pages"]))


def _share(values: list[bool]) -> str:
    return f"{sum(values)} of {len(values)}"


def _yes(value: bool) -> str:
    return "yes" if value else "**no**"


def _answer_lines(report: Report, answer: Answer) -> list[str]:
    lines = []
    for statement in answer.statements:
        pages = "; ".join(report.cite(source.pages) for source in statement.sources)
        lines.append(f"- {statement.text} [{pages}]")
    if not lines:
        lines.append("- *No supported answer*")
    if answer.removed:
        lines.append(f"- *Removed by the source check: {answer.removed}*")
    return lines


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the quality of quotes, search and AI answers.")
    parser.add_argument("pdf", help=f"path to {QUESTIONS['report']}")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama model (default: {DEFAULT_MODEL})")
    parser.add_argument("--search-only", action="store_true", help="do not use the language model or save results")
    options = parser.parse_args(arguments)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    try:
        report = read_pdf(options.pdf)
    except PdfReadError as error:
        print(error, file=sys.stderr)
        return 1
    index = SearchIndex(report)
    answerable, unanswerable = QUESTIONS["answerable"], QUESTIONS["unanswerable"]

    verbatim = [is_verbatim(report, finding) for finding in analyse(report)]
    found = [finds_page(index, question) for question in answerable]
    summary = [
        "| Measure | Result |",
        "|---|---|",
        f"| Quotes from the rule-based analysis that are on the cited page | {_share(verbatim)} |",
        f"| Questions where the search finds a page with the answer | {_share(found)} |",
    ]
    if options.search_only:
        print("\n".join(summary))
        for question, hit in zip(answerable, found, strict=True):
            if not hit:
                print(f"Not found: {question['question']}")
        return 0

    facts, citations, refused, seconds, removed = [], [], [], [], 0
    table = ["| Question | Search | Fact in answer | Correct page cited | Seconds |", "|---|---|---|---|---|"]
    details = []
    questions = [*answerable, *({"question": text} for text in unanswerable)]
    for number, question in enumerate(questions, start=1):
        text = question["question"]
        print(f"{number}/{len(questions)} {text}", flush=True)
        start = time.perf_counter()
        try:
            answer = answer_question(index, text, options.model)
        except ModelError as error:
            print(error, file=sys.stderr)
            return 1
        seconds.append(time.perf_counter() - start)
        removed += answer.removed
        details += [f"\n**{text}**\n", *_answer_lines(report, answer)]
        if number <= len(answerable):
            facts.append(has_facts(answer, question))
            citations.append(cites_page(answer, question))
            cells = [_yes(found[number - 1]), _yes(facts[-1]), _yes(citations[-1])]
            table.append(f"| {text} | {' | '.join(cells)} | {seconds[-1]:.0f} |")
        else:
            refused.append(not answer.statements)

    summary += [
        f"| Answers that contain the expected fact | {_share(facts)} |",
        f"| Answers that cite a page with the answer | {_share(citations)} |",
        f"| Questions without an answer in the report that were refused | {_share(refused)} |",
        f"| Statements removed by the source check | {removed} |",
        f"| Median time per question | {statistics.median(seconds):.0f} seconds |",
    ]
    heading = f"Date: {date.today()}. Model: `{options.model}`. System: {platform.system()}, {platform.machine()}."
    content = ["# Evaluation results", "", heading, "", *summary, "", "## Questions with an answer in the report", ""]
    content += [*table, "", "## All answers", ""]
    content.append("The AI wrote the statements. The page references are from the report.")
    RESULTS.write_text("\n".join([*content, *details]) + "\n", encoding="utf-8")
    print("\n" + "\n".join(summary) + f"\n\nSaved in {RESULTS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

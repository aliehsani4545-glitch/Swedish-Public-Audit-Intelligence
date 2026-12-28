"""User interface. Start it from the project root:

    streamlit run app.py
"""

from __future__ import annotations

import re
import tempfile
from collections import Counter
from pathlib import Path

import pymupdf
import streamlit as st

from audit_intelligence import ollama_client
from audit_intelligence.analysis import AMOUNT, CATEGORIES, RECOMMENDATION, Finding, analyse
from audit_intelligence.assistant import DEFAULT_MODEL, answer_question
from audit_intelligence.ollama_client import ModelError
from audit_intelligence.pdf_reader import PdfReadError, Report, read_pdf
from audit_intelligence.search import SearchIndex

REPORTS_FOLDER = Path("data/reports")


@st.cache_resource(show_spinner="Läser rapporten ...", max_entries=5)
def load(file_name: str, data: bytes) -> tuple[Report, list[Finding], SearchIndex]:
    """Read and analyse a report. The result is kept until another report needs the space."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / Path(file_name).name
        path.write_bytes(data)
        report = read_pdf(path)
    return report, analyse(report), SearchIndex(report)


@st.cache_data(show_spinner=False, max_entries=20)
def page_image(data: bytes, number: int) -> bytes:
    with pymupdf.open(stream=data, filetype="pdf") as document:
        return document[number - 1].get_pixmap(dpi=130).tobytes("png")


@st.cache_data(show_spinner=False, ttl=10)
def installed_models() -> list[str]:
    return ollama_client.list_models()


def escape(text: str) -> str:
    """Show text from the report or the model exactly as it is, without Markdown formatting."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", " ".join(text.split()))


@st.dialog("Sida i rapporten", width="large")
def show_pages(report: Report, data: bytes, pages: tuple[int, ...]) -> None:
    for number in pages:
        st.caption(report.cite((number,)))
        st.image(page_image(data, number), width="stretch")


def show_quote(report: Report, data: bytes, text: str, pages: tuple[int, ...], section: str, key: str) -> None:
    """Show a quote from the report with its reference and a button that opens the page."""
    with st.container(border=True):
        quote, button = st.columns([7, 1], vertical_alignment="center")
        quote.markdown(f"”{escape(text)}”")
        quote.caption(escape(report.cite(pages) + (f" · {section}" if section else "")))
        if button.button("Visa sida", key=key):
            show_pages(report, data, pages)


def choose_report() -> tuple[str, bytes] | None:
    """Let the user upload a report or choose one from the reports folder."""
    st.sidebar.header("Rapport")
    uploaded = st.sidebar.file_uploader("Ladda upp en PDF", type="pdf")
    if uploaded:
        return uploaded.name, uploaded.getvalue()
    files = sorted(REPORTS_FOLDER.glob("*.pdf"))
    if not files:
        return None
    path = st.sidebar.selectbox("Eller välj en sparad rapport", files, format_func=lambda file: file.name)
    return path.name, path.read_bytes()


def show_overview(report: Report, data: bytes, findings: list[Finding]) -> None:
    key_findings = Counter(finding.category for finding in findings if finding.is_key or finding.category == AMOUNT)
    columns = st.columns(len(CATEGORIES) + 1)
    columns[0].metric("Sidor", len(report.pages))
    for column, (category, name) in zip(columns[1:], CATEGORIES.items(), strict=True):
        column.metric(name, key_findings[category])
    st.caption("Fynd i sammanfattningen och slutsatserna. Belopp räknas i hela rapporten.")

    if report.repaired:
        st.warning("PDF-filen var skadad och har reparerats. Innehåll kan saknas.")
    if report.empty_pages:
        st.caption(f"Sidor utan text, som inte har analyserats: {report.cite(tuple(report.empty_pages))}")

    st.subheader("Rekommendationer")
    recommendations = [finding for finding in findings if finding.category == RECOMMENDATION]
    if not recommendations:
        st.info("Inga rekommendationer hittades. De kan vara skrivna på ett sätt som verktyget inte känner igen.")
    for number, finding in enumerate(recommendations):
        show_quote(report, data, finding.text, finding.pages, finding.section, key=f"overview-{number}")


def show_findings(report: Report, data: bytes, findings: list[Finding]) -> None:
    st.caption(
        "Alla fynd är citat ur rapporten. Fasta ordregler har valt ut dem, inte AI. "
        "Ett fynd betyder att rapporten använder ordet, inte att meningen är viktig."
    )
    category = st.segmented_control(
        "Kategori", list(CATEGORIES), default=RECOMMENDATION, format_func=CATEGORIES.get, required=True
    )
    left, right = st.columns(2, vertical_alignment="bottom")
    search = left.text_input("Sök i fynden", placeholder="Till exempel kompetens").strip().lower()
    all_chapters = right.toggle(
        "Ta med alla kapitel", help="Annars visas bara sammanfattningen och slutsatserna. Belopp visas alltid."
    )

    shown = [
        (number, finding)
        for number, finding in enumerate(findings)
        if finding.category == category
        and (finding.is_key or all_chapters or category == AMOUNT)
        and search in finding.text.lower()
    ]
    st.write(f"**{len(shown)} fynd**")
    for number, finding in shown:
        show_quote(report, data, finding.text, finding.pages, finding.section, key=f"finding-{number}")


def show_questions(report: Report, data: bytes, index: SearchIndex, report_id: int) -> None:
    st.caption("En språkmodell på din dator svarar. Rapporten och frågorna skickas inte till internet.")
    models = installed_models()
    if not models:
        st.info(f"Starta appen Ollama för att ställa frågor. Saknas en modell, kör: ollama pull {DEFAULT_MODEL}")
        return

    with st.form("question"):
        question = st.text_input("Din fråga", max_chars=300, placeholder="Hur stora är statens it-kostnader?")
        default = models.index(DEFAULT_MODEL) if DEFAULT_MODEL in models else 0
        model = st.selectbox("Modell", models, index=default)
        asked = st.form_submit_button("Fråga", type="primary")

    if asked and question.strip():
        st.session_state.pop("answer", None)
        try:
            with st.spinner("Modellen arbetar. Det tar ofta en till två minuter. Vänta med att klicka så länge."):
                answer = answer_question(index, question.strip(), model)
            st.session_state["answer"] = (report_id, question.strip(), answer)
        except ModelError as error:
            st.error(str(error))

    saved_id, saved_question, answer = st.session_state.get("answer", (None, "", None))
    if answer is None or saved_id != report_id:
        return

    st.subheader(escape(saved_question))
    if not answer.statements:
        st.info("Inget svar med stöd i rapporten hittades. Prova att formulera frågan på ett annat sätt.")
    else:
        st.warning("AI:n har skrivit påståendena och kan ha tolkat fel. Jämför med citaten innan du använder svaret.")
    for number, statement in enumerate(answer.statements):
        with st.container(border=True):
            st.markdown(f":blue-badge[AI:ns formulering] {escape(statement.text)}")
            st.markdown(":gray-badge[Citat ur rapporten]")
            for position, source in enumerate(statement.sources):
                show_quote(report, data, source.text, source.pages, "", key=f"source-{number}-{position}")
    if answer.removed:
        st.caption(f"Påståenden som källkontrollen tog bort: {answer.removed}")


def main() -> None:
    st.set_page_config(page_title="Swedish Public Audit Intelligence", page_icon="🔎", layout="wide")
    chosen = choose_report()
    if chosen is None:
        st.title("Swedish Public Audit Intelligence")
        st.info("Ladda upp en PDF-rapport i menyn till vänster för att börja.")
        return

    file_name, data = chosen
    try:
        report, findings, index = load(file_name, data)
    except PdfReadError as error:
        st.error(str(error))
        return

    st.title(escape(report.title or report.file_name))
    overview, analysis, questions = st.tabs(["Översikt", "Fynd", "Fråga rapporten"])
    with overview:
        show_overview(report, data, findings)
    with analysis:
        show_findings(report, data, findings)
    with questions:
        show_questions(report, data, index, report_id=hash(data))


main()

# Swedish Public Audit Intelligence

AI-powered analysis of Swedish public sector audit reports.

> **Status:** the application works and has been evaluated on one report. The AI can misread its sources, so its
> statements must be compared with the quotes.

## Purpose

Audit reports are long and detailed. This tool is intended to make them easier to examine, while keeping every
factual claim traceable to a page in the source document.

Planned features:

- Read PDF reports and keep page numbers.
- Identify problems, risks, costs, conclusions and recommendations.
- Answer questions about a report, with page references.
- Separate what the report states from what the AI interprets.
- Say so when the report does not support an answer.

## First report

**RiR 2026:29, It-system i staten – inköp, utveckling och förvaltning**, by Riksrevisionen (the Swedish National
Audit Office). See [data/reports/README.md](data/reports/README.md) for the source. The PDF is not included in this
repository.

## Technology

- Python 3.11 or later
- PyMuPDF for PDF text extraction
- Streamlit for the user interface
- A local language model through [Ollama](https://ollama.com) (no paid API)

## Project structure

```text
app.py                User interface
audit_intelligence/   Application code
data/reports/         Report PDFs (local only, ignored by Git)
docs/                 Documentation
evaluation/           Questions, measurements and results
tests/                Automated tests
requirements.txt      Python dependencies
```

## Installation

In PowerShell, from the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

To ask questions, also install [Ollama](https://ollama.com) and download the default model (2.5 GB):

```powershell
ollama pull qwen3:4b
```

## Usage

Download the report as described in [data/reports/README.md](data/reports/README.md), or upload another PDF in the
application. Start the application:

```powershell
python -m streamlit run app.py
```

It opens in the browser, and only this computer can reach it. The interface is in Swedish and has three tabs:

- **Översikt:** number of findings and the recommendations.
- **Fynd:** all findings by category, with search.
- **Fråga rapporten:** questions to the local AI model. Ollama must be running.

Every quote has a button that shows the page in the original report.

### Command line

The same functions are available in the terminal. Show a summary of the file, or the text of one page:

```powershell
python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf
python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf --page 4
```

Page numbers are positions in the PDF file, starting at 1. They can differ from the numbers printed on the pages.

Find recommendations, conclusions, problems, risks and amounts:

```powershell
python -m audit_intelligence.analysis data/reports/rir-2026-29.pdf
python -m audit_intelligence.analysis data/reports/rir-2026-29.pdf --category risk --all
```

By default, only findings from the summary and the conclusions are shown, together with all amounts. `--all` includes
every chapter.

### How the analysis works

Every finding is quoted from the report with its page numbers. Nothing is rewritten or interpreted, and no AI is used
in this step. Fixed word rules choose the sentences, for example "risk" or "Riksrevisionen bedömer". This has limits:

- A finding means that the report uses the wording, not that the sentence is important.
- Problems and risks described in other words are missed.
- One sentence can belong to several categories.
- Diagrams are not read. Amounts in tables are found only when a full sentence states them.
- The rules are written for reports in Swedish with the layout Riksrevisionen uses.

Ask a question. Use `--model` to choose another installed Ollama model:

```powershell
python -m audit_intelligence.assistant data/reports/rir-2026-29.pdf "Hur stora är statens it-kostnader?"
```

### How questions are answered

1. The program finds the six passages that best match the question. This search uses no AI.
2. The local model gets the sentences in these passages, numbered. It writes short statements and names the sentences
   that support each one.
3. The program takes the quotes and page numbers from the report, never from the model. It removes statements that
   refer to a sentence that does not exist, or that contain numbers missing from the source.

The checks do not prove that a statement interprets its source correctly, so each one is shown with its quote. Compare
them before you use the answer. The report and the questions stay on the computer: cloud models are refused.

Run the tests:

```powershell
python -m pytest
```

## Evaluation

Tested on RiR 2026:29 with `qwen3:4b`:

| Measure | Result |
|---|---|
| Quotes from the rule-based analysis that are on the cited page | 209 of 209 |
| Questions where the search finds a page with the answer | 18 of 18 |
| AI answers that contain the expected fact | 16 of 18 |
| Questions without an answer in the report that were refused | 10 of 10 |

A review of all 39 AI statements found two that contradict their source and three that are misleading. Read about the
method, the errors and the limits in [docs/evaluation.md](docs/evaluation.md).

Repeat the measurement (about 20 minutes on a computer without a separate graphics card):

```powershell
python -m evaluation.evaluate data/reports/rir-2026-29.pdf
```

## Roadmap

- [x] 1. Project structure
- [x] 2. PDF ingestion
- [x] 3. Document analysis
- [x] 4. Local AI with source references
- [x] 5. User interface
- [x] 6. Tests and quality
- [ ] 7. Documentation and portfolio

## Disclaimer

This is an independent project and is not affiliated with Riksrevisionen. AI-generated output can be wrong; check it
against the original report.

## License

The project's own code is under the [MIT License](LICENSE). Dependencies have their own licenses. PyMuPDF is
dual-licensed under GNU AGPL 3.0 or a commercial license from Artifex.

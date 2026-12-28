# Swedish Public Audit Intelligence

A tool for examining Swedish public audit reports, where every finding and answer can be traced to a page in the
report. It combines fixed rules with a language model that runs on your own computer.

**På svenska:** Verktyget läser granskningsrapporter från Riksrevisionen, lyfter fram rekommendationer, slutsatser,
problem, risker och belopp och besvarar frågor med citat och sidhänvisning. AI:ns egna formuleringar visas alltid skilda
från rapportens text.

![A question with the AI's statement, the quote from the report and the page reference](docs/images/question.png)

*An answer from the evaluation. It shows why the quote matters: the AI states as a fact what the report describes as an
estimate from a couple of agencies.*

## What it does

- Reads PDF reports and keeps the page numbers.
- Finds recommendations, conclusions, problems, risks and amounts with fixed rules, without AI.
- Answers questions with a local language model. Quotes and page numbers are taken from the report, not from the model.
- Says so when it finds no support in the report.
- Opens the original page from every quote.

| Overview | Findings |
|---|---|
| ![Overview with the number of findings and the recommendations](docs/images/overview.png) | ![Findings in the risk category](docs/images/findings.png) |

## How it works

```mermaid
flowchart LR
    PDF[PDF report] --> Text[Text with page numbers]
    Text --> Rules[Fixed rules] --> Findings[Quoted findings]
    Text --> Search[Search] --> Model[Local AI model] --> Check[Source check] --> Answer[Statements with quotes]
```

Read more in [docs/architecture.md](docs/architecture.md).

## Evaluation

Tested on one report, RiR 2026:29, with the model `qwen3:4b`:

| Measure | Result |
|---|---|
| Quotes from the rule-based analysis that are on the cited page | 209 of 209 |
| Questions where the search finds a page with the answer | 18 of 18 |
| AI answers that contain the expected fact | 16 of 18 |
| Questions without an answer in the report that were refused | 10 of 10 |

A review of all 39 AI statements found two that contradict their source and four that are misleading. **Compare every AI
statement with its quote before you use it.** The method, the errors and the limits are described in
[docs/evaluation.md](docs/evaluation.md).

## Installation

You need Python 3.11 or later. In PowerShell:

```powershell
git clone https://github.com/aliehsani4545-glitch/Swedish-Public-Audit-Intelligence.git
cd Swedish-Public-Audit-Intelligence
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

To ask questions, also install [Ollama](https://ollama.com) and download the model (2.5 GB). The rest works without it.

```powershell
ollama pull qwen3:4b
```

## Usage

1. Download the report as described in [data/reports/README.md](data/reports/README.md), or upload a PDF in the
   application. The report is not included in this repository.
2. Start the application. It opens in the browser, and only your computer can reach it.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Run the tests, and repeat the evaluation (about 20 minutes on a computer without a separate graphics card):

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m evaluation.evaluate data/reports/rir-2026-29.pdf
```

## Project structure

```text
app.py                User interface (Streamlit)
audit_intelligence/   PDF reading, analysis, search and AI answers
data/reports/         Report PDFs (local only, ignored by Git)
docs/                 Architecture, evaluation and screenshots
evaluation/           Questions, measurements and results
tests/                Automated tests (pytest)
```

## Limitations

- The rules are written for Swedish reports with the layout Riksrevisionen uses. Other reports can give worse results.
- Diagrams and scanned pages are not read.
- The evaluation covers one report and one model.
- A small local model can reverse or generalise what its source says.

## Disclaimer and license

This is an independent project and is not affiliated with Riksrevisionen, the Swedish National Audit Office. Check
everything against the original report.

The project's own code is under the [MIT License](LICENSE). Dependencies have their own licenses. PyMuPDF is
dual-licensed under GNU AGPL 3.0 or a commercial license from Artifex.

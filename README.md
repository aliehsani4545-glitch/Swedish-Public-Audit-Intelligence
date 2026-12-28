# Swedish Public Audit Intelligence

AI-powered analysis of Swedish public sector audit reports.

> **Status:** early development. PDF reports can be read page by page. Analysis and AI features are not
> implemented yet.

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
- A local language model, for example through Ollama (planned; no paid API)

## Project structure

```text
audit_intelligence/   Application code
data/reports/         Report PDFs (local only, ignored by Git)
docs/                 Documentation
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

## Usage

Download the report as described in [data/reports/README.md](data/reports/README.md). Show a summary of the file, or
the text of one page:

```powershell
python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf
python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf --page 4
```

Page numbers are positions in the PDF file, starting at 1. They can differ from the numbers printed on the pages.

Run the tests:

```powershell
python -m pytest
```

## Roadmap

- [x] 1. Project structure
- [x] 2. PDF ingestion
- [ ] 3. Document analysis
- [ ] 4. Local AI with source references
- [ ] 5. User interface
- [ ] 6. Tests and quality
- [ ] 7. Documentation and portfolio

## Disclaimer

This is an independent project and is not affiliated with Riksrevisionen. AI-generated output can be wrong; check it
against the original report.

## License

The project's own code is under the [MIT License](LICENSE). Dependencies have their own licenses. PyMuPDF is
dual-licensed under GNU AGPL 3.0 or a commercial license from Artifex.

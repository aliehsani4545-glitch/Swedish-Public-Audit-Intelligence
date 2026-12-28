# Architecture

The program is a small Python application without a database or server. Everything runs on the user's computer.

```mermaid
flowchart TD
    PDF[PDF report] --> Reader["pdf_reader.py<br/>text, page numbers, headings, notes"]
    Reader --> Passages["passages.py<br/>passages and sentences with pages"]
    Passages --> Analysis["analysis.py<br/>word rules, no AI"]
    Passages --> Search["search.py<br/>finds six relevant passages"]
    Question[User's question] --> Search
    Search --> Assistant["assistant.py<br/>numbers the sentences, checks the reply"]
    Assistant <--> Model["ollama_client.py<br/>local language model"]
    Analysis --> App["app.py<br/>user interface"]
    Assistant --> App
```

## Reading the PDF

PyMuPDF gives the text of each page with its size. The most common size is the body text. Larger text is a heading, and
small text that starts with a raised number is a footnote. Sentences that continue on the next page are joined and keep
both page numbers.

Each page has two numbers: its position in the PDF file and the number printed in the report. References show both, for
example "s. 4 (PDF-sida 6)".

## Rule-based analysis

Every finding is quoted from the report. Nothing is rewritten, and no AI is used. Fixed word rules choose the
sentences, for example "risk" or "Riksrevisionen bedömer". This has limits:

- A finding means that the report uses the wording, not that the sentence is important.
- Problems and risks described in other words are missed.
- One sentence can belong to several categories.
- Diagrams are not read. Amounts in tables are found only when a full sentence states them.
- The rules are written for reports in Swedish with the layout Riksrevisionen uses.

## Answering questions

1. The search finds the six passages that best match the question. It compares short character sequences, so that
   "kompetensbrist" matches "brist på kompetens". This needs no AI.
2. The model gets the sentences in these passages, numbered. For each statement it must first choose the sentences that
   support it and then write the statement.
3. The program takes the quotes and page numbers from the report, never from the model. It removes statements that refer
   to a sentence that does not exist, or that contain numbers missing from the source.

The checks do not prove that a statement interprets its source correctly. Each statement is therefore shown with its
quote.

## Design decisions

| Decision | Reason |
|---|---|
| The model points to sentence numbers and does not write quotes | Quotes cannot be invented or changed |
| Word rules for recommendations, risks and amounts | The same report always gives the same result, and every finding can be traced |
| Search with character sequences instead of an embedding model | Works with Swedish compounds, needs no extra model and found the right page for all 18 evaluation questions |
| No field where the model says if the question can be answered | A small model answered no and then gave the correct answer. An empty list now means no answer |
| Local model only | No cost, and the report and questions stay on the computer. Cloud models are refused |
| No database | One report is read in a few seconds |

## Command line

The same functions are available in the terminal:

```powershell
python -m audit_intelligence.pdf_reader data/reports/rir-2026-29.pdf --page 6
python -m audit_intelligence.analysis data/reports/rir-2026-29.pdf --category risk --all
python -m audit_intelligence.assistant data/reports/rir-2026-29.pdf "Hur stora är statens it-kostnader?"
```

Without `--all`, the analysis shows findings from the summary and the conclusions, together with all amounts.

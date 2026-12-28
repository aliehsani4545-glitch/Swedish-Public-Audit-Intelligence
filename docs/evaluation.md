# Evaluation

Report: RiR 2026:29. Model: `qwen3:4b`. Date: 2026-12-28. Every answer is in
[evaluation/results.md](../evaluation/results.md).

## Method

[evaluation/questions.json](../evaluation/questions.json) has 18 questions with an answer in the report and 10 on
related subjects that the report does not answer. The pages and expected facts were taken from the report before the
model was asked. The program was not adjusted to these questions afterwards.

| Measure | Result |
|---|---|
| Quotes from the rule-based analysis that are on the cited page | 209 of 209 |
| Questions where the search finds a page with the answer | 18 of 18 |
| Answers that contain the expected fact | 16 of 18 |
| Answers that cite a page with the answer | 18 of 18 |
| Questions without an answer in the report that were refused | 10 of 10 |
| Median time per question (computer without a separate graphics card) | 39 seconds |

## Review of the answers

The measures only check for the expected fact. All 39 statements were therefore also compared with their quotes. This
review was made with AI assistance and not by an independent person.

**Two statements contradict their source:**

- "Brist på upphandlingskompetens är en utmaning." The report says that the IT managers see this as a challenge only
  to a low extent (p. 55).
- "Myndigheterna med stor it-organisation har svårast att tillgodose behovet av teknisk specialistkompetens och
  juridisk kompetens." The report says this only about legal competence (p. 53).

**Four statements are misleading:**

- "Konsulter generellt sett är omkring 80–100 procent dyrare ..." is stated as a fact. The report describes it as an
  estimate from a couple of the agencies that were interviewed (p. 55).
- "Endast cirka fem procent av myndigheterna ..." applies only to the agencies that have such a need (p. 45).
- One statement about obstacles to AI is based on a passage about private cloud services (p. 31).
- One statement presents an argument in the report (p. 64) as a formal recommendation.

**Two answers lack the expected fact:**

- The answer about recommendations has two of the three. The passage with the third was ranked seventh, and the model
  gets six. The rule-based analysis finds all three.
- The answer about It-säkkollen gives the share for level 3 instead of level 1, although the right sentence was in the
  text that the model got.

The source check did not remove any statement. It stops invented sources and numbers, but not a reversed meaning.

## Conclusions

- The quotes, page numbers and search are reliable for this report.
- The model refused every question that the report does not answer.
- The model's own wording must be compared with the quote. This is why the application always shows them together.
- For recommendations, use the rule-based list and not the AI.

## Limits of the evaluation

- One report, one model and 28 questions. The results cannot be generalised to other reports.
- The rules for problems and risks have not been compared with a complete manual list, so it is not known how many
  problems and risks they miss.

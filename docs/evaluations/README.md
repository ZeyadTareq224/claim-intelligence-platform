# Evaluation results and evidence

These reports describe evaluations on **synthetic fixtures**. They do not establish production reliability. Keep accompanying JSON, configuration, dataset fingerprints, negative results and limitations.

## Week 1 — claim extraction

- [Original 12-case report](week-01/week-01-evaluation.md) and [JSON result](week-01/week-01-evaluation.json).
- [Expanded 40-case report](week-01/week-01-evaluation-v2.md) and [JSON result](week-01/week-01-evaluation-v2.json).
- [Label review record](week-01/week-01-v2-label-review.md).
- [Human factual-support review artifact](week-01/week-01-support-review-v2.json).

The executable input datasets and scoring code remain in `backend/app/ai/evaluation/`. Schema validity and matching labels do not by themselves demonstrate factual support.

## Week 2 — OCR and document ingestion

- [OCR evaluation report](week-02/week-02-evaluation.md) and [JSON result](week-02/week-02-evaluation.json).

The fixed PDFs and ground truth remain in `backend/fixtures/pdf/`. The reported scores measure a small synthetic regression set, not OCR quality on real insurer documents.

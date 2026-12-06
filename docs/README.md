# Claim Intelligence Platform — engineering documentation

The repository root [README](../README.md) contains environment setup, CLI usage, and the local demo. This directory documents design, delivery, and evaluation. The [architecture overview](architecture/overview.md) separates implemented behavior from future proposals.

## Architecture

- [System overview](architecture/overview.md) — components, data flow, constraints, and retrieval boundary.
- [Domain model](architecture/domain-model.md) — business entities and database consistency.
- [AI extraction contract](architecture/ai-extraction.md) — structured model extraction and validation.
- [Document ingestion](architecture/document-ingestion.md) — PDFs, OCR, source provenance, and retries.

## Development

- [Engineering workflow](engineering/development-workflow.md) — feature lifecycle and Codex collaboration rules.
- [Week 3 requirements](requirements/week-03-retrieval.md) — approved scope is determined by the engineer before implementation.
- [Week 3 proposed plan](plans/week-03-implementation-plan.md) — concrete sequencing and validation checkpoints; proposed, not approved.
- [Architecture decisions](decisions/README.md) — how to record consequential choices.

## Evaluations and history

- [Evaluation index](evaluations/README.md) — original and expanded Week 1 results and Week 2 OCR measurements.
- [Week 1 concept notes](archive/week-01-concepts.md) — historical design notes, not current instructions.

## Documentation rules

- Update an architecture page when an implementation changes an actual data flow or contract.
- Keep historical evaluation artifacts and their source datasets rather than silently overwriting baselines.
- Distinguish test results, modeled expectations, and unverified real-world behavior.
- Keep secrets and real customer information out of the repository.
- When moving a file, update relative Markdown links and example paths in the root README.

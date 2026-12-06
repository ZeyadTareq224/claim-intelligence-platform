# Architecture overview

**Verified baseline:** repository `ZeyadTareq224/claim-intelligence-platform`, GitHub `main` at `0200e7c1` (2026-11-27). This is a point-in-time description, not a claim about later local commits.

## Application topology

The system is a Python modular monolith. `backend/app` contains domain models, repositories, services, AI adapters and CLI commands. The Streamlit application is in `frontend/`. The application container connects to a PostgreSQL 16 service through Docker Compose; Alembic manages database schema changes. The `main` baseline uses `postgres:16` without pgvector.

- **Domain and persistence:** `backend/app/domain/models.py`, `backend/app/repositories/`, `backend/app/persistence/db.py`.
- **Business services:** `backend/app/services/` orchestrates claim extraction and PDF handling.
- **AI adapters:** `backend/app/ai/providers/` contains configurable OpenAI and Gemini extraction adapters.
- **Evidence extraction:** `backend/app/services/document_ingestion.py`, `pdf_input.py`, `pdf_extraction.py`, and `pdf_page_worker.py`.
- **UI and command interface:** `frontend/main.py` and `backend/app/cli.py`.
- **Verification:** `backend/tests/` and `frontend/tests/`, including PostgreSQL integration and OCR tests executed in GitHub Actions.

## Currently implemented evidence flow

```text
PolicyDocument or ClaimDocument
    → DocumentProcessingRun
    → ExtractedPage
    → ExtractedBlock
```

Processing runs preserve source and extraction configuration identity. Blocks preserve raw/normalized text, location and extraction method. Document versions and source hashes matter for evidence identity. Table relationships are not reliably reconstructed, so OCR text should not be interpreted as authoritative structured table data.

## Planned Week 3 retrieval — not implemented in this baseline

```text
Completed DocumentProcessingRun
    → structure-aware chunking
    → embedding generation
    → DocumentChunk stored with pgvector
    → exact organization + policy + run validation
    → PostgreSQL full-text + vector retrieval
    → rank fusion → source-linked results
```

The applicable policy version must be supplied or explicitly validated. `PolicyDocument.document_version` is an integer and does not represent endorsement effective dates. No generated policy-coverage answer is required in Week 3.

## Data and security boundaries

- Database tenant-consistency constraints do not replace authentication or authorization.
- The local Streamlit interface has no user authentication; use synthetic data in controlled environments.
- Automated integration tests must use a genuinely separate database; never run destructive tests or volume resets against shared data.
- PDF evidence requires preserved stored bytes as well as the database metadata and hashes.
- External LLM services should be faked in CI; deterministic tests cannot prove real-provider reliability.

## Operations

`.github/workflows/ci.yml` runs Bandit, unit tests, PostgreSQL-backed integration tests and real OCR fixture tests. Follow the root README for setup, migrations and evaluation commands. The repo has a committed `backend/uv.lock` dependency lockfile.

See [document ingestion](document-ingestion.md), [domain model](domain-model.md) and [AI extraction](ai-extraction.md) for detailed implementation contracts.

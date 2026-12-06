# Week 3 — retrieval implementation plan

**Status:** Proposed; requires engineer review and explicit approval before implementation.

**Requirements:** [Week 3 — Embeddings & Hybrid Retrieval](../requirements/week-03-retrieval.md).

**Baseline:** GitHub `main` at `0200e7c1` (2026-11-27). Reinspect the active local branch before implementation.

## Existing integration boundary

Week 2 persists `DocumentProcessingRun`, `ExtractedPage` and `ExtractedBlock`. New retrieval functionality must read persisted extracted blocks and must not rerun PDF extraction or alter ingestion semantics. `backend/app/ai/retrieval/` is reserved and has no retrieval implementation in this baseline.

## Task 1 — pgvector infrastructure and schema

- Select a PostgreSQL 16 image with compatible pgvector support and confirm image/volume upgrade safety.
- Add the new Alembic migration and a `DocumentChunk` ORM model with run identity, chunk order, content hash, embedding metadata, vector dimension, and ordered source-block provenance.
- Add uniqueness and filtered-search indexes without breaking existing data.
- Verify migration on an isolated PostgreSQL test database; retain the existing Week 2 tests.
- **Decision checkpoint:** approve the embedding dimension and migration/index strategy before coding.

## Task 2 — deterministic, evidence-preserving chunking

- Read completed-run blocks in page and block order and emit best-effort 300–600-token chunks.
- Preserve a traceable, ordered set of source blocks/pages for every chunk.
- Keep related clauses together when evidence supports doing so, without inventing headings or table structure.
- Add unit tests for boundaries, empty text, exclusions, repeatability, and document/run isolation.

## Task 3 — embedding provider and safe indexing

- Add `EmbeddingProvider` with one real provider and a deterministic test fake.
- Validate model, dimension and chunker version; reject dimension mismatch.
- Implement idempotent indexing for completed runs, using atomic publication of the resulting chunk set.
- Add `index-document --run-id UUID` and failure/retry integration tests that cannot leave a partial index visible.

## Task 4 — exact scoping and hybrid retrieval

- Validate organization, policy number, and explicit document-processing run before searching.
- Implement PostgreSQL full-text and vector retrieval inside the validated scope.
- Fuse rankings without adding uncalibrated raw scores; return source document, run, version, page, block and bbox provenance.
- Add `search-policy` CLI and tests for wrong tenant, wrong policy, wrong version, empty query, and no match.

## Task 5 — deterministic evaluation and CI

- Add at least 12 labeled search questions including paraphrases, exact identifiers, exclusions, multi-clause evidence and negative isolation cases.
- Report Recall@3, Recall@5, Precision@3 and MRR for keyword-only, vector-only and hybrid search.
- Add a reproducible evaluation command and include PostgreSQL/pgvector integration tests in GitHub Actions.
- CI must use fake embeddings and must fail if required integration tests are skipped.

## Approval and verification rules

- The five tasks are **proposed sequence**, not approved architecture; change the plan when repository evidence warrants it.
- Every task gets a focused test and independent review before its commit.
- Source-run/version validation must fail closed. No cross-tenant fallback, no made-up coverage answers, and no automatic endorsement-date inference.
- Finish Week 3 only when the linked requirement's acceptance checks pass and the CI run is documented.

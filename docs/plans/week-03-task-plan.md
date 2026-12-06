# Week 3 — Embeddings & Hybrid Retrieval: Task Plan

**Status:** Tasks 1–10 implemented. Task 11 local verification completed; final GitHub Actions verification remains pending.
**Source of truth:** `docs/requirements/week-03-requirements.md`.
**Scope:** Retrieve grounded policy evidence; no LLM coverage answers (Week 4).

## Workflow rules

- Read the requirements and only the source files needed for the current task.
- Before implementing a task, explain its design choices, alternatives, dependencies and test strategy; request approval for material decisions.
- Implement **one task at a time**. Add focused tests, run applicable checks, show the diff, report unverified behavior; stop before starting another task.
- Do not commit, push, reset databases, alter production data, call real external services in CI, or change unrelated files without explicit approval.
- Preserve tenant/policy/run scoping and document provenance; never claim auth is implemented when the project only has organization-scoped integrity checks.
- Use only synthetic policy data and synthetic queries with external embedding services. Use deterministic fake embeddings in CI.
- Treat the task list as a sequence of deliverables, not a requirement to create 11 commits; review the boundaries against the existing code.

## Tasks

### Task 1 — Baseline and architecture
- **Goal:** Inspect Week 2 data flow, tests, schema, repositories and current configuration. Choose embedding provider/model/dimensions, scope-resolution rules, indexing atomicity and version behavior.
- **Deliverable:** Approved architecture decisions and implementation sequencing; baseline test results. No production code changes.
- **Acceptance:** Existing behaviors and risks are recorded; key design decisions reviewed before implementation.
- **Integration:** Reuse `make_sessions()` and add a focused `DocumentRepository` read for ordered run evidence. Keep SQL in the chunk repository and inject the embedding adapter into indexing and search.
- **Baseline:** 120 backend unit tests and one real Tesseract OCR smoke test passed. With database URLs unset, 55 PostgreSQL integration tests and two Streamlit tests skipped. Two database-backed OCR tests were collected only. The existing Alembic head is `20261127_04`.

### Task 2 — Enable pgvector in development and CI
- [x] **Prerequisite:** The baseline PostgreSQL 16 integration suite passed with 55 tests and zero skips against a disposable database migrated to `20261127_04`.
- **Goal:** Use a PostgreSQL 16-compatible image with pgvector in Docker Compose and CI. Define safe volume migration/backup steps.
- **Deliverable:** Updated Compose/CI setup and verification instructions.
- **Acceptance:** The extension can be enabled in isolated local and CI databases; current data is not destroyed.

### Task 3 — Chunk persistence schema
- **Goal:** Add a `DocumentChunk` model, repository and Alembic migration after `20261127_04`. Add the pgvector Python dependency, enable `vector` in the migration, and create `VECTOR(1536)` storage, the unique `(run_id, embedding_provider, embedding_model, chunker_version, chunk_index)` key, a B-tree for run/profile filtering, and an English `tsvector` with a GIN index.
- **Provenance:** Persist the source run FK, ordered `source_block_ids` and their page references with the chunk text, vector, embedding profile, chunk index, content hash and timestamp. Validate in the repository before publication that each block belongs to a page in the same run and that the stored page reference matches. Read bounding boxes from the original blocks.
- **Deliverable:** SQLAlchemy model, migration, repository, schema/integration tests.
- **Acceptance:** The database enforces run referential integrity, chunk uniqueness and vector dimensions. Repository tests cover valid ordered references, missing blocks, cross-run block IDs and incorrect page references. Migrations and indexes are verified on an isolated test database.

### Task 4 — Structure-aware chunking
- **Goal:** Create chunks from ordered, nonempty `ExtractedBlock.normalized_text` of a **completed policy** run. Use a configurable 450-token target, a 600-token cap and zero overlap by default. Keep short related clauses together when the text supports it, and split oversized blocks while preserving citations. Use only the structure present in the extracted evidence.
- **Deliverable:** Pure chunker and unit tests.
- **Acceptance:** Correct ordering, bounded sizes, preserved related clauses when feasible, traceable block/page references; no cross-run/version chunks.

### Task 5 — Embedding provider integration
- **Goal:** Define a separate embedding interface with an OpenAI `text-embedding-3-small` adapter at 1,536 dimensions using the existing SDK and `OPENAI_API_KEY`. Provide a deterministic fake with a distinct profile for offline tests.
- **Deliverable:** Adapter, settings, validation and unit tests.
- **Acceptance:** Provider, model, dimensions and effective chunker version are recorded. The chunker version identifies the tokenizer, budget and overlap settings. Invalid provider outputs and dimension mismatches are rejected. CI makes no embedding provider calls.

### Task 6 — Safe, idempotent indexing
- **Goal:** Implement `index-document --run-id UUID` for completed policy runs. Check for an existing run/profile index, compute and validate all chunks and vectors outside the write transaction, then lock and recheck the run in a short transaction before publishing the entire set.
- **Deliverable:** Index service, CLI, integration tests.
- **Acceptance:** Retries and concurrent callers publish at most one complete set per run/profile. A later batch failure leaves previously published indexes intact. A completed blank run returns an explicit no-indexable-text outcome. Changed profiles are separately identifiable.

### Task 7 — Verified policy/run scope
- **Goal:** Require an explicit processing run ID and use the run’s policy document to verify the supplied organization and exact policy number. Require the run to be completed and indexed for the configured profile before query embedding or candidate retrieval. The caller selects the applicable run. There is no separate expected-version parameter.
- **Deliverable:** Scope validation and negative integration tests.
- **Acceptance:** Wrong organization or policy, claim runs, and incomplete or unindexed runs produce explicit errors. A valid older run returns only its own evidence, using its recorded source hash and version. Test that an indexed sibling version is never used as a fallback.

### Task 8 — Three retrieval modes
- **Goal:** Implement exact cosine ranking, English PostgreSQL full-text ranking, and hybrid Reciprocal Rank Fusion over the same verified run and embedding profile. Apply deterministic tie-breaking.
- **Deliverable:** Search module and database integration tests using the indexes from Task 3.
- **Acceptance:** Scope filters are applied before candidate retrieval. Test ranking, including hyphenated identifiers and near misses, and verify each hit’s document, run, hash, version, page, block and bounding-box provenance.

### Task 9 — User-facing search CLI
- **Goal:** Add `search-policy --organization-id UUID --policy-number STRING --run-id UUID --query STRING --top-k 5` to existing CLI.
- **Deliverable:** CLI and tests for validation, empty results and result formatting.
- **Acceptance:** Ranked source evidence is understandable and traceable; it does not fabricate a coverage determination.

### Task 10 — Retrieval evaluation
- **Goal:** Build at least 12 labeled synthetic examples covering paraphrases, exact identifiers, conditions and exclusions, multi-clause evidence, and cross-tenant and version-isolation cases from Task 7. Compare keyword-only, vector-only and hybrid retrieval.
- **Deliverable:** Reproducible eval command, fixtures and concise report.
- **Acceptance:** Recall@3, Recall@5, Precision@3 and MRR are computed with documented relevance labels; offline CI tests use fake embeddings.

### Task 11 — Full verification and PR readiness
- **Goal:** Run all Week 1–3 tests (including OCR and PostgreSQL integration), migrations, security checks and CI; review final behavior against acceptance criteria and update documentation.
- **Deliverable:** Final test evidence and PR-ready diff.
- **Acceptance:** No skipped required CI tests; documented limits; no scope creep into Week 4.
- **Local verification:** 262 backend, PostgreSQL integration, real OCR and Streamlit tests passed with no skips against a disposable PostgreSQL 16/pgvector database. Bandit passed. The offline evaluation and its limitations are recorded in `docs/evaluations/week-03-retrieval.md`. GitHub Actions for the final changes has not been run.

## Progress tracker

- [x] 1. Baseline review and architecture approval
- [x] 2. PostgreSQL + pgvector
- [x] 3. Chunk persistence
- [x] 4. Chunking
- [x] 5. Embedding providers
- [x] 6. Safe indexing
- [x] 7. Policy/run scoping
- [x] 8. Hybrid retrieval
- [x] 9. Search CLI
- [x] 10. Retrieval evaluation
- [ ] 11. Final verification

## First Codex prompt

> Read `AGENTS.md`, `docs/requirements/week-03-requirements.md`, and `docs/plans/week-03-task-plan.md`. We will implement Week 3 one task at a time. First, inspect the actual repository and focus **only on Task 1**. Use the installed architecture/planning skills if applicable. Show important design decisions, trade-offs, dependencies, possible plan adjustments, and baseline test results. Do not implement, migrate, commit, push, or begin Task 2. Wait for my approval.

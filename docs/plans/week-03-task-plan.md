# Week 3 — Embeddings & Hybrid Retrieval: Task Plan

**Status:** Proposed; review before implementation.
**Source of truth:** `docs/requirements/week-03-requirements.md`.
**Scope:** Retrieve grounded policy evidence; no LLM coverage answers (Week 4).

## Workflow rules

- Read the requirements and only the source files needed for the current task.
- Before implementing a task, explain its design choices, alternatives, dependencies and test strategy; request approval for material decisions.
- Implement **one task at a time**. Add focused tests, run applicable checks, show the diff, report unverified behavior; stop before starting another task.
- Do not commit, push, reset databases, alter production data, call real external services in CI, or change unrelated files without explicit approval.
- Preserve tenant/policy/run scoping and document provenance; never claim auth is implemented when the project only has organization-scoped integrity checks.
- Treat the task list as a sequence of deliverables, not a requirement to create 11 commits; review the boundaries against the existing code.

## Tasks

### Task 1 — Baseline and architecture
- **Goal:** Inspect Week 2 data flow, tests, schema, repositories and current configuration. Choose embedding provider/model/dimensions, scope-resolution rules, indexing atomicity and version behavior.
- **Deliverable:** Approved architecture decisions and implementation sequencing; baseline test results. No production code changes.
- **Acceptance:** Existing behaviors and risks are recorded; key design decisions reviewed before implementation.

### Task 2 — Enable pgvector in development and CI
- **Goal:** Use a PostgreSQL 16-compatible image with pgvector in Docker Compose and CI. Define safe volume migration/backup steps.
- **Deliverable:** Updated Compose/CI setup and verification instructions.
- **Acceptance:** The extension can be enabled in isolated local and CI databases; current data is not destroyed.

### Task 3 — Chunk persistence schema
- **Goal:** Add a `DocumentChunk` model, Alembic migration and repository. Persist source run, ordered source blocks/pages, chunk text, embedding + model/config identity, chunk index, content hash and timestamps.
- **Deliverable:** SQLAlchemy model, migration, repository, schema/integration tests.
- **Acceptance:** Uniqueness and referential constraints enforce source fidelity; dimensions and indexes are validated; migrations work on test databases.

### Task 4 — Structure-aware chunking
- **Goal:** Create chunks from ordered, nonempty `ExtractedBlock.normalized_text` of a **completed** processing run. Target configurable 300–600 tokens and optional limited overlap. Do not invent headings or table relationships.
- **Deliverable:** Pure chunker and unit tests.
- **Acceptance:** Correct ordering, bounded sizes, preserved related clauses when feasible, traceable block/page references; no cross-run/version chunks.

### Task 5 — Embedding provider integration
- **Goal:** Define a provider abstraction, one configured real embedding provider and deterministic fake for offline tests.
- **Deliverable:** Adapter, settings, validation and unit tests.
- **Acceptance:** Provider/model/dimensions are explicit; invalid dimensions/outputs and API failures are handled; CI makes no paid/provider network calls.

### Task 6 — Safe, idempotent indexing
- **Goal:** Implement `index-document --run-id UUID`. Compute chunks and embeddings before atomic publication. Protect against concurrent attempts and retry/partial-failure issues.
- **Deliverable:** Index service, CLI, integration tests.
- **Acceptance:** Completed runs only; repeats create no duplicates; a failure cannot expose partial results or remove previously committed indexing; changed model/chunker versions are distinguishable.

### Task 7 — Verified policy/run scope
- **Goal:** Resolve and verify provided organization ID, exact policy number and explicit completed/indexed processing run before fetching candidates.
- **Deliverable:** Scope validation and negative integration tests.
- **Acceptance:** Wrong organization, policy or document/version returns explicit empty/error state; never use an implicit latest-version fallback.

### Task 8 — Three retrieval modes
- **Goal:** Implement cosine vector similarity, PostgreSQL FTS keyword matching, and hybrid Reciprocal Rank Fusion under already validated scope.
- **Deliverable:** Search component, indexes and database integration tests.
- **Acceptance:** Filters are applied before candidate retrieval, results rank correctly, and each hit carries document/run/hash/version/page/block/bbox provenance.

### Task 9 — User-facing search CLI
- **Goal:** Add `search-policy --organization-id UUID --policy-number STRING --run-id UUID --query STRING --top-k 5` to existing CLI.
- **Deliverable:** CLI and tests for validation, empty results and result formatting.
- **Acceptance:** Ranked source evidence is understandable and traceable; it does not fabricate a coverage determination.

### Task 10 — Retrieval evaluation
- **Goal:** Build at least 12 labeled examples: paraphrases, exact identifiers, conditions/exclusions, multi-clause evidence, cross-tenant and wrong-version negatives. Compare keyword-only/vector-only/hybrid.
- **Deliverable:** Reproducible eval command, fixtures and concise report.
- **Acceptance:** Recall@3, Recall@5, Precision@3 and MRR are computed with documented relevance labels; offline CI tests use fake embeddings.

### Task 11 — Full verification and PR readiness
- **Goal:** Run all Week 1–3 tests (including OCR and PostgreSQL integration), migrations, security checks and CI; review final behavior against acceptance criteria and update documentation.
- **Deliverable:** Final test evidence and PR-ready diff.
- **Acceptance:** No skipped required CI tests; documented limits; no scope creep into Week 4.

## Progress tracker

- [ ] 1. Baseline and architecture
- [ ] 2. PostgreSQL + pgvector
- [ ] 3. Chunk persistence
- [ ] 4. Chunking
- [ ] 5. Embedding providers
- [ ] 6. Safe indexing
- [ ] 7. Policy/run scoping
- [ ] 8. Hybrid retrieval
- [ ] 9. Search CLI
- [ ] 10. Retrieval evaluation
- [ ] 11. Final verification

## First Codex prompt

> Read `AGENTS.md`, `docs/requirements/week-03-requirements.md`, and `docs/plans/week-03-task-plan.md`. We will implement Week 3 one task at a time. First, inspect the actual repository and focus **only on Task 1**. Use the installed architecture/planning skills if applicable. Show important design decisions, trade-offs, dependencies, possible plan adjustments, and baseline test results. Do not implement, migrate, commit, push, or begin Task 2. Wait for my approval.

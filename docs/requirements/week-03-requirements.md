# Week 3 — Embeddings & Hybrid Retrieval: Task Plan

**Status (2026-12-06):** Tasks 1–8 implemented and pushed to `main` (`e3f7554d`). GitHub Actions CI for that commit succeeded. **Tasks 9–11 remain.**

**Source of truth:** `docs/requirements/week-03-requirements.md` (8 requirements; this plan has 11 implementation tasks).

**Scope:** Retrieve grounded insurance-policy evidence. No LLM-generated coverage answers (reserved for Week 4).

> **Status note:** A successful CI run verifies the tests that ran; it is not by itself evidence of real embedding-model retrieval quality. Task 11 must still assess the full requirements and close test-coverage gaps.

## Workflow rules

- Read `AGENTS.md`, the requirements file and only the source files relevant to the current task.
- Work on **one remaining task at a time**. Before making material design changes, state the decision and request approval.
- Add focused tests, run applicable checks and report actual results, changed files, risks and unverified behavior.
- Do not commit, push, modify unrelated files or perform destructive database operations without approval.
- Preserve organization/policy/run scoping, original document versions and source-block/page/bounding-box provenance.
- Do not claim that organization-scope verification is user authentication or authorization.
- Use only synthetic policy content and synthetic questions with external embedding services. Use deterministic fake embeddings in CI.
- Avoid unrelated refactoring and Week 4 functionality.
- **Response format:** Summary (max 5 lines); decisions requiring approval; tests; blockers. Expand details only when requested.

## Completed work — Tasks 1–8

### Task 1 — Baseline and architecture ✅
**Completed:** Reviewed Week 2 ingestion, document-run relationships and relevant tests. Approved OpenAI `text-embedding-3-small` at 1,536 dimensions, explicit source-run selection, repository-verified provenance, profile-aware persistence, atomic publication and hybrid retrieval. Verified the existing 55 PostgreSQL integration tests against an isolated PostgreSQL 16 database before changing the image.

### Task 2 — Enable pgvector in development and CI ✅
**Completed:** Switched Docker Compose and GitHub Actions to PostgreSQL 16 with pgvector; documented backup/rollback precautions; verified extension availability and local regression tests.

### Task 3 — Chunk persistence schema ✅
**Completed:** Added `DocumentChunk`, chunk repository and Alembic migration `20261206_05` with `VECTOR(1536)`, English `tsvector`/GIN, ordered source block/page references and uniqueness across `(run_id, embedding_provider, embedding_model, chunker_version, chunk_index)`. Added provider isolation and multi-page provenance tests.

### Task 4 — Structure-aware chunking ✅
**Completed:** Added best-effort ordered chunking using a 450-token target, 600-token cap, zero default overlap and source references. Packaged verified `cl100k_base` vocabulary for cold-cache offline operation and added tests.

### Task 5 — Embedding provider integration ✅
**Completed:** Added real OpenAI embedding adapter and deterministic fake provider. Validates dimensions, response shape and raw JSON values before SDK coercion; tests include `httpx.MockTransport` malformed responses.

### Task 6 — Safe, idempotent indexing ✅
**Completed:** Added `index-document --run-id UUID`. Chunks and embeddings are computed before atomic publication. Added idempotency, concurrent-indexer, blank-run and later-batch-failure tests.

### Task 7 — Verified policy/run scope ✅ (implemented; final negative-test audit pending)
**Completed:** Retrieval validates exact organization, policy number, completed run and matching indexed embedding profile before searching; preserves explicit document/run version. **Carry forward:** confirm explicit integration tests cover claim-document runs and incomplete runs, not just wrong organization/policy and unindexed versions.

### Task 8 — Three retrieval modes ✅
**Completed:** Added scoped keyword-only PostgreSQL full-text search, exact cosine vector search and RRF hybrid ranking with deterministic tie-breaking and source provenance in `app/ai/retrieval/search.py`. Integration tests exist. More realistic quality evaluation belongs to Task 10.

## Remaining work

### Task 9 — User-facing search CLI ⬜
**Maps to:** Requirement 6 — CLI portion.

**Goal:** Expose the existing `search_policy()` service through `backend/app/cli.py`, without duplicating or weakening its scope checks.

**Required command:**

```bash
search-policy \
  --organization-id UUID \
  --policy-number STRING \
  --run-id UUID \
  --query STRING \
  --top-k 5
```

**Work:**
- Add the `search-policy` parser and argument validation; default `top-k` to 5.
- Reuse `make_sessions()`, the configured embedding provider and the existing `search_policy()` service.
- Render ranked evidence as structured JSON containing chunk text, rank/score, `run_id`, source document ID/hash/version, page numbers, source block IDs and bounding boxes.
- Return explicit failure statuses for invalid/unauthorized-by-scope organization, policy, run, query or embedding profile. An ordinary no-match result must be unambiguously empty rather than silently searching a different policy/version.
- Handle provider/database failures without exposing credentials or sensitive internals.
- Add deterministic CLI tests, including valid search, empty results, invalid arguments, wrong organization/policy/run and provenance formatting.

**Acceptance:** A complete CLI-to-PostgreSQL search is exercised with synthetic evidence; no fabricated insurance coverage answer is generated. Existing CLI commands remain working.

**Boundary:** Do not implement evaluation, a public API, agent tools, authentication or LLM answer generation.

### Task 10 — Reproducible retrieval evaluation ⬜
**Maps to:** Requirement 8.

**Goal:** Measure evidence retrieval quality, rather than only verifying that SQL executes.

**Work:**
- Create **at least 12 labeled synthetic policy questions** and corresponding known-relevant source chunks/blocks. Cover paraphrases, identifiers, coverage conditions/exclusions and evidence spread across clauses.
- Add separate negative scenarios for cross-organization, wrong-policy, unindexed-run and wrong-version isolation. **Do not mix rejected scope cases into ranking metric denominators.**
- Implement `backend/app/ai/retrieval/evaluation.py` and a reproducible invocation (CLI command or documented script).
- Compare **keyword-only**, **vector-only** and **hybrid (RRF)** on the same fixed fixtures, selected run and embedding profile.
- Report **Recall@3**, **Recall@5**, **Precision@3** and **MRR** with clearly defined relevance labels and calculation rules.
- Use the deterministic fake provider in offline CI; explicitly label such results as deterministic correctness/baseline checks, **not evidence of production semantic quality**.
- If running a real OpenAI embedding evaluation separately, use synthetic data only; keep external calls and credentials out of CI. Do not invent or promise score thresholds not established in the requirements.
- Add tests for metric arithmetic, ranking comparisons, fixture stability and reproducibility. Save a concise results report under `docs/evaluations/`.

**Acceptance:** A fresh developer/CI environment can reproduce the offline comparison and all four reported metrics with no external provider calls.

### Task 11 — Full Week 3 acceptance and regression verification ⬜
**Maps to:** Requirements Section 4 (definition of done).

**Goal:** Verify that Requirements 1–8 work together and that the earlier ingestion system still behaves correctly.

**Work:**
- Run the full Week 1–3 test suite: backend unit, PostgreSQL/pgvector integration, PDF ingestion/OCR, CLI and Streamlit/UI tests, using isolated databases.
- Verify Alembic upgrade behavior and stored vector dimensions/indexes; retain migration/backup safety notes.
- Verify repeated and concurrent indexing, provider failures after successful earlier batches, atomic publication and profile/version separation.
- Test cross-tenant/wrong-policy, claim-document run, incomplete/unindexed run and old-version selection cases explicitly. Confirm rejection occurs before query embeddings/candidate reads.
- Verify text, block order, page numbers, bounding boxes and document hash/version in search results.
- Re-run Task 10's reproducible benchmark and record all four metrics and keyword/vector/hybrid comparisons.
- Verify GitHub Actions on the **final** commit and confirm no required checks were skipped.
- Update `docs/plans/week-03-task-plan.md`, and relevant README/docs with verified results and known limitations. Obtain independent review and address blocking findings.

**Acceptance checklist:**
- [ ] Existing Week 2 PDF/OCR/CLI/UI behavior remains passing.
- [ ] Completed policy extraction runs produce complete, source-traceable indexed chunks.
- [ ] Indexing is idempotent, atomic and rejects dimension mismatches.
- [ ] Organization + policy + explicit run/profile filtering prevents fallback to another scope/version.
- [ ] CLI hybrid search returns ranked text plus verifiable provenance, not a coverage decision.
- [ ] Evaluation is reproducible with Recall@3, Recall@5, Precision@3 and MRR for all three retrieval modes.
- [ ] Final GitHub Actions run is green with no skipped required tests.

**Out of scope:** Week 4 RAG answer generation, agents/tool calling, queues/Celery, authentication/public APIs, automatic endorsement applicability, Arabic evaluation and reconstructed table relationships.

## Progress tracker

- [x] 1. Baseline and architecture
- [x] 2. PostgreSQL + pgvector
- [x] 3. Chunk persistence
- [x] 4. Chunking
- [x] 5. Embedding providers
- [x] 6. Safe indexing
- [x] 7. Policy/run scoping (implementation; review test coverage in Task 11)
- [x] 8. Hybrid retrieval engine
- [ ] 9. Search CLI
- [ ] 10. Retrieval evaluation
- [ ] 11. Final verification

**Verified GitHub checkpoint:** `main` at `e3f7554d`; GitHub Actions for that commit succeeded. Re-check after subsequent changes.

## Next Codex prompt — Task 9 only

> Read `AGENTS.md`, `docs/requirements/week-03-requirements.md` and this plan. Start **Task 9 — User-facing search CLI** only. First inspect `app/cli.py`, the existing `search_policy()` interface and their tests. Implement the required command without changing retrieval behavior or weakening scope checks; add deterministic CLI/integration tests and run relevant checks. Do not start Task 10, commit or push without my approval. Reply with a concise summary, changed files, test results and blockers.

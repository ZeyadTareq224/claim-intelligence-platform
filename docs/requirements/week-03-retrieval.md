# Week 3 — Embeddings & Hybrid Retrieval

**Repository:** `ZeyadTareq224/claim-intelligence-platform` · based on `main` commit `0200e7c1` (2026-11-27)  
**Goal:** Search extracted insurance-policy evidence by meaning **and** keywords, without losing document provenance.

## 1. Integration with the current system

```text
EXISTING (Week 2)
PolicyDocument / ClaimDocument
   -> DocumentProcessingRun (source hash, version, status)
   -> ExtractedPage -> ExtractedBlock (normalized/raw text, page, bbox)

NEW (Week 3)
completed DocumentProcessingRun -> Chunker -> EmbeddingProvider -> DocumentChunk (PostgreSQL + pgvector)
policy number + authorized organization + explicit source run -> exact filtering
user question -> query embedding + PostgreSQL full-text search -> fused top-K chunks + citations
```

- **Reuse** `backend/app/domain/models.py`, `app.persistence.db.make_sessions()`, `DocumentRepository` and the existing Alembic migrations. Do not re-extract PDFs or modify Week 2's ingestion pipeline.
- Only index **completed** processing runs. Build chunks from stored `ExtractedPage.blocks` in page/block order; never combine different documents, versions, or runs in a chunk.
- The existing `ExtractedBlock.block_type` is `unknown`: **table relationships are not reliably parsed**. Do not claim table-safe retrieval or reconstruct table relationships by guessing.

## 2. Implementation requirements

1. **PostgreSQL/pgvector:** Change the `db` image in `docker-compose.yml` from plain PostgreSQL 16 to a compatible PostgreSQL **16 image with pgvector installed**; update the GitHub Actions PostgreSQL service image too. Add an Alembic migration for `CREATE EXTENSION IF NOT EXISTS vector` and the new storage/indexes. Keep the existing PostgreSQL data volume; document backup/upgrade precautions.
2. **Chunking:** Implement structure-aware *best effort* chunking over ordered, nonempty `normalized_text` blocks. Prefer natural paragraph/section boundaries; keep short related conditions/exclusions together; use a configurable token budget (initial target 300–600 tokens) and limited overlap where helpful. Store a list of source `ExtractedBlock.id`s and their page references for each chunk. Never fabricate missing headings/table structure.
3. **Embeddings:** Introduce a separate `EmbeddingProvider` interface under `backend/app/ai/retrieval/`. Implement **one real embedding provider** using existing project credentials/configuration, plus a deterministic fake for tests. Explicitly configure and store provider, model, vector dimensions and chunker version. Reject mismatched dimensions. Do not reuse the chat/completion provider as if it were an embedding API.
4. **Chunk persistence:** Add `DocumentChunk` to `app/domain/models.py` and a repository under `app/repositories/`. Required fields: `id`, `run_id` FK, `chunk_index`, `text`, `source_block_ids` (ordered), `embedding` (`VECTOR(n)`), `embedding_model`, `chunker_version`, `content_hash`, `created_at`. `organization_id`, policy and policy version must be **derived/verified through existing document relationships**, not trusted from a request. Enforce unique `(run_id, embedding_model, chunker_version, chunk_index)` and indexes for filtered search.
5. **Safe indexing:** Add an explicit `index-document --run-id UUID` CLI command to `app/cli.py`. Repeating the same run/model/chunker config must not duplicate chunks. On embedding failure, keep previously committed chunks unchanged and do not expose a half-indexed set (compute first, then commit atomically). A changed model/chunker version should be separately identifiable.
6. **Search:** Add `search-policy --organization-id UUID --policy-number STRING --run-id UUID --query STRING --top-k 5` to `app/cli.py`, backed by `app/ai/retrieval/search.py`. Verify the run belongs to the exact policy and organization, is completed **and indexed**, then search **only its chunks**. Combine cosine vector similarity with PostgreSQL full-text ranking (`tsvector`/GIN; English baseline), using rank fusion such as RRF; do not combine uncalibrated raw scores directly. Return content, ranking/score, `run_id`, source document ID/hash/version, and source page/block/bbox references. Empty/ambiguous scope or no matches => explicit empty/error result, never a fallback to another tenant or policy.
7. **Version rule:** The current `PolicyDocument.document_version` is an integer; there is **no per-endorsement effective-date model**. Therefore **do not automatically use the highest version** for an incident. The caller must supply a validated applicable source run/document version; selecting the correct endorsement for an incident is out of Week 3 scope.
8. **Evaluation:** Add >=12 labeled policy questions covering paraphrases, exact identifiers, coverage conditions/exclusions, multi-clause evidence, and negative cross-tenant/wrong-version cases. Report **Recall@3, Recall@5, Precision@3 and MRR** against known relevant source chunks/blocks. Compare keyword-only, vector-only, hybrid retrieval. Add deterministic unit tests, PostgreSQL/pgvector integration tests, and a reproducible evaluation command. Keep external API calls out of CI; use fake embeddings there.

## 3. File locations

| Existing file / area | Action |
|---|---|
| `backend/app/ai/retrieval/` (currently placeholder) | Add `chunking.py`, `embeddings.py`, `indexing.py`, `search.py`, `evaluation.py` |
| `backend/app/domain/models.py` | Add `DocumentChunk` SQLAlchemy model |
| `backend/app/repositories/` | Add `chunks.py` for writes and scoped reads |
| `backend/migrations/versions/` | Add new Alembic migration after `20261127_04` |
| `backend/app/cli.py` | Add `index-document`, `search-policy`, and optional `evaluate-retrieval` commands |
| `backend/pyproject.toml`, `.env.example` | Add pgvector Python dependency and embedding settings |
| `docker-compose.yml`, `.github/workflows/ci.yml` | Enable pgvector in PostgreSQL 16 and integration tests |
| `backend/tests/`, `docs/` | Add chunking/search/indexing/evaluation tests and a small results report |

## 4. Acceptance (definition of done)

- [ ] Existing Week 2 PDF ingestion, OCR, CLI and UI tests still pass unchanged.
- [ ] A completed policy extraction run creates chunks with vectors and traceable source blocks/pages.
- [ ] Reindexing is idempotent; failures cannot publish partial indexes; dimensional mismatch is rejected.
- [ ] Exact organization + policy + run filtering happens **before** candidate retrieval; negative tenant/version tests pass.
- [ ] Hybrid search returns ranked text and verifiable provenance; no invented coverage answer is generated.
- [ ] Retrieval evaluation runs reproducibly and reports all four metrics and baseline comparisons.
- [ ] GitHub Actions passes with real PostgreSQL + pgvector and no skipped required tests.

**Out of scope:** RAG answer generation/citations in LLM output (Week 4), tool calling/agents, queues/Celery, authentication/public APIs, automatic endorsement applicability, Arabic OCR/search evaluation, and reliable table-structure interpretation.

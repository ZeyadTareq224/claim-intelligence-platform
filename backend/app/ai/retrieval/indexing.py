"""Compute and atomically publish chunks for a completed policy run."""
import hashlib
import math

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.ai.retrieval.chunking import chunk_run, chunker_version
from app.domain.models import DocumentChunk, DocumentProcessingRun, ExtractedPage
from app.repositories.chunks import ChunkRepository


def index_document(sessions, provider, run_id):
    repository = ChunkRepository(sessions)
    version = chunker_version()
    with sessions() as session:
        run = session.scalar(select(DocumentProcessingRun).where(DocumentProcessingRun.id == run_id)
                             .options(selectinload(DocumentProcessingRun.pages).selectinload(ExtractedPage.blocks)))
        if run is None or run.status != "completed" or run.policy_document_id is None:
            raise ValueError("a completed policy processing run is required")
        existing = session.scalar(select(DocumentChunk.id).where(
            DocumentChunk.run_id == run_id, DocumentChunk.embedding_provider == provider.provider_name,
            DocumentChunk.embedding_model == provider.model_name, DocumentChunk.chunker_version == version).limit(1))
        if existing is not None:
            return "already_indexed"
        chunks = chunk_run(run)
    if not chunks:
        return "no_indexable_text"
    if provider.dimensions != 1536:
        raise ValueError("embedding dimensions must be 1536")
    vectors = []
    for start in range(0, len(chunks), 100):
        batch = chunks[start:start + 100]
        result = provider.embed([chunk.text for chunk in batch])
        if len(result) != len(batch):
            raise ValueError("embedding count mismatch")
        for vector in result:
            if (len(vector) != provider.dimensions
                    or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in vector)
                    or not any(vector)):
                raise ValueError("invalid embedding")
        vectors.extend(result)
    records = [DocumentChunk(run_id=run_id, chunk_index=index, text=chunk.text,
                             source_block_ids=list(chunk.source_block_ids), source_page_numbers=list(chunk.source_page_numbers),
                             embedding=vector, embedding_provider=provider.provider_name, embedding_model=provider.model_name,
                             embedding_dimensions=provider.dimensions, chunker_version=version,
                             content_hash=hashlib.sha256(chunk.text.encode("utf-8")).hexdigest())
               for index, (chunk, vector) in enumerate(zip(chunks, vectors))]
    return "indexed" if repository.add(records, idempotent=True) else "already_indexed"

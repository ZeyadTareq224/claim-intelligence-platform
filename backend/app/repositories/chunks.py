"""Persist chunks with references to evidence from the same processing run."""
from sqlalchemy import select

from app.domain.models import DocumentChunk, DocumentProcessingRun, ExtractedBlock, ExtractedPage


class ChunkRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, chunks: list[DocumentChunk], *, idempotent: bool = False) -> bool:
        if not chunks:
            return False
        with self.sessions.begin() as session:
            run_ids = {chunk.run_id for chunk in chunks}
            runs = session.scalars(select(DocumentProcessingRun).where(
                DocumentProcessingRun.id.in_(run_ids)
            ).with_for_update()).all()
            if len(runs) != len(run_ids) or any(run.status != "completed" for run in runs):
                raise ValueError("chunks require completed processing runs")
            if idempotent:
                profiles = {(c.run_id, c.embedding_provider, c.embedding_model, c.chunker_version) for c in chunks}
                if len(profiles) != 1:
                    raise ValueError("publication requires one run and embedding profile")
                run_id, provider, model, version = next(iter(profiles))
                existing = session.scalar(select(DocumentChunk.id).where(
                    DocumentChunk.run_id == run_id, DocumentChunk.embedding_provider == provider,
                    DocumentChunk.embedding_model == model, DocumentChunk.chunker_version == version).limit(1))
                if existing is not None:
                    return False
            block_ids = {block_id for chunk in chunks for block_id in chunk.source_block_ids}
            rows = session.execute(select(ExtractedBlock.id, ExtractedPage.run_id, ExtractedPage.page_number)
                .join(ExtractedPage, ExtractedBlock.page_id == ExtractedPage.id)
                .where(ExtractedBlock.id.in_(block_ids))).all()
            sources = {block_id: (run_id, page_number) for block_id, run_id, page_number in rows}
            for chunk in chunks:
                if not chunk.source_block_ids or len(chunk.source_block_ids) != len(chunk.source_page_numbers):
                    raise ValueError("invalid chunk source references")
                if any(sources.get(block_id) != (chunk.run_id, page_number)
                       for block_id, page_number in zip(chunk.source_block_ids, chunk.source_page_numbers)):
                    raise ValueError("chunk source does not belong to run and page")
            session.add_all(chunks)
            return True

    def for_run(self, run_id, embedding_provider, embedding_model, chunker_version):
        with self.sessions() as session:
            return session.scalars(select(DocumentChunk).where(
                DocumentChunk.run_id == run_id,
                DocumentChunk.embedding_provider == embedding_provider,
                DocumentChunk.embedding_model == embedding_model,
                DocumentChunk.chunker_version == chunker_version,
            ).order_by(DocumentChunk.chunk_index)).all()

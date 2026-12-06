"""Scoped policy evidence retrieval over a single processing run."""
from collections import defaultdict
import math

from sqlalchemy import func, select

from app.ai.retrieval.chunking import chunker_version
from app.domain.models import (DocumentChunk, DocumentProcessingRun, ExtractedBlock, ExtractedPage,
                               Policy, PolicyDocument)


def search_policy(sessions, provider, *, organization_id, policy_number, run_id, query,
                  top_k=5, mode="hybrid", version=None):
    if not organization_id or not run_id or not isinstance(policy_number, str) or not policy_number.strip():
        raise ValueError("organization, policy number and run are required")
    if not isinstance(query, str) or not query.strip() or type(top_k) is not int or top_k < 1:
        raise ValueError("query and positive top_k are required")
    if mode not in ("keyword", "vector", "hybrid"):
        raise ValueError("invalid retrieval mode")
    if provider.dimensions != 1536:
        raise ValueError("embedding dimensions must be 1536")
    version = version or chunker_version()
    profile = (DocumentChunk.run_id == run_id, DocumentChunk.embedding_provider == provider.provider_name,
               DocumentChunk.embedding_model == provider.model_name, DocumentChunk.chunker_version == version)
    with sessions() as session:
        scope = session.execute(select(DocumentProcessingRun, PolicyDocument.id).join(
            PolicyDocument, DocumentProcessingRun.policy_document_id == PolicyDocument.id).join(
            Policy, PolicyDocument.policy_id == Policy.id).where(
            DocumentProcessingRun.id == run_id, DocumentProcessingRun.status == "completed",
            Policy.organization_id == organization_id, Policy.policy_number == policy_number)).one_or_none()
        if scope is None or session.scalar(select(DocumentChunk.id).where(*profile).limit(1)) is None:
            raise ValueError("policy run is unavailable or not indexed for this profile")
        run, document_id = scope
        limit = max(top_k * 10, 50)
        rankings = []
        if mode in ("keyword", "hybrid"):
            tsquery = func.websearch_to_tsquery("english", query)
            relevance = func.ts_rank_cd(DocumentChunk.search_vector, tsquery)
            rankings.append(session.scalars(select(DocumentChunk).where(
                *profile, DocumentChunk.search_vector.op("@@")(tsquery)).order_by(
                relevance.desc(), DocumentChunk.chunk_index, DocumentChunk.id).limit(limit)).all())
        if mode in ("vector", "hybrid"):
            vectors = [provider.embed_query(query)]
            if (len(vectors) != 1 or len(vectors[0]) != 1536
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vectors[0])
                    or not any(vectors[0])):
                raise ValueError("invalid query embedding")
            distance = DocumentChunk.embedding.cosine_distance(vectors[0])
            rankings.append(session.scalars(select(DocumentChunk).where(*profile).order_by(
                distance, DocumentChunk.chunk_index, DocumentChunk.id).limit(limit)).all())
        scores = defaultdict(float)
        found = {}
        for ranking in rankings:
            for rank, chunk in enumerate(ranking, 1):
                found[chunk.id] = chunk
                scores[chunk.id] += 1 / (60 + rank)
        ordered = sorted(found.values(), key=lambda item: (-scores[item.id], item.chunk_index, item.id))[:top_k]
        ids = {block_id for chunk in ordered for block_id in chunk.source_block_ids}
        rows = session.execute(select(ExtractedBlock, ExtractedPage).join(
            ExtractedPage, ExtractedBlock.page_id == ExtractedPage.id).where(
            ExtractedBlock.id.in_(ids), ExtractedPage.run_id == run_id)).all()
        blocks = {block.id: (block, page) for block, page in rows}
        results = []
        for rank, chunk in enumerate(ordered, 1):
            references = []
            for block_id, page_number in zip(chunk.source_block_ids, chunk.source_page_numbers):
                if block_id not in blocks or blocks[block_id][1].page_number != page_number:
                    raise ValueError("chunk source references are invalid")
                block, page = blocks[block_id]
                references.append({"block_id": str(block.id), "page_number": page.page_number,
                                   "block_index": block.block_index, "bbox": block.bbox})
            results.append({"rank": rank, "score": scores[chunk.id], "text": chunk.text,
                            "run_id": str(run.id), "document_id": str(document_id),
                            "source_hash": run.source_hash, "document_version": run.policy_document_version,
                            "sources": references})
        return results

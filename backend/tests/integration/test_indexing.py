"""Indexing tests against an isolated PostgreSQL database."""
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker

from app.ai.retrieval.chunking import chunker_version
from app.ai.retrieval.embeddings import FakeEmbeddingProvider
from app.ai.retrieval.indexing import index_document
from app.domain.models import DocumentChunk, DocumentProcessingRun, Policy, PolicyDocument
from app.repositories.chunks import ChunkRepository
from test_document_ingestion import sessions, make_source, make_pdf, ingestion


@pytest.fixture(autouse=True)
def cleanup_chunks(sessions):
    yield
    with sessions.begin() as session:
        run_ids = select(DocumentProcessingRun.id).join(PolicyDocument).join(Policy).where(
            Policy.organization_id.in_(sessions.test_org_ids))
        session.execute(delete(DocumentChunk).where(DocumentChunk.run_id.in_(run_ids)))


def policy_run(sessions, tmp_path):
    document = make_source(sessions, "policy")
    path = tmp_path / "policy.pdf"
    make_pdf(path)
    return ingestion(sessions, tmp_path).ingest("policy", document, path)


def test_index_is_idempotent_and_profile_scoped(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    assert index_document(sessions, provider, run_id) == "indexed"
    assert index_document(sessions, provider, run_id) == "already_indexed"
    chunks = ChunkRepository(sessions).for_run(run_id, provider.provider_name, provider.model_name, chunker_version())
    assert len(chunks) == 1 and chunks[0].source_page_numbers == [1]
    assert chunks[0].source_block_ids and len(chunks[0].embedding) == 1536
    assert len(chunks[0].content_hash) == 64


def test_index_uses_only_one_connection_for_initial_lookup(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    engine = create_engine(os.environ["TEST_DATABASE_URL"], pool_size=1, max_overflow=0, pool_timeout=1)
    try:
        limited_sessions = sessionmaker(engine, expire_on_commit=False)
        assert index_document(limited_sessions, FakeEmbeddingProvider(), run_id) == "indexed"
    finally:
        engine.dispose()


def test_embedding_failure_preserves_existing_profiles(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    assert index_document(sessions, FakeEmbeddingProvider(), run_id) == "indexed"

    class Broken(FakeEmbeddingProvider):
        model_name = "broken"
        def embed(self, texts):
            raise RuntimeError("synthetic failure")

    with pytest.raises(RuntimeError, match="synthetic failure"):
        index_document(sessions, Broken(), run_id)
    with sessions() as session:
        assert len(session.scalars(select(DocumentChunk).where(DocumentChunk.run_id == run_id)).all()) == 1


def test_failure_on_later_batch_publishes_nothing(sessions, tmp_path, monkeypatch):
    from app.ai.retrieval import indexing
    run_id = policy_run(sessions, tmp_path)
    original = indexing.chunk_run
    monkeypatch.setattr(indexing, "chunk_run", lambda run: original(run) * 101)

    class FailsSecondBatch(FakeEmbeddingProvider):
        calls = 0
        def embed(self, texts):
            self.calls += 1
            if self.calls == 2:
                raise ValueError("second batch failed")
            return super().embed(texts)

    with pytest.raises(ValueError, match="second batch failed"):
        index_document(sessions, FailsSecondBatch(), run_id)
    with sessions() as session:
        assert session.scalars(select(DocumentChunk).where(DocumentChunk.run_id == run_id)).all() == []


def test_gemini_failure_on_later_batch_preserves_existing_profile(sessions, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.ai.retrieval import indexing
    from app.ai.retrieval.embeddings import GeminiEmbeddingProvider
    from app.ai.providers.base import ProviderError
    run_id = policy_run(sessions, tmp_path)
    assert index_document(sessions, FakeEmbeddingProvider(), run_id) == "indexed"
    original = indexing.chunk_run
    monkeypatch.setattr(indexing, "chunk_run", lambda run: original(run) * 101)
    call = Mock(side_effect=[SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 1536) for _ in range(100)]),
                             ValueError("synthetic provider failure")])
    provider = GeminiEmbeddingProvider(api_key="synthetic", client=SimpleNamespace(models=SimpleNamespace(embed_content=call)))
    with pytest.raises(ProviderError, match="invalid_output"):
        index_document(sessions, provider, run_id)
    assert call.call_count == 2
    with sessions() as session:
        rows = session.scalars(select(DocumentChunk).where(DocumentChunk.run_id == run_id)).all()
        assert len(rows) == 1 and rows[0].embedding_provider == "fake"


def test_empty_run_and_cli(sessions, tmp_path, monkeypatch, capsys):
    from app import cli
    run_id = policy_run(sessions, tmp_path)
    monkeypatch.setattr(cli, "make_sessions", lambda: sessions)
    monkeypatch.setattr(cli, "make_embedding_provider", FakeEmbeddingProvider)
    assert cli.main(["index-document", "--run-id", str(run_id)]) == 0
    assert '"status": "indexed"' in capsys.readouterr().out
    assert cli.main(["index-document", "--run-id", str(run_id)]) == 0
    assert '"status": "already_indexed"' in capsys.readouterr().out
    blank_id = policy_run(sessions, tmp_path)
    with sessions.begin() as session:
        blank_run = session.get(DocumentProcessingRun, blank_id)
        for page in blank_run.pages:
            for block in page.blocks:
                block.normalized_text = " "
    assert cli.main(["index-document", "--run-id", str(blank_id)]) == 1
    assert '"status": "no_indexable_text"' in capsys.readouterr().out


def test_concurrent_publication_is_atomic(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    barrier = Barrier(2, timeout=10)

    class ConcurrentFake(FakeEmbeddingProvider):
        def embed(self, texts):
            barrier.wait()
            return super().embed(texts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: index_document(sessions, ConcurrentFake(), run_id), range(2)))
    assert sorted(results) == ["already_indexed", "indexed"]
    with sessions() as session:
        assert len(session.scalars(select(DocumentChunk).where(DocumentChunk.run_id == run_id)).all()) == 1


def test_invalid_run_does_not_call_provider(sessions, tmp_path):
    class NeverCalled(FakeEmbeddingProvider):
        def embed(self, texts):
            raise AssertionError("provider called")
    with pytest.raises(ValueError):
        index_document(sessions, NeverCalled(), uuid4())
    run_id = policy_run(sessions, tmp_path)
    with sessions.begin() as session:
        session.get(DocumentProcessingRun, run_id).status = "partial"
    with pytest.raises(ValueError):
        index_document(sessions, NeverCalled(), run_id)

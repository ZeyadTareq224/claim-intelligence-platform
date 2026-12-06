"""Exercise chunk persistence against an isolated migrated PostgreSQL database."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import sessionmaker

from app.domain.models import (Claim, ClaimDocument, ClaimStatus, DocumentChunk, DocumentProcessingRun,
                               ExtractedBlock, ExtractedPage, Organization, ProcessingStatus)
from app.repositories.chunks import ChunkRepository


@pytest.fixture
def evidence():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("set TEST_DATABASE_URL to an isolated migrated PostgreSQL database")
    if url == os.environ.get("DATABASE_URL"):
        pytest.fail("TEST_DATABASE_URL must differ from DATABASE_URL")
    engine = create_engine(url)
    sessions = sessionmaker(engine, expire_on_commit=False)
    org_id, claim_id, document_id, run_id, other_run_id, page_id, other_page_id, block_id, other_block_id = [uuid4() for _ in range(9)]
    with sessions.begin() as session:
        session.add(Organization(id=org_id, name="Synthetic", code=org_id.hex))
        session.flush()
        session.add(Claim(id=claim_id, organization_id=org_id, claim_number="C1", description="Synthetic", status=ClaimStatus.DRAFT))
        session.flush()
        session.add(ClaimDocument(id=document_id, claim_id=claim_id, document_type="test", filename="test.pdf", content_type="application/pdf", storage_key="test", processing_status=ProcessingStatus.COMPLETED))
        session.flush()
        for number, ident in enumerate((run_id, other_run_id)):
            session.add(DocumentProcessingRun(id=ident, claim_document_id=document_id, source_hash=str(number) * 64, config_hash="a" * 64, extractor_version="1", config={}, status="completed", page_count=1))
        session.flush()
        for ident, run in ((page_id, run_id), (other_page_id, other_run_id)):
            session.add(ExtractedPage(id=ident, run_id=run, page_number=1, status="completed", method="native", width=100, height=100, rotation=0))
        session.flush()
        for ident, page in ((block_id, page_id), (other_block_id, other_page_id)):
            session.add(ExtractedBlock(id=ident, page_id=page, block_index=0, raw_text="coverage", normalized_text="coverage", block_type="unknown", method="native", bbox=[0, 0, 5, 5]))
    yield sessions, run_id, other_run_id, block_id, other_block_id
    with sessions.begin() as session:
        session.execute(delete(DocumentChunk).where(DocumentChunk.run_id.in_([run_id, other_run_id])))
        session.execute(delete(DocumentProcessingRun).where(DocumentProcessingRun.id.in_([run_id, other_run_id])))
        session.execute(delete(ClaimDocument).where(ClaimDocument.id == document_id))
        session.execute(delete(Claim).where(Claim.id == claim_id))
        session.execute(delete(Organization).where(Organization.id == org_id))
    engine.dispose()


def make_chunk(run_id, block_ids, page_numbers):
    return DocumentChunk(run_id=run_id, chunk_index=0, text="coverage condition", source_block_ids=block_ids,
                         source_page_numbers=page_numbers, embedding=[0.1] * 1536, embedding_provider="fake",
                         embedding_model="fake", embedding_dimensions=1536, chunker_version="1", content_hash="a" * 64)


def test_chunk_round_trip_and_search_index(evidence):
    sessions, run_id, _, block_id, _ = evidence
    repo = ChunkRepository(sessions)
    repo.add([make_chunk(run_id, [block_id], [1])])
    result = repo.for_run(run_id, "fake", "fake", "1")
    assert len(result) == 1 and result[0].source_block_ids == [block_id]
    assert result[0].source_page_numbers == [1] and len(result[0].embedding) == 1536
    with sessions() as session:
        assert session.scalar(text("SELECT search_vector @@ plainto_tsquery('english', 'coverage') FROM document_chunks WHERE run_id = :run_id"), {"run_id": run_id})
        assert session.scalar(text("SELECT count(*) FROM pg_indexes WHERE indexname = 'ix_chunk_search_vector'")) == 1


def test_ordered_sources_round_trip_across_pages(evidence):
    sessions, run_id, _, first_block_id, _ = evidence
    second_page_id, second_block_id = uuid4(), uuid4()
    with sessions.begin() as session:
        run = session.get(DocumentProcessingRun, run_id)
        run.page_count = 2
        session.add(ExtractedPage(id=second_page_id, run_id=run_id, page_number=2, status="completed",
                                  method="native", width=100, height=100, rotation=0))
        session.flush()
        session.add(ExtractedBlock(id=second_block_id, page_id=second_page_id, block_index=0,
                                   raw_text="condition", normalized_text="condition", block_type="unknown",
                                   method="native", bbox=[0, 0, 5, 5]))
    repo = ChunkRepository(sessions)
    repo.add([make_chunk(run_id, [first_block_id, second_block_id], [1, 2])])
    chunk = repo.for_run(run_id, "fake", "fake", "1")[0]
    assert chunk.source_block_ids == [first_block_id, second_block_id]
    assert chunk.source_page_numbers == [1, 2]


def test_providers_with_same_model_are_isolated(evidence):
    sessions, run_id, _, block_id, _ = evidence
    first = make_chunk(run_id, [block_id], [1])
    first.embedding_provider = "provider-a"
    second = make_chunk(run_id, [block_id], [1])
    second.embedding_provider = "provider-b"
    repo = ChunkRepository(sessions)
    repo.add([first, second])

    assert [chunk.embedding_provider for chunk in repo.for_run(run_id, "provider-a", "fake", "1")] == ["provider-a"]
    assert [chunk.embedding_provider for chunk in repo.for_run(run_id, "provider-b", "fake", "1")] == ["provider-b"]
    assert repo.for_run(run_id, "provider-c", "fake", "1") == []
    duplicate = make_chunk(run_id, [block_id], [1])
    duplicate.embedding_provider = "provider-a"
    with pytest.raises(IntegrityError):
        repo.add([duplicate])


@pytest.mark.parametrize("source", ["missing", "other_run", "wrong_page", "empty", "mismatched"])
def test_invalid_provenance_is_rejected(evidence, source):
    sessions, run_id, _, block_id, other_block_id = evidence
    ids, pages = {
        "missing": ([uuid4()], [1]), "other_run": ([other_block_id], [1]),
        "wrong_page": ([block_id], [2]), "empty": ([], []), "mismatched": ([block_id], []),
    }[source]
    with pytest.raises(ValueError):
        ChunkRepository(sessions).add([make_chunk(run_id, ids, pages)])
    assert ChunkRepository(sessions).for_run(run_id, "fake", "fake", "1") == []


def test_unique_key_and_vector_dimensions(evidence):
    sessions, run_id, _, block_id, _ = evidence
    repo = ChunkRepository(sessions)
    repo.add([make_chunk(run_id, [block_id], [1])])
    with pytest.raises(IntegrityError):
        repo.add([make_chunk(run_id, [block_id], [1])])
    bad = make_chunk(run_id, [block_id], [1])
    bad.chunk_index = 1
    bad.embedding = [0.1] * 3
    with pytest.raises((ValueError, StatementError)):
        repo.add([bad])
    assert len(repo.for_run(run_id, "fake", "fake", "1")) == 1


def test_batch_failure_publishes_nothing(evidence):
    sessions, run_id, _, block_id, other_block_id = evidence
    first = make_chunk(run_id, [block_id], [1])
    second = make_chunk(run_id, [other_block_id], [1])
    second.chunk_index = 1
    with pytest.raises(ValueError):
        ChunkRepository(sessions).add([first, second])
    assert ChunkRepository(sessions).for_run(run_id, "fake", "fake", "1") == []


def test_database_rejects_missing_run(evidence):
    sessions, _, _, block_id, _ = evidence
    with pytest.raises(IntegrityError):
        with sessions.begin() as session:
            session.add(make_chunk(uuid4(), [block_id], [1]))

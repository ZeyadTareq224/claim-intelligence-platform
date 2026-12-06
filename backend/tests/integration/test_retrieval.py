"""Policy retrieval against isolated PostgreSQL with deterministic embeddings."""
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.ai.retrieval.embeddings import FakeEmbeddingProvider
from app.ai.retrieval.indexing import index_document
from app.ai.retrieval.search import search_policy
from app.ai.retrieval.chunking import chunker_version
from app.domain.models import DocumentChunk, DocumentProcessingRun, Policy, PolicyDocument
from app.repositories.chunks import ChunkRepository
from test_indexing import cleanup_chunks, policy_run, sessions
from test_document_ingestion import ingestion, make_pdf, make_source


def scope_for(sessions, run_id):
    with sessions() as session:
        return session.execute(select(Policy.organization_id, Policy.policy_number).join(
            PolicyDocument, PolicyDocument.policy_id == Policy.id).join(
            DocumentProcessingRun, DocumentProcessingRun.policy_document_id == PolicyDocument.id).where(
            DocumentProcessingRun.id == run_id)).one()


@pytest.mark.parametrize("mode", ["keyword", "vector", "hybrid"])
def test_modes_return_scoped_evidence_with_provenance(sessions, tmp_path, mode):
    run_id = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    index_document(sessions, provider, run_id)
    org, number = scope_for(sessions, run_id)
    hits = search_policy(sessions, provider, organization_id=org, policy_number=number,
                         run_id=run_id, query="P-123", mode=mode)
    assert len(hits) == 1
    assert "P-123" in hits[0]["text"] and hits[0]["rank"] == 1
    assert hits[0]["run_id"] == str(run_id) and hits[0]["document_version"] == 1
    assert len(hits[0]["source_hash"]) == 64 and hits[0]["document_id"]
    assert hits[0]["sources"][0]["page_number"] == 1 and hits[0]["sources"][0]["bbox"]


def test_wrong_scope_and_unindexed_fail_before_embedding(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    org, number = scope_for(sessions, run_id)

    class NeverCalled(FakeEmbeddingProvider):
        def embed(self, texts):
            raise AssertionError("query embedding called")

    for wrong_org, wrong_number in [(org, number), (uuid4(), number), (org, "wrong")]:
        with pytest.raises(ValueError):
            search_policy(sessions, NeverCalled(), organization_id=wrong_org, policy_number=wrong_number,
                          run_id=run_id, query="coverage")
    index_document(sessions, provider, run_id)
    for wrong_org, wrong_number in [(uuid4(), number), (org, "wrong")]:
        with pytest.raises(ValueError):
            search_policy(sessions, NeverCalled(), organization_id=wrong_org, policy_number=wrong_number,
                          run_id=run_id, query="coverage")


def test_claim_and_incomplete_run_rejected_before_embedding(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    index_document(sessions, provider, run_id)
    org, number = scope_for(sessions, run_id)
    with sessions.begin() as session:
        session.get(DocumentProcessingRun, run_id).status = "partial"
    claim_document = make_source(sessions, "claim")
    path = tmp_path / "claim.pdf"
    make_pdf(path)
    claim_run = ingestion(sessions, tmp_path).ingest("claim", claim_document, path)

    class NeverCalled(FakeEmbeddingProvider):
        def embed(self, texts):
            raise AssertionError("query embedding called")

    for invalid in (run_id, claim_run):
        with pytest.raises(ValueError):
            search_policy(sessions, NeverCalled(), organization_id=org, policy_number=number,
                          run_id=invalid, query="coverage")


def test_keyword_no_match_is_empty(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    index_document(sessions, provider, run_id)
    org, number = scope_for(sessions, run_id)
    assert search_policy(sessions, provider, organization_id=org, policy_number=number,
                         run_id=run_id, query="unrelatedtermxyz", mode="keyword") == []


def test_search_cli_uses_scoped_database_evidence(sessions, tmp_path, monkeypatch, capsys):
    import json
    from app import cli
    run_id = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    index_document(sessions, provider, run_id)
    org, number = scope_for(sessions, run_id)
    monkeypatch.setattr(cli, "make_sessions", lambda: sessions)
    monkeypatch.setattr(cli, "make_embedding_provider", lambda: provider)
    args = ["search-policy", "--organization-id", str(org), "--policy-number", number,
            "--run-id", str(run_id), "--query", "P-123"]
    assert cli.main(args) == 0
    result = json.loads(capsys.readouterr().out)["results"][0]
    assert result["run_id"] == str(run_id) and result["sources"][0]["bbox"]
    args[2] = str(uuid4())
    assert cli.main(args) == 1
    assert "policy run is unavailable" in capsys.readouterr().err


def test_same_policy_number_cannot_cross_organizations(sessions, tmp_path):
    first_run = policy_run(sessions, tmp_path)
    second_run = policy_run(sessions, tmp_path)
    provider = FakeEmbeddingProvider()
    index_document(sessions, provider, first_run)
    index_document(sessions, provider, second_run)
    first_org, first_number = scope_for(sessions, first_run)
    second_org, second_number = scope_for(sessions, second_run)
    assert first_org != second_org and first_number == second_number
    with pytest.raises(ValueError):
        search_policy(sessions, provider, organization_id=first_org, policy_number=first_number,
                      run_id=second_run, query="P-123")


def test_gemini_and_openai_profiles_are_indexed_and_searched_separately(sessions, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.ai.retrieval.embeddings import GeminiEmbeddingProvider
    run_id = policy_run(sessions, tmp_path)
    org, number = scope_for(sessions, run_id)

    class OpenAIProfile(FakeEmbeddingProvider):
        provider_name = "openai"
        model_name = "text-embedding-3-small"

    call = Mock(side_effect=lambda **kwargs: SimpleNamespace(embeddings=[
        SimpleNamespace(values=[0.1] * 1536) for _ in kwargs["contents"]]))
    gemini = GeminiEmbeddingProvider(api_key="synthetic", client=SimpleNamespace(models=SimpleNamespace(embed_content=call)))
    openai = OpenAIProfile()
    index_document(sessions, openai, run_id)
    with pytest.raises(ValueError, match="not indexed"):
        search_policy(sessions, gemini, organization_id=org, policy_number=number, run_id=run_id, query="P-123")
    call.assert_not_called()
    assert index_document(sessions, gemini, run_id) == "indexed"
    assert call.call_args.kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert index_document(sessions, gemini, run_id) == "already_indexed"
    result = search_policy(sessions, gemini, organization_id=org, policy_number=number, run_id=run_id, query="P-123")
    assert len(result) == 1 and result[0]["run_id"] == str(run_id)
    assert call.call_args.kwargs["config"].task_type == "RETRIEVAL_QUERY"
    repository = ChunkRepository(sessions)
    assert len(repository.for_run(run_id, "openai", openai.model_name, chunker_version())) == 1
    assert len(repository.for_run(run_id, "gemini", gemini.model_name, chunker_version())) == 1


def test_run_version_is_explicit_and_unindexed_sibling_is_rejected(sessions, tmp_path):
    old_run = policy_run(sessions, tmp_path)
    with sessions.begin() as session:
        document_id = session.get(DocumentProcessingRun, old_run).policy_document_id
        session.get(PolicyDocument, document_id).document_version = 2
    new_run = ingestion(sessions, tmp_path).ingest("policy", document_id, tmp_path / "policy.pdf")
    provider = FakeEmbeddingProvider()
    index_document(sessions, provider, old_run)
    org, number = scope_for(sessions, old_run)
    old_hits = search_policy(sessions, provider, organization_id=org, policy_number=number,
                             run_id=old_run, query="P-123", mode="keyword")
    assert old_hits[0]["document_version"] == 1 and old_hits[0]["run_id"] == str(old_run)
    with pytest.raises(ValueError, match="not indexed"):
        search_policy(sessions, provider, organization_id=org, policy_number=number,
                      run_id=new_run, query="P-123", mode="keyword")
    index_document(sessions, provider, new_run)
    new_hits = search_policy(sessions, provider, organization_id=org, policy_number=number,
                             run_id=new_run, query="P-123", mode="keyword")
    assert new_hits[0]["document_version"] == 2 and new_hits[0]["run_id"] == str(new_run)


def test_three_modes_rank_candidates_within_verified_scope(sessions, tmp_path):
    run_id = policy_run(sessions, tmp_path)
    org, number = scope_for(sessions, run_id)
    with sessions() as session:
        block_id = session.get(DocumentProcessingRun, run_id).pages[0].blocks[0].id

    class DirectionalFake(FakeEmbeddingProvider):
        def embed(self, texts):
            return [[1.0] + [0.0] * 1535 for _ in texts]

    provider = DirectionalFake()
    chunks = []
    for index, (text, vector) in enumerate([
        ("identifier P-123 covered", [0.0, 1.0]),
        ("unrelated semantic evidence", [1.0, 0.0]),
        ("identifier P-124 excluded", [-1.0, 0.0]),
    ]):
        chunks.append(DocumentChunk(run_id=run_id, chunk_index=index, text=text,
            source_block_ids=[block_id], source_page_numbers=[1], embedding=vector + [0.0] * 1534,
            embedding_provider=provider.provider_name, embedding_model=provider.model_name,
            embedding_dimensions=1536, chunker_version=chunker_version(), content_hash="a" * 64))
    ChunkRepository(sessions).add(chunks)
    args = dict(organization_id=org, policy_number=number, run_id=run_id, query="P-123", top_k=3)
    keyword = search_policy(sessions, provider, mode="keyword", **args)
    vector = search_policy(sessions, provider, mode="vector", **args)
    hybrid = search_policy(sessions, provider, mode="hybrid", **args)
    assert keyword[0]["text"] == "identifier P-123 covered"
    assert vector[0]["text"] == "unrelated semantic evidence"
    assert {hit["text"] for hit in hybrid} == {chunk.text for chunk in chunks}
    assert [hit["score"] for hit in hybrid] == sorted((hit["score"] for hit in hybrid), reverse=True)


def test_offline_evaluation_is_reproducible(sessions):
    from app.ai.retrieval.evaluation import evaluate
    first = evaluate(sessions)
    second = evaluate(sessions)
    assert first == second
    assert first["question_count"] >= 12 and all(first["scope_rejections"].values())
    assert set(first["metrics"]) == {"keyword", "vector", "hybrid"}
    for values in first["metrics"].values():
        assert set(values) == {"recall_at_3", "recall_at_5", "precision_at_3", "mrr"}
        assert all(0 <= value <= 1 for value in values.values())

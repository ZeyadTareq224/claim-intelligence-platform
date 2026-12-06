import json
import math
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from google import genai

from app.ai.providers.base import ProviderError
from app.ai.retrieval.embeddings import GeminiEmbeddingProvider, make_embedding_provider


@pytest.fixture
def client():
    return SimpleNamespace(models=SimpleNamespace(embed_content=Mock()))


def test_document_and_query_use_separate_task_types(client):
    client.models.embed_content.return_value = SimpleNamespace(embeddings=[SimpleNamespace(values=[2.0] * 1536)])
    provider = GeminiEmbeddingProvider(api_key="synthetic", client=client)
    document = provider.embed(["synthetic document"])[0]
    document_call = client.models.embed_content.call_args.kwargs
    assert document_call["model"] == "gemini-embedding-001"
    assert document_call["contents"] == ["synthetic document"]
    assert document_call["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert document_call["config"].output_dimensionality == 1536
    query = provider.embed_query("synthetic question")
    assert client.models.embed_content.call_args.kwargs["config"].task_type == "RETRIEVAL_QUERY"
    assert len(query) == 1536 and math.isclose(math.hypot(*document), 1.0)
    assert query == document


@pytest.mark.parametrize("values", [None, [], [1.0] * 3, [True] * 1536, ["1"] * 1536,
                                    [float("nan")] * 1536, [float("inf")] * 1536, [0.0] * 1536])
def test_invalid_sdk_outputs_are_rejected(client, values):
    client.models.embed_content.return_value = SimpleNamespace(embeddings=[SimpleNamespace(values=values)])
    with pytest.raises(ProviderError, match="invalid_output"):
        GeminiEmbeddingProvider(api_key="synthetic", client=client).embed(["synthetic"])


def test_response_count_and_input_validation(client):
    provider = GeminiEmbeddingProvider(api_key="synthetic", client=client)
    assert provider.embed([]) == []
    with pytest.raises(ValueError):
        provider.embed_query(" ")
    client.models.embed_content.assert_not_called()
    client.models.embed_content.return_value = SimpleNamespace(embeddings=[])
    with pytest.raises(ProviderError, match="invalid_output"):
        provider.embed(["synthetic"])


@pytest.mark.parametrize("value,valid", [(0.25, True), (True, False), ("1.0", False)])
@pytest.mark.parametrize("task_type", ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"])
def test_real_sdk_transport_validates_raw_values(monkeypatch, value, valid, task_type):
    captured = []
    original = genai.Client

    def handle(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={"embeddings": [{"values": [value] * 1536}]})

    def create_client(**kwargs):
        kwargs["http_options"].client_args["transport"] = httpx.MockTransport(handle)
        return original(**kwargs)

    monkeypatch.setattr(genai, "Client", create_client)
    provider = GeminiEmbeddingProvider(api_key="synthetic")
    try:
        embed = (lambda: provider.embed(["synthetic"])[0]) if task_type == "RETRIEVAL_DOCUMENT" else (lambda: provider.embed_query("synthetic"))
        if valid:
            assert len(embed()) == 1536
        else:
            with pytest.raises(ProviderError, match="invalid_output"):
                embed()
        assert len(captured) == 1
        assert captured[0]["requests"][0]["taskType"] == task_type
        assert captured[0]["requests"][0]["outputDimensionality"] == 1536
    finally:
        provider.client.close()


def test_configuration_selects_gemini_without_openai_key(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-3-small")
    provider = make_embedding_provider()
    try:
        assert provider.provider_name == "gemini"
        assert provider.model_name == "gemini-embedding-001" and provider.dimensions == 1536
    finally:
        provider.client.close()


def test_configuration_rejects_unknown_provider(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="EMBEDDING_PROVIDER"):
        make_embedding_provider()


@pytest.mark.parametrize("settings", [dict(api_key=""), dict(api_key="key", model_name="other"),
                                      dict(api_key="key", dimensions=768), dict(api_key="key", timeout_seconds=0)])
def test_invalid_gemini_configuration_is_rejected(settings, client):
    with pytest.raises(ValueError):
        GeminiEmbeddingProvider(client=client, **settings)


def test_rate_limit_is_sanitized(client):
    client.models.embed_content.side_effect = genai.errors.ClientError(429, {"error": {"message": "secret"}})
    with pytest.raises(ProviderError) as error:
        GeminiEmbeddingProvider(api_key="synthetic", client=client).embed(["synthetic"])
    assert str(error.value) == "rate_limit"


def test_transport_failure_is_sanitized_through_sdk(monkeypatch):
    original = genai.Client

    def handle(request):
        raise httpx.ReadError("sensitive transport details", request=request)

    def create_client(**kwargs):
        kwargs["http_options"].client_args["transport"] = httpx.MockTransport(handle)
        return original(**kwargs)

    monkeypatch.setattr(genai, "Client", create_client)
    provider = GeminiEmbeddingProvider(api_key="synthetic")
    try:
        with pytest.raises(ProviderError) as error:
            provider.embed(["synthetic"])
        assert str(error.value) == "connection"
    finally:
        provider.client.close()

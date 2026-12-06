from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import openai
import pytest

from app.ai.providers.base import ProviderError
from app.ai.retrieval.chunking import chunker_version
from app.ai.retrieval.embeddings import FakeEmbeddingProvider, OpenAIEmbeddingProvider, make_embedding_provider


@pytest.fixture
def client():
    return SimpleNamespace(embeddings=SimpleNamespace(with_raw_response=SimpleNamespace(create=Mock())))


def provider(client):
    return OpenAIEmbeddingProvider(api_key="synthetic-key", client=client)


def test_openai_returns_vectors_in_input_order(client):
    client.embeddings.with_raw_response.create.return_value.http_response.json.return_value = {"data": [
        {"index": 1, "embedding": [2.0] * 1536},
        {"index": 0, "embedding": [1.0] * 1536},
    ]}
    assert provider(client).embed(["first", "second"]) == [[1.0] * 1536, [2.0] * 1536]
    client.embeddings.with_raw_response.create.assert_called_once_with(
        model="text-embedding-3-small", input=["first", "second"], dimensions=1536, encoding_format="float")


def test_openai_sdk_embedding_request_uses_mock_transport():
    import json

    captured = {}

    def handle(request):
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"object": "list", "model": "text-embedding-3-small",
                                        "data": [{"object": "embedding", "index": 0, "embedding": [0.1] * 1536}],
                                        "usage": {"prompt_tokens": 1, "total_tokens": 1}})

    http_client = httpx.Client(transport=httpx.MockTransport(handle))
    sdk = openai.OpenAI(api_key="synthetic-key", http_client=http_client, max_retries=0)
    try:
        vectors = OpenAIEmbeddingProvider(api_key="synthetic-key", client=sdk).embed(["synthetic"])
    finally:
        sdk.close()
    assert len(vectors[0]) == 1536
    assert captured == {"model": "text-embedding-3-small", "input": ["synthetic"],
                        "dimensions": 1536, "encoding_format": "float"}


@pytest.mark.parametrize("value", [True, "1.0"])
def test_sdk_raw_response_rejects_coercible_values(value):
    def handle(request):
        return httpx.Response(200, json={"object": "list", "model": "text-embedding-3-small",
                                        "data": [{"object": "embedding", "index": 0, "embedding": [value] * 1536}],
                                        "usage": {"prompt_tokens": 1, "total_tokens": 1}})

    http_client = httpx.Client(transport=httpx.MockTransport(handle))
    sdk = openai.OpenAI(api_key="synthetic-key", http_client=http_client, max_retries=0)
    try:
        with pytest.raises(ProviderError, match="invalid_output"):
            OpenAIEmbeddingProvider(api_key="synthetic-key", client=sdk).embed(["synthetic"])
    finally:
        sdk.close()


@pytest.mark.parametrize("payload", [None, [], {}, {"data": {}}, {"data": [{"embedding": [1.0] * 1536}]}])
def test_malformed_response_structure_is_rejected(client, payload):
    client.embeddings.with_raw_response.create.return_value.http_response.json.return_value = payload
    with pytest.raises(ProviderError, match="invalid_output"):
        provider(client).embed(["synthetic"])


@pytest.mark.parametrize("data", [
    [], [{"index": 0, "embedding": [1.0] * 3}],
    [{"index": 1, "embedding": [1.0] * 1536}],
    [{"index": 0, "embedding": [0.0] * 1536}],
    [{"index": 0, "embedding": [float("nan")] * 1536}],
    [{"index": 0, "embedding": [float("inf")] * 1536}],
    [{"index": 0, "embedding": [True] * 1536}],
    [{"index": 0, "embedding": ["1.0"] * 1536}],
    [{"index": 0, "embedding": None}], [{"index": False, "embedding": [1.0] * 1536}],
    [None], "invalid", None,
])
def test_invalid_provider_output_is_rejected(client, data):
    client.embeddings.with_raw_response.create.return_value.http_response.json.return_value = {"data": data}
    with pytest.raises(ProviderError, match="invalid_output"):
        provider(client).embed(["synthetic"])


def test_duplicate_response_indices_are_rejected(client):
    client.embeddings.with_raw_response.create.return_value.http_response.json.return_value = {"data": [
        {"index": 0, "embedding": [1.0] * 1536},
        {"index": 0, "embedding": [1.0] * 1536},
    ]}
    with pytest.raises(ProviderError, match="invalid_output"):
        provider(client).embed(["one", "two"])


def test_invalid_input_and_empty_batch_do_not_call_provider(client):
    adapter = provider(client)
    assert adapter.embed([]) == []
    with pytest.raises(ValueError):
        adapter.embed([" "])
    client.embeddings.with_raw_response.create.assert_not_called()


def test_provider_errors_are_sanitized(client):
    response = httpx.Response(401, request=httpx.Request("POST", "https://example.invalid"))
    client.embeddings.with_raw_response.create.side_effect = openai.AuthenticationError("secret details", response=response, body=None)
    with pytest.raises(ProviderError) as error:
        provider(client).embed(["synthetic"])
    assert str(error.value) == "authentication"


@pytest.mark.parametrize("kind,expected", [("timeout", "timeout"), ("connection", "connection"), ("rate", "rate_limit")])
def test_provider_failures(client, kind, expected):
    request = httpx.Request("POST", "https://example.invalid")
    errors = {
        "timeout": openai.APITimeoutError(request=request),
        "connection": openai.APIConnectionError(request=request),
        "rate": openai.RateLimitError("sensitive", response=httpx.Response(429, request=request), body=None),
    }
    client.embeddings.with_raw_response.create.side_effect = errors[kind]
    with pytest.raises(ProviderError) as error:
        provider(client).embed(["synthetic"])
    assert str(error.value) == expected


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf")])
def test_invalid_timeout_is_rejected(client, timeout):
    with pytest.raises(ValueError):
        OpenAIEmbeddingProvider(api_key="key", timeout_seconds=timeout, client=client)


def test_settings_require_key_and_compatible_profile(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        make_embedding_provider()
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")
    with pytest.raises(ValueError, match="1536"):
        make_embedding_provider()
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1536")
    monkeypatch.setenv("EMBEDDING_MODEL", "other")
    with pytest.raises(ValueError, match="text-embedding-3-small"):
        make_embedding_provider()


def test_fake_is_deterministic_and_has_distinct_profile():
    fake = FakeEmbeddingProvider()
    first = fake.embed(["synthetic", "other"])
    assert first == fake.embed(["synthetic", "other"])
    assert first[0] != first[1] and len(first[0]) == 1536
    assert (fake.provider_name, fake.model_name) != ("openai", "text-embedding-3-small")
    assert fake.embed([]) == []
    with pytest.raises(ValueError):
        fake.embed([""])


def test_chunker_version_encodes_effective_configuration():
    assert chunker_version() == "v1-cl100k_base-target450-max600-overlap0"
    assert chunker_version(target_tokens=300, max_tokens=500) == "v1-cl100k_base-target300-max500-overlap0"
    with pytest.raises(ValueError):
        chunker_version(target_tokens=601)

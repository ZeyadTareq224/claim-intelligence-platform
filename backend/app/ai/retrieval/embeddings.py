"""Embedding adapters for retrieval, independent of claim extraction."""
import hashlib
import math
import os
from typing import Protocol

import openai

from app.ai.providers.base import ProviderError


class EmbeddingProvider(Protocol):
    provider_name: str
    model_name: str
    dimensions: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbeddingProvider:
    provider_name = "openai"

    def __init__(self, *, api_key: str, model_name: str = "text-embedding-3-small",
                 dimensions: int = 1536, timeout_seconds: float = 30, client=None):
        if not api_key.strip():
            raise ValueError("OPENAI_API_KEY is required")
        if model_name != "text-embedding-3-small" or dimensions != 1536:
            raise ValueError("embedding model must be text-embedding-3-small with 1536 dimensions")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("embedding timeout must be positive")
        self.model_name = model_name
        self.dimensions = dimensions
        self.client = client if client is not None else openai.OpenAI(
            api_key=api_key, timeout=timeout_seconds, max_retries=0)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("embedding inputs must be nonempty strings")
        if not texts:
            return []
        try:
            response = self.client.embeddings.with_raw_response.create(
                model=self.model_name, input=texts, dimensions=self.dimensions, encoding_format="float")
            payload = response.http_response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ProviderError("invalid_output")
            rows = payload["data"]
            if (len(rows) != len(texts)
                    or any(not isinstance(row, dict) or type(row.get("index")) is not int for row in rows)
                    or sorted(row["index"] for row in rows) != list(range(len(texts)))):
                raise ProviderError("invalid_output")
            vectors = []
            for row in sorted(rows, key=lambda row: row["index"]):
                vector = row.get("embedding")
                if (not isinstance(vector, list) or len(vector) != self.dimensions
                        or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in vector)
                        or not any(vector)):
                    raise ProviderError("invalid_output")
                vectors.append([float(value) for value in vector])
            return vectors
        except ProviderError:
            raise
        except openai.APITimeoutError as exc:
            raise ProviderError("timeout") from exc
        except openai.AuthenticationError as exc:
            raise ProviderError("authentication") from exc
        except openai.APIConnectionError as exc:
            raise ProviderError("connection") from exc
        except openai.RateLimitError as exc:
            raise ProviderError("rate_limit") from exc
        except openai.OpenAIError as exc:
            raise ProviderError("provider_error") from exc
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            raise ProviderError("invalid_output") from exc


class FakeEmbeddingProvider:
    """Stable test vectors with a profile distinct from real embeddings."""
    provider_name = "fake"
    model_name = "deterministic-shake256-v1"
    dimensions = 1536

    def embed(self, texts: list[str]) -> list[list[float]]:
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("embedding inputs must be nonempty strings")
        return [[(value - 127.5) / 127.5 for value in hashlib.shake_256(text.encode("utf-8")).digest(self.dimensions)]
                for text in texts]


def make_embedding_provider() -> OpenAIEmbeddingProvider:
    return OpenAIEmbeddingProvider(
        api_key=os.getenv("OPENAI_API_KEY", ""),
        model_name=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
        dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "1536")),
        timeout_seconds=float(os.getenv("OPENAI_TIMEOUT_SECONDS", "30")),
    )

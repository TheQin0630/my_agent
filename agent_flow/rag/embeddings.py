import hashlib
import math
import os
from time import perf_counter
from typing import List, Protocol, Sequence

import httpx
from opentelemetry.propagate import inject
from observability import TelemetryCollector


class EmbeddingProvider(Protocol):
    dimension: int

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        ...

    def embed_query(self, text: str) -> List[float]:
        ...


class HashingEmbeddingProvider:
    """Deterministic local embedding for development and tests.

    Production should configure an embedding API; this provider deliberately has
    no model download and preserves character n-gram overlap for Chinese text.
    """

    def __init__(self, dimension: int = 384) -> None:
        if dimension < 32:
            raise ValueError("dimension must be at least 32")
        self.dimension = dimension

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)

    def _embed(self, text: str) -> List[float]:
        normalized = "".join(text.lower().split())
        features = list(normalized)
        features.extend(
            normalized[index : index + 2]
            for index in range(max(0, len(normalized) - 1))
        )
        vector = [0.0] * self.dimension
        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]


class OpenAIEmbeddingProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        dimension: int,
        timeout_seconds: float = 30.0,
        telemetry: TelemetryCollector | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.dimension = dimension
        self.timeout_seconds = timeout_seconds
        self.telemetry = telemetry

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if self.telemetry:
            inject(headers)
        started = perf_counter()
        success = True
        span = (
            self.telemetry.span(
                "dependency.embedding",
                {"gen_ai.request.model": self.model},
            )
            if self.telemetry
            else _NullContext()
        )
        try:
            with span:
                response = httpx.post(
                    f"{self.base_url}/embeddings",
                    headers=headers,
                    json={"model": self.model, "input": list(texts)},
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
                payload = response.json()
                ordered = sorted(payload["data"], key=lambda item: item["index"])
                vectors = [item["embedding"] for item in ordered]
                if len(vectors) != len(texts) or any(
                    len(item) != self.dimension for item in vectors
                ):
                    raise RuntimeError("Embedding API returned an unexpected vector shape.")
                return vectors
        except Exception:
            success = False
            raise
        finally:
            if self.telemetry:
                self.telemetry.record_dependency(
                    "embedding",
                    "embed_documents",
                    success,
                    int((perf_counter() - started) * 1000),
                )

    def embed_query(self, text: str) -> List[float]:
        return self.embed_documents([text])[0]


def build_embedding_provider_from_env(
    telemetry: TelemetryCollector | None = None,
) -> EmbeddingProvider:
    provider = os.getenv("EMBEDDING_PROVIDER", "hashing").strip().lower()
    dimension = int(os.getenv("EMBEDDING_DIMENSION", "384"))
    if provider == "openai_compatible":
        api_key = os.getenv("EMBEDDING_API_KEY", "")
        base_url = os.getenv("EMBEDDING_BASE_URL", "")
        model = os.getenv("EMBEDDING_MODEL", "")
        if not api_key or not base_url or not model:
            raise RuntimeError("Embedding API configuration is incomplete.")
        return OpenAIEmbeddingProvider(
            base_url,
            api_key,
            model,
            dimension,
            telemetry=telemetry,
        )
    if provider != "hashing":
        raise RuntimeError(f"Unsupported embedding provider: {provider}")
    return HashingEmbeddingProvider(dimension)


class _NullContext:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc_value, traceback):
        return False

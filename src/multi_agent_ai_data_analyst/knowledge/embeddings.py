"""Local Ollama embedding client with model and vector validation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class EmbeddingServiceError(RuntimeError):
    """Local embedding service returned an invalid or unavailable response."""


@dataclass(frozen=True, slots=True)
class EmbeddingModelInfo:
    name: str
    digest: str
    dimensions: int


class OllamaEmbeddingClient:
    """Call Ollama locally; no remote embedding service is permitted."""

    def __init__(
        self,
        model: str = "nomic-embed-text:v1.5",
        base_url: str = "http://127.0.0.1:11434",
        dimensions: int = 768,
        timeout: float = 180.0,
        batch_size: int = 8,
    ) -> None:
        parsed = urlsplit(base_url)

        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Ollama must use a local HTTP loopback address.")

        if not model.strip():
            raise ValueError("An embedding model name is required.")

        if dimensions != 768:
            raise ValueError("This knowledge store requires 768 dimensions.")

        if timeout <= 0 or batch_size < 1:
            raise ValueError("Invalid embedding timeout or batch size.")

        self.model = model
        self.base_url = base_url.rstrip("/")
        self.dimensions = dimensions
        self.timeout = timeout
        self.batch_size = batch_size

    def _request_json(
        self,
        path: str,
        payload: dict[str, object] | None = None,
    ) -> dict[str, object]:
        data = None
        headers = {"Accept": "application/json"}

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method="POST" if data is not None else "GET",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read())

        except HTTPError as exc:
            raise EmbeddingServiceError(
                f"Ollama returned HTTP {exc.code} for {path}."
            ) from exc

        except URLError as exc:
            raise EmbeddingServiceError(
                f"Ollama is unavailable for {path}: {type(exc.reason).__name__}."
            ) from exc

        except (TimeoutError, OSError) as exc:
            raise EmbeddingServiceError(
                f"Ollama request failed for {path}: {type(exc).__name__}."
            ) from exc

        if not isinstance(result, dict):
            raise EmbeddingServiceError("Ollama response must be a JSON object.")

        return result

    def model_info(self) -> EmbeddingModelInfo:
        response = self._request_json("/api/tags")
        models = response.get("models")

        if not isinstance(models, list):
            raise EmbeddingServiceError("Ollama model list is invalid.")

        model = next(
            (
                item
                for item in models
                if isinstance(item, dict)
                and (item.get("name") == self.model or item.get("model") == self.model)
            ),
            None,
        )

        if model is None:
            raise EmbeddingServiceError(
                f"Required local model is not installed: {self.model}."
            )

        digest = model.get("digest")

        if not isinstance(digest, str) or not digest.strip():
            raise EmbeddingServiceError("Ollama did not report a model digest.")

        return EmbeddingModelInfo(
            name=self.model,
            digest=digest,
            dimensions=self.dimensions,
        )

    def _validate_vector(self, vector: object) -> list[float]:
        if not isinstance(vector, list):
            raise EmbeddingServiceError("Embedding must be a numeric array.")

        if len(vector) != self.dimensions:
            raise EmbeddingServiceError(
                f"Expected {self.dimensions} dimensions; received {len(vector)}."
            )

        result: list[float] = []

        for value in vector:
            if (
                isinstance(value, bool)
                or not isinstance(value, (float, int))
                or not math.isfinite(value)
            ):
                raise EmbeddingServiceError(
                    "Embedding contains a non-finite or non-numeric value."
                )

            result.append(float(value))

        norm = math.sqrt(sum(value * value for value in result))

        if not math.isfinite(norm) or norm <= 0:
            raise EmbeddingServiceError("Embedding has an invalid vector norm.")

        return result

    def embed_documents(
        self,
        documents: list[str],
    ) -> list[list[float]]:
        if not documents:
            return []

        if any(not isinstance(item, str) or not item.strip() for item in documents):
            raise ValueError("Embedding documents must be non-empty strings.")

        vectors: list[list[float]] = []

        for start in range(0, len(documents), self.batch_size):
            batch = documents[start : start + self.batch_size]

            response = self._request_json(
                "/api/embed",
                {
                    "model": self.model,
                    "input": ["search_document: " + item for item in batch],
                    "truncate": False,
                },
            )

            returned = response.get("embeddings")

            if not isinstance(returned, list) or len(returned) != len(batch):
                raise EmbeddingServiceError(
                    "Ollama returned an unexpected number of document vectors."
                )

            vectors.extend(self._validate_vector(item) for item in returned)

        return vectors

    def embed_query(self, query: str) -> list[float]:
        if not query.strip():
            raise ValueError("The search query must not be empty.")

        response = self._request_json(
            "/api/embed",
            {
                "model": self.model,
                "input": ["search_query: " + query],
                "truncate": False,
            },
        )

        returned = response.get("embeddings")

        if not isinstance(returned, list) or len(returned) != 1:
            raise EmbeddingServiceError(
                "Ollama returned an unexpected query embedding response."
            )

        return self._validate_vector(returned[0])

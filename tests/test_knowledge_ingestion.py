"""Deterministic chunking and local Ollama embedding tests."""

import math

import pytest

from multi_agent_ai_data_analyst.knowledge.chunking import (
    CHUNKING_VERSION,
    chunk_text,
)
from multi_agent_ai_data_analyst.knowledge.embeddings import (
    EmbeddingServiceError,
    OllamaEmbeddingClient,
)


def test_chunking_is_deterministic_and_bounded():
    content = "Paragraph with useful business context. " * 80
    first = chunk_text(content, max_chars=160, overlap_chars=20)
    second = chunk_text(content, max_chars=160, overlap_chars=20)

    assert first == second
    assert len(first) > 1
    assert all(0 < len(chunk) <= 160 for chunk in first)


def test_chunking_empty_content_returns_no_chunks():
    assert chunk_text("") == ()
    assert chunk_text("  \n  ") == ()


def test_chunking_normalizes_line_endings():
    chunks = chunk_text("first paragraph.\r\n\r\nsecond paragraph.")
    assert all("\r" not in chunk for chunk in chunks)


def test_chunking_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_text("some content", max_chars=10, overlap_chars=10)

    with pytest.raises(ValueError):
        chunk_text("some content", max_chars=10, overlap_chars=-1)


def test_chunking_version_is_explicit():
    assert CHUNKING_VERSION == "char-window-v1-1600-160"


def test_ollama_client_accepts_only_local_base_urls():
    with pytest.raises(ValueError, match="local HTTP loopback"):
        OllamaEmbeddingClient(base_url="https://example.com")


def test_model_digest_is_read_from_ollama_tags(monkeypatch):
    client = OllamaEmbeddingClient()

    monkeypatch.setattr(
        client,
        "_request_json",
        lambda path, payload=None: {
            "models": [
                {
                    "name": "nomic-embed-text:v1.5",
                    "digest": "sha256:example",
                }
            ]
        },
    )

    info = client.model_info()

    assert info.name == "nomic-embed-text:v1.5"
    assert info.digest == "sha256:example"
    assert info.dimensions == 768


def test_document_embeddings_use_document_prefix(monkeypatch):
    client = OllamaEmbeddingClient()
    captured = {}

    def fake_request(path, payload=None):
        captured["path"] = path
        captured["payload"] = payload
        return {
            "embeddings": [
                [1.0] + [0.0] * 767,
                [0.0, 1.0] + [0.0] * 766,
            ]
        }

    monkeypatch.setattr(client, "_request_json", fake_request)

    vectors = client.embed_documents(["first document", "second document"])

    assert captured["path"] == "/api/embed"
    assert captured["payload"]["input"] == [
        "search_document: first document",
        "search_document: second document",
    ]
    assert len(vectors) == 2
    assert all(len(vector) == 768 for vector in vectors)


def test_query_embedding_uses_query_prefix(monkeypatch):
    client = OllamaEmbeddingClient()
    captured = {}

    def fake_request(path, payload=None):
        captured["payload"] = payload
        return {"embeddings": [[1.0] + [0.0] * 767]}

    monkeypatch.setattr(client, "_request_json", fake_request)

    vector = client.embed_query("How are sales calculated?")

    assert captured["payload"]["input"] == ["search_query: How are sales calculated?"]
    assert len(vector) == 768


def test_rejects_wrong_embedding_dimensions(monkeypatch):
    client = OllamaEmbeddingClient()

    monkeypatch.setattr(
        client,
        "_request_json",
        lambda path, payload=None: {"embeddings": [[1.0, 2.0]]},
    )

    with pytest.raises(EmbeddingServiceError, match="Expected 768"):
        client.embed_query("question")


@pytest.mark.parametrize(
    "bad_value",
    [
        0.0,
        float("nan"),
        float("inf"),
    ],
)
def test_rejects_zero_or_non_finite_embeddings(monkeypatch, bad_value):
    client = OllamaEmbeddingClient()

    monkeypatch.setattr(
        client,
        "_request_json",
        lambda path, payload=None: {"embeddings": [[bad_value] + [0.0] * 767]},
    )

    with pytest.raises(EmbeddingServiceError):
        client.embed_query("question")


def test_rejects_embedding_response_with_wrong_batch_count(monkeypatch):
    client = OllamaEmbeddingClient()

    monkeypatch.setattr(
        client,
        "_request_json",
        lambda path, payload=None: {"embeddings": [[1.0] + [0.0] * 767]},
    )

    with pytest.raises(EmbeddingServiceError, match="number of document"):
        client.embed_documents(["first", "second"])


def test_embeddings_are_finite_and_have_positive_norm():
    client = OllamaEmbeddingClient()
    vector = client._validate_vector([0.5] + [0.0] * 767)

    assert all(math.isfinite(value) for value in vector)
    assert math.sqrt(sum(value * value for value in vector)) > 0

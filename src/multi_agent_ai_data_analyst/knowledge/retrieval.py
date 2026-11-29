"""Exact cosine-similarity retrieval over the local pgvector knowledge store."""

from __future__ import annotations

import math
from dataclasses import dataclass

from sqlalchemy import Engine, text

from multi_agent_ai_data_analyst.knowledge.embeddings import (
    OllamaEmbeddingClient,
)


@dataclass(frozen=True, slots=True)
class RetrievalHit:
    chunk_id: str
    source_type: str
    source_key: str
    title: str
    source_uri: str | None
    chunk_index: int
    content: str
    cosine_distance: float


class KnowledgeRetriever:
    """Retrieve source chunks using the local embedding model and pgvector."""

    def __init__(
        self,
        engine: Engine,
        embedding_client: OllamaEmbeddingClient,
        max_query_chars: int = 2000,
        max_top_k: int = 20,
    ) -> None:
        if not 1 <= max_query_chars <= 2000:
            raise ValueError("max_query_chars must be between 1 and 2000.")

        if not 1 <= max_top_k <= 20:
            raise ValueError("max_top_k must be between 1 and 20.")

        self._engine = engine
        self._embedding_client = embedding_client
        self._max_query_chars = max_query_chars
        self._max_top_k = max_top_k

    def search(
        self,
        query: str,
        top_k: int = 5,
    ) -> tuple[RetrievalHit, ...]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query must not be empty.")

        if len(query) > self._max_query_chars:
            raise ValueError("Search query exceeds the configured length limit.")

        if not 1 <= top_k <= self._max_top_k:
            raise ValueError(f"top_k must be between 1 and {self._max_top_k}.")

        vector = self._embedding_client.embed_query(query)
        vector_literal = "[" + ",".join(repr(float(value)) for value in vector) + "]"

        statement = text("""
            SELECT
                c.chunk_id::text AS chunk_id,
                d.source_type,
                d.source_key,
                d.title,
                d.source_uri,
                c.chunk_index,
                c.content,
                c.embedding OPERATOR(extensions.<=>)
                    CAST(:query_vector AS extensions.vector)
                    AS cosine_distance
            FROM knowledge.chunks c
            JOIN knowledge.documents d
              ON d.document_id = c.document_id
            WHERE d.is_active = true
            ORDER BY
                c.embedding OPERATOR(extensions.<=>)
                    CAST(:query_vector AS extensions.vector),
                c.chunk_id
            LIMIT :top_k
        """)

        with self._engine.connect() as connection:
            rows = (
                connection.execute(
                    statement,
                    {
                        "query_vector": vector_literal,
                        "top_k": top_k,
                    },
                )
                .mappings()
                .all()
            )

        results = []

        for row in rows:
            distance = float(row["cosine_distance"])

            if not math.isfinite(distance):
                raise RuntimeError("Vector search returned a non-finite distance.")

            results.append(
                RetrievalHit(
                    chunk_id=row["chunk_id"],
                    source_type=row["source_type"],
                    source_key=row["source_key"],
                    title=row["title"],
                    source_uri=row["source_uri"],
                    chunk_index=int(row["chunk_index"]),
                    content=row["content"],
                    cosine_distance=distance,
                )
            )

        return tuple(results)

"""Idempotently ingest live schema documentation into local pgvector."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from multi_agent_ai_data_analyst.database.config import (  # noqa: E402
    DatabaseSettings,
)
from multi_agent_ai_data_analyst.database.engine import (  # noqa: E402
    create_database_engine,
)
from multi_agent_ai_data_analyst.knowledge.chunking import (  # noqa: E402
    CHUNKING_VERSION,
)
from multi_agent_ai_data_analyst.knowledge.embeddings import (  # noqa: E402
    OllamaEmbeddingClient,
)
from multi_agent_ai_data_analyst.knowledge.ingestion import (  # noqa: E402
    KnowledgeDocument,
    build_schema_documents,
)

MODEL = "nomic-embed-text:v1.5"
DIMENSIONS = 768
PREFIX = "search_document:"


def stop(message: str) -> None:
    raise RuntimeError(message)


def writer_connection(settings, password: str):
    return psycopg.connect(
        host=settings.host,
        port=settings.port,
        dbname=settings.database,
        user="knowledge_ingester",
        password=password,
        connect_timeout=10,
        options="-c statement_timeout=15000 -c lock_timeout=3000",
        autocommit=True,
    )


def check_writer_identity(connection, database: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT
                current_user,
                current_database(),
                role.rolcanlogin,
                role.rolsuper,
                role.rolcreatedb,
                role.rolcreaterole,
                role.rolinherit,
                role.rolreplication,
                role.rolbypassrls,
                has_schema_privilege(current_user, 'knowledge', 'USAGE'),
                has_schema_privilege(current_user, 'knowledge', 'CREATE'),
                has_schema_privilege(current_user, 'extensions', 'USAGE'),
                has_schema_privilege(current_user, 'extensions', 'CREATE'),
                has_schema_privilege(current_user, 'business', 'USAGE')
            FROM pg_roles role
            WHERE role.rolname = current_user
        """)

        expected = (
            "knowledge_ingester",
            database,
            True,
            False,
            False,
            False,
            False,
            False,
            False,
            True,
            False,
            True,
            False,
            False,
        )

        if cursor.fetchone() != expected:
            stop("Ingestion role identity or schema privileges are incorrect.")

        for table in ("knowledge.documents", "knowledge.chunks"):
            cursor.execute(
                """
                SELECT
                    has_table_privilege(current_user, %s, 'SELECT'),
                    has_table_privilege(current_user, %s, 'INSERT'),
                    has_table_privilege(current_user, %s, 'UPDATE'),
                    has_table_privilege(current_user, %s, 'DELETE'),
                    has_table_privilege(current_user, %s, 'TRUNCATE')
            """,
                (table, table, table, table, table),
            )

            if cursor.fetchone() != (True, True, True, True, False):
                stop(f"Unexpected ingestion permissions on {table}.")


def is_document_current(
    connection,
    document: KnowledgeDocument,
    chunk_hashes: list[str],
    model_digest: str,
) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT document_id, content_sha256
            FROM knowledge.documents
            WHERE source_type = %s AND source_key = %s
        """,
            (document.source_type, document.source_key),
        )

        stored_document = cursor.fetchone()

        if not stored_document:
            return False

        document_id, content_hash = stored_document

        if content_hash != document.content_sha256:
            return False

        cursor.execute(
            """
            SELECT
                chunk_index,
                content_sha256,
                embedding_model,
                embedding_model_digest,
                embedding_dimensions,
                embedding_prefix,
                metadata
            FROM knowledge.chunks
            WHERE document_id = %s
            ORDER BY chunk_index
        """,
            (document_id,),
        )

        stored_chunks = cursor.fetchall()

    if len(stored_chunks) != len(chunk_hashes):
        return False

    for index, row in enumerate(stored_chunks):
        (
            chunk_index,
            chunk_hash,
            model_name,
            digest,
            dimensions,
            prefix,
            metadata,
        ) = row

        if (
            chunk_index != index
            or chunk_hash != chunk_hashes[index]
            or model_name != MODEL
            or digest != model_digest
            or dimensions != DIMENSIONS
            or prefix != PREFIX
            or not isinstance(metadata, dict)
            or metadata.get("chunking_version") != CHUNKING_VERSION
        ):
            return False

    return True


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"


def verify_reader_and_retrieve(
    engine,
    embedding_client: OllamaEmbeddingClient,
    source_keys: list[str],
) -> tuple[int, int, list[dict[str, object]]]:
    query_vector = embedding_client.embed_query(
        "Which database tables, columns and relationships "
        "describe orders and customers?"
    )

    vector_value = vector_literal(query_vector)

    with engine.connect() as connection:
        permissions = connection.execute(
            text("""
            SELECT
                current_user,
                has_schema_privilege(current_user, 'knowledge', 'USAGE'),
                has_schema_privilege(current_user, 'knowledge', 'CREATE'),
                has_schema_privilege(current_user, 'extensions', 'USAGE'),
                has_schema_privilege(current_user, 'extensions', 'CREATE'),
                has_type_privilege(current_user, 'extensions.vector', 'USAGE'),
                has_table_privilege(current_user, 'knowledge.documents', 'SELECT'),
                has_table_privilege(current_user, 'knowledge.documents', 'INSERT'),
                has_table_privilege(current_user, 'knowledge.chunks', 'SELECT'),
                has_table_privilege(current_user, 'knowledge.chunks', 'INSERT'),
                current_setting('transaction_read_only')
        """)
        ).one()

        expected = (
            "analytics_reader",
            True,
            False,
            True,
            False,
            True,
            True,
            False,
            True,
            False,
            "on",
        )

        if tuple(permissions) != expected:
            stop("Reader vector retrieval permissions are incorrect.")

        counts = connection.execute(
            text("""
            SELECT
                count(DISTINCT d.document_id),
                count(c.chunk_id)
            FROM knowledge.documents d
            LEFT JOIN knowledge.chunks c
              ON c.document_id = d.document_id
            WHERE d.source_type = 'schema_reference'
              AND d.source_key = ANY(CAST(:source_keys AS text[]))
        """),
            {"source_keys": source_keys},
        ).one()

        document_count, chunk_count = map(int, counts)

        if document_count != len(source_keys) or chunk_count < document_count:
            stop("Ingested knowledge document/chunk counts are inconsistent.")

        # Exact cosine distance is used for the initial retrieval baseline.
        results = (
            connection.execute(
                text("""
            SELECT
                d.title,
                d.source_type,
                c.chunk_index,
                c.embedding OPERATOR(extensions.<=>)
                    CAST(:query_vector AS extensions.vector)
                    AS cosine_distance
            FROM knowledge.chunks c
            JOIN knowledge.documents d
              ON d.document_id = c.document_id
            WHERE d.is_active = true
            ORDER BY
                c.embedding OPERATOR(extensions.<=>)
                    CAST(:query_vector AS extensions.vector)
            LIMIT 3
        """),
                {"query_vector": vector_value},
            )
            .mappings()
            .all()
        )

    if not results:
        stop("Vector retrieval returned no matching knowledge chunks.")

    safe_results = [
        {
            "title": row["title"],
            "source_type": row["source_type"],
            "chunk_index": row["chunk_index"],
            "cosine_distance": round(float(row["cosine_distance"]), 6),
        }
        for row in results
    ]

    return document_count, chunk_count, safe_results


def main() -> int:
    root = Path(__file__).resolve().parents[1]

    settings = DatabaseSettings.from_environment()
    writer_password = os.environ.get("KNOWLEDGE_INGESTER_PASSWORD")

    # DatabaseSettings loads the .env file. Load the ingestion-only secret
    # through dotenv without printing it.
    from dotenv import load_dotenv

    load_dotenv(root / ".env", override=False)
    writer_password = os.environ.get("KNOWLEDGE_INGESTER_PASSWORD")

    if not writer_password:
        stop("KNOWLEDGE_INGESTER_PASSWORD is missing from the local environment.")

    embedding_client = OllamaEmbeddingClient(
        model=MODEL,
        base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        dimensions=DIMENSIONS,
        batch_size=8,
    )

    model_info = embedding_client.model_info()

    if model_info.name != MODEL or model_info.dimensions != DIMENSIONS:
        stop("Embedding model identity or dimensionality mismatch.")

    engine = create_database_engine(settings)

    try:
        documents = build_schema_documents(engine, root)
        prepared = []

        for document in documents:
            chunks = document.chunks
            chunk_hashes = [
                __import__("hashlib").sha256(chunk.encode("utf-8")).hexdigest()
                for chunk in chunks
            ]

            prepared.append((document, chunks, chunk_hashes))

        print("===== KNOWLEDGE CORPUS DISCOVERED =====")
        print("Live business tables:", len(documents) - 1)
        print("Version-controlled data model: 1")
        print("Total documents:", len(documents))
        print("Embedding model:", model_info.name)
        print("Model digest:", model_info.digest)
        print("Embedding dimensions:", model_info.dimensions)

        # Preflight writer permissions and determine which documents are
        # already current. No write transaction is open during embedding.
        with writer_connection(settings, writer_password) as connection:
            check_writer_identity(connection, settings.database)

            current = []
            for document, _chunks, hashes in prepared:
                current.append(
                    is_document_current(
                        connection,
                        document,
                        hashes,
                        model_info.digest,
                    )
                )

        unchanged_count = sum(current)
        changed = [
            item
            for item, is_current in zip(prepared, current, strict=True)
            if not is_current
        ]

        print("Unchanged documents skipped:", unchanged_count)
        print("Documents needing indexing:", len(changed))

        # Generate all new embeddings before opening a write transaction.
        embedded_documents = []

        for document, chunks, hashes in changed:
            vectors = embedding_client.embed_documents(list(chunks))

            if len(vectors) != len(chunks):
                stop("Embedding count does not match chunk count.")

            embedded_documents.append((document, chunks, hashes, vectors))

        # One transaction makes this ingestion run atomic. If any document
        # or chunk fails, the database rolls back all changes from this run.
        if embedded_documents:
            with writer_connection(settings, writer_password) as connection:
                check_writer_identity(connection, settings.database)

                with connection.transaction():
                    with connection.cursor() as cursor:
                        for document, chunks, hashes, vectors in embedded_documents:
                            cursor.execute(
                                """
                                INSERT INTO knowledge.documents (
                                    source_type,
                                    source_key,
                                    title,
                                    source_uri,
                                    content,
                                    content_sha256,
                                    is_active,
                                    metadata
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, true, %s)
                                ON CONFLICT (source_type, source_key)
                                DO UPDATE SET
                                    title = EXCLUDED.title,
                                    source_uri = EXCLUDED.source_uri,
                                    content = EXCLUDED.content,
                                    content_sha256 = EXCLUDED.content_sha256,
                                    is_active = true,
                                    metadata = EXCLUDED.metadata,
                                    updated_at = now()
                                RETURNING document_id
                            """,
                                (
                                    document.source_type,
                                    document.source_key,
                                    document.title,
                                    document.source_uri,
                                    document.content,
                                    document.content_sha256,
                                    Jsonb(document.metadata),
                                ),
                            )

                            document_id = cursor.fetchone()[0]

                            cursor.execute(
                                """
                                DELETE FROM knowledge.chunks
                                WHERE document_id = %s
                            """,
                                (document_id,),
                            )

                            for index, (chunk, chunk_hash, vector) in enumerate(
                                zip(chunks, hashes, vectors, strict=True)
                            ):
                                cursor.execute(
                                    """
                                    INSERT INTO knowledge.chunks (
                                        document_id,
                                        chunk_index,
                                        content,
                                        content_sha256,
                                        embedding,
                                        embedding_model,
                                        embedding_model_digest,
                                        embedding_dimensions,
                                        embedding_prefix,
                                        metadata
                                    )
                                    VALUES (
                                        %s, %s, %s, %s,
                                        CAST(%s AS extensions.vector),
                                        %s, %s, %s, %s, %s
                                    )
                                """,
                                    (
                                        document_id,
                                        index,
                                        chunk,
                                        chunk_hash,
                                        vector_literal(vector),
                                        MODEL,
                                        model_info.digest,
                                        DIMENSIONS,
                                        PREFIX,
                                        Jsonb(
                                            {
                                                "chunking_version": CHUNKING_VERSION,
                                                "character_count": len(chunk),
                                            }
                                        ),
                                    ),
                                )

        source_keys = [document.source_key for document in documents]

        document_count, chunk_count, retrieval = verify_reader_and_retrieve(
            engine,
            embedding_client,
            source_keys,
        )

        report_dir = root / "artifacts"
        report_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        report_path = report_dir / f"knowledge-ingestion-{timestamp}.json"

        report = {
            "status": "success",
            "model": model_info.name,
            "model_digest": model_info.digest,
            "dimensions": model_info.dimensions,
            "chunking_version": CHUNKING_VERSION,
            "documents_in_source_corpus": len(documents),
            "documents_skipped_unchanged": unchanged_count,
            "documents_indexed_or_updated": len(embedded_documents),
            "documents_verified": document_count,
            "chunks_verified": chunk_count,
            "retrieval_method": "exact cosine similarity",
            "retrieval_smoke_test": retrieval,
        }

        report_path.write_text(
            json.dumps(report, indent=2) + "\n",
            encoding="utf-8",
        )

        print("\n===== KNOWLEDGE INGESTION COMPLETE =====")
        print("Documents verified:", document_count)
        print("Chunks verified:", chunk_count)
        print("Unchanged documents skipped:", unchanged_count)
        print("New/updated documents:", len(embedded_documents))
        print("Reader retrieval and cosine search: PASS")

        for result in retrieval:
            print(
                "  ",
                result["title"],
                "| distance:",
                result["cosine_distance"],
            )

        print("Sanitized report:", report_path)
        print("Business schema and its records were not modified.")
        return 0

    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(
            "KNOWLEDGE INGESTION FAILED:",
            type(exc).__name__,
            str(exc),
        )
        raise SystemExit(1) from exc

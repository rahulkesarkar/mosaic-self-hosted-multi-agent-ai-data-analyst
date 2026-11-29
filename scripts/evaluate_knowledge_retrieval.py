"""Run the labeled schema-retrieval baseline against live PostgreSQL."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from multi_agent_ai_data_analyst.database.config import (  # noqa: E402
    DatabaseSettings,
)
from multi_agent_ai_data_analyst.database.engine import (  # noqa: E402
    create_database_engine,
)
from multi_agent_ai_data_analyst.knowledge.embeddings import (  # noqa: E402
    OllamaEmbeddingClient,
)
from multi_agent_ai_data_analyst.knowledge.evaluation import (  # noqa: E402
    SCHEMA_RETRIEVAL_CASES,
    evaluate_retrieval,
)
from multi_agent_ai_data_analyst.knowledge.retrieval import (  # noqa: E402
    KnowledgeRetriever,
)

MODEL = "nomic-embed-text:v1.5"
DIMENSIONS = 768
K = 3


def main() -> int:
    engine = None

    try:
        settings = DatabaseSettings.from_environment()

        embedding_client = OllamaEmbeddingClient(
            model=MODEL,
            base_url=os.environ.get(
                "OLLAMA_BASE_URL",
                "http://127.0.0.1:11434",
            ),
            dimensions=DIMENSIONS,
        )

        model_info = embedding_client.model_info()
        engine = create_database_engine(settings)

        with engine.connect() as connection:
            identity = connection.execute(
                text("""
                SELECT
                    current_user,
                    current_setting('transaction_read_only')
            """)
            ).one()

            if identity != ("analytics_reader", "on"):
                raise RuntimeError(
                    "Retrieval evaluation requires a read-only "
                    "analytics_reader session."
                )

            stored_models = connection.execute(
                text("""
                SELECT DISTINCT
                    embedding_model,
                    embedding_model_digest,
                    embedding_dimensions,
                    embedding_prefix
                FROM knowledge.chunks
            """)
            ).all()

            expected_model = (
                MODEL,
                model_info.digest,
                DIMENSIONS,
                "search_document:",
            )

            if stored_models != [expected_model]:
                raise RuntimeError(
                    "Stored embedding model metadata does not match "
                    "the active local model."
                )

            available_sources = set(
                connection.execute(
                    text("""
                    SELECT source_key
                    FROM knowledge.documents
                    WHERE is_active = true
                """)
                )
                .scalars()
                .all()
            )

        missing_labels = sorted(
            {
                source
                for case in SCHEMA_RETRIEVAL_CASES
                for source in case.relevant_sources
                if source not in available_sources
            }
        )

        if missing_labels:
            raise RuntimeError(
                "Evaluation labels refer to missing sources: "
                + ", ".join(missing_labels)
            )

        retriever = KnowledgeRetriever(
            engine=engine,
            embedding_client=embedding_client,
        )

        summary = evaluate_retrieval(
            retriever,
            cases=SCHEMA_RETRIEVAL_CASES,
            k=K,
            candidate_chunks=12,
        )

        print("===== KNOWLEDGE RETRIEVAL EVALUATION =====")
        print("Model:", model_info.name)
        print("Model digest:", model_info.digest)
        print("Embedding dimensions:", DIMENSIONS)
        print("Evaluation cases:", summary.case_count)
        print("Metric cutoff: K =", K)

        for item in summary.cases:
            print("\nCase:", item.case_id)
            print("Expected:", ", ".join(item.expected_sources))
            print("Retrieved:", ", ".join(item.retrieved_sources))
            print("Recall@3:", round(item.recall_at_k, 4))
            print("Precision@3:", round(item.precision_at_k, 4))
            print("Reciprocal rank:", round(item.reciprocal_rank_at_k, 4))

        print("\n===== MACRO-AVERAGED BASELINE =====")
        print("Recall@3:", round(summary.recall_at_k, 4))
        print("Precision@3:", round(summary.precision_at_k, 4))
        print("MRR@3:", round(summary.mrr_at_k, 4))

        report = {
            "status": "completed",
            "evaluation_scope": "manually labeled schema retrieval",
            "model": model_info.name,
            "model_digest": model_info.digest,
            "dimensions": DIMENSIONS,
            "k": K,
            "case_count": summary.case_count,
            "candidate_chunks": 12,
            "recall_at_3": summary.recall_at_k,
            "precision_at_3": summary.precision_at_k,
            "mrr_at_3": summary.mrr_at_k,
            "cases": [
                {
                    "case_id": item.case_id,
                    "expected_sources": list(item.expected_sources),
                    "retrieved_sources": list(item.retrieved_sources),
                    "recall_at_3": item.recall_at_k,
                    "precision_at_3": item.precision_at_k,
                    "reciprocal_rank_at_3": item.reciprocal_rank_at_k,
                }
                for item in summary.cases
            ],
        }

        report_dir = Path(__file__).resolve().parents[1] / "artifacts"
        report_dir.mkdir(parents=True, exist_ok=True)

        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        report_path = report_dir / f"retrieval-evaluation-{stamp}.json"
        report_path.write_text(
            json.dumps(report, indent=2) + "\n",
            encoding="utf-8",
        )

        print("\nEvaluation report:", report_path)
        print("No database objects or records were modified.")
        print(
            "NOTE: These metrics are an initial schema-retrieval baseline, "
            "not an overall RAG or business-answer accuracy score."
        )
        return 0

    except Exception as exc:
        print(
            "RETRIEVAL EVALUATION FAILED:",
            type(exc).__name__,
            str(exc),
        )
        return 1

    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

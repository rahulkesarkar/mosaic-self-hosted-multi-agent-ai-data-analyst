"""Build reproducible knowledge documents from PostgreSQL and project docs."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, inspect

from multi_agent_ai_data_analyst.knowledge.chunking import chunk_text


@dataclass(frozen=True, slots=True)
class KnowledgeDocument:
    source_type: str
    source_key: str
    title: str
    source_uri: str
    content: str
    metadata: dict[str, object]

    @property
    def content_sha256(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()

    @property
    def chunks(self) -> tuple[str, ...]:
        return chunk_text(self.content)


def build_schema_documents(
    engine: Engine,
    project_root: Path,
) -> list[KnowledgeDocument]:
    """Create documents from live business metadata and the logical data model."""

    inspector = inspect(engine)
    schema = "business"
    table_names = sorted(inspector.get_table_names(schema=schema))

    if not table_names:
        raise RuntimeError("No tables were discovered in the business schema.")

    documents: list[KnowledgeDocument] = []

    for table_name in table_names:
        columns = inspector.get_columns(table_name, schema=schema)
        primary_key = inspector.get_pk_constraint(table_name, schema=schema)
        foreign_keys = inspector.get_foreign_keys(table_name, schema=schema)
        unique_constraints = inspector.get_unique_constraints(table_name, schema=schema)
        checks = inspector.get_check_constraints(table_name, schema=schema)
        comment = inspector.get_table_comment(table_name, schema=schema).get("text")

        lines = [
            f"# PostgreSQL table: {schema}.{table_name}",
            "",
            "This document was generated from live PostgreSQL catalog metadata.",
            "",
        ]

        if comment:
            lines.extend(["## Table description", str(comment), ""])

        lines.append("## Columns")

        for column in columns:
            nullable = "nullable" if column.get("nullable") else "not nullable"
            lines.append(f"- {column['name']}: {column['type']}; {nullable}")

            if column.get("comment"):
                lines.append(f"  Description: {column['comment']}")

        pk_columns = primary_key.get("constrained_columns") or []

        if pk_columns:
            lines.extend(
                [
                    "",
                    "## Primary key",
                    ", ".join(pk_columns),
                ]
            )

        if foreign_keys:
            lines.extend(["", "## Foreign keys"])

            for foreign_key in foreign_keys:
                local_columns = ", ".join(foreign_key.get("constrained_columns") or [])
                remote_columns = ", ".join(foreign_key.get("referred_columns") or [])
                remote_schema = foreign_key.get("referred_schema") or schema
                remote_table = foreign_key.get("referred_table", "unknown")

                lines.append(
                    f"- ({local_columns}) references "
                    f"{remote_schema}.{remote_table} ({remote_columns})"
                )

        if unique_constraints:
            lines.extend(["", "## Unique constraints"])

            for constraint in unique_constraints:
                names = ", ".join(constraint.get("column_names") or [])
                lines.append(f"- {constraint.get('name')}: ({names})")

        if checks:
            lines.extend(["", "## Check constraints"])

            for check in checks:
                lines.append(f"- {check.get('name')}: {check.get('sqltext')}")

        content = "\n".join(lines).strip()

        documents.append(
            KnowledgeDocument(
                source_type="schema_reference",
                source_key=f"{schema}.{table_name}",
                title=f"Database table: {schema}.{table_name}",
                source_uri=(
                    f"postgresql://{engine.url.database}/{schema}/{table_name}"
                ),
                content=content,
                metadata={
                    "source": "live_postgresql_catalog",
                    "schema": schema,
                    "table": table_name,
                    "catalog_format_version": 1,
                },
            )
        )

    model_path = project_root / "docs" / "data-model.md"

    if not model_path.is_file():
        raise RuntimeError("The existing docs/data-model.md file is missing.")

    model_content = model_path.read_text(encoding="utf-8").strip()

    if not model_content:
        raise RuntimeError("The logical data model document is empty.")

    documents.append(
        KnowledgeDocument(
            source_type="schema_reference",
            source_key="docs/data-model.md",
            title="Logical business data model",
            source_uri="project://docs/data-model.md",
            content=model_content,
            metadata={
                "source": "version_controlled_project_document",
                "source_path": "docs/data-model.md",
                "document_format": "markdown",
            },
        )
    )

    source_keys = [(item.source_type, item.source_key) for item in documents]

    if len(source_keys) != len(set(source_keys)):
        raise RuntimeError("Duplicate source document keys were generated.")

    if any(not item.chunks for item in documents):
        raise RuntimeError("A source document produced no text chunks.")

    return documents

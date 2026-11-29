"""Static contract checks tying CSV export columns to PostgreSQL DDL."""

from __future__ import annotations

import re
from pathlib import Path

from multi_agent_ai_data_analyst.data_generation.synthetic_ecommerce import (
    TABLE_COLUMNS,
)

ROOT = Path(__file__).resolve().parents[1]
DDL_PATH = ROOT / "database" / "sql" / "001_create_business_schema.sql"


def test_every_seed_table_and_column_exists_in_business_ddl() -> None:
    ddl = DDL_PATH.read_text(encoding="utf-8")
    for table, expected_columns in TABLE_COLUMNS.items():
        match = re.search(
            rf"CREATE TABLE business\.{re.escape(table)}\s*\((.*?)\n\);",
            ddl,
            flags=re.DOTALL,
        )
        assert match is not None, f"Missing DDL table: business.{table}"

        actual_columns = []
        column_pattern = re.compile(
            (
                r"^([a-z][a-z0-9_]*)\s+"
                r"(BIGINT|VARCHAR|CHAR|BOOLEAN|TIMESTAMPTZ|NUMERIC|SMALLINT|INTEGER)\b"
            ),
            flags=re.IGNORECASE,
        )
        for raw_line in match.group(1).splitlines():
            match_column = column_pattern.match(raw_line.strip())
            if match_column:
                actual_columns.append(match_column.group(1))

        assert tuple(actual_columns) == expected_columns, (
            f"CSV/DDL column mismatch for {table}: "
            f"expected {expected_columns}, got {tuple(actual_columns)}"
        )


def test_ddl_enables_pgvector_in_dedicated_schema() -> None:
    ddl = DDL_PATH.read_text(encoding="utf-8")
    assert "CREATE SCHEMA IF NOT EXISTS extensions;" in ddl
    assert "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;" in ddl


def test_return_lifecycle_has_distinct_receipt_and_refund_timestamps() -> None:
    ddl = DDL_PATH.read_text(encoding="utf-8")
    expected_columns = (
        "requested_at TIMESTAMPTZ",
        "received_at TIMESTAMPTZ",
        "refunded_at TIMESTAMPTZ",
    )
    for expected in expected_columns:
        assert expected in ddl
    assert "ck_return_events_refunded_chronology" in ddl


def test_payment_and_return_lifecycle_constraints_match_generator():
    ddl = DDL_PATH.read_text(encoding="utf-8")
    assert "ck_payments_processed_state" in ddl
    assert "payment_status = 'pending' AND processed_at IS NULL" in ddl
    assert "payment_status <> 'pending' AND processed_at IS NOT NULL" in ddl
    assert "ck_return_events_refund_lifecycle" in ddl
    assert "return_status = 'approved' AND refund_status = 'pending'" in ddl
    assert "refund_amount IS NULL OR refund_amount > 0" in ddl


def test_psql_loader_columns_match_generator_contract() -> None:
    loader = (ROOT / "database" / "seed" / "load_seed.psql").read_text(encoding="utf-8")
    for table, expected_columns in TABLE_COLUMNS.items():
        pattern = rf"\\copy business\.{re.escape(table)} \(([^)]*)\) FROM "
        match = re.search(pattern, loader)
        assert match is not None, f"Missing psql COPY command for {table}"
        actual_columns = tuple(column.strip() for column in match.group(1).split(","))
        assert actual_columns == expected_columns, (
            f"COPY/generator column mismatch for {table}: "
            f"expected {expected_columns}, got {actual_columns}"
        )


def test_return_status_values_match_generator_and_model_contract() -> None:
    ddl = DDL_PATH.read_text(encoding="utf-8")
    assert "return_status IN ('requested', 'approved', 'rejected', 'received')" in ddl
    assert "'closed'" not in ddl


def test_country_and_currency_columns_use_variable_character_types() -> None:
    ddl = DDL_PATH.read_text(encoding="utf-8")
    assert "country_code VARCHAR(2) NOT NULL" in ddl
    assert "customer_country_at_order VARCHAR(2) NOT NULL" in ddl
    assert "currency_code VARCHAR(3) NOT NULL" in ddl

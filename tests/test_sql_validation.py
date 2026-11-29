"""SQLGlot read-only SQL policy unit and live catalog tests."""

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from multi_agent_ai_data_analyst.database.catalog import table_names
from multi_agent_ai_data_analyst.database.config import DatabaseSettings
from multi_agent_ai_data_analyst.database.engine import create_database_engine
from multi_agent_ai_data_analyst.sql_validation import (
    MAX_RESULT_ROWS,
    ReadOnlySQLValidator,
    SQLValidationError,
)

ALLOWED_TABLES = {
    "categories",
    "customers",
    "marketing_campaigns",
    "order_items",
    "orders",
    "payments",
    "products",
    "return_events",
}


@pytest.fixture
def validator() -> ReadOnlySQLValidator:
    return ReadOnlySQLValidator(ALLOWED_TABLES)


def test_accepts_qualified_select_and_adds_default_limit(validator):
    result = validator.validate("SELECT customer_id FROM business.customers")

    assert result.referenced_tables == ("customers",)
    assert result.applied_row_limit == MAX_RESULT_ROWS
    assert "LIMIT 500" in result.sql


def test_preserves_a_smaller_existing_limit(validator):
    result = validator.validate("SELECT customer_id FROM business.customers LIMIT 25")

    assert result.applied_row_limit == 25
    assert "LIMIT 25" in result.sql


def test_caps_an_existing_large_limit(validator):
    result = validator.validate(
        "SELECT customer_id FROM business.customers LIMIT 100000"
    )

    assert result.applied_row_limit == MAX_RESULT_ROWS
    assert "LIMIT 500" in result.sql
    assert "100000" not in result.sql


def test_accepts_cte_and_tracks_physical_tables(validator):
    result = validator.validate("""
        WITH completed_orders AS (
            SELECT customer_id
            FROM business.orders
            WHERE status = 'completed'
        )
        SELECT customer_id
        FROM completed_orders
    """)

    assert result.referenced_tables == ("orders",)
    assert "LIMIT 500" in result.sql


def test_accepts_join_across_approved_tables(validator):
    result = validator.validate("""
        SELECT c.customer_id, COUNT(o.order_id)
        FROM business.customers AS c
        JOIN business.orders AS o
          ON o.customer_id = c.customer_id
        GROUP BY c.customer_id
        LIMIT 20
    """)

    assert result.referenced_tables == ("customers", "orders")


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   ",
        "SELECT customer_id FROM business.customers; SELECT 1",
        "SELECT 1 UNION SELECT 2",
    ],
)
def test_rejects_empty_multiple_or_unsupported_statements(validator, sql):
    with pytest.raises(SQLValidationError):
        validator.validate(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO business.customers VALUES (1)",
        "UPDATE business.customers SET customer_id = 1",
        "DELETE FROM business.customers",
        "CREATE TABLE business.temp_table (id INT)",
        "DROP TABLE business.customers",
        "TRUNCATE TABLE business.customers",
    ],
)
def test_rejects_write_and_ddl_statements(validator, sql):
    with pytest.raises(SQLValidationError):
        validator.validate(sql)


def test_rejects_data_modification_inside_cte(validator):
    sql = """
        WITH removed AS (
            DELETE FROM business.customers
            RETURNING customer_id
        )
        SELECT customer_id FROM removed
    """

    with pytest.raises(SQLValidationError):
        validator.validate(sql)


def test_rejects_unqualified_table(validator):
    with pytest.raises(SQLValidationError, match="explicitly qualified"):
        validator.validate("SELECT customer_id FROM customers")


def test_rejects_non_business_schema(validator):
    with pytest.raises(SQLValidationError, match="schema"):
        validator.validate("SELECT id FROM public.customers")


def test_rejects_unknown_table(validator):
    with pytest.raises(SQLValidationError, match="approved catalog"):
        validator.validate("SELECT * FROM business.secret_table")


def test_rejects_select_into_and_row_locks(validator):
    with pytest.raises(SQLValidationError):
        validator.validate(
            "SELECT customer_id INTO temp_customers FROM business.customers"
        )

    with pytest.raises(SQLValidationError):
        validator.validate("SELECT customer_id FROM business.customers FOR UPDATE")


def test_rejects_restricted_database_functions(validator):
    with pytest.raises(SQLValidationError, match="restricted"):
        validator.validate("SELECT pg_sleep(5) FROM business.customers")


def test_rejects_offsets(validator):
    with pytest.raises(SQLValidationError, match="OFFSET"):
        validator.validate(
            "SELECT customer_id FROM business.customers "
            "ORDER BY customer_id OFFSET 10000"
        )


def test_rejects_invalid_limits(validator):
    for sql in (
        "SELECT customer_id FROM business.customers LIMIT 0",
        "SELECT customer_id FROM business.customers LIMIT ALL",
    ):
        with pytest.raises(SQLValidationError):
            validator.validate(sql)


def test_rejects_oversized_sql(validator):
    restricted = ReadOnlySQLValidator(ALLOWED_TABLES, max_sql_length=20)

    with pytest.raises(SQLValidationError, match="length"):
        restricted.validate("SELECT customer_id FROM business.customers")


def test_rejects_invalid_policy_configuration():
    with pytest.raises(ValueError):
        ReadOnlySQLValidator(ALLOWED_TABLES, max_rows=501)

    with pytest.raises(ValueError):
        ReadOnlySQLValidator(set())


def test_live_postgres_catalog_drives_allowlist():
    engine: Engine | None = None

    try:
        settings = DatabaseSettings.from_environment()
        engine = create_database_engine(settings)

        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")

        discovered = set(table_names(engine, schema="business"))
        policy = ReadOnlySQLValidator(discovered)

        result = policy.validate("SELECT COUNT(*) FROM business.customers")

        assert result.referenced_tables == ("customers",)
        assert result.applied_row_limit == MAX_RESULT_ROWS

    except (ValueError, SQLAlchemyError, OSError) as exc:
        pytest.skip(f"Live PostgreSQL catalog unavailable: {type(exc).__name__}")

    finally:
        if engine is not None:
            engine.dispose()

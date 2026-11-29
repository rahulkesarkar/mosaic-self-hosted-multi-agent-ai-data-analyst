"""Tests for bounded, validated, read-only PostgreSQL SQL execution."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from multi_agent_ai_data_analyst.database.config import DatabaseSettings
from multi_agent_ai_data_analyst.database.engine import create_database_engine
from multi_agent_ai_data_analyst.database.executor import (
    QueryExecutionError,
    QueryResultTooLarge,
    ReadOnlyQueryExecutor,
    create_read_only_query_executor,
)
from multi_agent_ai_data_analyst.sql_validation import (
    ReadOnlySQLValidator,
    SQLValidationError,
)


@pytest.fixture(scope="module")
def live_engine() -> Iterator[Engine]:
    engine = create_database_engine(DatabaseSettings.from_environment())

    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    except (SQLAlchemyError, OSError):
        engine.dispose()
        pytest.skip("Local PostgreSQL is unavailable.")

    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def executor(live_engine: Engine) -> ReadOnlyQueryExecutor:
    return create_read_only_query_executor(live_engine)


def test_executes_count_query_and_returns_structured_result(executor):
    result = executor.execute("""
        SELECT COUNT(*) AS customer_count
        FROM business.customers
    """)

    assert result.row_count == 1
    assert result.rows[0]["customer_count"] == 700
    assert result.columns == ("customer_count",)
    assert result.referenced_tables == ("customers",)
    assert result.elapsed_ms >= 0
    assert result.result_bytes > 0


def test_caps_rows_at_validator_limit(executor):
    result = executor.execute("""
        SELECT customer_id
        FROM business.customers
        ORDER BY customer_id
    """)

    assert result.row_count == 500
    assert result.applied_row_limit == 500
    assert len(result.rows) == 500


def test_preserves_decimal_and_date_values(executor):
    result = executor.execute("""
        SELECT
            CAST(12.34 AS NUMERIC) AS amount,
            DATE '2026-11-25' AS as_of
    """)

    assert result.rows[0]["amount"] == "12.34"
    assert result.rows[0]["as_of"] == "2026-11-25"


def test_rejects_oversized_serialized_result(live_engine):
    validator = ReadOnlySQLValidator(
        allowed_tables={"customers"},
        schema="business",
    )

    small_executor = ReadOnlyQueryExecutor(
        live_engine,
        validator,
        max_result_bytes=128,
    )

    with pytest.raises(QueryResultTooLarge):
        small_executor.execute("SELECT repeat('x', 512) AS payload")


def test_rejects_duplicate_result_column_names(executor):
    with pytest.raises(
        QueryExecutionError,
        match="Duplicate result column names",
    ):
        executor.execute("SELECT 1 AS duplicate, 2 AS duplicate")


def test_rejects_write_query_before_opening_connection():
    class NeverConnect:
        def connect(self):
            raise AssertionError(
                "Database connection should not be opened for invalid SQL."
            )

    validator = ReadOnlySQLValidator(
        allowed_tables={"customers"},
        schema="business",
    )

    executor = ReadOnlyQueryExecutor(
        NeverConnect(),  # type: ignore[arg-type]
        validator,
    )

    with pytest.raises(SQLValidationError):
        executor.execute("DELETE FROM business.customers")


def test_database_errors_do_not_echo_raw_sql(executor):
    sql = "SELECT deliberately_missing_sensitive_column FROM business.customers"

    with pytest.raises(QueryExecutionError) as caught:
        executor.execute(sql)

    assert "deliberately_missing_sensitive_column" not in str(caught.value)


@pytest.mark.parametrize("attribute", ["sqlstate", "pgcode"])
def test_database_error_preserves_sqlstate_and_sanitizes_details(attribute):
    class DriverError(Exception):
        pass

    driver_error = DriverError("sensitive database detail")
    setattr(driver_error, attribute, "42703")

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def scalar(self, statement):
            return "on"

        def execution_options(self, **kwargs):
            return self

        def execute(self, statement):
            raise ProgrammingError(str(statement), {}, driver_error)

    class FakeEngine:
        def connect(self):
            return FakeConnection()

    executor = ReadOnlyQueryExecutor(
        FakeEngine(),
        ReadOnlySQLValidator({"orders"}, schema="business"),
    )
    with pytest.raises(QueryExecutionError) as caught:
        executor.execute("SELECT missing_column FROM business.orders")

    assert caught.value.sqlstate == "42703"
    assert "sensitive database detail" not in str(caught.value)
    assert "missing_column" not in str(caught.value)

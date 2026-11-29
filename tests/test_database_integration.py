"""Live integration tests for the local PostgreSQL analytics reader."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from multi_agent_ai_data_analyst.database.catalog import (
    PRIVILEGE_QUERY,
    table_privileges,
    table_row_counts,
)
from multi_agent_ai_data_analyst.database.config import (
    PROJECT_ROOT,
    DatabaseSettings,
)
from multi_agent_ai_data_analyst.database.engine import create_database_engine
from multi_agent_ai_data_analyst.database.health import check_database_health

EXPECTED_COUNTS = {
    "categories": 6,
    "customers": 700,
    "marketing_campaigns": 8,
    "order_items": 5670,
    "orders": 2618,
    "payments": 2857,
    "products": 36,
    "return_events": 439,
}


@pytest.fixture(scope="module")
def live_engine() -> Iterator[Engine]:
    if not (PROJECT_ROOT / ".env").is_file():
        pytest.skip("Local .env is unavailable.")

    settings = DatabaseSettings.from_environment()
    engine = create_database_engine(settings)

    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    except (SQLAlchemyError, OSError):
        engine.dispose()
        raise

    yield engine
    engine.dispose()


def test_application_connects_as_read_only_analytics_role(
    live_engine: Engine,
) -> None:
    health = check_database_health(live_engine)
    settings = DatabaseSettings.from_environment()

    assert health.current_user == "analytics_reader"
    assert health.current_database == settings.database
    assert health.default_transaction_read_only
    assert health.transaction_read_only


def test_application_can_read_all_expected_seed_tables(
    live_engine: Engine,
) -> None:
    assert table_row_counts(live_engine) == EXPECTED_COUNTS


def test_reader_has_select_but_no_data_modification_privileges(
    live_engine: Engine,
) -> None:
    privileges = table_privileges(live_engine)

    assert {item.table_name for item in privileges} == set(EXPECTED_COUNTS)
    assert len(privileges) == 8
    assert all(item.can_select and item.is_read_only for item in privileges)

    # Regression guard: PostgreSQL format() needs concrete parameter types.
    sql = str(PRIVILEGE_QUERY)
    assert sql.count("CAST(:schema_name AS text)") == 5
    assert sql.count("CAST(:table_name AS text)") == 5

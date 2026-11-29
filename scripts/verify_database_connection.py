"""Verify live application connectivity without exposing credentials."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from multi_agent_ai_data_analyst.database.catalog import (  # noqa: E402
    table_privileges,
    table_row_counts,
)
from multi_agent_ai_data_analyst.database.config import (  # noqa: E402
    DatabaseSettings,
)
from multi_agent_ai_data_analyst.database.engine import (  # noqa: E402
    create_database_engine,
)
from multi_agent_ai_data_analyst.database.health import (  # noqa: E402
    check_database_health,
)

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


def main() -> int:
    engine = None

    try:
        settings = DatabaseSettings.from_environment()
        engine = create_database_engine(settings)
        health = check_database_health(engine)

        print("Database:", health.current_database)
        print("Role:", health.current_user)
        print("PostgreSQL:", health.server_version)

        if health.current_user != "analytics_reader":
            raise RuntimeError("Unexpected database role.")

        if health.current_database != settings.database:
            raise RuntimeError("Unexpected database name.")

        if not (health.default_transaction_read_only and health.transaction_read_only):
            raise RuntimeError("Database session is not read-only.")

        counts = table_row_counts(engine)

        if counts != EXPECTED_COUNTS:
            raise RuntimeError("Database row counts differ from seed data.")

        privileges = table_privileges(engine)

        if len(privileges) != 8 or not all(item.is_read_only for item in privileges):
            raise RuntimeError("Unexpected table privileges.")

        print("Read-only session: PASS")
        print("Eight table counts: PASS")

        for name, count in sorted(counts.items()):
            print(f"  {name}: {count:,}")

        print("SELECT allowed; write privileges denied: PASS")
        print("DATABASE ACCESS VERIFICATION: SUCCESS")
        return 0

    except Exception as exc:
        print(
            "DATABASE ACCESS VERIFICATION: FAILED",
            type(exc).__name__,
            str(exc),
        )
        return 1

    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

"""Verify the validated, bounded, read-only SQL execution path."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from multi_agent_ai_data_analyst.database.config import DatabaseSettings  # noqa: E402
from multi_agent_ai_data_analyst.database.engine import create_database_engine  # noqa: E402
from multi_agent_ai_data_analyst.database.executor import (  # noqa: E402
    QueryResultTooLarge,
    ReadOnlyQueryExecutor,
    create_read_only_query_executor,
)
from multi_agent_ai_data_analyst.sql_validation import (  # noqa: E402
    SQLValidationError,
)


def main() -> int:
    engine = None

    try:
        engine = create_database_engine(DatabaseSettings.from_environment())
        executor = create_read_only_query_executor(engine)

        result = executor.execute("""
            SELECT COUNT(*) AS order_count
            FROM business.orders
        """)

        if result.rows[0]["order_count"] != 2618:
            raise RuntimeError("Order-count verification failed.")

        print("Validated SELECT execution: PASS")
        print("Orders returned by aggregate:", result.rows[0]["order_count"])
        print("Execution time (ms):", result.elapsed_ms)
        print("Serialized response bytes:", result.result_bytes)

        limited = executor.execute("""
            SELECT customer_id
            FROM business.customers
            ORDER BY customer_id
        """)

        if limited.row_count != 500:
            raise RuntimeError("Result row cap verification failed.")

        print("500-row result cap: PASS")

        try:
            executor.execute("DELETE FROM business.customers")
        except SQLValidationError:
            print("Write statement rejected before execution: PASS")
        else:
            raise RuntimeError("A DELETE statement was unexpectedly accepted.")

        small_executor = ReadOnlyQueryExecutor(
            engine,
            executor._validator,
            max_result_bytes=128,
        )

        try:
            small_executor.execute("SELECT repeat('x', 512) AS payload")
        except QueryResultTooLarge:
            print("Response-size limit: PASS")
        else:
            raise RuntimeError("Response-size limit was not enforced.")

        print("SAFE SQL EXECUTION VERIFICATION: SUCCESS")
        return 0

    except Exception as exc:
        print(
            "SAFE SQL EXECUTION VERIFICATION: FAILED:",
            type(exc).__name__,
            str(exc),
        )
        return 1

    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

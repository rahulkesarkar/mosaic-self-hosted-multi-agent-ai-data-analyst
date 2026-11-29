"""Bounded execution of SQL validated by the read-only query policy."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from math import isfinite
from time import perf_counter
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from multi_agent_ai_data_analyst.sql_validation import (
    ReadOnlySQLValidator,
)

MAX_RESULT_BYTES = 1_048_576
RESULT_BATCH_SIZE = 25


class QueryExecutionError(RuntimeError):
    """A query could not be safely executed or represented."""

    def __init__(self, message: str, *, sqlstate: str | None = None) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


class QueryResultTooLarge(QueryExecutionError):
    """The serialized query result exceeds the application response limit."""


@dataclass(frozen=True, slots=True)
class QueryExecutionResult:
    sql: str
    submitted_sql: str
    sql_has_explicit_limit: bool
    columns: tuple[str, ...]
    rows: tuple[dict[str, object], ...]
    row_count: int
    elapsed_ms: float
    result_bytes: int
    referenced_tables: tuple[str, ...]
    applied_row_limit: int


def _json_safe(value: object) -> object:
    """Convert supported PostgreSQL values into loss-aware JSON values."""

    if value is None or isinstance(value, (str, bool, int)):
        return value

    if isinstance(value, float):
        if not isfinite(value):
            raise QueryExecutionError(
                "Non-finite floating-point values are not supported."
            )
        return value

    if isinstance(value, Decimal):
        if not value.is_finite():
            raise QueryExecutionError("Non-finite decimal values are not supported.")
        # Strings preserve decimal precision; converting to float could
        # silently change financial values.
        return format(value, "f")

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, (date, time)):
        return value.isoformat()

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, Mapping):
        converted = {}

        for key, item in value.items():
            if not isinstance(key, str):
                raise QueryExecutionError("JSON object keys must be strings.")
            converted[key] = _json_safe(item)

        return converted

    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]

    if isinstance(value, (bytes, bytearray, memoryview)):
        raise QueryExecutionError(
            "Binary result columns are not supported by the analyst API."
        )

    raise QueryExecutionError(
        f"Unsupported database result type: {type(value).__name__}."
    )


class ReadOnlyQueryExecutor:
    """Execute raw SQL only after revalidating it against an AST policy."""

    def __init__(
        self,
        engine: Engine,
        validator: ReadOnlySQLValidator,
        max_result_bytes: int = MAX_RESULT_BYTES,
    ) -> None:
        if not 1 <= max_result_bytes <= MAX_RESULT_BYTES:
            raise ValueError(
                f"max_result_bytes must be between 1 and {MAX_RESULT_BYTES}."
            )

        self._engine = engine
        self._validator = validator
        self._max_result_bytes = max_result_bytes

    def execute(self, sql: str) -> QueryExecutionResult:
        # Revalidate at the execution boundary. Do not accept a caller-created
        # ValidatedQuery object as proof that a statement is still safe.
        validated = self._validator.validate(sql)
        started = perf_counter()

        try:
            with self._engine.connect() as connection:
                read_only = connection.scalar(
                    text("SELECT current_setting('transaction_read_only')")
                )

                if read_only != "on":
                    raise QueryExecutionError(
                        "Refusing execution: the database transaction is not read-only."
                    )

                statement = text(validated.sql)

                # yield_per selects server-side cursor / bounded fetching
                # when supported by the PostgreSQL dialect and driver.
                streaming = connection.execution_options(yield_per=RESULT_BATCH_SIZE)

                with streaming.execute(statement) as result:
                    columns = tuple(str(name) for name in result.keys())

                    if len(columns) != len(set(columns)):
                        raise QueryExecutionError(
                            "Duplicate result column names are not permitted. "
                            "Use unique SQL aliases."
                        )

                    rows: list[dict[str, object]] = []

                    payload = {
                        "columns": list(columns),
                        "rows": [],
                    }
                    result_bytes = len(
                        json.dumps(
                            payload,
                            ensure_ascii=False,
                            separators=(",", ":"),
                            allow_nan=False,
                        ).encode("utf-8")
                    )

                    for row in result:
                        if len(rows) >= validated.applied_row_limit:
                            raise QueryExecutionError(
                                "The database returned more rows than "
                                "the validated row limit."
                            )

                        values = [_json_safe(value) for value in row]
                        record = dict(zip(columns, values, strict=True))

                        encoded_row = json.dumps(
                            record,
                            ensure_ascii=False,
                            separators=(",", ":"),
                            allow_nan=False,
                        ).encode("utf-8")

                        delimiter_bytes = 1 if rows else 0
                        new_size = result_bytes + delimiter_bytes + len(encoded_row)

                        if new_size > self._max_result_bytes:
                            raise QueryResultTooLarge(
                                "Query result exceeds the configured "
                                "serialized response-size limit."
                            )

                        rows.append(record)
                        result_bytes = new_size

            elapsed_ms = (perf_counter() - started) * 1000

            return QueryExecutionResult(
                sql=validated.sql,
                submitted_sql=validated.submitted_sql,
                sql_has_explicit_limit=validated.sql_has_explicit_limit,
                columns=columns,
                rows=tuple(rows),
                row_count=len(rows),
                elapsed_ms=round(elapsed_ms, 3),
                result_bytes=result_bytes,
                referenced_tables=validated.referenced_tables,
                applied_row_limit=validated.applied_row_limit,
            )

        except QueryExecutionError:
            raise

        except SQLAlchemyError as exc:
            original = getattr(exc, "orig", None)
            error_type = (
                type(original).__name__ if original is not None else type(exc).__name__
            )
            # Do not include raw SQL, credentials, driver parameters,
            # or full database exception text in application responses.
            sqlstate = getattr(original, "sqlstate", None) or getattr(
                original, "pgcode", None
            )
            if (
                not isinstance(sqlstate, str)
                or len(sqlstate) != 5
                or not sqlstate.isascii()
                or not sqlstate.isalnum()
            ):
                sqlstate = None
            raise QueryExecutionError(
                f"Database query failed ({error_type}).", sqlstate=sqlstate
            ) from exc


def create_read_only_query_executor(
    engine: Engine,
) -> ReadOnlyQueryExecutor:
    """Build the execution policy from the live business table catalog."""

    from multi_agent_ai_data_analyst.database.catalog import table_names
    from multi_agent_ai_data_analyst.sql_validation import (
        ReadOnlySQLValidator,
    )

    allowed_tables = table_names(engine, schema="business")

    validator = ReadOnlySQLValidator(
        allowed_tables=allowed_tables,
        schema="business",
    )

    return ReadOnlyQueryExecutor(engine, validator)

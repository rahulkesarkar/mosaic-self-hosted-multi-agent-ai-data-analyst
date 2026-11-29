"""AST-based read-only PostgreSQL query policy using SQLGlot."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

MAX_RESULT_ROWS = 500
MAX_SQL_LENGTH = 20_000

FORBIDDEN_NODE_TYPES = frozenset(
    {
        "Insert",
        "Update",
        "Delete",
        "Merge",
        "Create",
        "Drop",
        "Alter",
        "Command",
        "Copy",
        "Transaction",
        "Grant",
        "Revoke",
        "TruncateTable",
        "Set",
        "Use",
        "Pragma",
        "Call",
        "Execute",
        "Into",
        "Lock",
        "Placeholder",
        "Parameter",
        "Vacuum",
        "Analyze",
        "Refresh",
        "Kill",
        "Attach",
        "Detach",
        "Commit",
        "Rollback",
        "Begin",
        "Savepoint",
        "Release",
        "Declare",
        "Fetch",
        "Prepare",
        "Deallocate",
        "Discard",
        "Reset",
        "Listen",
        "Notify",
        "Unlisten",
        "Do",
        "Explain",
        "TableSample",
    }
)

FORBIDDEN_FUNCTIONS = frozenset(
    {
        "pg_sleep",
        "pg_sleep_for",
        "pg_sleep_until",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "pg_reload_conf",
        "pg_rotate_logfile",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "pg_create_restore_point",
        "pg_switch_wal",
        "pg_advisory_lock",
        "pg_try_advisory_lock",
        "pg_advisory_xact_lock",
        "pg_try_advisory_xact_lock",
        "nextval",
        "setval",
        "lo_import",
        "lo_export",
        "dblink",
        "dblink_exec",
        "dblink_connect",
        "dblink_connect_u",
        "set_config",
    }
)


class SQLValidationError(ValueError):
    """Raised when a SQL statement violates the read-only query policy."""


@dataclass(frozen=True, slots=True)
class ValidatedQuery:
    sql: str
    submitted_sql: str
    sql_has_explicit_limit: bool
    referenced_tables: tuple[str, ...]
    applied_row_limit: int


class ReadOnlySQLValidator:
    """Validate one read-only SELECT against a discovered table allowlist."""

    def __init__(
        self,
        allowed_tables: Iterable[str],
        schema: str = "business",
        max_rows: int = MAX_RESULT_ROWS,
        max_sql_length: int = MAX_SQL_LENGTH,
    ) -> None:
        tables = frozenset(allowed_tables)

        if not tables:
            raise ValueError("The allowed-table catalog must not be empty.")

        if not schema or not schema.isidentifier():
            raise ValueError("A valid database schema is required.")

        if not 1 <= max_rows <= MAX_RESULT_ROWS:
            raise ValueError(f"max_rows must be between 1 and {MAX_RESULT_ROWS}.")

        if not 1 <= max_sql_length <= MAX_SQL_LENGTH:
            raise ValueError(f"max_sql_length must be between 1 and {MAX_SQL_LENGTH}.")

        self.allowed_tables = tables
        self.schema = schema
        self.max_rows = max_rows
        self.max_sql_length = max_sql_length

    def validate(self, sql: str) -> ValidatedQuery:
        if not isinstance(sql, str) or not sql.strip():
            raise SQLValidationError("SQL must be a non-empty string.")

        if len(sql) > self.max_sql_length:
            raise SQLValidationError("SQL exceeds the maximum allowed length.")
        submitted_sql = sql.strip()

        try:
            statements = sqlglot.parse(sql, read="postgres")
        except ParseError as exc:
            raise SQLValidationError(f"PostgreSQL SQL parsing failed: {exc}") from exc

        if len(statements) != 1 or statements[0] is None:
            raise SQLValidationError("Exactly one non-empty SQL statement is required.")

        tree = statements[0]

        # Set operations are deliberately excluded from the first policy
        # version. CTEs and nested SELECT queries remain supported.
        if not isinstance(tree, exp.Select):
            raise SQLValidationError("Only a single SELECT statement is permitted.")

        for node in tree.walk():
            node_type = node.__class__.__name__

            if node_type in FORBIDDEN_NODE_TYPES:
                raise SQLValidationError(
                    f"Forbidden SQL operation detected: {node_type}."
                )

            if isinstance(node, exp.Func):
                function_names = {
                    str(node.sql_name()).casefold(),
                    str(node.name).casefold(),
                }

                function_names.discard("")

                if function_names & FORBIDDEN_FUNCTIONS:
                    raise SQLValidationError(
                        "A restricted database function was requested."
                    )

                # Arbitrary schema-qualified function execution is outside
                # the initial application policy.
                target = node.args.get("this")
                if isinstance(target, exp.Dot):
                    raise SQLValidationError(
                        "Schema-qualified function calls are not permitted."
                    )

        # CTE aliases are query-local names, not physical database tables.
        cte_names = set()

        for cte in tree.find_all(exp.CTE):
            alias = cte.args.get("alias")
            if alias is not None and getattr(alias, "this", None) is not None:
                cte_names.add(alias.this.name)

        referenced_tables = set()

        for table in tree.find_all(exp.Table):
            table_name = table.name
            table_schema = table.db
            catalog = table.catalog

            if not table_schema and not catalog and table_name in cte_names:
                continue

            if catalog:
                raise SQLValidationError(
                    "Cross-database table references are not permitted."
                )

            if table_schema != self.schema:
                raise SQLValidationError(
                    f"Tables must be explicitly qualified with "
                    f"the {self.schema!r} schema."
                )

            if table_name not in self.allowed_tables:
                raise SQLValidationError(
                    f"Table is not present in the approved catalog: "
                    f"{self.schema}.{table_name}."
                )

            referenced_tables.add(table_name)

        # OFFSET is rejected because large offsets can still require
        # expensive scans even when the returned row count is small.
        if tree.find(exp.Offset):
            raise SQLValidationError("OFFSET is not permitted.")

        current_limit = tree.args.get("limit")
        sql_has_explicit_limit = current_limit is not None

        if current_limit is None:
            applied_limit = self.max_rows
            tree.set(
                "limit",
                exp.Limit(expression=exp.Literal.number(applied_limit)),
            )
        else:
            limit_expression = current_limit.expression

            if (
                not isinstance(limit_expression, exp.Literal)
                or limit_expression.is_string
            ):
                raise SQLValidationError("LIMIT must be a positive integer literal.")

            try:
                requested_limit = int(limit_expression.this)
            except (TypeError, ValueError) as exc:
                raise SQLValidationError(
                    "LIMIT must be a positive integer literal."
                ) from exc

            if requested_limit < 1:
                raise SQLValidationError("LIMIT must be greater than zero.")

            applied_limit = min(requested_limit, self.max_rows)

            if requested_limit > self.max_rows:
                current_limit.set(
                    "expression",
                    exp.Literal.number(self.max_rows),
                )

        normalized_sql = tree.sql(dialect="postgres")

        return ValidatedQuery(
            submitted_sql=submitted_sql,
            sql_has_explicit_limit=sql_has_explicit_limit,
            sql=normalized_sql,
            referenced_tables=tuple(sorted(referenced_tables)),
            applied_row_limit=applied_limit,
        )

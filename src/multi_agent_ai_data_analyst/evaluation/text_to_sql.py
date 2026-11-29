"""Deterministic evaluation primitives for Text-to-SQL benchmarks."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol


class BenchmarkExecutor(Protocol):
    """Minimal interface implemented by the existing read-only executor."""

    def execute(self, sql: str) -> Any: ...


@dataclass(frozen=True, slots=True)
class BenchmarkCase:
    case_id: str
    question: str
    category: str
    difficulty: str
    gold_sql: str
    expected_columns: tuple[str, ...]
    expected_rows: tuple[tuple[object, ...], ...]
    expected_tables: tuple[str, ...]
    decimal_columns: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.case_id.strip():
            raise ValueError("Benchmark case ID must not be empty.")
        if not self.question.strip():
            raise ValueError("Benchmark question must not be empty.")
        if not self.gold_sql.strip():
            raise ValueError("Gold SQL must not be empty.")
        if self.difficulty not in {"easy", "medium", "hard"}:
            raise ValueError("Difficulty must be easy, medium or hard.")
        if not self.expected_columns:
            raise ValueError("Expected columns must not be empty.")
        if len(self.expected_columns) != len(set(self.expected_columns)):
            raise ValueError("Expected column names must be unique.")
        if not set(self.decimal_columns).issubset(self.expected_columns):
            raise ValueError("Decimal columns must exist in expected columns.")
        if len(self.expected_tables) != len(set(self.expected_tables)):
            raise ValueError("Expected table names must be unique.")
        for row in self.expected_rows:
            if len(row) != len(self.expected_columns):
                raise ValueError("Expected row width does not match columns.")


@dataclass(frozen=True, slots=True)
class CaseEvaluation:
    case_id: str
    question: str
    category: str
    difficulty: str
    submitted_sql: str
    executed_sql: str | None
    execution_success: bool
    columns_match: bool
    rows_match: bool
    result_correct: bool
    tables_match: bool
    passed: bool
    expected_row_count: int
    actual_row_count: int | None
    expected_tables: tuple[str, ...]
    actual_tables: tuple[str, ...]
    elapsed_ms: float | None
    error_type: str | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    benchmark_version: str
    dataset_seed: int
    total_cases: int
    execution_successes: int
    correct_results: int
    passed_cases: int
    execution_success_rate: float
    result_accuracy: float
    table_scope_accuracy: float
    pass_rate: float
    mean_execution_ms: float
    cases: tuple[CaseEvaluation, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "benchmark_version": self.benchmark_version,
            "dataset_seed": self.dataset_seed,
            "summary": {
                "total_cases": self.total_cases,
                "execution_successes": self.execution_successes,
                "correct_results": self.correct_results,
                "passed_cases": self.passed_cases,
                "execution_success_rate": self.execution_success_rate,
                "result_accuracy": self.result_accuracy,
                "table_scope_accuracy": self.table_scope_accuracy,
                "pass_rate": self.pass_rate,
                "mean_execution_ms": self.mean_execution_ms,
            },
            "cases": [case.to_dict() for case in self.cases],
        }


def _decimal_equal(expected: object, actual: object) -> bool:
    """Compare financial values without converting through binary floats."""
    if isinstance(actual, bool) or isinstance(actual, float):
        return False
    if not isinstance(expected, Decimal):
        return False
    if isinstance(actual, Decimal):
        actual_decimal = actual
    elif isinstance(actual, (str, int)):
        try:
            actual_decimal = Decimal(str(actual))
        except InvalidOperation:
            return False
    else:
        return False
    return (
        expected.is_finite()
        and actual_decimal.is_finite()
        and expected == actual_decimal
    )


def _value_equal(
    column: str,
    expected: object,
    actual: object,
    decimal_columns: tuple[str, ...],
) -> bool:
    if column in decimal_columns:
        return _decimal_equal(expected, actual)
    if type(expected) is not type(actual):
        return False
    return expected == actual


def _rows_match(
    case: BenchmarkCase,
    actual_rows: tuple[dict[str, object], ...],
) -> bool:
    """Compare ordered result rows and their values against the gold result."""
    if len(actual_rows) != len(case.expected_rows):
        return False

    for actual_row, expected_row in zip(actual_rows, case.expected_rows, strict=True):
        if set(actual_row) != set(case.expected_columns):
            return False

        for column, expected_value in zip(
            case.expected_columns, expected_row, strict=True
        ):
            if not _value_equal(
                column,
                expected_value,
                actual_row[column],
                case.decimal_columns,
            ):
                return False

    return True


def _failed_evaluation(
    case: BenchmarkCase,
    submitted_sql: str,
    error_type: str,
) -> CaseEvaluation:
    return CaseEvaluation(
        case_id=case.case_id,
        question=case.question,
        category=case.category,
        difficulty=case.difficulty,
        submitted_sql=submitted_sql,
        executed_sql=None,
        execution_success=False,
        columns_match=False,
        rows_match=False,
        result_correct=False,
        tables_match=False,
        passed=False,
        expected_row_count=len(case.expected_rows),
        actual_row_count=None,
        expected_tables=tuple(sorted(case.expected_tables)),
        actual_tables=(),
        elapsed_ms=None,
        error_type=error_type,
    )


def evaluate_execution_result(
    case: BenchmarkCase,
    submitted_sql: str,
    result: Any,
) -> CaseEvaluation:
    """Compare a previously executed result without executing SQL again."""
    if not isinstance(submitted_sql, str) or not submitted_sql.strip():
        return _failed_evaluation(case, "", "InvalidSQLInput")

    try:
        if isinstance(result, Mapping):
            if result.get("ok") is not True:
                error_type = result.get("error_type")
                if not isinstance(error_type, str) or not error_type:
                    error_type = "SQLExecutionError"
                return _failed_evaluation(case, submitted_sql, error_type)

            columns_value = result["columns"]
            rows_value = result["rows"]
            row_count = result["row_count"]
            tables_value = result["referenced_tables"]
            elapsed_value = result["elapsed_ms"]
            executed_value = result.get("executed_sql") or result.get("sql")
        else:
            columns_value = result.columns
            rows_value = result.rows
            row_count = result.row_count
            tables_value = result.referenced_tables
            elapsed_value = result.elapsed_ms
            executed_value = result.sql

        if (
            not isinstance(columns_value, Sequence)
            or isinstance(columns_value, (str, bytes))
            or not all(isinstance(column, str) for column in columns_value)
        ):
            raise TypeError("Invalid result columns.")

        if not isinstance(rows_value, Sequence) or isinstance(rows_value, (str, bytes)):
            raise TypeError("Invalid result rows.")

        rows_valid = all(isinstance(row, Mapping) for row in rows_value)
        rows = tuple(dict(row) for row in rows_value if isinstance(row, Mapping))
        columns = tuple(columns_value)

        if (
            not isinstance(tables_value, Sequence)
            or isinstance(tables_value, (str, bytes))
            or not all(isinstance(table, str) for table in tables_value)
        ):
            raise TypeError("Invalid referenced tables.")

        actual_tables = tuple(sorted(tables_value))
        if not isinstance(executed_value, str):
            executed_value = None

        if isinstance(elapsed_value, bool) or not isinstance(
            elapsed_value, (int, float)
        ):
            elapsed_ms = None
        else:
            elapsed_ms = float(elapsed_value)
            if not math.isfinite(elapsed_ms) or elapsed_ms < 0:
                elapsed_ms = None

    except Exception:
        return _failed_evaluation(case, submitted_sql, "MalformedExecutionResult")

    shape_valid = (
        isinstance(row_count, int)
        and not isinstance(row_count, bool)
        and row_count == len(rows)
        and rows_valid
        and all(set(row) == set(columns) for row in rows)
        and len(columns) == len(set(columns))
    )
    columns_match = columns == case.expected_columns
    rows_match = shape_valid and columns_match and _rows_match(case, rows)
    tables_match = actual_tables == tuple(sorted(case.expected_tables))
    result_correct = columns_match and rows_match

    return CaseEvaluation(
        case_id=case.case_id,
        question=case.question,
        category=case.category,
        difficulty=case.difficulty,
        submitted_sql=submitted_sql,
        executed_sql=executed_value,
        execution_success=True,
        columns_match=columns_match,
        rows_match=rows_match,
        result_correct=result_correct,
        tables_match=tables_match,
        passed=result_correct and tables_match,
        expected_row_count=len(case.expected_rows),
        actual_row_count=(
            row_count
            if isinstance(row_count, int) and not isinstance(row_count, bool)
            else None
        ),
        expected_tables=tuple(sorted(case.expected_tables)),
        actual_tables=actual_tables,
        elapsed_ms=elapsed_ms,
        error_type=None,
    )


def values_match_by_position(
    case: BenchmarkCase,
    result: Any,
) -> bool:
    """Compare exact projected values while ignoring output column aliases.

    This is a diagnostic metric, not a replacement for strict result
    correctness. Values are compared by projection position using the
    expected column's type and Decimal rules.
    """
    if not isinstance(result, Mapping) or result.get("ok") is not True:
        return False

    columns = result.get("columns")
    rows = result.get("rows")
    row_count = result.get("row_count")

    if (
        not isinstance(columns, Sequence)
        or isinstance(columns, (str, bytes))
        or not all(isinstance(column, str) for column in columns)
        or len(columns) != len(case.expected_columns)
        or len(columns) != len(set(columns))
    ):
        return False

    if (
        not isinstance(rows, Sequence)
        or isinstance(rows, (str, bytes))
        or not isinstance(row_count, int)
        or isinstance(row_count, bool)
        or row_count != len(rows)
        or len(rows) != len(case.expected_rows)
    ):
        return False

    for actual_row, expected_row in zip(rows, case.expected_rows, strict=True):
        if not isinstance(actual_row, Mapping) or set(actual_row) != set(columns):
            return False

        for index, (expected_column, expected_value) in enumerate(
            zip(case.expected_columns, expected_row, strict=True)
        ):
            actual_value = actual_row[columns[index]]
            if not _value_equal(
                expected_column,
                expected_value,
                actual_value,
                case.decimal_columns,
            ):
                return False

    return True


def evaluate_case(
    executor: BenchmarkExecutor,
    case: BenchmarkCase,
    sql: str | None = None,
) -> CaseEvaluation:
    """Execute one query and evaluate its result against a benchmark case."""
    submitted_sql = case.gold_sql if sql is None else sql
    if not isinstance(submitted_sql, str) or not submitted_sql.strip():
        return _failed_evaluation(case, "", "InvalidSQLInput")

    try:
        result = executor.execute(submitted_sql)
    except Exception as exc:
        return _failed_evaluation(case, submitted_sql, type(exc).__name__)

    return evaluate_execution_result(case, submitted_sql, result)


def run_benchmark(
    executor: BenchmarkExecutor,
    cases: Sequence[BenchmarkCase],
    *,
    benchmark_version: str = "1.0.0",
    dataset_seed: int = 20261125,
) -> EvaluationReport:
    """Run a deterministic benchmark and calculate aggregate metrics."""
    if not cases:
        raise ValueError("Benchmark must contain at least one case.")

    identifiers = [case.case_id for case in cases]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Benchmark case IDs must be unique.")

    results = tuple(evaluate_case(executor, case) for case in cases)
    total = len(results)
    successes = sum(case.execution_success for case in results)
    correct = sum(case.result_correct for case in results)
    table_matches = sum(case.tables_match for case in results)
    passed = sum(case.passed for case in results)

    durations = [
        case.elapsed_ms
        for case in results
        if case.execution_success and case.elapsed_ms is not None
    ]

    return EvaluationReport(
        benchmark_version=benchmark_version,
        dataset_seed=dataset_seed,
        total_cases=total,
        execution_successes=successes,
        correct_results=correct,
        passed_cases=passed,
        execution_success_rate=round(successes / total, 4),
        result_accuracy=round(correct / total, 4),
        table_scope_accuracy=round(table_matches / total, 4),
        pass_rate=round(passed / total, 4),
        mean_execution_ms=(
            round(sum(durations) / len(durations), 3) if durations else 0.0
        ),
        cases=results,
    )

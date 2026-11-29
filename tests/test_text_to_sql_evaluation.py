from decimal import Decimal
from types import SimpleNamespace

import pytest

from multi_agent_ai_data_analyst.evaluation.text_to_sql import (
    BenchmarkCase,
    evaluate_case,
    run_benchmark,
)


class FakeExecutor:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.received_sql = None
        self.calls = 0

    def execute(self, sql):
        self.calls += 1
        self.received_sql = sql
        if self.error is not None:
            raise self.error
        return self.result


def make_result(
    *,
    columns=("order_count",),
    rows=({"order_count": 42},),
    row_count=1,
    tables=("orders",),
    elapsed_ms=2.5,
):
    return SimpleNamespace(
        sql="SELECT COUNT(*) AS order_count FROM business.orders LIMIT 500",
        columns=columns,
        rows=rows,
        row_count=row_count,
        referenced_tables=tables,
        elapsed_ms=elapsed_ms,
    )


def make_case(
    *,
    columns=("order_count",),
    rows=((42,),),
    tables=("orders",),
    decimal_columns=(),
):
    return BenchmarkCase(
        case_id="COUNT-001",
        question="How many order records exist?",
        category="record_count",
        difficulty="easy",
        gold_sql="SELECT COUNT(*) AS order_count FROM business.orders",
        expected_columns=columns,
        expected_rows=rows,
        expected_tables=tables,
        decimal_columns=decimal_columns,
    )


def test_evaluate_case_accepts_correct_result():
    executor = FakeExecutor(make_result())

    result = evaluate_case(executor, make_case())

    assert result.execution_success is True
    assert result.columns_match is True
    assert result.rows_match is True
    assert result.result_correct is True
    assert result.tables_match is True
    assert result.passed is True
    assert executor.received_sql == make_case().gold_sql


def test_financial_decimal_matches_json_safe_string():
    case = make_case(
        columns=("net_sales_usd",),
        rows=((Decimal("2032623.76"),),),
        decimal_columns=("net_sales_usd",),
    )
    executor = FakeExecutor(
        make_result(
            columns=("net_sales_usd",),
            rows=({"net_sales_usd": "2032623.76"},),
        )
    )

    result = evaluate_case(executor, case)

    assert result.result_correct is True
    assert result.passed is True


def test_financial_decimal_rejects_binary_float():
    case = make_case(
        columns=("net_sales_usd",),
        rows=((Decimal("2032623.76"),),),
        decimal_columns=("net_sales_usd",),
    )
    executor = FakeExecutor(
        make_result(
            columns=("net_sales_usd",),
            rows=({"net_sales_usd": 2032623.76},),
        )
    )

    result = evaluate_case(executor, case)

    assert result.rows_match is False
    assert result.passed is False


def test_null_values_match_null_expected_values():
    case = make_case(columns=("optional_value",), rows=((None,),))
    executor = FakeExecutor(
        make_result(columns=("optional_value",), rows=({"optional_value": None},))
    )
    result = evaluate_case(executor, case)
    assert result.rows_match is True
    assert result.passed is True


def test_duplicate_result_rows_preserve_multiplicity():
    case = make_case(rows=((42,), (42,)))
    executor = FakeExecutor(
        make_result(rows=({"order_count": 42}, {"order_count": 42}), row_count=2)
    )
    result = evaluate_case(executor, case)
    assert result.actual_row_count == 2
    assert result.rows_match is True
    assert result.passed is True


def test_missing_duplicate_result_row_fails():
    case = make_case(rows=((42,), (42,)))
    executor = FakeExecutor(make_result(rows=({"order_count": 42},), row_count=1))
    result = evaluate_case(executor, case)
    assert result.rows_match is False
    assert result.passed is False


def test_incorrect_result_value_fails():
    executor = FakeExecutor(make_result(rows=({"order_count": 41},)))

    result = evaluate_case(executor, make_case())

    assert result.execution_success is True
    assert result.result_correct is False
    assert result.passed is False


def test_unexpected_table_reference_fails():
    executor = FakeExecutor(make_result(tables=("orders", "payments")))

    result = evaluate_case(executor, make_case())

    assert result.result_correct is True
    assert result.tables_match is False
    assert result.passed is False


def test_inconsistent_executor_row_count_fails():
    executor = FakeExecutor(make_result(row_count=2))

    result = evaluate_case(executor, make_case())

    assert result.execution_success is True
    assert result.rows_match is False
    assert result.passed is False


def test_column_mismatch_fails():
    executor = FakeExecutor(make_result(columns=("total_orders",)))

    result = evaluate_case(executor, make_case())

    assert result.columns_match is False
    assert result.result_correct is False
    assert result.passed is False


def test_execution_error_is_recorded_as_failed_case():
    executor = FakeExecutor(error=RuntimeError("Database unavailable"))

    result = evaluate_case(executor, make_case())

    assert result.execution_success is False
    assert result.result_correct is False
    assert result.passed is False
    assert result.error_type == "RuntimeError"
    assert result.elapsed_ms is None


def test_empty_submitted_sql_is_rejected_without_execution():
    executor = FakeExecutor(make_result())

    result = evaluate_case(executor, make_case(), sql="  ")

    assert result.execution_success is False
    assert result.error_type == "InvalidSQLInput"
    assert executor.calls == 0


def test_duplicate_benchmark_columns_are_rejected():
    with pytest.raises(ValueError, match="unique"):
        make_case(columns=("count", "count"), rows=((42, 42),))


def test_empty_benchmark_is_rejected():
    with pytest.raises(ValueError, match="at least one"):
        run_benchmark(FakeExecutor(), [])


def test_duplicate_benchmark_case_ids_are_rejected():
    case = make_case()

    with pytest.raises(ValueError, match="unique"):
        run_benchmark(FakeExecutor(), [case, case])


def test_benchmark_metrics_include_execution_failures():
    cases = [
        make_case(),
        BenchmarkCase(
            case_id="COUNT-002",
            question="How many nonexistent records exist?",
            category="record_count",
            difficulty="easy",
            gold_sql="SELECT COUNT(*) FROM business.orders",
            expected_columns=("count",),
            expected_rows=((0,),),
            expected_tables=("orders",),
        ),
    ]
    executor = FakeExecutor()
    results = [
        make_result(),
        RuntimeError("Execution failed"),
    ]

    def execute(sql):
        item = results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    executor.execute = execute

    report = run_benchmark(executor, cases)
    summary = report.to_dict()["summary"]

    assert summary["total_cases"] == 2
    assert summary["execution_successes"] == 1
    assert summary["correct_results"] == 1
    assert summary["passed_cases"] == 1
    assert summary["execution_success_rate"] == 0.5
    assert summary["result_accuracy"] == 0.5
    assert summary["pass_rate"] == 0.5
    assert summary["mean_execution_ms"] == 2.5

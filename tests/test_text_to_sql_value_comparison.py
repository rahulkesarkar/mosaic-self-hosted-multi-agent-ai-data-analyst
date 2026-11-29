from decimal import Decimal

from multi_agent_ai_data_analyst.evaluation.text_to_sql import (
    BenchmarkCase,
    evaluate_execution_result,
    values_match_by_position,
)


def make_case(
    *,
    columns: tuple[str, ...] = ("total_orders",),
    rows: tuple[tuple[object, ...], ...] = ((42,),),
    decimal_columns: tuple[str, ...] = (),
) -> BenchmarkCase:
    return BenchmarkCase(
        case_id="VALUE-001",
        question="How many orders exist?",
        category="record_count",
        difficulty="easy",
        gold_sql="SELECT COUNT(*) AS total_orders FROM business.orders",
        expected_columns=columns,
        expected_rows=rows,
        expected_tables=("orders",),
        decimal_columns=decimal_columns,
    )


def make_result(
    *,
    columns: list[str] | None = None,
    rows: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    actual_columns = columns if columns is not None else ["total_order_records"]
    actual_rows = rows if rows is not None else [{"total_order_records": 42}]
    return {
        "ok": True,
        "columns": actual_columns,
        "rows": actual_rows,
        "row_count": len(actual_rows),
        "referenced_tables": ["orders"],
        "elapsed_ms": 1.0,
    }


def test_alias_difference_does_not_hide_matching_values() -> None:
    case = make_case()
    result = make_result()

    strict = evaluate_execution_result(case, "SELECT 42", result)

    assert strict.columns_match is False
    assert strict.rows_match is False
    assert strict.result_correct is False
    assert values_match_by_position(case, result) is True


def test_positional_comparison_rejects_wrong_value() -> None:
    case = make_case()
    result = make_result(rows=[{"total_order_records": 43}])

    assert values_match_by_position(case, result) is False


def test_positional_comparison_rejects_wrong_projection_count() -> None:
    case = make_case()
    result = make_result(
        columns=["first", "second"],
        rows=[{"first": 42, "second": 7}],
    )

    assert values_match_by_position(case, result) is False


def test_positional_comparison_preserves_null_and_type_semantics() -> None:
    case = make_case(columns=("optional_value",), rows=((None,),))
    result = make_result(
        columns=["renamed_value"],
        rows=[{"renamed_value": None}],
    )

    assert values_match_by_position(case, result) is True

    wrong_type = make_result(
        columns=["renamed_value"],
        rows=[{"renamed_value": "None"}],
    )
    assert values_match_by_position(case, wrong_type) is False


def test_positional_comparison_preserves_decimal_precision() -> None:
    case = make_case(
        columns=("net_sales_usd",),
        rows=((Decimal("123.45"),),),
        decimal_columns=("net_sales_usd",),
    )
    exact = make_result(
        columns=["renamed_sales"],
        rows=[{"renamed_sales": Decimal("123.45")}],
    )
    inexact = make_result(
        columns=["renamed_sales"],
        rows=[{"renamed_sales": 123.45}],
    )

    assert values_match_by_position(case, exact) is True
    assert values_match_by_position(case, inexact) is False


def test_positional_comparison_rejects_row_count_mismatch() -> None:
    case = make_case()
    result = make_result()
    result["row_count"] = 2

    assert values_match_by_position(case, result) is False

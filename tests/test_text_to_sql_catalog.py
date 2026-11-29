from decimal import Decimal

from multi_agent_ai_data_analyst.evaluation.catalog import (
    BENCHMARK_VERSION,
    load_initial_benchmark,
)
from multi_agent_ai_data_analyst.sql_validation import ReadOnlySQLValidator


def test_initial_catalog_has_nine_unique_cases():
    cases = load_initial_benchmark()

    assert len(cases) == 9
    assert len({case.case_id for case in cases}) == 9
    assert all(case.gold_sql.strip() for case in cases)


def test_catalog_uses_the_expected_financial_ground_truth():
    cases = {case.case_id: case for case in load_initial_benchmark()}

    assert cases["T2SQL-004"].expected_rows == ((Decimal("2032623.76"),),)
    assert cases["T2SQL-005"].expected_rows == ((Decimal("1105289.11"),),)
    assert cases["T2SQL-006"].expected_rows[0][2:] == (
        Decimal("-927334.65"),
        Decimal("-45.6225"),
    )


def test_top_product_decline_uses_raw_quarter_totals_for_change():
    case = next(c for c in load_initial_benchmark() if c.case_id == "T2SQL-009")
    network_switch = next(
        row for row in case.expected_rows if row[0] == "Network Switch"
    )
    assert network_switch == (
        "Network Switch",
        Decimal("200522.64"),
        Decimal("135701.18"),
        Decimal("-64821.45"),
    )
    assert "ROUND(q2_sales_raw, 2) AS q2_sales_usd" in case.gold_sql
    assert "ROUND(q3_sales_raw, 2) AS q3_sales_usd" in case.gold_sql
    assert "ROUND(q3_sales_raw - q2_sales_raw, 2) AS change_usd" in case.gold_sql
    assert Decimal("135701.18") - Decimal("200522.64") == Decimal("-64821.46")


def test_total_order_count_is_distinct_from_completed_order_count():
    cases = {case.case_id: case for case in load_initial_benchmark()}

    total = cases["T2SQL-001"].expected_rows[0][0]
    completed = cases["T2SQL-002"].expected_rows[0][0]

    assert total == 2618
    assert completed == 2429
    assert total > completed


def test_segment_and_category_cases_use_historical_order_attributes():
    cases = {case.case_id: case for case in load_initial_benchmark()}

    assert "customer_segment_at_order" in cases["T2SQL-007"].gold_sql
    assert "category_id_at_order" in cases["T2SQL-008"].gold_sql


def test_all_catalog_queries_pass_read_only_sql_validation():
    validator = ReadOnlySQLValidator(
        allowed_tables={
            "orders",
            "order_items",
            "categories",
            "products",
        },
        schema="business",
    )

    for case in load_initial_benchmark():
        validated = validator.validate(case.gold_sql)
        assert validated.referenced_tables == tuple(sorted(case.expected_tables))


def test_catalog_defines_stable_difficulty_and_version():
    cases = load_initial_benchmark()

    assert BENCHMARK_VERSION == "1.0.1"
    assert {case.difficulty for case in cases} == {"easy", "medium", "hard"}

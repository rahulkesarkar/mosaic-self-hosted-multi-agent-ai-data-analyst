"""Independently specified gold SQL cases for the synthetic ecommerce dataset."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from multi_agent_ai_data_analyst.evaluation.text_to_sql import BenchmarkCase

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_GROUND_TRUTH = PROJECT_ROOT / "artifacts/seed_data/ground_truth.json"
BENCHMARK_VERSION = "1.0.1"

_SALES_PERIODS = """
WHERE o.order_status = 'completed'
  AND o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00'
  AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00'
"""

_SALES_CTE = (
    """
WITH sales_lines AS (
    SELECT
        o.order_ts,
        o.customer_segment_at_order::text AS customer_segment,
        (oi.quantity * oi.unit_price - oi.discount_amount)
            * o.fx_rate_to_usd AS net_sales_usd
    FROM business.orders AS o
    JOIN business.order_items AS oi
      ON oi.order_id = o.order_id
    """
    + _SALES_PERIODS
    + """
)
"""
)

_Q2_SALES = """
ROUND(
    SUM(
        CASE WHEN order_ts < TIMESTAMPTZ '2026-07-01 00:00:00+00'
             THEN net_sales_usd ELSE 0 END
    ), 2
)
"""

_Q3_SALES = """
ROUND(
    SUM(
        CASE WHEN order_ts >= TIMESTAMPTZ '2026-07-01 00:00:00+00'
             THEN net_sales_usd ELSE 0 END
    ), 2
)
"""


def _money(value: object) -> Decimal:
    """Build an exact expected financial value from the ground-truth JSON."""
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Ground-truth financial values must be finite.")
    return result


def _quarter_rows(values: dict[str, Any]) -> tuple[tuple[object, ...], ...]:
    return tuple((quarter, int(count)) for quarter, count in sorted(values.items()))


def load_initial_benchmark(
    ground_truth_path: Path = DEFAULT_GROUND_TRUTH,
) -> tuple[BenchmarkCase, ...]:
    """Load the initial gold-query cases and expected results."""
    data = json.loads(ground_truth_path.read_text(encoding="utf-8"))

    seed = data.get("seed")
    if type(seed) is not int:
        raise ValueError("Ground-truth dataset seed must be an integer.")

    counts = data["record_counts"]
    quarterly_counts = data["quarterly_completed_order_counts"]
    quarterly_sales = data["quarterly_net_merchandise_sales_usd"]
    quarterly_segments = data["quarterly_net_sales_by_segment_usd"]
    quarterly_categories = data["quarterly_net_sales_by_category_usd"]
    comparison = data["q2_vs_q3_2026"]

    q2 = "2026-Q2"
    q3 = "2026-Q3"

    cases: list[BenchmarkCase] = [
        BenchmarkCase(
            case_id="T2SQL-001",
            question="How many order records exist in the orders table?",
            category="record_count",
            difficulty="easy",
            gold_sql=("SELECT COUNT(*) AS total_orders FROM business.orders"),
            expected_columns=("total_orders",),
            expected_rows=((int(counts["orders"]),),),
            expected_tables=("orders",),
        ),
        BenchmarkCase(
            case_id="T2SQL-002",
            question="How many orders have completed status?",
            category="filtered_count",
            difficulty="easy",
            gold_sql=(
                "SELECT COUNT(*) AS completed_orders "
                "FROM business.orders "
                "WHERE order_status = 'completed'"
            ),
            expected_columns=("completed_orders",),
            expected_rows=((sum(int(value) for value in quarterly_counts.values()),),),
            expected_tables=("orders",),
        ),
        BenchmarkCase(
            case_id="T2SQL-003",
            question="How many completed orders were placed in each calendar quarter?",
            category="date_aggregation",
            difficulty="medium",
            gold_sql="""
                SELECT
                    TO_CHAR(
                        DATE_TRUNC('quarter', order_ts AT TIME ZONE 'UTC'),
                        'YYYY-"Q"Q'
                    ) AS quarter,
                    COUNT(*) AS completed_orders
                FROM business.orders
                WHERE order_status = 'completed'
                GROUP BY 1
                ORDER BY 1
            """,
            expected_columns=("quarter", "completed_orders"),
            expected_rows=_quarter_rows(quarterly_counts),
            expected_tables=("orders",),
        ),
        BenchmarkCase(
            case_id="T2SQL-004",
            question="What was Net Merchandise Sales (USD) in Q2 2026?",
            category="financial_aggregation",
            difficulty="medium",
            gold_sql=(
                _SALES_CTE + f"SELECT {_Q2_SALES} AS q2_net_merchandise_sales_usd "
                "FROM sales_lines"
            ),
            expected_columns=("q2_net_merchandise_sales_usd",),
            expected_rows=((_money(quarterly_sales[q2]),),),
            expected_tables=("orders", "order_items"),
            decimal_columns=("q2_net_merchandise_sales_usd",),
        ),
        BenchmarkCase(
            case_id="T2SQL-005",
            question="What was Net Merchandise Sales (USD) in Q3 2026?",
            category="financial_aggregation",
            difficulty="medium",
            gold_sql=(
                _SALES_CTE + f"SELECT {_Q3_SALES} AS q3_net_merchandise_sales_usd "
                "FROM sales_lines"
            ),
            expected_columns=("q3_net_merchandise_sales_usd",),
            expected_rows=((_money(quarterly_sales[q3]),),),
            expected_tables=("orders", "order_items"),
            decimal_columns=("q3_net_merchandise_sales_usd",),
        ),
        BenchmarkCase(
            case_id="T2SQL-006",
            question=(
                "Compare Q2 and Q3 2026 Net Merchandise Sales (USD), "
                "including absolute and percentage change."
            ),
            category="financial_comparison",
            difficulty="medium",
            gold_sql=_SALES_CTE
            + f"""
                SELECT
                    {_Q2_SALES} AS q2_sales_usd,
                    {_Q3_SALES} AS q3_sales_usd,
                    ROUND(
                        {_Q3_SALES} - {_Q2_SALES},
                        2
                    ) AS absolute_change_usd,
                    ROUND(
                        ({_Q3_SALES} - {_Q2_SALES})
                        / NULLIF({_Q2_SALES}, 0) * 100,
                        4
                    ) AS percentage_change
                FROM sales_lines
            """,
            expected_columns=(
                "q2_sales_usd",
                "q3_sales_usd",
                "absolute_change_usd",
                "percentage_change",
            ),
            expected_rows=(
                (
                    _money(comparison["q2_2026_net_merchandise_sales_usd"]),
                    _money(comparison["q3_2026_net_merchandise_sales_usd"]),
                    _money(comparison["absolute_change_usd"]),
                    _money(comparison["percentage_change"]),
                ),
            ),
            expected_tables=("orders", "order_items"),
            decimal_columns=(
                "q2_sales_usd",
                "q3_sales_usd",
                "absolute_change_usd",
                "percentage_change",
            ),
        ),
        BenchmarkCase(
            case_id="T2SQL-007",
            question=(
                "Compare Q2 and Q3 2026 Net Merchandise Sales (USD) "
                "by the customer segment recorded at order time."
            ),
            category="historical_segmentation",
            difficulty="hard",
            gold_sql=_SALES_CTE
            + f"""
                SELECT
                    customer_segment,
                    {_Q2_SALES} AS q2_sales_usd,
                    {_Q3_SALES} AS q3_sales_usd
                FROM sales_lines
                GROUP BY customer_segment
                ORDER BY customer_segment
            """,
            expected_columns=(
                "customer_segment",
                "q2_sales_usd",
                "q3_sales_usd",
            ),
            expected_rows=tuple(
                (
                    segment,
                    _money(quarterly_segments[q2][segment]),
                    _money(quarterly_segments[q3][segment]),
                )
                for segment in sorted(quarterly_segments[q2])
            ),
            expected_tables=("orders", "order_items"),
            decimal_columns=("q2_sales_usd", "q3_sales_usd"),
        ),
        BenchmarkCase(
            case_id="T2SQL-008",
            question=(
                "Compare Q2 and Q3 2026 Net Merchandise Sales (USD) "
                "by historical product category."
            ),
            category="dimensional_aggregation",
            difficulty="hard",
            gold_sql="""
                WITH sales_lines AS (
                    SELECT
                        o.order_ts,
                        c.category_name::text AS category_name,
                        (oi.quantity * oi.unit_price - oi.discount_amount)
                            * o.fx_rate_to_usd AS net_sales_usd
                    FROM business.orders AS o
                    JOIN business.order_items AS oi
                      ON oi.order_id = o.order_id
                    JOIN business.categories AS c
                      ON c.category_id = oi.category_id_at_order
                    """
            + _SALES_PERIODS
            + """
                )
                SELECT
                    category_name,
                    ROUND(SUM(
                        CASE WHEN order_ts <
                            TIMESTAMPTZ '2026-07-01 00:00:00+00'
                        THEN net_sales_usd ELSE 0 END
                    ), 2) AS q2_sales_usd,
                    ROUND(SUM(
                        CASE WHEN order_ts >=
                            TIMESTAMPTZ '2026-07-01 00:00:00+00'
                        THEN net_sales_usd ELSE 0 END
                    ), 2) AS q3_sales_usd
                FROM sales_lines
                GROUP BY category_name
                ORDER BY category_name
            """,
            expected_columns=(
                "category_name",
                "q2_sales_usd",
                "q3_sales_usd",
            ),
            expected_rows=tuple(
                (
                    category,
                    _money(quarterly_categories[q2][category]),
                    _money(quarterly_categories[q3][category]),
                )
                for category in sorted(quarterly_categories[q2])
            ),
            expected_tables=("categories", "orders", "order_items"),
            decimal_columns=("q2_sales_usd", "q3_sales_usd"),
        ),
        BenchmarkCase(
            case_id="T2SQL-009",
            question=(
                "Which five products had the largest absolute decline "
                "in Net Merchandise Sales (USD) from Q2 to Q3 2026?"
            ),
            category="top_n_analysis",
            difficulty="hard",
            gold_sql="""
                WITH product_sales AS (
                    SELECT
                        p.product_name::text AS product_name,
                        o.order_ts,
                        (
                            ROUND(
                                ROUND(oi.quantity * oi.unit_price, 2)
                                - oi.discount_amount,
                                2
                            ) * o.fx_rate_to_usd
                        ) AS net_sales_usd
                    FROM business.orders AS o
                    JOIN business.order_items AS oi
                      ON oi.order_id = o.order_id
                    JOIN business.products AS p
                      ON p.product_id = oi.product_id
                    WHERE o.order_status = 'completed'
                      AND o.order_ts >=
                          TIMESTAMPTZ '2026-04-01 00:00:00+00'
                      AND o.order_ts <
                          TIMESTAMPTZ '2026-10-01 00:00:00+00'
                ),
                product_quarters AS (
                    SELECT
                        product_name,
                        SUM(
                            CASE WHEN order_ts <
                                TIMESTAMPTZ '2026-07-01 00:00:00+00'
                            THEN net_sales_usd ELSE 0 END
                        ) AS q2_sales_raw,
                        SUM(
                            CASE WHEN order_ts >=
                                TIMESTAMPTZ '2026-07-01 00:00:00+00'
                            THEN net_sales_usd ELSE 0 END
                        ) AS q3_sales_raw
                    FROM product_sales
                    GROUP BY product_name
                )
                SELECT
                    product_name,
                    ROUND(q2_sales_raw, 2) AS q2_sales_usd,
                    ROUND(q3_sales_raw, 2) AS q3_sales_usd,
                    ROUND(q3_sales_raw - q2_sales_raw, 2) AS change_usd
                FROM product_quarters
                ORDER BY change_usd ASC, product_name ASC
                LIMIT 5
            """,
            expected_columns=(
                "product_name",
                "q2_sales_usd",
                "q3_sales_usd",
                "change_usd",
            ),
            expected_rows=tuple(
                (
                    item["name"],
                    _money(item["q2_2026_usd"]),
                    _money(item["q3_2026_usd"]),
                    _money(item["change_usd"]),
                )
                for item in comparison["largest_product_declines"][:5]
            ),
            expected_tables=("orders", "order_items", "products"),
            decimal_columns=("q2_sales_usd", "q3_sales_usd", "change_usd"),
        ),
    ]

    if data.get("generator_version") != "0.1.0":
        raise ValueError("Unsupported synthetic dataset generator version.")

    if len({case.case_id for case in cases}) != len(cases):
        raise ValueError("Initial benchmark contains duplicate case IDs.")

    return tuple(cases)

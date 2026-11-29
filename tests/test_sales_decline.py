from decimal import Decimal
from types import SimpleNamespace

from multi_agent_ai_data_analyst.analysis.sales_decline import (
    analyze_q2_q3_2026,
)


class FakeExecutor:
    def __init__(self):
        self.queries = []

    def execute(self, sql):
        self.queries.append(sql)

        if "GROUP BY segment, category" in sql:
            rows = [
                {
                    "dimension_name": "enterprise x Electronics",
                    "q2_sales_usd": "1059052.51",
                    "q3_sales_usd": "384343.28",
                }
            ]
        elif "GROUP BY segment" in sql:
            rows = [
                {
                    "dimension_name": "enterprise",
                    "q2_sales_usd": "1249253.80",
                    "q3_sales_usd": "476056.68",
                },
                {
                    "dimension_name": "small_business",
                    "q2_sales_usd": "596043.34",
                    "q3_sales_usd": "471414.73",
                },
                {
                    "dimension_name": "consumer",
                    "q2_sales_usd": "187326.62",
                    "q3_sales_usd": "157817.71",
                },
            ]
        elif "GROUP BY category" in sql:
            rows = [
                {
                    "dimension_name": "Electronics",
                    "q2_sales_usd": "1533516.05",
                    "q3_sales_usd": "772265.33",
                },
                {
                    "dimension_name": "Office Supplies",
                    "q2_sales_usd": "301883.76",
                    "q3_sales_usd": "177674.90",
                },
            ]
        elif "GROUP BY product" in sql:
            rows = [
                {
                    "dimension_name": "Professional Workstation",
                    "q2_sales_usd": "542226.71",
                    "q3_sales_usd": "250163.82",
                },
                {
                    "dimension_name": "Business Laptop",
                    "q2_sales_usd": "379397.90",
                    "q3_sales_usd": "198893.08",
                },
            ]
        else:
            rows = [
                {
                    "q2_sales_usd": "2032623.76",
                    "q3_sales_usd": "1105289.11",
                }
            ]

        return SimpleNamespace(rows=tuple(rows))


def test_overall_sales_match_verified_database_results():
    report = analyze_q2_q3_2026(FakeExecutor())
    assert report.q2_sales_usd == Decimal("2032623.76")
    assert report.q3_sales_usd == Decimal("1105289.11")
    assert report.change_usd == Decimal("-927334.65")
    assert report.change_pct == Decimal("-45.6225")


def test_enterprise_is_largest_segment_decline():
    report = analyze_q2_q3_2026(FakeExecutor())
    first = report.segments[0]
    assert first.name == "enterprise"
    assert first.change_usd == Decimal("-773197.12")
    assert first.decline_contribution_pct == Decimal("83.38")


def test_electronics_is_largest_category_decline():
    report = analyze_q2_q3_2026(FakeExecutor())
    first = report.categories[0]
    assert first.name == "Electronics"
    assert first.change_usd == Decimal("-761250.72")


def test_intersection_and_product_breakdowns_are_returned():
    report = analyze_q2_q3_2026(FakeExecutor())
    assert report.segment_categories[0].name == ("enterprise x Electronics")
    assert report.products[0].name == "Professional Workstation"
    assert report.products[0].change_usd == Decimal("-292062.89")


def test_all_five_queries_use_the_verified_line_sales_formula():
    executor = FakeExecutor()
    analyze_q2_q3_2026(executor)
    assert len(executor.queries) == 5

    for sql in executor.queries:
        assert "business.orders" in sql
        assert "business.order_items" in sql
        assert "order_status = 'completed'" in sql
        assert "ROUND(oi.quantity * oi.unit_price, 2)" in sql
        assert "o.fx_rate_to_usd" in sql


def test_segment_reconciliation_accounts_for_cent_rounding():
    report = analyze_q2_q3_2026(FakeExecutor())
    segment_check = report.reconciliations[0]
    assert segment_check.passes
    assert segment_check.q3_difference_usd == Decimal("0.01")

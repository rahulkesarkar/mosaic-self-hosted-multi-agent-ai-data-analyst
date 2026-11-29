from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol


class SQLExecutor(Protocol):
    def execute(self, sql: str) -> Any: ...


@dataclass(frozen=True, slots=True)
class Breakdown:
    name: str
    q2_sales_usd: Decimal
    q3_sales_usd: Decimal
    change_usd: Decimal
    change_pct: Decimal
    decline_contribution_pct: Decimal


@dataclass(frozen=True, slots=True)
class Reconciliation:
    dimension: str
    q2_difference_usd: Decimal
    q3_difference_usd: Decimal
    rounding_tolerance_usd: Decimal
    passes: bool


@dataclass(frozen=True, slots=True)
class SalesDeclineReport:
    q2_sales_usd: Decimal
    q3_sales_usd: Decimal
    change_usd: Decimal
    change_pct: Decimal
    segments: tuple[Breakdown, ...]
    categories: tuple[Breakdown, ...]
    segment_categories: tuple[Breakdown, ...]
    products: tuple[Breakdown, ...]
    reconciliations: tuple[Reconciliation, ...]


_BASE_SQL = "\n".join(
    [
        "WITH sales_lines AS (",
        "    SELECT",
        "        o.order_ts,",
        "        o.customer_segment_at_order::text AS segment,",
        "        c.category_name::text AS category,",
        "        p.product_name::text AS product,",
        "        ROUND(ROUND(oi.quantity * oi.unit_price, 2)",
        "              - oi.discount_amount, 2)",
        "              * o.fx_rate_to_usd AS net_usd",
        "    FROM business.orders AS o",
        "    JOIN business.order_items AS oi ON oi.order_id = o.order_id",
        "    JOIN business.categories AS c",
        "      ON c.category_id = oi.category_id_at_order",
        "    JOIN business.products AS p ON p.product_id = oi.product_id",
        "    WHERE o.order_status = 'completed'",
        "      AND o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00'",
        "      AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00'",
        ")",
    ]
)

_AGGREGATES = "\n".join(
    [
        "ROUND(SUM(CASE WHEN order_ts <",
        "    TIMESTAMPTZ '2026-07-01 00:00:00+00'",
        "    THEN net_usd ELSE 0 END), 2) AS q2_sales_usd,",
        "ROUND(SUM(CASE WHEN order_ts >=",
        "    TIMESTAMPTZ '2026-07-01 00:00:00+00'",
        "    THEN net_usd ELSE 0 END), 2) AS q3_sales_usd",
    ]
)


def _query(expression: str | None = None, group_by: str | None = None) -> str:
    if expression is None:
        return f"{_BASE_SQL}\nSELECT {_AGGREGATES}\nFROM sales_lines"

    return (
        f"{_BASE_SQL}\nSELECT {expression} AS dimension_name,\n"
        f"{_AGGREGATES}\nFROM sales_lines\n"
        f"GROUP BY {group_by}\nORDER BY dimension_name"
    )


def _decimal(value: object) -> Decimal:
    if value is None:
        raise ValueError("A required financial result was NULL.")
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("A financial result was not finite.")
    return result


def _fetch(executor: SQLExecutor, sql: str) -> list[dict[str, object]]:
    result = executor.execute(sql)
    return [dict(row) for row in result.rows]


def _build_breakdowns(
    rows: list[dict[str, object]],
    total_decline: Decimal,
) -> tuple[Breakdown, ...]:
    result = []

    for row in rows:
        prior = _decimal(row["q2_sales_usd"])
        current = _decimal(row["q3_sales_usd"])
        change = current - prior
        percentage = (change / prior * Decimal("100")) if prior else Decimal("0")
        contribution = (
            (prior - current) / total_decline * Decimal("100")
            if total_decline
            else Decimal("0")
        )

        result.append(
            Breakdown(
                name=str(row["dimension_name"]),
                q2_sales_usd=prior,
                q3_sales_usd=current,
                change_usd=change,
                change_pct=percentage.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                decline_contribution_pct=contribution.quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                ),
            )
        )

    return tuple(
        sorted(
            result,
            key=lambda item: item.change_usd,
        )
    )


def _reconcile(
    dimension: str,
    rows: tuple[Breakdown, ...],
    total_q2: Decimal,
    total_q3: Decimal,
) -> Reconciliation:
    sum_q2 = sum((item.q2_sales_usd for item in rows), Decimal("0"))
    sum_q3 = sum((item.q3_sales_usd for item in rows), Decimal("0"))

    delta_q2 = sum_q2 - total_q2
    delta_q3 = sum_q3 - total_q3

    # Each independently rounded group can contribute up to one cent
    # of aggregate rounding difference.
    tolerance = Decimal("0.01") * max(1, len(rows))

    return Reconciliation(
        dimension=dimension,
        q2_difference_usd=delta_q2,
        q3_difference_usd=delta_q3,
        rounding_tolerance_usd=tolerance,
        passes=(abs(delta_q2) <= tolerance and abs(delta_q3) <= tolerance),
    )


def analyze_q2_q3_2026(executor: SQLExecutor) -> SalesDeclineReport:
    """Analyze Q2 versus Q3 2026 using the approved sales definition.

    All five queries pass through the supplied read-only query executor.
    Monetary calculations reproduce the synthetic generator.
    """

    totals = _fetch(executor, _query())
    if len(totals) != 1:
        raise ValueError("Expected exactly one overall sales result row.")

    q2 = _decimal(totals[0]["q2_sales_usd"])
    q3 = _decimal(totals[0]["q3_sales_usd"])
    change = q3 - q2
    percentage = (change / q2 * Decimal("100") if q2 else Decimal("0")).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )

    total_decline = abs(change)

    segments = _build_breakdowns(
        _fetch(executor, _query("segment", "segment")),
        total_decline,
    )
    categories = _build_breakdowns(
        _fetch(executor, _query("category", "category")),
        total_decline,
    )
    intersections = _build_breakdowns(
        _fetch(
            executor,
            _query(
                "segment || ' x ' || category",
                "segment, category",
            ),
        ),
        total_decline,
    )
    products = _build_breakdowns(
        _fetch(executor, _query("product", "product")),
        total_decline,
    )

    reconciliations = (
        _reconcile("customer_segments", segments, q2, q3),
        _reconcile("categories", categories, q2, q3),
        _reconcile("segment_categories", intersections, q2, q3),
        _reconcile("products", products, q2, q3),
    )

    return SalesDeclineReport(
        q2_sales_usd=q2,
        q3_sales_usd=q3,
        change_usd=change,
        change_pct=percentage,
        segments=segments,
        categories=categories,
        segment_categories=intersections,
        products=products,
        reconciliations=reconciliations,
    )

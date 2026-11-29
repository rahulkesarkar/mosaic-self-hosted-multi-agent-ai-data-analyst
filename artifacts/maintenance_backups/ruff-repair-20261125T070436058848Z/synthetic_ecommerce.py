"""Build deterministic, internally consistent synthetic e-commerce data.

The generator uses only the Python standard library so the data-generation
logic can be tested before PostgreSQL is installed. CSV files are intended to
be loaded into the versioned schema using the companion psql script.
"""

from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

DEFAULT_SEED = 20261125
GENERATOR_VERSION = "0.1.0"
CENT = Decimal("0.01")

CURRENCY_BY_COUNTRY = {
    "US": "USD",
    "GB": "GBP",
    "DE": "EUR",
    "FR": "EUR",
    "IN": "INR",
    "CA": "CAD",
    "AU": "AUD",
}
FX_TO_USD = {
    "USD": Decimal("1.00000000"),
    "GBP": Decimal("1.27000000"),
    "EUR": Decimal("1.08000000"),
    "INR": Decimal("0.01200000"),
    "CAD": Decimal("0.74000000"),
    "AUD": Decimal("0.66000000"),
}
COUNTRY_WEIGHTS = [
    ("US", 42),
    ("GB", 12),
    ("DE", 10),
    ("FR", 8),
    ("IN", 14),
    ("CA", 8),
    ("AU", 6),
]

SEGMENTS = ("consumer", "small_business", "enterprise")
SEGMENT_WEIGHTS = [("consumer", 62), ("small_business", 28), ("enterprise", 10)]

PERIODS = [
    (
        "2025-Q1",
        date(2025, 1, 1),
        date(2025, 4, 1),
        {"consumer": 130, "small_business": 65, "enterprise": 25},
    ),
    (
        "2025-Q2",
        date(2025, 4, 1),
        date(2025, 7, 1),
        {"consumer": 145, "small_business": 70, "enterprise": 28},
    ),
    (
        "2025-Q3",
        date(2025, 7, 1),
        date(2025, 10, 1),
        {"consumer": 140, "small_business": 68, "enterprise": 27},
    ),
    (
        "2025-Q4",
        date(2025, 10, 1),
        date(2026, 1, 1),
        {"consumer": 165, "small_business": 80, "enterprise": 32},
    ),
    (
        "2026-Q1",
        date(2026, 1, 1),
        date(2026, 4, 1),
        {"consumer": 170, "small_business": 90, "enterprise": 38},
    ),
    # Deliberate, documented demand contraction for the benchmark scenario.
    (
        "2026-Q2",
        date(2026, 4, 1),
        date(2026, 7, 1),
        {"consumer": 320, "small_business": 180, "enterprise": 100},
    ),
    (
        "2026-Q3",
        date(2026, 7, 1),
        date(2026, 10, 1),
        {"consumer": 300, "small_business": 130, "enterprise": 45},
    ),
    # Partial current quarter through November 25, 2026; November 26 is exclusive.
    (
        "2026-Q4-partial",
        date(2026, 10, 1),
        date(2026, 11, 26),
        {"consumer": 170, "small_business": 75, "enterprise": 25},
    ),
]

CATEGORY_DEFINITIONS = [
    (
        1,
        "Electronics",
        [
            ("Business Laptop", 1499),
            ("Professional Workstation", 2199),
            ("4K Monitor", 499),
            ("Network Switch", 899),
            ("Tablet Pro", 699),
            ("Wireless Headset", 199),
        ],
    ),
    (
        2,
        "Home & Kitchen",
        [
            ("Air Purifier", 249),
            ("Espresso Machine", 399),
            ("Cookware Set", 129),
            ("Robot Vacuum", 499),
            ("Air Fryer", 119),
            ("Smart Lighting Kit", 89),
        ],
    ),
    (
        3,
        "Office Supplies",
        [
            ("Ergonomic Chair", 320),
            ("Standing Desk", 499),
            ("Office Printer", 249),
            ("Conference Camera", 349),
            ("Docking Station", 159),
            ("Paper Supply Box", 35),
        ],
    ),
    (
        4,
        "Sports & Outdoors",
        [
            ("Fitness Watch", 229),
            ("Treadmill", 699),
            ("Camping Tent", 189),
            ("Road Bicycle", 899),
            ("Yoga Mat", 39),
            ("Hiking Backpack", 119),
        ],
    ),
    (
        5,
        "Beauty & Personal Care",
        [
            ("Hair Styling Kit", 79),
            ("Skin Care Set", 59),
            ("Electric Toothbrush", 89),
            ("Massage Device", 149),
            ("Travel Grooming Kit", 35),
            ("Premium Fragrance", 119),
        ],
    ),
    (
        6,
        "Apparel",
        [
            ("Running Jacket", 110),
            ("Everyday Sneakers", 95),
            ("Business Shirt", 55),
            ("Outdoor Trousers", 75),
            ("Winter Coat", 260),
            ("Travel Backpack", 85),
        ],
    ),
]

CATEGORY_WEIGHTS = {
    "consumer": [(1, 18), (2, 25), (3, 8), (4, 15), (5, 16), (6, 18)],
    "small_business": [(1, 28), (2, 10), (3, 42), (4, 6), (5, 4), (6, 10)],
    "enterprise": [(1, 58), (2, 5), (3, 30), (4, 3), (5, 1), (6, 3)],
}

PRODUCT_COST_FACTOR = Decimal("0.62")
CAMPAIGN_CHANNELS = ("paid_search", "paid_social", "email", "affiliate", "display")
SALES_CHANNELS = ("web", "mobile_app", "marketplace", "sales_assisted")
PAYMENT_METHODS = ("card", "bank_transfer", "wallet", "buy_now_pay_later")
RETURN_REASONS = (
    "damaged",
    "wrong_item",
    "not_as_described",
    "changed_mind",
    "size_or_fit",
)
DATA_CUTOFF_EXCLUSIVE = datetime(2026, 11, 26, tzinfo=timezone.utc)
DATA_LAST_INSTANT = DATA_CUTOFF_EXCLUSIVE - timedelta(seconds=1)

TABLE_COLUMNS = {
    "customers": (
        "customer_id",
        "customer_name",
        "country_code",
        "customer_segment",
        "created_at",
    ),
    "categories": ("category_id", "category_name"),
    "products": ("product_id", "sku", "product_name", "category_id", "is_active"),
    "marketing_campaigns": (
        "campaign_id",
        "campaign_name",
        "campaign_channel",
        "starts_at",
        "ends_at",
        "budget_usd",
    ),
    "orders": (
        "order_id",
        "customer_id",
        "campaign_id",
        "order_ts",
        "completed_at",
        "order_status",
        "sales_channel",
        "customer_segment_at_order",
        "customer_country_at_order",
        "currency_code",
        "fx_rate_to_usd",
    ),
    "order_items": (
        "order_item_id",
        "order_id",
        "product_id",
        "category_id_at_order",
        "line_number",
        "quantity",
        "unit_price",
        "discount_amount",
        "unit_cost",
    ),
    "payments": (
        "payment_id",
        "order_id",
        "payment_reference",
        "payment_method",
        "payment_status",
        "amount",
        "attempted_at",
        "processed_at",
    ),
    "return_events": (
        "return_id",
        "order_item_id",
        "quantity_requested",
        "quantity_received",
        "return_status",
        "refund_status",
        "reason_code",
        "refund_amount",
        "requested_at",
        "received_at",
        "refunded_at",
    ),
}


def money(value: Decimal | int | str) -> Decimal:
    """Round a final line-level monetary value to two decimals."""
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _quarter_key(value: datetime) -> str:
    quarter = (value.month - 1) // 3 + 1
    return f"{value.year}-Q{quarter}"


def _random_instant(rng: random.Random, start: date, end_exclusive: date) -> datetime:
    start_dt = datetime.combine(start, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_exclusive, time.min, tzinfo=timezone.utc)
    seconds = int((end_dt - start_dt).total_seconds())
    return start_dt + timedelta(seconds=rng.randrange(seconds))


def _status_for_segment(rng: random.Random, segment: str) -> str:
    roll = rng.random()
    completion_cutoff = {"consumer": 0.91, "small_business": 0.93, "enterprise": 0.95}[
        segment
    ]
    if roll < completion_cutoff:
        return "completed"
    if roll < completion_cutoff + 0.035:
        return "processing"
    if roll < completion_cutoff + 0.055:
        return "pending"
    return "cancelled"


def _line_count(rng: random.Random, segment: str) -> int:
    choices = {
        "consumer": ([1, 2, 3], [58, 32, 10]),
        "small_business": ([2, 3, 4], [28, 52, 20]),
        "enterprise": ([2, 3, 4, 5], [18, 34, 31, 17]),
    }
    values, weights = choices[segment]
    return rng.choices(values, weights=weights, k=1)[0]


def _quantity(rng: random.Random, segment: str) -> int:
    if segment == "consumer":
        return rng.choices([1, 2], weights=[82, 18], k=1)[0]
    if segment == "small_business":
        return rng.randint(1, 5)
    return rng.randint(2, 10)


def _build_reference_data() -> tuple[
    list[dict[str, Any]], list[dict[str, Any]], dict[int, dict[str, Any]]
]:
    categories = [
        {"category_id": category_id, "category_name": name}
        for category_id, name, _ in CATEGORY_DEFINITIONS
    ]
    products: list[dict[str, Any]] = []
    product_catalog: dict[int, dict[str, Any]] = {}
    product_id = 1
    for category_id, _, product_definitions in CATEGORY_DEFINITIONS:
        for sku_number, (product_name, base_price) in enumerate(
            product_definitions, start=1
        ):
            price = Decimal(base_price)
            product = {
                "product_id": product_id,
                "sku": f"CAT{category_id}-SKU{sku_number:03d}",
                "product_name": product_name,
                "category_id": category_id,
                "is_active": True,
            }
            products.append(product)
            product_catalog[product_id] = {
                **product,
                "base_price_usd": price,
                "base_cost_usd": money(price * PRODUCT_COST_FACTOR),
            }
            product_id += 1
    return categories, products, product_catalog


def build_dataset(seed: int = DEFAULT_SEED) -> dict[str, list[dict[str, Any]]]:
    """Build all eight business tables as deterministic in-memory records."""
    rng = random.Random(seed)
    categories, products, product_catalog = _build_reference_data()
    customers: list[dict[str, Any]] = []
    customers_by_segment: dict[str, list[int]] = {segment: [] for segment in SEGMENTS}

    for customer_id in range(1, 701):
        segment = rng.choices(
            [item[0] for item in SEGMENT_WEIGHTS],
            weights=[item[1] for item in SEGMENT_WEIGHTS],
            k=1,
        )[0]
        country = rng.choices(
            [item[0] for item in COUNTRY_WEIGHTS],
            weights=[item[1] for item in COUNTRY_WEIGHTS],
            k=1,
        )[0]
        created_at = datetime(2023, 1, 1, tzinfo=timezone.utc) + timedelta(
            days=rng.randrange(0, 730), seconds=rng.randrange(86400)
        )
        customers.append(
            {
                "customer_id": customer_id,
                "customer_name": f"Synthetic Customer {customer_id:04d}",
                "country_code": country,
                "customer_segment": segment,
                "created_at": _iso(created_at),
            }
        )
        customers_by_segment[segment].append(customer_id)

    campaigns: list[dict[str, Any]] = []
    campaigns_by_period: dict[str, int] = {}
    for campaign_id, (period_name, start, end, _) in enumerate(PERIODS, start=1):
        start_dt = datetime.combine(start, time.min, tzinfo=timezone.utc)
        end_dt = datetime.combine(end, time.min, tzinfo=timezone.utc)
        channel = CAMPAIGN_CHANNELS[(campaign_id - 1) % len(CAMPAIGN_CHANNELS)]
        campaigns.append(
            {
                "campaign_id": campaign_id,
                "campaign_name": f"{period_name} {channel.replace('_', ' ').title()} Campaign",
                "campaign_channel": channel,
                "starts_at": _iso(start_dt),
                "ends_at": _iso(end_dt),
                "budget_usd": money(Decimal(rng.randrange(8000, 30001))),
            }
        )
        campaigns_by_period[period_name] = campaign_id

    orders: list[dict[str, Any]] = []
    order_items: list[dict[str, Any]] = []
    payments: list[dict[str, Any]] = []
    return_events: list[dict[str, Any]] = []
    order_item_financials: dict[int, dict[str, Any]] = {}
    order_id = 1
    order_item_id = 1
    payment_id = 1
    return_id = 1

    for period_name, period_start, period_end, segment_counts in PERIODS:
        for segment in SEGMENTS:
            customer_pool = customers_by_segment[segment]
            for _ in range(segment_counts[segment]):
                customer_id = rng.choice(customer_pool)
                customer = customers[customer_id - 1]
                country = customer["country_code"]
                currency = CURRENCY_BY_COUNTRY[country]
                fx_rate = FX_TO_USD[currency]
                order_ts = _random_instant(rng, period_start, period_end)
                order_status = _status_for_segment(rng, segment)
                completed_at: datetime | None = None
                if order_status == "completed":
                    available_seconds = int(
                        (DATA_LAST_INSTANT - order_ts).total_seconds()
                    )
                    if available_seconds < 1800:
                        # Very recent orders remain processing rather than being
                        # assigned a completion time beyond the dataset cutoff.
                        order_status = "processing"
                    else:
                        max_seconds = min(4 * 86400, available_seconds)
                        completed_at = order_ts + timedelta(
                            seconds=rng.randint(1800, max_seconds)
                        )
                campaign_id = (
                    campaigns_by_period[period_name] if rng.random() < 0.42 else None
                )

                orders.append(
                    {
                        "order_id": order_id,
                        "customer_id": customer_id,
                        "campaign_id": campaign_id,
                        "order_ts": _iso(order_ts),
                        "completed_at": _iso(completed_at) if completed_at else None,
                        "order_status": order_status,
                        "sales_channel": rng.choice(SALES_CHANNELS),
                        "customer_segment_at_order": segment,
                        "customer_country_at_order": country,
                        "currency_code": currency,
                        "fx_rate_to_usd": fx_rate,
                    }
                )

                line_count = _line_count(rng, segment)
                order_net_local = Decimal("0.00")
                current_order_items: list[dict[str, Any]] = []
                for line_number in range(1, line_count + 1):
                    category_ids = [item[0] for item in CATEGORY_WEIGHTS[segment]]
                    category_weights = [item[1] for item in CATEGORY_WEIGHTS[segment]]
                    category_id = rng.choices(
                        category_ids, weights=category_weights, k=1
                    )[0]
                    category_products = [
                        item
                        for item in product_catalog.values()
                        if item["category_id"] == category_id
                    ]
                    product = rng.choice(category_products)
                    quantity = _quantity(rng, segment)
                    price_factor = Decimal(rng.randint(9000, 11000)) / Decimal(10000)
                    unit_price = money(
                        (product["base_price_usd"] * price_factor) / fx_rate
                    )
                    unit_cost = money(
                        (product["base_cost_usd"] * price_factor) / fx_rate
                    )
                    gross_line = money(unit_price * quantity)
                    discount_rate = Decimal(
                        rng.choice([0, 0, 300, 500, 800, 1000, 1500])
                    ) / Decimal(10000)
                    discount_amount = money(gross_line * discount_rate)
                    net_line = money(gross_line - discount_amount)
                    item = {
                        "order_item_id": order_item_id,
                        "order_id": order_id,
                        "product_id": product["product_id"],
                        "category_id_at_order": category_id,
                        "line_number": line_number,
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "discount_amount": discount_amount,
                        "unit_cost": unit_cost,
                    }
                    order_items.append(item)
                    current_order_items.append(item)
                    order_item_financials[order_item_id] = {
                        "net_line_local": net_line,
                        "quantity": quantity,
                        "fx_rate": fx_rate,
                    }
                    order_net_local += net_line
                    order_item_id += 1

                order_net_local = money(order_net_local)

                # A completed order gets one successful payment; a minority also
                # has a failed earlier attempt to create realistic payment history.
                if order_status == "completed":
                    failed_processed_at: datetime | None = None
                    if rng.random() < 0.10:
                        failed_at = order_ts + timedelta(minutes=rng.randint(1, 8))
                        failed_processed_at = failed_at + timedelta(
                            seconds=rng.randint(1, 30)
                        )
                        payments.append(
                            {
                                "payment_id": payment_id,
                                "order_id": order_id,
                                "payment_reference": f"PAY-{payment_id:08d}",
                                "payment_method": rng.choice(PAYMENT_METHODS),
                                "payment_status": "failed",
                                "amount": order_net_local,
                                "attempted_at": _iso(failed_at),
                                "processed_at": _iso(failed_processed_at),
                            }
                        )
                        payment_id += 1
                    success_at = completed_at or order_ts + timedelta(hours=1)
                    if failed_processed_at is not None:
                        payment_attempted_at = failed_processed_at + timedelta(
                            minutes=1
                        )
                    else:
                        payment_attempted_at = order_ts + timedelta(
                            minutes=rng.randint(1, 10)
                        )
                    payment_processed_at = payment_attempted_at + timedelta(
                        minutes=rng.randint(1, 5)
                    )
                    if payment_processed_at > success_at:
                        payment_processed_at = success_at
                    payments.append(
                        {
                            "payment_id": payment_id,
                            "order_id": order_id,
                            "payment_reference": f"PAY-{payment_id:08d}",
                            "payment_method": rng.choice(PAYMENT_METHODS),
                            "payment_status": "succeeded",
                            "amount": order_net_local,
                            "attempted_at": _iso(payment_attempted_at),
                            "processed_at": _iso(payment_processed_at),
                        }
                    )
                    payment_id += 1
                elif order_status in ("pending", "processing"):
                    attempted_at = min(
                        order_ts + timedelta(minutes=rng.randint(1, 20)),
                        DATA_LAST_INSTANT,
                    )
                    payment_status = "pending" if rng.random() < 0.75 else "failed"
                    payments.append(
                        {
                            "payment_id": payment_id,
                            "order_id": order_id,
                            "payment_reference": f"PAY-{payment_id:08d}",
                            "payment_method": rng.choice(PAYMENT_METHODS),
                            "payment_status": payment_status,
                            "amount": order_net_local,
                            "attempted_at": _iso(attempted_at),
                            "processed_at": (
                                _iso(
                                    min(
                                        attempted_at + timedelta(minutes=2),
                                        DATA_LAST_INSTANT,
                                    )
                                )
                                if payment_status == "failed"
                                else None
                            ),
                        }
                    )
                    payment_id += 1
                else:  # cancelled
                    attempted_at = min(
                        order_ts + timedelta(minutes=rng.randint(1, 20)),
                        DATA_LAST_INSTANT,
                    )
                    payment_status = rng.choice(["failed", "cancelled"])
                    payments.append(
                        {
                            "payment_id": payment_id,
                            "order_id": order_id,
                            "payment_reference": f"PAY-{payment_id:08d}",
                            "payment_method": rng.choice(PAYMENT_METHODS),
                            "payment_status": payment_status,
                            "amount": order_net_local,
                            "attempted_at": _iso(attempted_at),
                            "processed_at": _iso(
                                min(
                                    attempted_at + timedelta(minutes=2),
                                    DATA_LAST_INSTANT,
                                )
                            ),
                        }
                    )
                    payment_id += 1

                # Returns are created only for completed order lines and only
                # after a reasonable delay from order placement.
                if (
                    order_status == "completed"
                    and order_ts <= DATA_LAST_INSTANT - timedelta(days=14)
                ):
                    for item in current_order_items:
                        if rng.random() >= 0.075:
                            continue
                        remaining_quantity = item["quantity"]
                        event_count = (
                            2 if remaining_quantity >= 3 and rng.random() < 0.20 else 1
                        )
                        fin = order_item_financials[item["order_item_id"]]
                        remaining_refundable = fin["net_line_local"]
                        for _event_index in range(event_count):
                            if remaining_quantity <= 0:
                                break
                            requested_qty = rng.randint(1, remaining_quantity)
                            remaining_quantity -= requested_qty
                            return_status = rng.choices(
                                ["requested", "approved", "rejected", "received"],
                                weights=[12, 16, 12, 60],
                                k=1,
                            )[0]
                            quantity_received = (
                                requested_qty if return_status == "received" else 0
                            )
                            refund_status = "not_applicable"
                            refund_amount: Decimal | None = None
                            received_at: datetime | None = None
                            refunded_at: datetime | None = None
                            requested_at = min(
                                order_ts + timedelta(days=rng.randint(7, 75)),
                                DATA_LAST_INSTANT - timedelta(days=1),
                            )
                            if return_status == "approved":
                                refund_status = "pending"
                            elif return_status == "received":
                                received_at = min(
                                    requested_at + timedelta(days=rng.randint(1, 5)),
                                    DATA_LAST_INSTANT,
                                )
                                if rng.random() < 0.82:
                                    refund_status = "refunded"
                                    proposed_refund = money(
                                        fin["net_line_local"]
                                        * Decimal(quantity_received)
                                        / Decimal(fin["quantity"])
                                    )
                                    refund_amount = min(
                                        proposed_refund, remaining_refundable
                                    )
                                    remaining_refundable -= refund_amount
                                    refunded_at = min(
                                        received_at + timedelta(days=rng.randint(1, 8)),
                                        DATA_LAST_INSTANT,
                                    )
                                else:
                                    refund_status = "pending"
                            return_events.append(
                                {
                                    "return_id": return_id,
                                    "order_item_id": item["order_item_id"],
                                    "quantity_requested": requested_qty,
                                    "quantity_received": quantity_received,
                                    "return_status": return_status,
                                    "refund_status": refund_status,
                                    "reason_code": rng.choice(RETURN_REASONS),
                                    "refund_amount": refund_amount,
                                    "requested_at": _iso(requested_at),
                                    "received_at": _iso(received_at)
                                    if received_at
                                    else None,
                                    "refunded_at": _iso(refunded_at)
                                    if refunded_at
                                    else None,
                                }
                            )
                            return_id += 1
                order_id += 1

    dataset = {
        "customers": customers,
        "categories": categories,
        "products": products,
        "marketing_campaigns": campaigns,
        "orders": orders,
        "order_items": order_items,
        "payments": payments,
        "return_events": return_events,
    }
    validate_dataset(dataset)
    return dataset


def validate_dataset(dataset: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Validate primary/foreign keys and the model's critical invariants."""
    required_tables = set(TABLE_COLUMNS)
    if set(dataset) != required_tables:
        raise ValueError(
            f"Expected tables {sorted(required_tables)}, got {sorted(dataset)}"
        )
    for table, rows in dataset.items():
        expected_columns = set(TABLE_COLUMNS[table])
        for row_number, row in enumerate(rows, start=1):
            if set(row) != expected_columns:
                raise ValueError(
                    f"Unexpected columns in {table} row {row_number}: "
                    f"expected {sorted(expected_columns)}, got {sorted(row)}"
                )

    id_fields = {
        "customers": "customer_id",
        "categories": "category_id",
        "products": "product_id",
        "marketing_campaigns": "campaign_id",
        "orders": "order_id",
        "order_items": "order_item_id",
        "payments": "payment_id",
        "return_events": "return_id",
    }
    id_sets: dict[str, set[int]] = {}
    for table, id_field in id_fields.items():
        ids = [row[id_field] for row in dataset[table]]
        if any(value <= 0 for value in ids):
            raise ValueError(f"Primary keys must be positive in {table}.{id_field}")
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate primary key in {table}.{id_field}")
        id_sets[table] = set(ids)

    def require_fk(
        table: str, field: str, parent: str, *, nullable: bool = False
    ) -> None:
        valid = id_sets[parent]
        for row in dataset[table]:
            value = row[field]
            if value is None and nullable:
                continue
            if value not in valid:
                raise ValueError(f"Invalid foreign key: {table}.{field}={value}")

    require_fk("products", "category_id", "categories")
    require_fk("orders", "customer_id", "customers")
    require_fk("orders", "campaign_id", "marketing_campaigns", nullable=True)
    require_fk("order_items", "order_id", "orders")
    require_fk("order_items", "product_id", "products")
    require_fk("order_items", "category_id_at_order", "categories")
    require_fk("payments", "order_id", "orders")
    require_fk("return_events", "order_item_id", "order_items")

    items_by_id = {row["order_item_id"]: row for row in dataset["order_items"]}
    items_per_order: dict[int, int] = defaultdict(int)
    lines_per_order: set[tuple[int, int]] = set()
    for item in dataset["order_items"]:
        items_per_order[item["order_id"]] += 1
        line_key = (item["order_id"], item["line_number"])
        if line_key in lines_per_order:
            raise ValueError(f"Duplicate line number: {line_key}")
        lines_per_order.add(line_key)
        if item["quantity"] <= 0 or item["unit_price"] < 0 or item["unit_cost"] < 0:
            raise ValueError(
                f"Invalid order-item quantity or money: {item['order_item_id']}"
            )
        gross = money(item["unit_price"] * item["quantity"])
        if item["discount_amount"] < 0 or item["discount_amount"] > gross:
            raise ValueError(f"Invalid discount: order_item_id={item['order_item_id']}")
    for order in dataset["orders"]:
        if order["order_status"] == "completed" and not order["completed_at"]:
            raise ValueError(
                f"Completed order missing completion timestamp: {order['order_id']}"
            )
        if order["order_status"] != "completed" and order["completed_at"] is not None:
            raise ValueError(
                f"Non-completed order has completion timestamp: {order['order_id']}"
            )
        if (
            order["order_status"] == "completed"
            and items_per_order[order["order_id"]] < 1
        ):
            raise ValueError(f"Completed order has no items: {order['order_id']}")
        if Decimal(order["fx_rate_to_usd"]) <= 0:
            raise ValueError(f"Invalid FX rate: order_id={order['order_id']}")
        if order["currency_code"] == "USD" and Decimal(
            order["fx_rate_to_usd"]
        ) != Decimal("1"):
            raise ValueError(
                f"USD order has non-unit FX rate: order_id={order['order_id']}"
            )

    successful_payments: dict[int, int] = defaultdict(int)
    payment_refs: set[str] = set()
    for payment in dataset["payments"]:
        if payment["payment_reference"] in payment_refs:
            raise ValueError("Duplicate payment reference")
        payment_refs.add(payment["payment_reference"])
        if payment["amount"] <= 0:
            raise ValueError("Payment amount must be positive")
        if payment["payment_status"] == "succeeded":
            if payment["processed_at"] is None:
                raise ValueError("Successful payment missing processed_at")
            successful_payments[payment["order_id"]] += 1
    for order in dataset["orders"]:
        if (
            order["order_status"] == "completed"
            and successful_payments[order["order_id"]] < 1
        ):
            raise ValueError(
                f"Completed order has no successful payment: {order['order_id']}"
            )

    received_by_item: dict[int, int] = defaultdict(int)
    refunded_by_item: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for event in dataset["return_events"]:
        if event["quantity_requested"] <= 0:
            raise ValueError("Return quantity_requested must be positive")
        if not 0 <= event["quantity_received"] <= event["quantity_requested"]:
            raise ValueError("Return quantity_received is outside permitted bounds")
        received_by_item[event["order_item_id"]] += event["quantity_received"]
        if event["refund_status"] == "refunded":
            if event["refund_amount"] is None or event["refunded_at"] is None:
                raise ValueError("Refunded event must have amount and refunded_at")
            if event["refund_amount"] <= 0:
                raise ValueError("Refund amount must be positive")
            refunded_by_item[event["order_item_id"]] += event["refund_amount"]
        elif event["refund_amount"] is not None or event["refunded_at"] is not None:
            raise ValueError(
                "Non-refunded event must not have actual refund amount/timestamp"
            )
        if event["quantity_received"] == 0 and event["received_at"] is not None:
            raise ValueError("Return without received quantity cannot have received_at")
        if event["quantity_received"] > 0 and event["received_at"] is None:
            raise ValueError("Return with received quantity must have received_at")
        if event["received_at"] and event["received_at"] < event["requested_at"]:
            raise ValueError("Return received_at cannot precede requested_at")
        if (
            event["refunded_at"]
            and event["received_at"]
            and event["refunded_at"] < event["received_at"]
        ):
            raise ValueError("Refund cannot precede returned-item receipt")
        if event["return_status"] == "rejected" and event["quantity_received"] != 0:
            raise ValueError("Rejected return cannot have received quantity")
    for item_id, received_qty in received_by_item.items():
        item = items_by_id[item_id]
        if received_qty > item["quantity"]:
            raise ValueError(
                f"Return quantity exceeds purchased quantity: order_item_id={item_id}"
            )
    for item_id, refunded in refunded_by_item.items():
        item = items_by_id[item_id]
        refundable = money(
            item["unit_price"] * item["quantity"] - item["discount_amount"]
        )
        if refunded > refundable:
            raise ValueError(f"Refund exceeds net line amount: order_item_id={item_id}")

    def parse_utc(value: str, label: str) -> datetime:
        try:
            parsed = datetime.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid timestamp in {label}: {value!r}") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"Timezone required in {label}: {value!r}")
        return parsed.astimezone(timezone.utc)

    def require_unique(table: str, field: str) -> None:
        values = [row[field] for row in dataset[table]]
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate value in {table}.{field}")

    require_unique("categories", "category_name")
    require_unique("products", "sku")
    require_unique("marketing_campaigns", "campaign_name")

    customers_by_id = {row["customer_id"]: row for row in dataset["customers"]}
    campaigns_by_id = {
        row["campaign_id"]: row for row in dataset["marketing_campaigns"]
    }
    orders_by_id = {row["order_id"]: row for row in dataset["orders"]}
    items_by_order: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for item in dataset["order_items"]:
        items_by_order[item["order_id"]].append(item)

    allowed_order_statuses = {"pending", "processing", "completed", "cancelled"}
    allowed_payment_statuses = {"pending", "succeeded", "failed", "cancelled"}
    allowed_payment_methods = set(PAYMENT_METHODS)
    allowed_return_statuses = {"requested", "approved", "rejected", "received"}
    allowed_refund_statuses = {"not_applicable", "pending", "refunded", "failed"}
    refund_lifecycle = {
        "requested": {"not_applicable"},
        "approved": {"pending"},
        "rejected": {"not_applicable"},
        "received": {"not_applicable", "pending", "refunded", "failed"},
    }

    for customer in dataset["customers"]:
        created_at = parse_utc(customer["created_at"], "customers.created_at")
        if created_at >= DATA_CUTOFF_EXCLUSIVE:
            raise ValueError("Customer creation exceeds the exclusive data cutoff")
        if customer["country_code"] not in CURRENCY_BY_COUNTRY:
            raise ValueError("Unsupported synthetic customer country")
        if customer["customer_segment"] not in SEGMENTS:
            raise ValueError("Unsupported customer segment")

    for campaign in dataset["marketing_campaigns"]:
        starts_at = parse_utc(campaign["starts_at"], "campaign.starts_at")
        ends_at = parse_utc(campaign["ends_at"], "campaign.ends_at")
        if (
            ends_at <= starts_at
            or campaign["campaign_channel"] not in CAMPAIGN_CHANNELS
        ):
            raise ValueError("Invalid campaign dates or channel")
        if campaign["budget_usd"] < 0:
            raise ValueError("Campaign budget cannot be negative")

    for order in dataset["orders"]:
        order_id = order["order_id"]
        order_ts = parse_utc(order["order_ts"], "orders.order_ts")
        if order_ts >= DATA_CUTOFF_EXCLUSIVE:
            raise ValueError(f"Order is at or after exclusive cutoff: {order_id}")
        if order["order_status"] not in allowed_order_statuses:
            raise ValueError(f"Unsupported order status: {order_id}")
        if order["customer_segment_at_order"] not in SEGMENTS:
            raise ValueError(f"Unsupported order segment: {order_id}")
        if order["sales_channel"] not in SALES_CHANNELS:
            raise ValueError(f"Unsupported sales channel: {order_id}")
        country = order["customer_country_at_order"]
        currency = order["currency_code"]
        if country not in CURRENCY_BY_COUNTRY:
            raise ValueError(f"Unsupported country snapshot: {order_id}")
        if CURRENCY_BY_COUNTRY[country] != currency or currency not in FX_TO_USD:
            raise ValueError(f"Currency does not match country snapshot: {order_id}")
        if Decimal(order["fx_rate_to_usd"]) != FX_TO_USD[currency]:
            raise ValueError(f"Unexpected deterministic FX rate: {order_id}")
        customer = customers_by_id[order["customer_id"]]
        if parse_utc(customer["created_at"], "customers.created_at") > order_ts:
            raise ValueError(f"Order predates customer creation: {order_id}")
        if not items_by_order[order_id]:
            raise ValueError(f"Order has no order items: {order_id}")
        campaign_id = order["campaign_id"]
        if campaign_id is not None:
            campaign = campaigns_by_id[campaign_id]
            starts_at = parse_utc(campaign["starts_at"], "campaign.starts_at")
            ends_at = parse_utc(campaign["ends_at"], "campaign.ends_at")
            if not starts_at <= order_ts < ends_at:
                raise ValueError(f"Order falls outside attributed campaign: {order_id}")
        completed_at = order["completed_at"]
        if order["order_status"] == "completed":
            if completed_at is None:
                raise ValueError(f"Completed order missing completed_at: {order_id}")
            completed_dt = parse_utc(completed_at, "orders.completed_at")
            if not order_ts <= completed_dt <= DATA_LAST_INSTANT:
                raise ValueError(f"Invalid completion timestamp: {order_id}")
        elif completed_at is not None:
            raise ValueError(f"Non-completed order has completed_at: {order_id}")

    for payment in dataset["payments"]:
        reference = payment["payment_reference"]
        status = payment["payment_status"]
        if status not in allowed_payment_statuses:
            raise ValueError(f"Unsupported payment status: {reference}")
        if (
            status == "succeeded"
            and orders_by_id[payment["order_id"]]["order_status"] != "completed"
        ):
            raise ValueError(
                f"Successful payment belongs to non-completed order: {reference}"
            )
        if payment["payment_method"] not in allowed_payment_methods:
            raise ValueError(f"Unsupported payment method: {reference}")
        attempted_at = parse_utc(payment["attempted_at"], "payments.attempted_at")
        order = orders_by_id[payment["order_id"]]
        order_ts = parse_utc(order["order_ts"], "orders.order_ts")
        if not order_ts <= attempted_at <= DATA_LAST_INSTANT:
            raise ValueError(f"Invalid payment attempt timestamp: {reference}")
        processed_value = payment["processed_at"]
        if status == "pending":
            if processed_value is not None:
                raise ValueError(f"Pending payment has processed_at: {reference}")
        else:
            if processed_value is None:
                raise ValueError(f"Processed payment lacks processed_at: {reference}")
            processed_at = parse_utc(processed_value, "payments.processed_at")
            if not attempted_at <= processed_at <= DATA_LAST_INSTANT:
                raise ValueError(f"Invalid payment processing time: {reference}")

    for event in dataset["return_events"]:
        return_id = event["return_id"]
        return_status = event["return_status"]
        refund_status = event["refund_status"]
        if return_status not in allowed_return_statuses:
            raise ValueError(f"Unsupported return status: {return_id}")
        if refund_status not in allowed_refund_statuses:
            raise ValueError(f"Unsupported refund status: {return_id}")
        if refund_status not in refund_lifecycle[return_status]:
            raise ValueError(f"Inconsistent return/refund lifecycle: {return_id}")
        if return_status == "received" and event["quantity_received"] <= 0:
            raise ValueError(f"Received return has no received quantity: {return_id}")
        if return_status != "received" and event["quantity_received"] != 0:
            raise ValueError(f"Unreceived return has received quantity: {return_id}")
        order_item = items_by_id[event["order_item_id"]]
        order = orders_by_id[order_item["order_id"]]
        if order["order_status"] != "completed":
            raise ValueError(f"Return belongs to a non-completed order: {return_id}")
        order_ts = parse_utc(order["order_ts"], "orders.order_ts")
        requested_at = parse_utc(event["requested_at"], "return_events.requested_at")
        if not order_ts <= requested_at <= DATA_LAST_INSTANT:
            raise ValueError(f"Invalid return request time: {return_id}")
        if event["received_at"] is not None:
            received_at = parse_utc(event["received_at"], "return_events.received_at")
            if not requested_at <= received_at <= DATA_LAST_INSTANT:
                raise ValueError(f"Invalid return receipt time: {return_id}")
        if event["refunded_at"] is not None:
            refunded_at = parse_utc(event["refunded_at"], "return_events.refunded_at")
            received_at_value = event["received_at"]
            if received_at_value is None:
                raise ValueError(f"Refund exists without item receipt: {return_id}")
            received_at = parse_utc(received_at_value, "return_events.received_at")
            if not received_at <= refunded_at <= DATA_LAST_INSTANT:
                raise ValueError(f"Invalid refund time: {return_id}")

    return {table: len(rows) for table, rows in dataset.items()}


def summarize_dataset(
    dataset: dict[str, list[dict[str, Any]]], seed: int = DEFAULT_SEED
) -> dict[str, Any]:
    """Build evaluation ground truth from completed order-item records."""
    orders_by_id = {row["order_id"]: row for row in dataset["orders"]}
    items_by_id = {row["order_item_id"]: row for row in dataset["order_items"]}
    product_names = {
        row["product_id"]: row["product_name"] for row in dataset["products"]
    }
    category_names = {
        row["category_id"]: row["category_name"] for row in dataset["categories"]
    }

    gross_by_quarter: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    discounts_by_quarter: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    net_by_quarter: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    cogs_by_quarter: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    segment_net: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(lambda: Decimal("0.00"))
    )
    product_net: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(lambda: Decimal("0.00"))
    )
    category_net: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(lambda: Decimal("0.00"))
    )
    completed_orders: dict[str, set[int]] = defaultdict(set)
    order_cohort_refunds: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    refunds_by_refund_quarter: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    successful_collections_by_quarter: dict[str, Decimal] = defaultdict(
        lambda: Decimal("0.00")
    )

    for item in dataset["order_items"]:
        order = orders_by_id[item["order_id"]]
        if order["order_status"] != "completed":
            continue
        order_ts = datetime.fromisoformat(order["order_ts"])
        quarter = _quarter_key(order_ts)
        fx_rate = Decimal(order["fx_rate_to_usd"])
        gross_local = money(item["quantity"] * item["unit_price"])
        discount_local = item["discount_amount"]
        net_local = money(gross_local - discount_local)
        cogs_local = money(item["quantity"] * item["unit_cost"])
        gross_usd = gross_local * fx_rate
        discount_usd = discount_local * fx_rate
        net_usd = net_local * fx_rate
        cogs_usd = cogs_local * fx_rate
        gross_by_quarter[quarter] += gross_usd
        discounts_by_quarter[quarter] += discount_usd
        net_by_quarter[quarter] += net_usd
        cogs_by_quarter[quarter] += cogs_usd
        segment_net[quarter][order["customer_segment_at_order"]] += net_usd
        product_net[quarter][product_names[item["product_id"]]] += net_usd
        category_net[quarter][category_names[item["category_id_at_order"]]] += net_usd
        completed_orders[quarter].add(order["order_id"])

    for event in dataset["return_events"]:
        if event["refund_status"] != "refunded":
            continue
        item = items_by_id[event["order_item_id"]]
        order = orders_by_id[item["order_id"]]
        fx_rate = Decimal(order["fx_rate_to_usd"])
        refund_usd = event["refund_amount"] * fx_rate
        refund_quarter = _quarter_key(datetime.fromisoformat(event["refunded_at"]))
        order_quarter = _quarter_key(datetime.fromisoformat(order["order_ts"]))
        refunds_by_refund_quarter[refund_quarter] += refund_usd
        order_cohort_refunds[order_quarter] += refund_usd

    for payment in dataset["payments"]:
        if payment["payment_status"] != "succeeded":
            continue
        order = orders_by_id[payment["order_id"]]
        payment_quarter = _quarter_key(datetime.fromisoformat(payment["processed_at"]))
        successful_collections_by_quarter[payment_quarter] += payment[
            "amount"
        ] * Decimal(order["fx_rate_to_usd"])

    def serialize_map(values: dict[str, Decimal]) -> dict[str, str]:
        return {key: str(money(value)) for key, value in sorted(values.items())}

    quarter_keys = sorted(net_by_quarter)
    q2 = net_by_quarter.get("2026-Q2", Decimal("0.00"))
    q3 = net_by_quarter.get("2026-Q3", Decimal("0.00"))
    absolute_change = money(q3 - q2)
    percentage_change = (q3 - q2) / q2 * Decimal("100") if q2 else Decimal("0")

    def top_declines(
        before_values: dict[str, Decimal],
        after_values: dict[str, Decimal],
        limit: int = 5,
    ) -> list[dict[str, str]]:
        keys = set(before_values) | set(after_values)
        rows = []
        for key in keys:
            before = before_values.get(key, Decimal("0.00"))
            after = after_values.get(key, Decimal("0.00"))
            delta = money(after - before)
            if delta < 0:
                rows.append(
                    {
                        "name": key,
                        "q2_2026_usd": str(money(before)),
                        "q3_2026_usd": str(money(after)),
                        "change_usd": str(delta),
                    }
                )
        return sorted(rows, key=lambda row: (Decimal(row["change_usd"]), row["name"]))[
            :limit
        ]

    gross_profit_by_quarter = {
        quarter: net_by_quarter[quarter] - cogs_by_quarter[quarter]
        for quarter in quarter_keys
    }
    net_after_cohort_refunds = {
        quarter: net_by_quarter[quarter]
        - order_cohort_refunds.get(quarter, Decimal("0.00"))
        for quarter in quarter_keys
    }
    return {
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "reporting_currency": "USD",
        "primary_sales_metric": "Net Merchandise Sales (USD)",
        "sales_period_assignment": "orders.order_ts; completed orders only",
        "refund_flow_period_assignment": "return_events.refunded_at; refunded status only",
        "data_cutoff_exclusive": _iso(DATA_CUTOFF_EXCLUSIVE),
        "cohort_refund_as_of": _iso(DATA_CUTOFF_EXCLUSIVE),
        "quarterly_gross_merchandise_sales_usd": {
            q: str(money(gross_by_quarter[q])) for q in quarter_keys
        },
        "quarterly_discounts_usd": {
            q: str(money(discounts_by_quarter[q])) for q in quarter_keys
        },
        "quarterly_net_merchandise_sales_usd": {
            q: str(money(net_by_quarter[q])) for q in quarter_keys
        },
        "quarterly_cost_of_goods_sold_usd": {
            q: str(money(cogs_by_quarter[q])) for q in quarter_keys
        },
        "quarterly_gross_profit_before_returns_usd": {
            q: str(money(gross_profit_by_quarter[q])) for q in quarter_keys
        },
        "quarterly_refunds_issued_usd_by_refund_date": serialize_map(
            refunds_by_refund_quarter
        ),
        "quarterly_net_sales_after_cohort_refunds_as_of_cutoff_usd": {
            q: str(money(net_after_cohort_refunds[q])) for q in quarter_keys
        },
        "quarterly_successful_payment_collections_usd_by_processed_date": serialize_map(
            successful_collections_by_quarter
        ),
        "quarterly_completed_order_counts": {
            q: len(completed_orders[q]) for q in quarter_keys
        },
        "quarterly_net_sales_by_segment_usd": {
            q: serialize_map(segment_net[q]) for q in quarter_keys
        },
        "quarterly_net_sales_by_category_usd": {
            q: serialize_map(category_net[q]) for q in quarter_keys
        },
        "quarterly_net_sales_by_product_usd": {
            q: serialize_map(product_net[q]) for q in quarter_keys
        },
        "q2_vs_q3_2026": {
            "q2_2026_net_merchandise_sales_usd": str(money(q2)),
            "q3_2026_net_merchandise_sales_usd": str(money(q3)),
            "absolute_change_usd": str(absolute_change),
            "percentage_change": str(
                percentage_change.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            ),
            "largest_segment_declines": top_declines(
                segment_net["2026-Q2"], segment_net["2026-Q3"]
            ),
            "largest_product_declines": top_declines(
                product_net["2026-Q2"], product_net["2026-Q3"]
            ),
            "largest_category_declines": top_declines(
                category_net["2026-Q2"], category_net["2026-Q3"]
            ),
        },
        "record_counts": {table: len(rows) for table, rows in dataset.items()},
    }


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def write_dataset(
    dataset: dict[str, list[dict[str, Any]]],
    output_dir: Path,
    seed: int = DEFAULT_SEED,
    force: bool = False,
) -> dict[str, Any]:
    """Write deterministic CSVs and ground-truth JSON to a local directory."""
    validate_dataset(dataset)
    output_dir = Path(output_dir)
    known_files = [f"{table}.csv" for table in TABLE_COLUMNS] + [
        "ground_truth.json",
        "manifest.json",
    ]
    if output_dir.exists() and any(output_dir.iterdir()) and not force:
        raise FileExistsError(
            f"Output directory is not empty: {output_dir}. Choose a new directory or pass --force to replace generated files."
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    for table, columns in TABLE_COLUMNS.items():
        path = output_dir / f"{table}.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=columns, extrasaction="raise", lineterminator="\n"
            )
            writer.writeheader()
            for row in dataset[table]:
                writer.writerow(
                    {column: _csv_value(row.get(column)) for column in columns}
                )
    ground_truth = summarize_dataset(dataset, seed=seed)
    (output_dir / "ground_truth.json").write_text(
        json.dumps(ground_truth, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    manifest = {
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "files": known_files,
        "record_counts": {table: len(rows) for table, rows in dataset.items()},
        "data_cutoff_exclusive": _iso(DATA_CUTOFF_EXCLUSIVE),
        "notes": [
            "Synthetic business data only; not representative of a real company.",
            "Ground-truth data is for evaluation and must not be supplied to the model "
            "during benchmark questions.",
            "Q4 2026 records cover October 1 through November 25, 2026 "
            "(exclusive end November 26 UTC).",
        ],
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "output_dir": str(output_dir),
        "record_counts": manifest["record_counts"],
        "ground_truth": ground_truth,
    }

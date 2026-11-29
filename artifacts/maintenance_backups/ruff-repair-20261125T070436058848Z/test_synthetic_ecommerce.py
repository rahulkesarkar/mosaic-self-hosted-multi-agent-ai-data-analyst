"""Tests for deterministic synthetic e-commerce data and business invariants."""

from __future__ import annotations

import copy
import csv
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from multi_agent_ai_data_analyst.data_generation import (
    DATA_CUTOFF_EXCLUSIVE,
    DATA_LAST_INSTANT,
    DEFAULT_SEED,
    build_dataset,
    summarize_dataset,
    validate_dataset,
    write_dataset,
)


@pytest.fixture(scope="module")
def dataset():
    return build_dataset(DEFAULT_SEED)


def test_generator_is_deterministic():
    first = build_dataset(DEFAULT_SEED)
    second = build_dataset(DEFAULT_SEED)
    assert first == second


def test_all_tables_and_expected_relationships_exist(dataset):
    counts = validate_dataset(dataset)
    assert set(counts) == {
        "customers",
        "categories",
        "products",
        "marketing_campaigns",
        "orders",
        "order_items",
        "payments",
        "return_events",
    }
    assert all(count > 0 for count in counts.values())


def test_completed_orders_have_completion_timestamp_and_successful_payment(dataset):
    successful_order_ids = {
        row["order_id"]
        for row in dataset["payments"]
        if row["payment_status"] == "succeeded"
    }
    for order in dataset["orders"]:
        if order["order_status"] == "completed":
            assert order["completed_at"] is not None
            assert order["order_id"] in successful_order_ids
            assert order["completed_at"] >= order["order_ts"]
        else:
            assert order["completed_at"] is None
    for payment in dataset["payments"]:
        if payment["processed_at"] is not None:
            assert payment["processed_at"] >= payment["attempted_at"]


def test_financial_and_return_invariants(dataset):
    items = {row["order_item_id"]: row for row in dataset["order_items"]}
    received = {}
    refunded = {}
    for event in dataset["return_events"]:
        item_id = event["order_item_id"]
        received[item_id] = received.get(item_id, 0) + event["quantity_received"]
        if event["refund_status"] == "refunded":
            item_id = event["order_item_id"]
            refunded[item_id] = (
                refunded.get(item_id, Decimal("0.00")) + event["refund_amount"]
            )
    for item_id, quantity in received.items():
        assert quantity <= items[item_id]["quantity"]
    for item_id, amount in refunded.items():
        item = items[item_id]
        maximum = item["unit_price"] * item["quantity"] - item["discount_amount"]
        assert amount <= maximum


def test_event_timestamps_respect_exclusive_data_cutoff(dataset):
    cutoff = DATA_CUTOFF_EXCLUSIVE
    last_instant = DATA_LAST_INSTANT
    for row in dataset["orders"]:
        assert datetime.fromisoformat(row["order_ts"]) < cutoff
        if row["completed_at"] is not None:
            assert datetime.fromisoformat(row["completed_at"]) <= last_instant
    for row in dataset["payments"]:
        assert datetime.fromisoformat(row["attempted_at"]) <= last_instant
        if row["processed_at"] is not None:
            assert datetime.fromisoformat(row["processed_at"]) <= last_instant
    for row in dataset["return_events"]:
        assert datetime.fromisoformat(row["requested_at"]) <= last_instant
        if row["received_at"] is not None:
            assert datetime.fromisoformat(row["received_at"]) <= last_instant
        if row["refunded_at"] is not None:
            assert datetime.fromisoformat(row["refunded_at"]) <= last_instant


def test_validator_rejects_event_at_exclusive_cutoff(dataset):
    invalid = copy.deepcopy(dataset)
    invalid["payments"][0]["attempted_at"] = DATA_CUTOFF_EXCLUSIVE.isoformat()
    with pytest.raises(ValueError, match="Invalid payment attempt timestamp"):
        validate_dataset(invalid)


def test_validator_rejects_inconsistent_return_refund_lifecycle(dataset):
    invalid = copy.deepcopy(dataset)
    requested_event = next(
        event
        for event in invalid["return_events"]
        if event["return_status"] == "requested"
    )
    requested_event["refund_status"] = "pending"
    with pytest.raises(ValueError, match="Inconsistent return/refund lifecycle"):
        validate_dataset(invalid)


def test_q3_2026_sales_decline_is_present_and_measurable(dataset):
    summary = summarize_dataset(dataset)
    comparison = summary["q2_vs_q3_2026"]
    q2 = Decimal(comparison["q2_2026_net_merchandise_sales_usd"])
    q3 = Decimal(comparison["q3_2026_net_merchandise_sales_usd"])
    assert q2 > 0
    assert q3 > 0
    assert q3 < q2
    assert Decimal(comparison["percentage_change"]) < 0
    assert comparison["largest_segment_declines"]
    assert comparison["largest_product_declines"]
    gross = summary["quarterly_gross_merchandise_sales_usd"]["2026-Q2"]
    net = summary["quarterly_net_merchandise_sales_usd"]["2026-Q2"]
    assert gross >= net
    assert Decimal(summary["quarterly_cost_of_goods_sold_usd"]["2026-Q2"]) > 0
    assert Decimal(summary["quarterly_gross_profit_before_returns_usd"]["2026-Q2"]) > 0


def test_csv_export_and_ground_truth_are_reproducible(tmp_path: Path):
    data = build_dataset(DEFAULT_SEED)
    output = tmp_path / "seed_data"
    result = write_dataset(data, output, seed=DEFAULT_SEED)
    assert (output / "customers.csv").is_file()
    assert (output / "ground_truth.json").is_file()
    with (output / "orders.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(data["orders"])
    ground_truth = json.loads(
        (output / "ground_truth.json").read_text(encoding="utf-8")
    )
    assert ground_truth["seed"] == DEFAULT_SEED
    assert ground_truth["data_cutoff_exclusive"] == DATA_CUTOFF_EXCLUSIVE.isoformat()
    assert result["record_counts"] == validate_dataset(data)
    second_output = tmp_path / "seed_data_second"
    write_dataset(build_dataset(DEFAULT_SEED), second_output, seed=DEFAULT_SEED)
    for filename in sorted(path.name for path in output.iterdir()):
        assert (output / filename).read_bytes() == (
            second_output / filename
        ).read_bytes()
    with (output / "return_events.csv").open(encoding="utf-8", newline="") as handle:
        return_reader = csv.DictReader(handle)
        assert "received_at" in (return_reader.fieldnames or [])


def test_export_refuses_to_overwrite_nonempty_directory(tmp_path: Path):
    data = build_dataset(DEFAULT_SEED)
    output = tmp_path / "existing"
    output.mkdir()
    sentinel = output / "keep.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_dataset(data, output, seed=DEFAULT_SEED)
    assert sentinel.read_text(encoding="utf-8") == "preserve"


def test_currency_conversion_configuration_is_explicit(dataset):
    fx_by_currency = {}
    for order in dataset["orders"]:
        currency = order["currency_code"]
        rate = Decimal(order["fx_rate_to_usd"])
        if currency in fx_by_currency:
            assert fx_by_currency[currency] == rate
        else:
            fx_by_currency[currency] = rate
        if currency == "USD":
            assert rate == Decimal("1.00000000")


def test_force_export_preserves_unrelated_files(tmp_path: Path):
    data = build_dataset(DEFAULT_SEED)
    output = tmp_path / "seed_data"
    output.mkdir()
    sentinel = output / "do_not_delete.txt"
    sentinel.write_text("keep", encoding="utf-8")
    write_dataset(data, output, seed=DEFAULT_SEED, force=True)
    assert sentinel.read_text(encoding="utf-8") == "keep"
    assert (output / "orders.csv").is_file()

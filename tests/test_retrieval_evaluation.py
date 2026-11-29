"""Unit tests for document-level retrieval evaluation metrics."""

from dataclasses import dataclass

import pytest

from multi_agent_ai_data_analyst.knowledge.evaluation import (
    RetrievalCase,
    score_case,
    unique_sources,
)


@dataclass(frozen=True)
class FakeHit:
    source_key: str


def test_duplicate_chunks_count_as_one_source_document():
    hits = (
        FakeHit("business.orders"),
        FakeHit("business.orders"),
        FakeHit("business.customers"),
        FakeHit("docs/data-model.md"),
    )

    assert unique_sources(hits) == (
        "business.orders",
        "business.customers",
        "docs/data-model.md",
    )


def test_recall_precision_and_reciprocal_rank():
    case = RetrievalCase(
        "orders",
        "How are orders stored?",
        ("business.orders", "business.order_items"),
    )

    result = score_case(
        case,
        (
            "business.customers",
            "business.orders",
            "business.order_items",
        ),
        k=3,
    )

    assert result.recall_at_k == 1.0
    assert result.precision_at_k == pytest.approx(2 / 3)
    assert result.reciprocal_rank_at_k == 0.5


def test_metrics_when_no_relevant_source_is_retrieved():
    case = RetrievalCase(
        "orders",
        "How are orders stored?",
        ("business.orders",),
    )

    result = score_case(
        case,
        ("business.customers", "business.products"),
        k=3,
    )

    assert result.recall_at_k == 0.0
    assert result.precision_at_k == 0.0
    assert result.reciprocal_rank_at_k == 0.0


def test_duplicate_source_keys_do_not_inflate_precision():
    case = RetrievalCase(
        "orders",
        "How are orders stored?",
        ("business.orders",),
    )

    result = score_case(
        case,
        (
            "business.orders",
            "business.orders",
            "business.customers",
        ),
        k=3,
    )

    assert result.recall_at_k == 1.0
    assert result.precision_at_k == pytest.approx(1 / 3)
    assert result.reciprocal_rank_at_k == 1.0


def test_invalid_evaluation_input_is_rejected():
    case = RetrievalCase("empty", "Question?", ())

    with pytest.raises(ValueError):
        score_case(case, (), k=3)

    with pytest.raises(ValueError):
        score_case(
            RetrievalCase("valid", "Question?", ("business.orders",)),
            (),
            k=0,
        )

"""Transparent document-level retrieval evaluation metrics."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Protocol


class Searcher(Protocol):
    def search(self, query: str, top_k: int = 5) -> Sequence[object]: ...


@dataclass(frozen=True, slots=True)
class RetrievalCase:
    case_id: str
    query: str
    relevant_sources: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CaseScore:
    case_id: str
    expected_sources: tuple[str, ...]
    retrieved_sources: tuple[str, ...]
    recall_at_k: float
    precision_at_k: float
    reciprocal_rank_at_k: float


@dataclass(frozen=True, slots=True)
class EvaluationSummary:
    k: int
    case_count: int
    recall_at_k: float
    precision_at_k: float
    mrr_at_k: float
    cases: tuple[CaseScore, ...]


# First manually labeled schema-focused benchmark.
# These labels describe which source documents should support each question.
SCHEMA_RETRIEVAL_CASES = (
    RetrievalCase(
        "customer_segments",
        "How are customer accounts segmented for business analysis?",
        ("business.customers",),
    ),
    RetrievalCase(
        "order_lifecycle",
        "Which fields describe when purchases were placed, completed, "
        "and their current status?",
        ("business.orders",),
    ),
    RetrievalCase(
        "order_items",
        "How do we connect an individual purchased item to its product "
        "and the order it belongs to?",
        ("business.order_items", "business.products"),
    ),
    RetrievalCase(
        "payments",
        "Where are payment methods, transaction amounts, and payment "
        "statuses recorded?",
        ("business.payments",),
    ),
    RetrievalCase(
        "returns",
        "How is a merchandise return tracked from receipt until the "
        "customer receives a refund?",
        ("business.return_events",),
    ),
    RetrievalCase(
        "product_catalog",
        "Where are product names, descriptions, and prices maintained?",
        ("business.products",),
    ),
    RetrievalCase(
        "product_categories",
        "How is each merchandise item associated with its category?",
        ("business.products", "business.categories"),
    ),
    RetrievalCase(
        "marketing",
        "Which records describe marketing campaigns and their channels?",
        ("business.marketing_campaigns",),
    ),
    RetrievalCase(
        "categories",
        "What is the merchandise category taxonomy?",
        ("business.categories",),
    ),
    RetrievalCase(
        "logical_model",
        "What are the principal business entities and relationships "
        "in the ecommerce data model?",
        ("docs/data-model.md",),
    ),
)


def unique_sources(hits: Sequence[object]) -> tuple[str, ...]:
    """Keep the first rank for each source document, discarding duplicate chunks."""

    result: list[str] = []
    seen: set[str] = set()

    for hit in hits:
        source = getattr(hit, "source_key", None)

        if not isinstance(source, str) or not source:
            raise ValueError("Every retrieval hit must have a source_key.")

        if source not in seen:
            seen.add(source)
            result.append(source)

    return tuple(result)


def score_case(
    case: RetrievalCase,
    ranked_sources: Sequence[str],
    k: int = 3,
) -> CaseScore:
    if k < 1:
        raise ValueError("Evaluation k must be positive.")

    expected = set(case.relevant_sources)

    if not expected:
        raise ValueError("A retrieval case needs relevant source labels.")

    ranked_unique = tuple(dict.fromkeys(ranked_sources))
    retrieved = ranked_unique[:k]

    matches = [
        (rank, source)
        for rank, source in enumerate(retrieved, start=1)
        if source in expected
    ]

    recall = len(matches) / len(expected)
    precision = len(matches) / k
    reciprocal_rank = 1.0 / matches[0][0] if matches else 0.0

    return CaseScore(
        case_id=case.case_id,
        expected_sources=tuple(sorted(expected)),
        retrieved_sources=retrieved,
        recall_at_k=recall,
        precision_at_k=precision,
        reciprocal_rank_at_k=reciprocal_rank,
    )


def evaluate_retrieval(
    searcher: Searcher,
    cases: Sequence[RetrievalCase] = SCHEMA_RETRIEVAL_CASES,
    k: int = 3,
    candidate_chunks: int = 12,
) -> EvaluationSummary:
    if not cases:
        raise ValueError("At least one evaluation case is required.")

    if candidate_chunks < k or candidate_chunks > 20:
        raise ValueError("candidate_chunks must be between k and 20.")

    scores = []

    for case in cases:
        hits = searcher.search(
            case.query,
            top_k=candidate_chunks,
        )

        # Multiple chunks from one source count as one retrieved document.
        ranked_sources = unique_sources(hits)

        scores.append(score_case(case, ranked_sources, k=k))

    return EvaluationSummary(
        k=k,
        case_count=len(scores),
        recall_at_k=fmean(item.recall_at_k for item in scores),
        precision_at_k=fmean(item.precision_at_k for item in scores),
        mrr_at_k=fmean(item.reciprocal_rank_at_k for item in scores),
        cases=tuple(scores),
    )

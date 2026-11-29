# 0010 — Schema retrieval evaluation baseline

- Status: Accepted
- Date: 2026-11-25

## Decision

A manually labeled, schema-focused retrieval set establishes the first
measurement baseline for the knowledge store.

Ten representative questions map to relevant live table documents or the
logical data-model document. These labels are initial engineering judgments
based on the source corpus and should be reviewed as the corpus expands.

## Metrics

Evaluation deduplicates retrieved chunks by source document, preserving the
rank of the first occurrence. This prevents a document with many similar
chunks from occupying multiple document-level result positions.

The baseline reports macro-averaged Recall@3, Precision@3 and MRR@3.

- Recall@3 measures the fraction of labeled relevant documents retrieved.
- Precision@3 measures the fraction of the three ranked positions that are
  relevant.
- MRR@3 measures the reciprocal rank of the first relevant document.

The evaluator retrieves up to 12 chunks, deduplicates by source, and scores
the first three distinct source documents.

## Scope and limitations

This benchmark measures schema-reference retrieval only. It does not measure
business KPI retrieval, SQL generation, execution correctness, explanation
quality, or end-to-end task success.

No acceptance threshold is imposed before observing the baseline. The labels
and queries must evolve as curated business definitions and approved SQL
examples are added.

## Reproducibility

Reports record the Ollama model name and digest, embedding dimensions,
evaluation cutoff, labels, retrieved source keys and per-case metrics.

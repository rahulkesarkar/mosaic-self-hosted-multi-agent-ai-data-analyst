# 0009 — Local, reproducible knowledge ingestion

- Status: Accepted
- Date: 2026-11-25

## Source corpus

The initial corpus contains live PostgreSQL metadata for each table in the
business schema and the version-controlled logical data model in
`docs/data-model.md`.

Table documents include columns, data types, nullability, comments,
primary keys, foreign keys, unique constraints and check constraints.
Metadata is read through the least-privilege analytics_reader connection.

Business KPI definitions and approved SQL examples are deliberately not
inferred from names or column types. They will be curated and evaluated
as separate knowledge sources.

## Chunking

The initial deterministic character-window algorithm uses a maximum
chunk size of 1,600 characters and 160 characters of overlap. Its version
is stored with each chunk. Document and chunk SHA-256 hashes provide
content identity and support reproducible re-indexing.

## Embeddings

Embeddings are generated locally through Ollama using
`nomic-embed-text:v1.5`. Stored document text uses the `search_document:`
task prefix; queries use `search_query:`. The model digest and dimension
are recorded for every chunk.

Remote embedding services are not permitted by the client configuration.

## Identity and writes

Source metadata is discovered with analytics_reader. Only the dedicated
knowledge_ingester identity writes knowledge.documents and
knowledge.chunks. The ingestion role has no access to the business schema.

A full changed-document batch is written in one transaction. Existing
documents with identical content hashes, chunk hashes, chunking version,
model identity and model digest are skipped. Unrelated documents are never
deleted automatically.

## Retrieval baseline

The initial retrieval strategy is exact cosine-distance search using the
pgvector `<=>` operator. No approximate index is created until corpus size
and latency measurements justify one.

## Verification

Unit tests cover deterministic chunking, dimension validation, finite
vectors, model digest lookup, local-only API configuration and the
document/query task prefixes.

The ingestion run verifies writer and reader privileges, stored document
and chunk counts, and a real query-embedding similarity search.

## Limitations

Schema documentation does not replace a curated business glossary.
Semantic retrieval quality has not yet been benchmarked; the first search
is a smoke test, not a Recall@K or Precision@K measurement.

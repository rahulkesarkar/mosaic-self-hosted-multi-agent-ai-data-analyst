# 0008 — PostgreSQL and pgvector knowledge store

- Status: Accepted
- Date: 2026-11-25

## Architecture

The existing knowledge schema is owned by analyst_admin. Two tables,
documents and chunks, store canonical sources, provenance, hashes,
metadata, deterministic chunks and 768-dimensional pgvector embeddings.

The embedding model is nomic-embed-text:v1.5. Its document-task prefix
is recorded with every chunk. The model digest is also stored to make
re-indexing and model changes auditable.

## Identity and permissions

analyst_admin is used only for the one-time migration.

knowledge_ingester is a separate LOGIN role with no superuser, role
creation, database creation, replication, bypass-RLS, inheritance, or
schema CREATE privileges. It can SELECT, INSERT, UPDATE and DELETE only
the two knowledge tables. It has no USAGE on the business schema.

analytics_reader remains the application analysis identity. It can
SELECT the knowledge tables and use the vector type and distance
operators. It cannot insert, update, delete, truncate, or create objects.

The ingestion password is generated locally and stored in the private
.env file. The original .env is backed up outside the Git repository.

## Retrieval and indexing

The initial search strategy is exact cosine-distance retrieval. No HNSW
or IVFFlat index is created until measured corpus size and latency justify
approximate search.

## Migration policy

Future knowledge-table migrations must explicitly grant SELECT to
analytics_reader and the required knowledge-table write privileges to
knowledge_ingester. No default privileges or broad extension grants
are created.

## Verification

The migration verifies schema ownership, role attributes, effective
privileges, vector type access and the cosine-distance operator. It
performs a temporary document/chunk write probe inside a rolled-back
savepoint to prove writer access without retaining test data.

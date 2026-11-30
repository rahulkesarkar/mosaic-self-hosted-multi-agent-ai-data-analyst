# Database Foundation

This directory contains the PostgreSQL business schema, deterministic synthetic-data fixture, CSV seed loader, local database scripts, and database validation instructions.

## Current verified instance

The project’s local PostgreSQL 18 / pgvector environment has been provisioned and exercised by the live application.

- Database: analyst_db.
- PostgreSQL image: pgvector/pgvector:0.8.7-pg18-bookworm.
- Business schema: eight tables covering customers, categories, products, campaigns, orders, order items, payments, and return events.
- Synthetic dataset: seed 20261125; 12,334 rows across eight business entities, including 2,618 orders and 2,429 completed orders.
- Application access: dedicated analytics_reader role with restricted SELECT privileges.
- Live read-only SQL, unsafe-query rejection, and SQL provenance were validated against PostgreSQL.
- The public all-status monthly workflow reconciled 2,618 order rows using the local PostgreSQL service.

These facts describe the validated project instance. A fresh machine must execute the bootstrap sequence below; the presence of seed files does not mean its database is already provisioned.

## Fresh local bootstrap

Prerequisites: Apple Silicon macOS, Homebrew, Python 3.12, uv, Docker CLI/Compose, Colima, and a working Ollama service.

Install the local container tools if missing:

\`\`\`bash
bash scripts/install_local_container_tools.sh
\`\`\`

Synchronize the Python environment and create private database credentials:

\`\`\`bash
uv sync
uv run python scripts/create_local_env.py
\`\`\`

The environment script creates .env with mode 0600, generates distinct bootstrap and reader passwords, does not print secrets, and refuses to overwrite an existing .env.

Start PostgreSQL, apply the initial DDL, load the committed synthetic CSV files, create the restricted reader role, and run the negative permission tests:

\`\`\`bash
bash scripts/start_database.sh
bash scripts/apply_database_schema.sh
bash scripts/load_synthetic_seed.sh
bash scripts/create_analytics_reader.sh
bash scripts/test_analytics_reader_permissions.sh
\`\`\`

The schema wrapper refuses to apply initial DDL when business tables already exist. The seed loader is transactional and does not truncate or delete existing data; duplicate keys cause it to fail. Do not use docker compose down -v as routine troubleshooting because it deletes the persistent database volume.

The committed reference CSV fixture is in artifacts/seed_data/. To generate a new fixture, use a new empty output directory or consciously use the generator's force behavior; do not overwrite unrelated files.

## Local models

With Ollama installed and running:

\`\`\`bash
ollama pull qwen3.5:2b-q4_K_M
ollama pull nomic-embed-text:v1.5
\`\`\`

The Qwen model is used for local reasoning and SQL generation. The Nomic model produces the 768-dimensional embeddings used by the knowledge retrieval implementation.

## Knowledge-index bootstrap boundary

The validated deployed database contains a populated knowledge index. The repository includes scripts/ingest_knowledge.py, but it expects a pre-provisioned knowledge_ingester login, the KNOWLEDGE_INGESTER_PASSWORD secret, and the knowledge.documents and knowledge.chunks tables with the expected grants. The general analytics-reader bootstrap script does not create these objects, and the current clean-install scripts do not yet automate the complete knowledge-index bootstrap.

Do not substitute the analytics_reader password or use the application reader role for ingestion. Until the dedicated ingestion role/table bootstrap is added and tested, a fresh database setup should be described as business-schema and seed provisioning, not a complete one-command recreation of the deployed RAG index.

## Integrity and permissions

After loading the fixture, run:

\`\`\`bash
bash scripts/verify_seed_integrity.sh
bash scripts/test_analytics_reader_permissions.sh
\`\`\`

The integrity validator checks order-item presence, successful-payment coverage for completed orders, payment chronology and state, return quantities and refunds, campaign attribution, customer chronology, and the exclusive event-time cutoff. It also prints loaded row counts and Q2/Q3 reporting summaries.

The reader permission test checks successful SELECT access and verifies that INSERT, UPDATE, DELETE, TRUNCATE, DDL, temporary-table creation, and role escalation are denied even when the session-level default read-only setting is overridden. Database grants and ownership are the authorization boundary; session defaults are defense in depth.

## PostgreSQL 18 persistence detail

PostgreSQL 18 images use PGDATA under /var/lib/postgresql/18/docker and declare /var/lib/postgresql as the volume. The Compose file mounts the named volume at /var/lib/postgresql. Do not replace this with the older /var/lib/postgresql/data mount used by earlier image versions.

## Validation boundary

The local project instance has exercised schema provisioning, seed loading, restricted database access, live MCP query execution, and end-to-end Qwen/LangGraph/PostgreSQL workflows. The reference data is synthetic, and the measured results are not real-company statistics.

For a new machine, repeat the bootstrap commands and retain the actual command output. Full clean-room recreation of the pgvector knowledge index remains a documented setup gap until the dedicated ingestion role and table bootstrap is automated and validated.
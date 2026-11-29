# Database Foundation — Implementation Plan and Evidence

**Status:** Local PostgreSQL 18/pgvector integration, live MCP verification and real-Qwen SQL acceptance exercised on 2026-11-26. The preparation-workspace details below are historical; subsequent local validation is recorded in the addendum.

## Components prepared

1. `database/sql/001_create_business_schema.sql` — creates logical schemas, enables pgvector, creates the eight business tables, constraints, comments and initial query indexes.
2. `src/multi_agent_ai_data_analyst/data_generation/synthetic_ecommerce.py` — deterministic generator and in-memory integrity checks using the Python standard library.
3. `scripts/generate_synthetic_data.py` — CLI for CSV and ground-truth generation.
4. `database/seed/load_seed.psql` — non-destructive CSV loader with identity-sequence advancement.
5. `compose.yaml` — PostgreSQL 18/pgvector container with an ARM64 platform and PostgreSQL 18-correct persistent volume mount.
6. `scripts/create_local_env.py` — creates a private `.env` with separate generated bootstrap and reader passwords, without printing either secret and without overwriting an existing `.env`.
7. `database/sql/002_create_analytics_reader.psql` — creates a fresh least-privilege reader role, refuses to reuse an existing unverified role, disables BYPASSRLS, and applies read-only-oriented defaults and SELECT grants.
8. `scripts/create_analytics_reader.sh` — applies the role script without placing credentials on the shell command line; detects Homebrew `libpq` when needed.
9. `scripts/start_database.sh` — validates Compose configuration, starts only the database service, and waits for readiness without deleting persistent volumes.
10. `scripts/apply_database_schema.sh` — checks that the business schema is empty before applying initial DDL; refuses to reapply it to a populated schema.
11. `scripts/load_synthetic_seed.sh` — verifies all seed CSVs exist and invokes the transactional `psql` loader.
12. `scripts/test_analytics_reader_permissions.sh` — verifies approved SELECT access and negative DML/DDL/temp-table/role-escalation permissions after overriding the role's default read-only setting.
13. `scripts/install_local_container_tools.sh` — installs only missing Homebrew Colima, Docker CLI, Compose plugin and libpq tools; it does not start the VM or database.
14. `database/sql/003_verify_seed_integrity.sql` and `scripts/verify_seed_integrity.sh` — read-only post-load cross-row integrity checks and Q2/Q3 reporting summaries.
15. `tests/` — tests deterministic data, relationships, transaction/financial/return invariants, controlled Q2/Q3 ground truth, schema/CSV/loader column alignment, environment-file permissions and no-overwrite behavior, least-privilege role configuration, and safe database scripts.

## Synthetic scenario

The generator covers Q1 2025 through November 25, 2026. Q2 and Q3 2026 contain an intentional demand contraction, particularly in the small-business and enterprise segments. The actual net-merchandise-sales totals and largest product/segment changes are computed from generated rows and written to `ground_truth.json`.

The ground-truth file is for evaluator use only. It must not be supplied to the model during benchmark questions. The reference seed run creates 700 customers, 6 categories, 36 products, 8 campaigns, 2,618 orders, 5,670 order items, 2,857 payment records and 439 return records. These are synthetic fixture counts, not business statistics.

In the reference seed run, Q2 2026 Net Merchandise Sales are USD 2,032,623.76 and Q3 2026 Net Merchandise Sales are USD 1,105,289.11, a designed decrease of USD 927,334.65 (45.6225%). The largest synthetic segment decline is enterprise (USD 773,197.12); the largest category decline is Electronics (USD 761,250.72). These figures are ground truth for testing that the system discovers the known scenario; they are not measured model accuracy or real company performance.

## Important PostgreSQL 18 persistence detail

The official PostgreSQL 18 image changed its `PGDATA` layout to `/var/lib/postgresql/18/docker` and its declared volume to `/var/lib/postgresql`. The Compose file mounts the named volume at `/var/lib/postgresql`. This avoids copying the old pre-18 `/var/lib/postgresql/data` example into a PostgreSQL 18 deployment.

## Preparation-workspace validation

The database-foundation unit and static-contract suite passed **31 tests under Python 3.13.5** in the preparation workspace. Python bytecode compilation passed; all seven shell scripts passed `bash -n`; the Compose YAML parsed and the selected ARM64 image, loopback-only port and PostgreSQL 18 volume mount were structurally verified. The seed generator produced the documented record counts and ground-truth output for seed `20261125`. Event timestamps are bounded by the half-open data cutoff `2026-11-26T00:00:00+00:00`; no payment or return event is generated at or after that boundary.

The target Mac uses Python 3.12.16. The included `scripts/verify_database_foundation.sh` runs Ruff formatting, linting, formatting verification and the full test suite under the project interpreter before database provisioning. Ruff was not executed in the preparation workspace because the Ruff binary was unavailable there; the user's pinned Ruff 0.17.6 is invoked by that verification script.

## Validation boundary

The generator and Python tests can be validated without a database. The SQL DDL, Compose service startup, extension installation, COPY loading, role permissions, and PostgreSQL integration are **not** marked passed until executed against the actual local PostgreSQL 18/pgvector container.

## Local acceptance sequence

1. Confirm the existing local environment and available memory/disk.
2. Install only missing local container tools and the `psql` client.
3. Generate `.env` only if it does not already exist.
4. Start Colima with conservative resources using the prepared start script.
5. Pull and inspect the selected ARM64 image; record its digest.
6. Start PostgreSQL and verify health, version and architecture.
7. Apply the schema SQL using the guarded wrapper.
8. Verify extension and table definitions from PostgreSQL catalogs.
9. Generate deterministic seed CSV files and evaluator-only ground truth.
10. Load the seed into the empty schema.
11. Run SQL-level integrity and metric reconciliation queries.
12. Create the restricted reader role using the separate password stored in `.env`.
13. Run the read-only post-load integrity validator and reconcile its Q2/Q3 sales summaries with evaluator-only ground truth.
14. Run negative permission tests (INSERT/UPDATE/DELETE/TRUNCATE/DDL/temp-table creation/role escalation must fail) before the application connects.

## Live local validation update — 2026-11-26

The earlier preparation-workspace validation notes are historical. The database foundation was subsequently exercised against the local PostgreSQL 18 and pgvector container.

### Verified local evidence

- PostgreSQL container was running and accepting connections.
- The business schema and deterministic synthetic ecommerce dataset were available to the application.
- The reference dataset contains 12,334 rows across eight business entities, including 2,618 orders.
- Live MCP read-only SQL returned an actual database count of 2,618 orders.
- Unsafe SQL was rejected, and database state remained unchanged.
- The live sales-analysis tool passed four reconciliation checks.
- Real local Qwen, LangGraph, MCP stdio and PostgreSQL acceptance returned 2,618 from an aggregate COUNT(*) query.
- SQL provenance validation, independent Verification Agent approval and deterministic evidence checks passed.
- The full automated regression suite passed 155 tests on November 26, 2026.

### Infrastructure and limitations

The Compose service binds PostgreSQL to 127.0.0.1:54329, uses a named persistent volume and includes a PostgreSQL readiness health check. Database startup, schema application and seed loading are separate operations. Schema application uses guarded scripts.

This evidence confirms the local integration used by the project. It does not establish that a fresh installation has been independently validated on every machine. The dataset is synthetic; query results do not independently establish source-table completeness or individual-record validity.

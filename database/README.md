# Database Foundation

This directory contains the initial PostgreSQL business schema, deterministic synthetic-data generator, CSV seed loader and local database instructions.

## Status

- Logical model: selected in `docs/data-model.md` (version 0.4).
- Initial business DDL: prepared and statically contract-tested; not yet executed against PostgreSQL.
- Seed generator: implemented with Python standard-library components and tested.
- CSV loader: prepared; not yet executed against PostgreSQL.
- Database roles: bootstrap script prepared; actual grants and negative permission tests remain pending.
- Post-load SQL integrity checks: prepared in `database/sql/003_verify_seed_integrity.sql`; execution against PostgreSQL remains pending.
- pgvector: extension is requested by the schema bootstrap; extension creation and version remain to be verified on the local server.
- Alembic migrations: not yet implemented. The initial SQL bootstrap is the first database provisioning artifact, not a substitute for later versioned migrations.

## Generate the synthetic data

From the repository root:

```bash
uv run python scripts/generate_synthetic_data.py --seed 20261125
```

Output is written to `artifacts/seed_data/` and is ignored by Git. The generator validates primary keys, foreign keys, transaction chronology, financial limits, payment/return invariants and the controlled Q2/Q3 analytical scenario before writing output.

The default seed is `20261125`. The output directory must be empty or absent. The generator refuses to overwrite a non-empty directory unless `--force` is explicitly supplied. When `--force` is used, only its known generated CSV and JSON filenames are replaced; unrelated files are preserved.

`ground_truth.json` is for evaluator use only. **Never include it in model prompts or expose it to the agents during benchmark questions.** The CSV files contain synthetic business facts; the ground-truth file contains expected evaluation outcomes.

## Local database startup

Install the local container tools (Docker CLI, Compose plugin, Colima and the PostgreSQL client) if they are absent:

```bash
bash scripts/install_local_container_tools.sh
```

The script installs only missing Homebrew formulae and configures the Docker Compose CLI plugin under `~/.docker/cli-plugins`. It does not start a VM or container and does not edit `.zshrc` or another shell startup file.

1. Create private local credentials once:

   ```bash
   uv run python scripts/create_local_env.py
   ```

   The script generates distinct bootstrap and reader passwords, creates `.env` with file permissions `0600`, never prints the secrets, and refuses to overwrite an existing `.env`.

2. Start the PostgreSQL/pgvector container:

   ```bash
   bash scripts/start_database.sh
   ```

   The script starts Colima with two CPUs, 2 GiB memory and a 30 GiB virtual disk if Docker is not reachable, validates Compose configuration, starts only the `db` service and waits up to 60 seconds for PostgreSQL readiness. It never deletes the persistent volume.

The service binds to `127.0.0.1:54329`; it is not published on all network interfaces. PostgreSQL is configured with `shared_buffers=128MB`, `work_mem=4MB`, `maintenance_work_mem=64MB`, `max_connections=20`, `max_parallel_workers=0` and JIT disabled to keep the initial container conservative on the 8 GB host. These are starting settings and will be adjusted only from observed workload measurements.

## Apply the schema

The scripts use the Homebrew `psql` client. If it is not installed:

```bash
brew install libpq
```

The schema wrapper detects the standard Homebrew `libpq` installation automatically. Apply the initial DDL with:

```bash
bash scripts/apply_database_schema.sh
```

The wrapper checks that `business` contains no tables and refuses to reapply initial DDL to a non-empty business schema. The DDL itself runs inside a transaction with `ON_ERROR_STOP` behavior. It creates the logical schemas, enables pgvector in `extensions`, creates the eight business tables, constraints, comments and initial indexes.

The script uses the local bootstrap administrator created by the official container image. That account has elevated privileges and is used only for local initialization/migration tasks. It must never be used by the application or supplied to the model.

## Load the synthetic data

Generate the CSV files first, then run:

```bash
bash scripts/load_synthetic_seed.sh
```

The wrapper verifies that all eight CSV files exist and uses the bootstrap connection to invoke `database/seed/load_seed.psql`. The psql loader uses client-side `\copy`, inserts explicit identity values, advances identity sequences and runs `ANALYZE` inside a transaction.

The loader never issues `TRUNCATE` or `DELETE`. It is intended for an empty business schema. Duplicate-key errors intentionally prevent accidental reseeding; the transaction rolls back instead of silently replacing existing records.

After loading, execute the read-only cross-row integrity checks and quarterly sales summaries:

```bash
bash scripts/verify_seed_integrity.sh
```

The check verifies order-item presence, completed-order payment coverage, payment chronology, return quantity/refund ceilings, campaign-period attribution, customer/order chronology and the exclusive event-time cutoff. It then reports loaded row counts and Q2/Q3 2026 net merchandise sales. These database checks remain pending until they are run against the local PostgreSQL instance.

## Configure the restricted analytics role

After schema creation and seed loading, run:

```bash
bash scripts/create_analytics_reader.sh
```

This creates the `analytics_reader` login using a separate password from `.env`. The role receives only `CONNECT`, `USAGE` and `SELECT` grants on the approved business/analytics schemas. The script also revokes the default PUBLIC temporary-table privilege on the database, applies a restricted default search path and sets read-only-oriented session defaults, statement timeout, lock timeout and idle-transaction timeout.

These defaults are defense in depth, not the primary security boundary. Run the included negative permission tests:

```bash
bash scripts/test_analytics_reader_permissions.sh
```

The script first verifies approved SELECT access. It then attempts INSERT, UPDATE, DELETE, TRUNCATE, CREATE, ALTER, DROP, temporary-table creation and role escalation. For these negative tests, it changes the session's default read-only setting before beginning each transaction, so the tests verify PostgreSQL privileges and ownership rather than merely observing the default read-only transaction. Each attempted statement is isolated in a transaction and rolled back if it unexpectedly succeeds; any unexpected success fails the script. The application will still validate SQL independently.

## PostgreSQL 18 persistence detail

PostgreSQL 18 images use `PGDATA=/var/lib/postgresql/18/docker` and declare `/var/lib/postgresql` as the volume. The Compose file mounts the named volume at `/var/lib/postgresql`. Do not replace this with the older `/var/lib/postgresql/data` mount used by earlier image versions.

## Validation boundary

Python generator tests, static DDL/CSV contract tests, Compose YAML parsing and shell syntax checks can run before PostgreSQL exists. The actual DDL, extension installation, COPY loading, role permissions, query execution and database integration are **not** marked passed until executed against the local PostgreSQL 18/pgvector container.

The named database volume is persistent. Do not use `docker compose down -v` as routine troubleshooting. A destructive reset requires an explicit backup decision and deliberate approval.

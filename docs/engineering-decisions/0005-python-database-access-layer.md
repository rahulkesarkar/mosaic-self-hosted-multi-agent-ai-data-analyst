# 0005 — Python database access layer

- Status: Accepted
- Date: 2026-11-25

## Decision

The local application connects to PostgreSQL through SQLAlchemy 2.x and
Psycopg 3. It authenticates exclusively as `analytics_reader`, using
`ANALYTICS_READER_PASSWORD`. Administrator credentials are never used by
the application.

SQLAlchemy `URL.create()` constructs the connection URL safely. The engine
uses a bounded two-connection pool, pre-ping, a 15-second statement timeout,
a 3-second lock timeout and read-only transaction defaults.

The database catalog is discovered through SQLAlchemy inspection. Identifiers
used for row counts are quoted through the dialect identifier preparer.
Effective privileges are checked with PostgreSQL `has_table_privilege`.

PostgreSQL `format()` is polymorphic. Parameters passed to its variadic
arguments are explicitly cast to `text` to avoid indeterminate parameter
types with Psycopg 3.

## Alternatives and trade-offs

Psycopg alone would require more manual connection lifecycle management.
A manually concatenated connection URL was rejected because special
characters in passwords require careful escaping. The administrator account
was rejected for application queries. Unbounded connection pooling was
rejected for the constrained local machine.

## Verification

Tests cover configuration, administrator-credential isolation, missing
settings, connection identity, read-only transaction defaults, all eight
seed table counts and effective SELECT versus write privileges.

The standalone verifier prints no passwords. The database role remains the
authoritative security boundary; application-side read-only defaults are
defense in depth.

## Limitations

This is a local development configuration. Remote connectivity and TLS are
not configured. Pool settings are conservative starting values and should
only be changed after workload measurements.

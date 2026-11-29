# 0007 — Validated, bounded SQL execution

- Status: Accepted
- Date: 2026-11-25

## Context and decision

The application executes only SQL accepted by the SQLGlot read-only policy.
The execution boundary accepts raw SQL and performs validation itself;
callers cannot bypass the check by constructing a purported validated
query object.

The executor connects through the existing SQLAlchemy engine as
`analytics_reader`. It verifies the active transaction is read-only before
executing the validated statement. PostgreSQL permissions remain the
authoritative write-prevention boundary.

PostgreSQL results are consumed using SQLAlchemy's `yield_per` execution
option with a 25-row batch. The application enforces a 500-row query limit
and a 1 MiB serialized response limit. Duplicate column labels and binary
result values are rejected. Decimal values are serialized as strings to
preserve exactness; dates, times and UUID values use stable string forms.

Database exceptions are converted to sanitized application errors that do
not echo SQL text or driver parameters.

## Alternatives and trade-offs

Buffered result fetching was rejected because it can allocate all rows
before the application can enforce its response-size budget. A server-side
cursor with bounded fetching reduces buffering, at the cost of keeping a
cursor and database connection occupied while results are consumed.

Returning Decimal values as float was rejected because it can lose
financial precision. Returning arbitrary database-specific objects was
rejected because downstream agent and API consumers need predictable
JSON-safe values.

## Security boundaries

The executor revalidates raw SQL. SQLGlot AST validation is an application
policy, not a security sandbox or proof of semantic correctness. Read-only
transactions, least-privilege PostgreSQL grants, statement timeouts and
lock timeouts remain independent defense-in-depth controls.

The response-size limit controls serialized output; it cannot guarantee
that a single unusually large database value is never temporarily allocated
by the database driver before the application inspects it.

## Verification

Live integration tests exercise aggregate queries, the 500-row cap,
Decimal/date serialization, duplicate output labels, write-query rejection,
response-size limits and sanitized database errors.

## Limitations

The 500-row and 1 MiB limits are conservative initial policy values.
They should be revised only after benchmark evidence and workload tests.
Cancellation, concurrency quotas and query-cost estimation remain future
work.

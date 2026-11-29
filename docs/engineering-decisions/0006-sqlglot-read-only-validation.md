# 0006 — SQLGlot read-only query validation

- Status: Accepted
- Date: 2026-11-25

## Context and decision

LLM-generated SQL is untrusted input. The application therefore parses
PostgreSQL SQL into an AST and applies an explicit policy before it can
reach the execution layer.

The initial policy permits one SELECT statement, including CTEs and
subqueries. It rejects writes, DDL, locking clauses, OFFSET, restricted
functions, schema-qualified function calls, cross-database references,
unqualified tables, unknown tables, and unsupported statement roots.

Physical tables must be explicitly qualified under the discovered
`business` schema and must appear in the live database table catalog.
CTE names are distinguished from physical tables.

A default LIMIT of 500 rows is added. Larger literal limits are capped.
SQL length is bounded. The policy is deliberately restrictive: top-level
UNION, INTERSECT and EXCEPT are not supported in this first version.

## Security boundaries

SQLGlot parsing and AST policy checks are not a security sandbox and do
not establish semantic correctness. PostgreSQL remains authoritative:
the application connects as `analytics_reader`, its sessions default to
read-only, the database role has no table write privileges, and server-side
statement/lock timeouts constrain execution.

A successful parse is not proof that PostgreSQL will accept or execute a
query correctly. Database errors remain part of normal validation.

## Alternatives and trade-offs

Regular expressions were rejected because they cannot safely reason about
nested SQL, CTEs, comments, or quoted identifiers. SQLGlot provides a
PostgreSQL-aware AST and dialect-aware SQL generation.

The first version favors a narrow supported SQL subset over permissive
acceptance. Column-level semantic validation, cost estimation, and measured
workload limits remain future work.

## Verification

Tests cover statement shape, multiple statements, CTEs, table allowlists,
schema restrictions, DML/DDL rejection, row locks, restricted functions,
OFFSET, and result limits. A live catalog test uses the actual PostgreSQL
database to construct the allowlist.

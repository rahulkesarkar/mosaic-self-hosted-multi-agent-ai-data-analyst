# ADR 0012: SQL-Specialist-specific deterministic generation

- Date: 2026-11-27
- Status: Accepted for the current evaluation configuration; reassess after the full benchmark.

## Context

The SQL Specialist prompt already required `COUNT(*) AS total_orders`, but two live runs generated different aliases. Both returned the correct value (2618), but only `total_orders` satisfied strict output-column comparison.

## Decision

Add optional validated `generation_options` to structured Ollama generation.

For general SQL tasks only, the SQL Specialist receives:

- `temperature = 0.0`
- `seed = 42`

Other agent roles retain their prior settings. The dedicated sales-decline tool-selection path is not changed.

The evaluation, live, and simulation tracing wrappers accept and forward these settings.

## Alternatives considered

1. Repeating the prompt instruction was rejected because the exact alias example was already present.
2. Rewriting aliases after generation was rejected because it could silently change valid SQL output contracts or leak benchmark-specific expectations.
3. Relaxing strict column matching was rejected because result schemas are part of the application interface.
4. Applying deterministic settings globally was rejected because it would affect unrelated agent roles.
5. SQL-Specialist-specific generation settings were selected because the observed inconsistency occurred in SQL generation and the change can be isolated.

## Validation

- Full repository suite: 189 tests passed.
- Regression tests cover option validation, defaults, forwarding, workflow scoping, and evaluator tracing.
- Three independent live T2SQL-001 runs passed strict evaluation.
- All three generated `SELECT COUNT(*) AS total_orders FROM business.orders;`.
- All three returned column `total_orders`, value `2618`, and the expected table scope.
- Mean workflow time: approximately 42.57 seconds.
- Mean database execution time: approximately 27.01 milliseconds.

Reports:

- `artifacts/evaluation-reports/text-to-sql-qwen-20261126T185913Z.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-20261126T185955Z.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-20261126T190041Z.json`

## Limitations

The 3/3 result covers one easy aggregate-count question, one dataset seed, one model build, and one local runtime. A fixed seed and zero temperature do not guarantee semantic correctness or identical outputs across runtimes and hardware.

The historical nine-case Qwen baseline of 0/9 remains preserved. The single-case 3/3 result is not directly comparable to it. A complete nine-case rerun is required before making broader accuracy claims.

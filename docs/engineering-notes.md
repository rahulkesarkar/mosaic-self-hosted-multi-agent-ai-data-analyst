# Engineering Notes

Incremental record of implementation, decisions, validation evidence, and limitations. The ecommerce dataset is synthetic; its measurements must not be presented as real-company findings.

**Reading this document:** dated sections preserve the state and open work at each historical checkpoint. Earlier statements that a later release step was pending are historical, not the current release status. The latest public acceptance record at the end of this document is authoritative for the 29 November 2026 release state.

## 2026-11-25 — SQL execution provenance and finalizer correctness

### Implementation

- Preserve model-submitted SQL separately from validated, executed SQL.
- MCP results expose `submitted_sql`, `executed_sql`,
  `sql_has_explicit_limit` and `applied_row_limit`.
- The validator applies a default maximum result-row limit of 500 and
  distinguishes it from an explicit LIMIT in submitted SQL.
- SQLGlot-based deterministic validation checks the relationship between
  submitted SQL and executed SQL.
- The Verification Agent fails closed on invalid or contradictory provenance.
- The general SQL Finalizer reports submitted and executed statements under
  separate labels, using MCP execution evidence.
- The live acceptance runner requires successful SQL provenance verification.

### Validation evidence

- Full automated test suite: **136 passed**.
- LangGraph workflow tests after the Finalizer correction: **15 passed**.
- Repository-wide Ruff lint and formatting checks passed.
- `git diff --check` passed.
- Live MCP verification passed, including tool discovery, knowledge retrieval,
  safe SQL execution, unsafe-query rejection, database integrity after
  rejection and four sales-analysis reconciliation checks.
- The live database query returned **2,618** order records.
- The real local Qwen + LangGraph + MCP stdio subprocess + PostgreSQL workflow
  passed with all six required LLM roles.
- The live run confirmed that the submitted SQL had no explicit LIMIT, while
  the executed SQL contained the automatic LIMIT 500.
- `applied_row_limit` was 500 and independent provenance verification passed.
- The Finalizer regression test confirms that submitted SQL is never
  mislabeled as executed SQL.

### Interpretation and limitations

The automatic LIMIT 500 caps returned result rows. It does not cap the source
records counted by an aggregate `COUNT(*)`. The live aggregate query returned
one result row with the value 2,618.

This result belongs to the local synthetic ecommerce dataset. It is not a
finding about a real company or production database. Successful query
execution does not independently establish source-table completeness or the
business validity of individual records.

This milestone does not establish broad end-to-end Text-to-SQL accuracy,
interactive visualization quality, production observability coverage or
deployment readiness.

## 2026-11-26 — SQL provenance regression and live MCP revalidation

### Validation evidence

- Full automated test suite: **155 passed** in 2.33 seconds.
- Targeted SQL validation, execution, MCP server and LangGraph tests: **52 passed**.
- Ruff check and formatting check for the repaired SQL validator passed.
- Live MCP verification: **SUCCESS**.
- Live knowledge retrieval returned three documents.
- Safe SQL execution returned **2,618** orders from local PostgreSQL.
- Unsafe SQL was rejected; database state remained unchanged.
- Live sales analysis returned Q2 sales of $2,032,623.76 and Q3 sales of $1,105,289.11, a decline of 45.6225%.
- All four sales reconciliation checks passed.

### Interpretation and limitations

The sales measurements are from the deterministic synthetic ecommerce dataset. They are not real-company findings. This revalidation confirms MCP and database integration, SQL safety and sales-analysis reconciliation. It does not constitute a new end-to-end Qwen multi-agent acceptance run or establish broad Text-to-SQL accuracy.

## 2026-11-26 — Real Qwen multi-agent SQL provenance acceptance

### End-to-end behavior verified

- Executed the real local Qwen model `qwen3.5:2b-q4_K_M` through the compiled LangGraph workflow.
- All six LLM roles participated: Supervisor, Planner, Schema Researcher, SQL Specialist, Business Analyst and Verification Agent.
- The workflow discovered all three MCP tools and used the real MCP stdio subprocess for knowledge retrieval and read-only SQL execution.
- The SQL Specialist generated `SELECT COUNT(*) AS total_order_count FROM business.orders;`.
- The validator preserved the submitted SQL and executed the validated statement with the automatic `LIMIT 500` result-row cap.
- Provenance reported no explicit submitted LIMIT, an applied row limit of 500 and successful independent SQLGlot provenance validation.
- Live PostgreSQL returned one aggregate row with `total_order_count = 2618`.
- The Verification Agent approved the result and the deterministic evidence check passed.
- The Finalizer displayed submitted and executed SQL separately and retained the query-scope limitations.

### Validation evidence

- Full automated test suite after the verifier-instruction change: **155 passed** in 2.29 seconds.
- LangGraph workflow tests: **15 passed**.
- Ruff lint and formatting checks for the updated workflow module passed.
- `LIVE QWEN LANGGRAPH + MCP + POSTGRESQL: PASS`.
- All required LLM roles and MCP tools were accounted for by the acceptance runner.
- Real PostgreSQL evidence marker, SQL result structure, provenance acceptance, independent approval and deterministic evidence checks all passed.

### Interpretation and limitations

This is an end-to-end acceptance result for the tested aggregate-count question, not a general Text-to-SQL accuracy benchmark. The count of 2,618 belongs to the local synthetic ecommerce dataset. The automatic result-row cap does not limit source records counted by `COUNT(*)`. The query result does not independently establish source-table completeness or individual-record validity. Broader query coverage, failure-mode evaluation, latency and resource benchmarks, and deployment readiness remain separate work.

## 2026-11-26 — Gold SQL benchmark v1.0.1 and rounding reconciliation

### Initial benchmark result

- Benchmark version 1.0.0 executed nine gold SQL cases against local PostgreSQL.
- All nine queries executed successfully and referenced the expected tables.
- Eight cases passed exact result comparison.
- T2SQL-009 failed by one cent for the Network Switch `change_usd` value.
- Original result: 8/9 passed; the original report was preserved.

### Root cause

The synthetic data generator calculates product decline using `money(after - before)`, where `before` and `after` are accumulated raw quarterly USD totals.

The gold SQL previously rounded Q2 and Q3 aggregates separately and then subtracted the rounded values.

For Network Switch:

- Rounded Q2 sales: USD 200,522.64.
- Rounded Q3 sales: USD 135,701.18.
- Difference between displayed values: USD -64,821.46.
- Generator-defined rounded change: USD -64,821.45.

The discrepancy was caused by rounding order, not incorrect query execution, table scope or product ranking.

### Implementation correction

- Retained unrounded Q2 and Q3 product aggregates inside the SQL CTE.
- Continued rounding Q2 and Q3 display columns independently to two decimals.
- Calculated `change_usd` from the raw quarterly aggregates, rounding only the final difference.
- Advanced the benchmark catalog version to 1.0.1.
- Kept dataset generator version 0.1.0, seed 20261125 and original ground-truth values unchanged.
- Added a regression test for the Network Switch one-cent discrepancy.
- Preserved exact decimal comparison without introducing a tolerance.

### Validation evidence

- Targeted catalog and comparison tests: 23 passed.
- Full automated test suite after the correction: 159 passed.
- Ruff lint and formatting checks for the corrected catalog and test modules passed.
- Gold SQL benchmark version: 1.0.1.
- Database role: `analytics_reader`.
- Dataset seed: 20261125.
- Execution successes: 9/9.
- Correct results: 9/9.
- Table-scope matches: 9/9.
- Overall passed cases: 9/9.
- Execution success rate: 1.0000.
- Result accuracy: 1.0000.
- Table-scope accuracy: 1.0000.
- Overall pass rate: 1.0000.
- Mean database execution time: 8.232 ms.

Report:
`artifacts/evaluation-reports/text-to-sql-gold-20261126T085030Z.json`

### Interpretation and limitations

This benchmark validates nine predefined SQL statements, their execution against the controlled synthetic database, exact result values and referenced table scope.

It is not a benchmark of SQL generated by Qwen. It covers one dataset seed and a limited set of nine questions. The execution-time result is from one benchmark run and is not a model latency or performance guarantee.

The original 1.0.0 report and its 8/9 result remain historical evidence. The corrected 1.0.1 result supersedes it for the current gold SQL definition.

## 2026-11-26 — Qwen SQL validation recovery

### Initial live failure

The first real Qwen Text-to-SQL pilot used T2SQL-001 through local Qwen, LangGraph, MCP stdio, and PostgreSQL. Qwen repeatedly submitted:

`SELECT COUNT(*) FROM orders;`

All three SQL attempts were rejected with SQLValidationError. No SQL reached database execution. The validator correctly requires explicit qualification with the approved business schema.

The schema retrieval tool also received SQL text instead of a natural-language research query. The failed pilot recorded 21 model calls, two knowledge searches, three SQL tool calls, approximately 97,281 ms total workflow time, and approximately 4,570 ms mean model-call latency. These are measurements from one failed pilot, not representative performance or model accuracy.

### Root causes and changes

1. Planner research queries are checked for SQL-shaped statements. Missing, empty, or SQL-shaped queries fall back to the natural-language user question.
2. The SQL Specialist is explicitly instructed to qualify base tables using `business.<table_name>`, including tables in joins and subqueries.
3. SQLValidationError triggers one bounded repair attempt. The repair prompt receives the previous SQL and exact validator feedback.
4. A separate SQL repair counter preserves the existing verification retry policy.
5. Failed SQL execution bypasses business analysis and verification. An exhausted repair returns an explicit failure and withholds business findings.
6. Duplicated and malformed verifier instructions were consolidated without removing deterministic evidence or provenance checks.
7. The Qwen evaluator records individual SQL attempts, structured MCP status, error messages, and rejected versus successful attempt counts.

### Validation

On 2026-11-26, the full repository validation passed: Ruff lint, formatting across 74 files, Python compilation, 165 pytest tests, and git diff whitespace validation.

Regression tests cover SQL-shaped retrieval fallback, one successful schema-qualification repair, fail-closed behavior after a second rejection, and attempt-level evaluator metrics.

### Limitations and next acceptance step

The SQL validator and database security controls were not weakened. The repair is limited to one SQLValidationError retry. Other execution failures do not trigger this schema repair path. SQL-shaped query detection is a lexical guard, not a general SQL parser or prompt-injection defense.

Post-fix live Qwen validation remains pending. Mocked regression tests do not establish live model SQL accuracy. The next step is a new T2SQL-001 live pilot with inspection of every SQL attempt before running the full benchmark.

## 2026-11-27 — SQL generation reproducibility milestone

### Problem
The SQL Specialist prompt already instructed Qwen to use
`COUNT(*) AS total_orders`, but repeated live T2SQL-001 runs
produced inconsistent aliases. One run passed strict evaluation;
another returned the correct count with an incorrect output alias.

The exact output-column comparison was retained.

### Implementation
- Added validated optional Ollama generation options.
- Configured general-SQL SQL Specialist calls with temperature 0.0
  and seed 42.
- Kept the override scoped to general SQL; other agent roles retain
  their original generation settings.
- Updated evaluation, live, and simulation tracing wrappers.
- Added regression tests for option validation, forwarding,
  workflow scoping, and evaluator tracing integration.
- Did not expose gold SQL to the model or weaken strict evaluation.

### Live results
Model: qwen3.5:2b-q4_K_M
Benchmark: 1.0.1
Dataset seed: 20261125
Case: T2SQL-001

Three independent live processes passed strict evaluation: 3/3.

All three generated:
`SELECT COUNT(*) AS total_orders FROM business.orders;`

All three returned:
- Column: total_orders
- Value: 2618
- Correct table scope
- Successful SQL execution

Mean workflow time: 42.57 seconds.
Mean database execution time: 27.01 milliseconds.
Model calls per workflow: 11.

Reports:
- text-to-sql-qwen-20261126T185913Z.json
- text-to-sql-qwen-20261126T185955Z.json
- text-to-sql-qwen-20261126T190041Z.json

Full repository validation: 189 tests passed.

### Limitations
This establishes repeatability for one question, one synthetic
dataset seed, one model build, and one local runtime. It does not
establish broad Text-to-SQL accuracy or production readiness.

The historical nine-case Qwen baseline of 0/9 remains preserved.
The 3/3 single-question result is not a replacement for that
benchmark.

### Next milestone
Run the complete nine-case Qwen-generated SQL benchmark using
the updated benchmark SQL mode and SQL-specific generation settings.
Inspect strict per-case results before making broader accuracy claims.

## 2026-11-28 — Full nine-case Text-to-SQL validation

### Evaluation configuration

- Benchmark version: `1.0.1`.
- Model: `qwen3.5:2b-q4_K_M`, running locally through Ollama.
- Synthetic dataset seed: `20261125`.
- Scope: all nine benchmark cases, `T2SQL-001` through `T2SQL-009`.
- Evaluation used the real LangGraph workflow, local model inference, MCP stdio tools, and PostgreSQL execution.

### Final measured results

| Measure | Result |
|---|---:|
| SQL generated | 9/9 |
| SQL tool invoked | 9/9 |
| Successful SQL executions | 9/9 |
| Correct result values and rows | 9/9 |
| Table-scope matches | 9/9 |
| Completed agent workflows | 9/9 |
| Verifier-approved workflows | 9/9 |
| End-to-end pass rate | 100% |

All nine cases completed with 11 model calls each, for 99 model calls in total. Each case used one schema-knowledge search and one successful SQL execution in the final run.

Measured performance in this run:

- Mean model inference per call: `6,695.998 ms`.
- Mean workflow duration: `74,014.719 ms`.
- Mean database execution duration: `46.823 ms`.

These are measurements from this local Apple Silicon environment and this benchmark run, not general performance guarantees.

### Correctness and workflow improvements

- General SQL generation remains scoped to the SQL Specialist, with deterministic generation settings already established in the preceding milestone.
- Grouped Q2/Q3 financial changes are derived using Python `Decimal` from returned database values, avoiding arithmetic delegation to the language model.
- Findings preserve each returned customer segment or historical category and show signed period movement and percentage change.
- SQL execution-limit provenance is checked independently of submitted SQL. The automatic response cap is not misrepresented as a ranking or population filter.
- Follow-up suggestions are excluded from factual claim verification; they do not create missing-evidence requirements for the original descriptive question.
- The Verification Agent remains mandatory. Deterministic arithmetic and fallback logic do not bypass independent verification.
- A guarded analyst fallback exists for a length-truncated structured response when the SQL result proves the exact ordered top-five product query. The fallback is recorded in the analysis trace and still requires verifier approval.
- The fallback was not used in the final nine-case run. T2SQL-009 completed through the normal model-generated analyst response and received verifier approval.

### T2SQL-007 corrected financial evidence

The final grouped findings report these Q2-to-Q3 decreases:

| Customer segment | Q2-to-Q3 decrease |
|---|---:|
| Consumer | `$29,508.91` |
| Enterprise | `$773,197.12` |
| Small Business | `$124,628.61` |

The earlier incorrect model-generated differences were replaced by deterministic calculations from returned SQL values.

### Regression validation

After the implementation changes:

- Full repository test suite: **229 passed**.
- Ruff repository-wide lint: passed.
- Targeted workflow and evaluator tests: 61 passed in the preceding validation checkpoint.
- The final nine-case evaluation reported SQL result validation and end-to-end workflow validation as passing.

### Reproducible evaluation artifacts

- `artifacts/evaluation-reports/text-to-sql-qwen-deterministic-followup-20261128.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-009-workflow-recovery-20261128.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-final-verified-20261128.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-final-end-to-end-20261128.json`

The final full-benchmark report is the authoritative artifact for the 9/9 end-to-end result.

### Limitations

The result establishes correctness for the nine defined benchmark cases on one synthetic dataset seed, one local model build, and one runtime configuration. It does not establish general Text-to-SQL accuracy, robustness across arbitrary schemas, adversarial prompt-injection resistance, production readiness, or performance on different hardware.

The project still requires its polished user-facing frontend, accessible deployment, portfolio integration, and broader usability and operational evaluation. The ₹0 infrastructure constraint and local-first inference requirement remain in force.

## 2026-11-28 — FastAPI application boundary

Added FastAPI health and analysis endpoints, request validation, request-scoped MCP lifecycle, and serialized local-model execution.

The POST analysis endpoint invokes the complete LangGraph workflow, returns SQL provenance, a bounded 50-row data preview, business findings, limitations, verification evidence, and agent trace. Internal exceptions are logged server-side and returned as sanitized HTTP errors.

Validation: 237 repository tests passed, Ruff passed, and a live request completed through the Finalizer. The unfiltered business.orders COUNT(*) returned 2,618. The automatic LIMIT 500 restricted returned rows, not source rows counted. The deterministic evidence check and independent verifier both approved the result; unsupported claims and missing evidence were empty.

Trade-offs and limitations: local model requests are serialized to protect the constrained inference runtime. The endpoint currently has no streaming, persistent query history, or authentication. Public deployment requires additional security, access control, resource limits, and operational hardening.

## 2026-11-28 — React analyst workspace

Implemented a responsive React 19 and TypeScript analyst workspace using Vite 8.4, Vite DevTools, and Lucide icons. The frontend communicates with the FastAPI application through a configurable API base URL.

Implemented natural-language question submission, API health monitoring, long-running request/loading and error states, business summaries, findings, limitations, tabular result previews, submitted-versus-executed SQL inspection, SQL clipboard actions, verification status, and agent execution trace.

Validated the browser-to-API-to-database-to-verifier-to-Finalizer path with a real request returning 2,618 business.orders records. The UI displayed the verified result, SQL provenance, limitations, evidence checks, and agent trace.

Added Vitest, jsdom, React Testing Library, user-event, and jest-dom. Four frontend tests pass: verified result rendering, completed-but-unverified result handling, sanitized API errors, and API health failure. The tests mock the HTTP boundary; the separate browser smoke test validates the live backend integration.

Validation: npm run test — 4 passed; npm run lint — passed; npm run build — passed. Production JavaScript bundle: 239.92 kB (75.54 kB gzip).

Trade-offs and limitations: analysis requests currently use a single HTTP response rather than streaming; query history is not persisted; browser testing does not replace end-to-end deployment testing. The API remains local and does not yet have production authentication or public-access hardening.

## 2026-11-28 — Production frontend served by FastAPI

FastAPI now serves the compiled React application from frontend/dist, including the root HTML document and static assets. API endpoints remain available under /api/v1. Production React requests use same-origin paths; the local Vite development API address is isolated in .env.development.local and excluded from Git.

Added regression tests for production HTML delivery, compiled asset delivery, missing frontend build behavior, and missing asset behavior. Asset paths are resolved against the production build directory and checked before serving.

Validation: 241 Python tests passed; four React tests passed; Ruff, ESLint, TypeScript, and Vite production build passed. Local production HTTP smoke tests returned HTTP 200 for the application, compiled JavaScript, and API health. A real browser analysis returned 2,618 business.orders records and displayed the approved evidence result and all 12 workflow trace events through Finalizer.

The local production application is validated. Cloudflare external access has not yet been revalidated against this production-serving configuration. The Quick Tunnel remains temporary and depends on the Mac runtime staying online.

## 2026-11-28 — Protected external HTTPS demonstration

Created a Cloudflare Quick Tunnel to the production FastAPI application on 127.0.0.1:8001, protected by email One-Time PIN authentication. A browser authenticated through the external HTTPS URL and successfully completed a real analysis against the local PostgreSQL database. The result was 2,618 business.orders records, with the submitted/executed SQL distinction, executor row-limit explanation, findings, limitations, deterministic evidence approval, and independent verifier approval.

This validates external browser access to the locally hosted production application, not a permanently hosted service. The Quick Tunnel hostname is temporary, its recipient policy currently contains one address, and the Mac and tunnel process must remain online. Quick Tunnel uptime is not guaranteed. Additional infrastructure spend: ₹0.

## 2026-11-28 — Deployment hardening and recording preparation

Added non-queuing inference admission: requests arriving while the local inference semaphore is occupied are rejected with HTTP 429 and Retry-After. Added baseline response headers for content-type sniffing, framing, referrer policy, and browser permissions. Regression tests cover busy inference admission and security headers.

Latest validation reported 243 Python tests passed, four React tests passed, and Ruff, ESLint, TypeScript, and Vite production build passed. The external Quick Tunnel previously completed a real browser analysis. After these latest server changes, the production process and external route must be restarted and revalidated before recording the final demonstration.

The next delivery milestone is a recorded, truthful demonstration and professional screenshots. No recording or screenshot is claimed complete yet.

## 2026-11-28 — FastAPI API milestone

- Added FastAPI health and analysis endpoints with request validation and structured JSON responses.
- Each analysis request manages its MCP stdio client lifecycle and invokes the existing multi-agent workflow.
- Model requests are serialized through an application-level semaphore.
- API responses include submitted and executed SQL, result previews, verification details, and agent traces.
- Added aggregate_count_contract_valid to expose deterministic aggregate-count verification.
- Validation: Ruff passed; full test suite passed with 246 tests.
- Live integration validation: HTTP 200; business.orders COUNT(*) returned 2,618; independent verification approved; deterministic evidence and aggregate-count contracts passed.
- Confirmed that the executor-added LIMIT 500 bounds returned rows and does not limit source rows counted by COUNT(*).
- Current deployment boundary: API is bound to 127.0.0.1 and is a local development service, not yet a public deployment.

## 2026-11-28 - Bounded verifier diagnostics and final benchmark artifact

- Added bounded verifier diagnostics to Qwen evaluation reports, preserving model approval, deterministic evidence status, SQL-limit provenance, unsupported claims, missing evidence, and verification notes.
- Diagnostic lists are capped at 8 entries and verification notes at 1,000 characters.
- Regression coverage verifies diagnostic preservation and bounds.
- Final saved report: artifacts/evaluation-reports/text-to-sql-qwen-final-end-to-end-verifier-diagnostics-20261128.json
- Saved benchmark: Qwen 3.5 2B Q4_K_M, seed 20261125, 9/9 SQL-correct cases, 9/9 end-to-end passes, 99 model calls, 18 MCP calls.
- All nine saved cases contain the seven expected verifier diagnostic fields; approval, deterministic evidence, SQL-limit provenance, and size-bound checks pass.
- Saved report mean workflow time: 81,201.395 ms; mean database execution time: 62.583 ms.
- A subsequent nine-case rerun also printed PASS for all cases but could not save because the destination already existed; its 105 model calls are not attributed to the saved report.

## 2026-11-28 - FastAPI integration milestone

- Added GET /api/v1/health and POST /api/v1/analyze with validated requests and structured analysis responses.
- Exposed submitted and executed SQL, result previews, findings, limitations, verification diagnostics, and agent traces.
- Live integration check returned 2,618 for an unfiltered business.orders COUNT(*), with independent approval and deterministic aggregate-count validation passing.
- Confirmed the executor-added LIMIT 500 bounds returned rows and does not limit source rows counted by COUNT(*).
- Full validation after these changes: Ruff passed and 246 tests passed.
- API remains a localhost development service; public deployment and frontend integration remain outstanding.

## 2026-11-28 — Live browser integration validated

- Verified the actual React/Vite browser application against the running FastAPI backend through the same-origin `/api` development proxy.
- Tested the order-count question in both Automatic SQL mode and explicitly selected General SQL mode.
- Both live workflows returned 2,618 records from an unfiltered `COUNT(*)` query.
- Both workflows completed all 12 recorded trace events, including independent Verification Agent approval and deterministic evidence validation, followed by Finalizer completion.
- Confirmed that submitted SQL and executed SQL are both visible in the interface. The execution layer appends `LIMIT 500` to returned rows; the deterministic aggregate-count contract confirms that this does not limit source rows counted.
- Frontend validation: ESLint passed, 5 React tests passed, TypeScript compilation passed, and the Vite production build succeeded.
- Backend validation at this milestone: 246 pytest tests passed and repository Ruff checks passed.
- Resolved the frontend API base URL and Vite proxy configuration mismatch. The browser now reaches FastAPI through the Vite proxy without changing the backend port.
- Remaining work: responsive and accessibility checks, production static-asset serving, secured public access, external deployment validation, demo recording, final screenshots, and portfolio integration.
- Deployment constraint: the model, MCP server, and PostgreSQL remain self-hosted. Public availability therefore depends on the host Mac, local services, and network connectivity.

## 2026-11-29 Authentication and Production Browser Verification

### What was implemented
- Added optional HTTP Basic authentication for the FastAPI application.
- Production startup fails closed unless APP_AUTH_REQUIRED=true.
- Credentials are configured through the ignored local .env file. The password is stored as a salted PBKDF2-HMAC-SHA256 hash, generated locally with 600,000 iterations and a random 16-byte salt.
- Protected the analysis endpoint and added an authentication status and credential-verification endpoint.
- Added a process-local failed-login throttle: five failed attempts per client address within a 15-minute window.
- Added a React login screen. The frontend sends the Authorization header for protected requests and clears its in-memory credentials on sign-out.
- Kept the production API bound to loopback; public access has not been enabled.

### Verified evidence
- Started a separate production-mode API on 127.0.0.1:51369 without stopping the existing local API on port 51368.
- Authentication status reported auth_required=true.
- An unauthenticated analysis request returned HTTP 401.
- The configured credentials were accepted by the authentication endpoint.
- The protected browser workflow completed and rendered the result for business.orders: 2,618 records.
- The unfiltered COUNT(*) query was independently approved. Deterministic validation confirmed that the executor LIMIT 500 bounded returned rows, not source rows counted.
- The UI rendered the submitted SQL, executed SQL, one aggregate result row, limitations, verification checks, and all 12 workflow events.
- Verification reported zero unsupported claims and zero missing evidence items.

### Regression validation
- Backend: Ruff passed; 250 pytest tests passed.
- Frontend: ESLint passed; 6 Vitest tests passed.
- TypeScript production build passed; Vite generated the production distribution successfully.

### Security and operational limitations
- HTTP Basic is stateless and must only be used through HTTPS when reachable outside the Mac.
- Failed-login throttling is in process memory and is not shared across multiple API workers or replicas.
- Sign-out clears credentials held by the frontend; it does not revoke a server-side session because no server-side session exists.
- The app still depends on this Mac, its local Ollama model, PostgreSQL, and MCP services. The Mac must remain awake and connected for external availability.
- Public tunnel, remote-browser verification, and uptime validation remain outstanding.

<!-- deployment-recovery-2026-11-29 -->
## 2026-11-29: Supervised Runtime and Recovery Validation

### Runtime configuration
- Registered Colima through Homebrew Services and verified that it was running and loaded.
- Changed the PostgreSQL container restart policy to `unless-stopped`.
- Verified PostgreSQL remained healthy after the change.
- Created the macOS user LaunchAgent `com.mosaic-analyst.api` with `RunAtLoad` and `KeepAlive`.
- Created `scripts/start_public_api.sh` to wait for healthy PostgreSQL and a responding local Ollama endpoint before starting Uvicorn.
- Configured the API to use a Unix socket under `~/.mosaic-analyst/run`.
- Restricted the socket parent directories to owner-only access (`0700`).
- Switched Tailscale Funnel to the managed socket while preserving the public hostname.
- Configured AC-power system idle sleep to never and display sleep to 10 minutes. Battery settings were preserved.

### Recovery validation
A controlled restart was performed using `launchctl kickstart -k` against the managed API LaunchAgent.

Observed evidence:
- LaunchAgent returned to `running`.
- LaunchAgent run count advanced to 2.
- API worker PID changed from 61766 to 64338.
- Local health returned `status=ok`.
- Authentication remained enabled.
- Unauthenticated analysis returned HTTP 401.
- Public HTTPS health returned `status=ok` after recovery.
- The managed API completed an authenticated analysis of `business.orders`.
- The result was 2,618 records, with deterministic evidence validation and independent model approval.
- The workflow returned all 12 agent trace events.
- The user independently confirmed that the public application worked from an iPhone over mobile data.

### Cleanup
- Retired the redundant test API process pair on port 51369 after verifying their process commands and parent-child relationship.
- Left unrelated development API instances untouched.
- Did not remove the obsolete `/tmp/mosaic-analyst-public.sock` because it still appeared to have an active file-handle owner. Funnel no longer uses that socket.

### Operational limitations
- The API process restart was tested; a complete Mac reboot and power-loss recovery have not been tested.
- The API LaunchAgent operates in the logged-in user GUI session.
- Availability still depends on the Mac remaining powered, connected to the internet, and running Tailscale, Colima, PostgreSQL, Ollama, MCP, and the API.
- AC-power sleep prevention does not protect against power loss, internet outages, or closing the MacBook lid.

## 29 November 2026 — monthly trend contract and release-candidate validation

### Defect and correction

A live Qwen run exposed an incorrect order-status filter in an all-status monthly trend query. The generic verifier approved the query because its result structure and SQL provenance were valid, but those checks did not prove that the query preserved the user's requested population.

A deterministic monthly contract now normalizes the Planner scope, replaces model-generated SQL with canonical unfiltered SQL before MCP execution, validates submitted SQL and monthly result evidence, derives the report from validated rows, and gates Verification Agent approval on the contract. The Finalizer displays the normalized report. The contract is limited to explicit all-status, all-date monthly order-count requests.

### Regression and live evidence

- Monthly regression tests: 2 passed, including rejection of status filters, date filters, and extra grouping dimensions.
- Full backend suite: 265 passed. Ruff passed.
- Live Qwen + LangGraph + real stdio MCP + PostgreSQL monthly validation: PASS.
- The live query returned 23 monthly groups (January 2025–November 2026), totaling 2,618 orders.
- Peak: June 2026, 220 orders. Minimum tie: March and April 2025, 71 each.
- Live workflow: 11 model calls, 2 MCP calls, one SQL execution, no retry. Deterministic evidence and independent verification both passed.

### Text-to-SQL benchmark

Report: `artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json`.

- End-to-end benchmark: 9/9 passed.
- SQL generation, tool invocation, execution, result accuracy, value-level accuracy, table-scope accuracy, and workflow completion: 9/9 each.
- SQL validation rejections: 0.
- Model calls: 99. MCP calls: 18.
- Mean workflow duration: 77,876.504 ms per case.
- Mean model inference: 7,045.047 ms per call.
- Mean database execution: 39.998 ms per case.

### Frontend validation

- Vitest: 6 passed.
- ESLint passed.
- TypeScript project compilation passed.
- Vite 8.4.0 production build passed; 2,171 modules transformed.

### Remaining work at the local release-candidate checkpoint

At this historical checkpoint, the public Tailscale Funnel deployment still required an update and fresh external checks. That work was completed in the subsequent public release acceptance record below. The remaining deliverables after public acceptance are the final recording, original screenshots, and portfolio integration.

Full macOS reboot and power-loss recovery have not been tested. Availability depends on the host Mac, its logged-in session, internet connectivity, Tailscale, Colima/PostgreSQL, Ollama, MCP, and the API.

## Public release acceptance — 29 November 2026

The updated public application completed the all-status monthly-order workflow through the production React frontend.

Observed results:
- 23 monthly groups, January 2025 through November 2026.
- 2,618 total orders.
- Peak: June 2026, 220 orders.
- Minimum tie: March and April 2025, 71 orders each.
- Submitted SQL contained no WHERE clause or explicit LIMIT.
- Executed SQL had the expected automatic LIMIT 500 appended by the executor.
- Deterministic all-status monthly trend contract passed.
- Independent model review approved.
- SQL provenance validated; zero unsupported claims and zero missing evidence items.
- All 12 workflow events completed through Finalizer.

This public browser result confirms that the updated application is executing the validated monthly contract against the live self-hosted PostgreSQL service. It complements the 265-test backend suite, 6-test frontend suite, production frontend build, 9/9 Text-to-SQL benchmark, and separate live Qwen monthly validation.

The application is ready for final video and screenshot capture. Full host reboot and power-loss recovery remain untested. Portfolio integration remains outstanding.

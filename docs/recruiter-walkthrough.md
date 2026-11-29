# Self-Hosted Multi-Agent AI Data Analyst
## Recruiter Walkthrough and Engineering Case Study

**Status:** Text-to-SQL benchmark milestone verified; overall product under active development.

## Executive summary

This project implements a local-first agentic analytics workflow that translates natural-language business questions into read-only SQL, executes queries through MCP against PostgreSQL, interprets returned evidence, and independently verifies material claims.

The stack uses Qwen3.5 through local Ollama inference, LangGraph for orchestration, MCP for tool integration, SQLGlot for SQL validation, and PostgreSQL for analytical execution.

The final nine-case benchmark, version 1.0.1, achieved 9/9 correct SQL results, 9/9 table-scope matches, and 9/9 completed and independently verifier-approved workflows. The repository regression suite passed 229 tests.

## Engineering problem and constraints

A reliable natural-language analytics system must do more than produce syntactically valid SQL. It must understand schema relationships, preserve metric definitions, execute safely, interpret values accurately, and distinguish measurements from unsupported explanations.

Development targets an Apple Silicon Mac with 8 GB unified memory and a strict ₹0 infrastructure budget. Inference and application execution are local; paid APIs and paid infrastructure are excluded.

## Architecture

The workflow uses six specialist roles and a deterministic Finalizer:

1. Supervisor: controls routing and bounded retries.
2. Planner: turns the business question into an analysis plan.
3. Schema Researcher: retrieves schema and business context.
4. SQL Specialist: generates read-only SQL.
5. Business Analyst: explains measured results and limitations.
6. Verification Agent: independently checks material claims against evidence.
7. Finalizer: constructs the result from verified workflow state.

LangGraph coordinates the agents. Ollama provides local structured generation. MCP stdio exposes knowledge retrieval and SQL execution. PostgreSQL stores the synthetic analytical dataset.

## Data and analytical correctness

The synthetic ecommerce dataset uses seed 20261125 and contains 12,334 rows, including 2,618 orders and 2,429 completed orders.

Net Merchandise Sales (USD) accounts for quantity, unit price, discounts and the order exchange rate. Quarter comparisons use UTC half-open date intervals. Grouped financial changes are calculated from returned SQL values using Python Decimal rather than model-generated arithmetic.

T2SQL-007 measured these Q2-to-Q3 sales decreases:

| Customer segment | Decrease |
|---|---:|
| Consumer | $29,508.91 |
| Enterprise | $773,197.12 |
| Small Business | $124,628.61 |

The system does not infer demand, churn, marketing effectiveness or other causal drivers unless the evidence measures them.

## SQL safety and evidence integrity

The execution boundary combines SQLGlot validation with a least-privilege read-only PostgreSQL role. Controls include approved table scope, execution timeouts, a 500-row response cap, response-size limits, separate submitted/executed SQL provenance, bounded validator-specific repair, and fail-closed evidence checks.

An automatic response cap is not treated as a source-population filter, aggregate-count restriction or ranking operation. SQL correctness and end-to-end workflow success are evaluated separately. A completed workflow requires Finalizer completion and independent verifier approval.

## Evaluation evidence

| Metric | Final result |
|---|---:|
| SQL generation | 9/9 |
| SQL execution | 9/9 |
| Correct result values and rows | 9/9 |
| Table-scope matches | 9/9 |
| End-to-end verifier-approved workflows | 9/9 |
| Regression tests | 229 passed |

Measured local performance: 99 model calls; mean inference 6.696 seconds per call; mean workflow duration 74.015 seconds; mean database execution 46.823 milliseconds.

Final benchmark report: `artifacts/evaluation-reports/text-to-sql-qwen-final-end-to-end-20261128.json`.

The structured-output fallback for a narrowly validated top-five product query remains available, but it was not invoked in the final nine-case benchmark. T2SQL-009 completed through normal model generation and independent verification.

## Trade-offs and limitations

Local inference preserves the zero-budget design and data locality but constrains memory and token budgets. Specialist prompts, bounded retries, deterministic arithmetic and independent verification address some of these limitations.

The nine-case result is evidence for the defined benchmark, model and dataset seed. It does not establish arbitrary-query accuracy, adversarial robustness, production readiness or performance on other hardware.

## Required next milestones

- Comprehensive ambiguous-question and adversarial failure-mode evaluation.
- Polished accessible frontend and interactive analytical dashboard.
- Validated FastAPI application interface.
- Durable workflow checkpoint persistence across process restarts.
- Accessible deployment within the ₹0 budget.
- Integration into the existing portfolio website.
- Demonstration video, screenshots and broader latency, throughput and memory measurements.
- Production-grade telemetry and multi-user operations.

## Reproducibility

Install and validate:

    uv sync
    uv run ruff check .
    uv run pytest -q

Run the full local Qwen benchmark:

    uv run python scripts/evaluate_text_to_sql_qwen.py --output artifacts/evaluation-reports/my-qwen-evaluation.json

## Live API demonstration

The FastAPI application exposes the multi-agent workflow over HTTP. A live request asking for the record count in business.orders returned 2,618 using an unfiltered COUNT(*) query. The SQL executor appended its automatic LIMIT 500, but deterministic validation correctly established that this did not limit the source rows counted.

The live request completed through the Finalizer. The deterministic evidence check and independent Verification Agent approved the result, with no unsupported claims or missing evidence. The full repository suite passed 237 tests and Ruff passed.

The API is locally validated. A polished frontend, secure public deployment, and portfolio integration remain project milestones.

## React frontend demonstration

A responsive React analyst workspace now provides a natural-language query composer, API connection status, result table, business findings and limitations, submitted and executed SQL, independent verification status, and multi-agent execution trace.

A live browser request successfully queried the local PostgreSQL database and displayed 2,618 order records. The UI showed the approved evidence check and verifier result. Four frontend integration tests passed, covering verified results, verifier rejection, API errors, and API health failures. ESLint and the Vite production build also passed.

The automated frontend tests mock HTTP responses; the actual local backend path was separately validated in the browser. Public deployment, access control, and portfolio integration are not yet complete.

## Production application demonstration

The compiled React application is served directly by FastAPI, with same-origin API calls. A live browser request against the production build queried the local PostgreSQL database and returned 2,618 records from business.orders. The interface showed the submitted and executed SQL, result table, limitations, deterministic evidence check, independent Verification Agent approval, and all 12 execution-trace events through the Finalizer.

Validation: 241 Python tests and four React tests passed. Ruff, ESLint, TypeScript, and the Vite production build passed. Local production HTML, JavaScript, CSS, favicon, icon sprite, and API health checks returned HTTP 200. External HTTPS access and portfolio integration remain outstanding.

## Protected external demonstration

The production application was tested through an externally reachable HTTPS Quick Tunnel with email One-Time PIN authentication. After authentication, a real browser request returned 2,618 records from the locally hosted business.orders table. The application presented the business summary, SQL provenance, limitations, and approved deterministic and independent verification evidence.

The external demo is temporary and currently restricted to the configured email recipient. The local Mac and tunnel must remain running. It is not represented as a permanently hosted or guaranteed-uptime service.

## Deployment hardening evidence

The API applies a single-request inference policy and rejects concurrent analysis submissions with HTTP 429 and Retry-After rather than allowing an unbounded queue. Baseline browser security headers are applied to responses. The latest validation reported 243 passing Python tests and four passing frontend tests, with Ruff, ESLint, TypeScript, and the Vite production build passing.

## API implementation milestone — 2026-11-28

The multi-agent workflow is now accessible through a FastAPI HTTP interface. A live request to count business.orders returned 2,618 records and passed independent verification.

The API preserves the distinction between submitted SQL and executed SQL, including the executor-added LIMIT 500. Deterministic aggregate-count validation confirms that this output limit does not restrict the source records counted.

Validation evidence: 246 automated tests passed, Ruff passed, and the live API contract assertion passed. The current service is a localhost development deployment; public deployment and frontend integration remain outstanding.

## 2026-11-28 - Verified benchmark and API walkthrough

The application exposes the multi-agent analytics workflow through FastAPI. A live request counted 2,618 records in business.orders and passed independent verification, including deterministic aggregate-count validation and SQL-limit provenance checks.

The saved Qwen benchmark report records 9/9 SQL-correct cases and 9/9 end-to-end passes. Each case includes bounded verifier diagnostics. The report records 99 model calls and 18 MCP calls.

The current API is a localhost development service. Frontend integration, public deployment, and deployment hardening remain outstanding.

## Live browser validation — 2026-11-28

### Demonstrated workflow

Question: How many order records are currently in `business.orders`?

The live browser demonstration was completed in both Automatic SQL mode and General SQL mode.

Observed evidence:
- Result: 2,618 records, returned as one aggregate row.
- SQL: unfiltered `COUNT(*)`; the execution layer appends `LIMIT 500` to bound returned rows, not source rows counted.
- Business summary and limitations are visible in the Results view.
- Submitted SQL and executed SQL are inspectable in the SQL view.
- The 12-event execution trace shows schema research, SQL execution, analysis, independent verification, and finalization.
- Deterministic evidence validation and independent model review both approved the result in both modes.

The local browser integration is validated. Public deployment, final recording, final screenshots, and portfolio integration are still release milestones, not completed claims.

## Authenticated production-mode demonstration — 29 November 2026

### Demonstrated workflow
1. Open the production-built React application served by FastAPI.
2. Sign in through the application login screen.
3. Submit a natural-language question asking for the count of records in business.orders.
4. Inspect the business summary, key finding, limitations, returned aggregate data, submitted SQL, executed SQL, and agent execution trace.
5. Inspect deterministic evidence checks and independent Verification Agent approval.

### Verified result
The system returned 2,618 order records from an unfiltered COUNT(*) query. It explained that the count reflects table state at query execution time. The executor appended LIMIT 500 to bound returned rows; the independent deterministic check confirmed that this did not restrict the source rows counted. One aggregate result row was returned. All 12 workflow events were rendered, including planning, schema research, SQL execution, business analysis, verification, and finalization. The verification report recorded zero unsupported claims and zero missing evidence items.

### Authentication and validation evidence
The production-mode API required authentication. A request without credentials returned HTTP 401, and the configured credentials were accepted. The full browser workflow completed through the production-built frontend.

At this milestone, backend validation passed with 250 tests; frontend validation passed with 6 tests; Ruff, ESLint, TypeScript compilation, and the Vite production build all passed.

### Honest deployment status
This is a verified local production-mode demonstration, not yet a publicly deployed service. Public HTTPS access, external-browser testing, operating availability, a final demo recording, screenshots, and portfolio integration are still required before the project is described as publicly deployed.

<!-- deployment-recovery-2026-11-29 -->
## Deployment and recovery validation — 29 November 2026

The application is publicly reachable through Tailscale Funnel at the project demo URL. Public traffic is forwarded to a FastAPI process supervised by a macOS user LaunchAgent and served through a private Unix-socket path.

The startup script checks PostgreSQL health and the local Ollama endpoint before starting Uvicorn. Colima is registered through Homebrew Services, and PostgreSQL uses the `unless-stopped` restart policy.

A controlled API restart was demonstrated. The LaunchAgent recovered, local health returned OK, authentication remained mandatory, unauthenticated analysis returned HTTP 401, and public HTTPS health recovered. The existing public hostname remained unchanged.

The managed API also completed an authenticated order-count analysis with a result of 2,618 records, deterministic evidence validation, independent model approval, and a 12-event agent trace.

The host is configured not to idle-sleep while connected to AC power. This is a self-hosted demonstration and depends on the Mac and its local services remaining available. Full reboot and power-loss recovery remain untested.

## Validated release candidate — 29 November 2026

### End-to-end capability

The self-hosted multi-agent analyst translates natural-language business questions into read-only PostgreSQL queries, retrieves schema context, validates SQL provenance and evidence, derives business findings, and subjects material claims to an independent Verification Agent.

A live all-status monthly trend scenario demonstrates scope enforcement. The request asks for every order across every calendar month. A deterministic contract replaces potentially scope-drifting SQL with an unfiltered monthly aggregation and rejects status predicates, date predicates, or extra grouping dimensions. Monthly totals and extrema are calculated from validated database rows.

The live Qwen + LangGraph + MCP + PostgreSQL run returned 23 months and reconciled to 2,618 orders. June 2026 was highest at 220 orders. March and April 2025 tied for the minimum at 71. Both deterministic evidence checks and independent verification passed.

### Measured evaluation

The final nine-case Qwen Text-to-SQL benchmark passed 9/9 end-to-end. SQL generation, tool invocation, execution, result accuracy, value-level accuracy, table-scope accuracy, and workflow completion each passed 9/9.

The benchmark used 99 model calls and 18 MCP calls. Mean workflow duration was 77,876.504 ms per case; mean model inference was 7,045.047 ms per call; mean database execution was 39.998 ms per case.

The backend suite passed 265 tests. The frontend passed 6 Vitest tests, ESLint, TypeScript compilation, and the Vite production build.

### Deployment and recording status

The self-hosted public deployment has previously passed HTTPS health and authentication checks. The latest locally validated source revision still needs a controlled rollout and fresh public-browser verification before it is used for the final recording.

The final video, unedited screenshots, and portfolio showcase remain outstanding. Full Mac reboot and power-loss recovery have not been tested. Public availability depends on the host Mac, its logged-in session, internet connectivity, Tailscale, Colima/PostgreSQL, Ollama, and the API/MCP processes.

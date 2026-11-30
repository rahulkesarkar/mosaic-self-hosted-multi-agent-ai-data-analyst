# Mosaic — Recruiter Walkthrough and Engineering Case Study

**Status — 30 November 2026:** Core application and benchmark validated; authenticated public self-hosted demonstration accepted on 29 November 2026. The edited 9:46 walkthrough, 11 screenshots, GitHub README evidence gallery, and portfolio case study are published.

## Executive summary

Mosaic is a self-hosted, multi-agent AI data analyst. It accepts a business question in natural language, retrieves database context, generates read-only SQL, validates and executes it against PostgreSQL, interprets the returned evidence, and independently verifies the result before finalization.

The project combines local Qwen inference through Ollama, LangGraph orchestration, MCP tool integration, PostgreSQL with pgvector, SQLGlot validation, a FastAPI application boundary, and a React/TypeScript frontend.

The objective is not simply to make a model write SQL. It is to make the whole path from business question to answer controlled, traceable, testable, and explicit about limitations.

## Motivation and problem framing

My Business Analyst experience exposed the repetitive work between a business question and a defensible answer: understanding the metric, finding the right tables, writing SQL, checking scope, reconciling figures, and communicating the result.

Mosaic explores how natural-language interaction and specialized AI agents can reduce that friction without treating a fluent model response as proof. The dataset is synthetic; this is a portfolio engineering project, not a deployment at a former employer or a claim of measured enterprise time savings.

## Architecture

LangGraph coordinates six LLM-driven roles:

1. **Supervisor** — routes tasks and controls bounded progression.
2. **Planner** — converts the question into an analytical plan.
3. **Schema Researcher** — retrieves schema and business definitions.
4. **SQL Specialist** — generates analytical SQL.
5. **Business Analyst** — interprets executed rows and states limitations.
6. **Verification Agent** — independently checks claims, evidence, result structure, and SQL provenance.

A deterministic **Finalizer** assembles the final response from workflow state; it is not a seventh LLM role. MCP stdio exposes controlled knowledge retrieval and read-only database execution. The application runs against a local PostgreSQL database.

## Engineering differentiators

### 1. SQL safety and execution provenance

Model-generated SQL is treated as untrusted input. SQLGlot parses and validates it before execution. PostgreSQL access uses a restricted analytics_reader role, separate from the bootstrap administrator. The executor applies execution controls and caps returned rows at 500.

Mosaic preserves the original submitted SQL separately from the validated/executed SQL. It also records whether the submitted query contained an explicit LIMIT and whether the executor applied the default row limit. This avoids confusing a response-size limit with the number of source records counted by an aggregate query.

### 2. Deterministic all-status monthly contract

A live model initially introduced an order-status filter into a request for all orders. The query executed successfully but changed the population being measured.

The correction is a narrowly scoped deterministic contract for explicit all-status, all-date monthly order counts. It validates the submitted SQL, rejects status/date predicates and extra grouping dimensions, requires the expected month/count aggregation, validates unique chronological month keys and nonnegative counts, reconciles the full total, and derives peak/minimum directly from validated rows.

The Verification Agent cannot approve this report unless the deterministic contract passes. Independent model approval does not override a deterministic scope failure.

### 3. Evidence-based answer construction

The Verification Agent checks the execution evidence and model review. Missing or contradictory evidence fails closed. The Finalizer constructs the response from verified workflow state rather than trusting free-form model text.

## Measured evaluation

### Nine-case Qwen Text-to-SQL benchmark

**Report:** artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json

| Metric | Result |
|---|---:|
| End-to-end cases passed | **9/9** |
| SQL generation | 9/9 |
| Tool invocation | 9/9 |
| SQL execution | 9/9 |
| Result and value accuracy | 9/9 |
| Table-scope accuracy | 9/9 |
| Workflow completion | 9/9 |
| SQL validation rejections | 0 |
| Model calls | 99 |
| MCP calls | 18 |
| Mean workflow duration | 77,876.504 ms per case |
| Mean model inference | 7,045.047 ms per call |
| Mean database execution | 39.998 ms per case |

The timings are measured on the local Mac for this benchmark configuration. They are not generalized latency guarantees. Most elapsed time comes from local model inference and agent orchestration rather than database execution.

### Separate live monthly-trend acceptance

The real local Qwen + LangGraph + MCP stdio + PostgreSQL workflow returned 23 monthly groups from January 2025 to November 2026 and reconciled to 2,618 orders. June 2026 was the peak at 220; March and April 2025 tied at 71.

The run used 11 model calls, two MCP calls, one SQL execution, and no retry. The deterministic contract, SQL provenance, and independent Verification Agent approval passed.

The authenticated public production frontend subsequently completed the same scenario. It returned 23 groups, 2,618 total orders, the same extrema, all 12 workflow events through the Finalizer, zero unsupported claims, and zero missing evidence items.

### Automated validation

- Backend: 265 pytest tests passed.
- Frontend: 6 Vitest tests passed.
- Ruff lint passed.
- ESLint passed.
- TypeScript project compilation passed.
- Vite 8.4.0 production build passed.

These are recorded outcomes for the validated release candidate. Re-running the suites on a new environment is required to establish results there.

## Deployment and operational boundaries

The public demonstration is served by FastAPI from a self-hosted Mac. The compiled React application and API are same-origin. A macOS user LaunchAgent supervises the API through a private Unix socket; Tailscale Funnel provides HTTPS ingress. HTTP Basic authentication is required.

The service depends on the host Mac, its logged-in session, internet connectivity, Tailscale, Colima/PostgreSQL, Ollama, MCP, and the API process. Controlled API restart and public health/authentication recovery were validated. Full operating-system reboot and power-loss recovery have not been demonstrated. This is not a multi-region or guaranteed-uptime cloud service.

The current public application URL is https://mosaic-analyst-demo.tail54a501.ts.net. Authentication is required; credentials are not included in this repository.

## Reproduction and review

See the root README for prerequisites, local development setup, validation commands, and the clean-install knowledge-index limitation.

Useful review paths:

- src/multi_agent_ai_data_analyst/agents/langgraph_workflow.py
- src/multi_agent_ai_data_analyst/sql_validation.py
- src/multi_agent_ai_data_analyst/database/executor.py
- src/multi_agent_ai_data_analyst/mcp_server.py
- scripts/validate_monthly_trend_qwen.py
- artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json

## Resume-oriented project summary

- Built a self-hosted six-role multi-agent Text-to-SQL application using Qwen3.5, LangGraph, MCP, PostgreSQL, FastAPI, and React; passed all 9 cases in a defined end-to-end benchmark with exact result and table-scope checks.
- Implemented SQLGlot validation, restricted read-only database access, auditable submitted/executed SQL provenance, deterministic monthly-scope verification, and independent evidence review; validated with 265 backend and 6 frontend tests.

These bullets describe the measured scope. They do not claim arbitrary-query accuracy, enterprise deployment, or measured business ROI.

## Published demo media and portfolio

- **Edited 9:46 walkthrough:** https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/download/mosaic-demo-2026-11-30/mosaic-final-demo.mp4
- **GitHub Release:** https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/tag/mosaic-demo-2026-11-30
- **Recruiter-facing portfolio case study:** https://rahulkesarkar.github.io/projects/mosaic.html
- **Mosaic repository screenshot evidence:** `artifacts/demo/screenshots/` (11 PNG files)
- **Portfolio screenshot gallery:** the case-study page references the 11 PNG files directly from `artifacts/demo/screenshots/` in this repository; no duplicate image folder is stored in the portfolio repository.

The video is a release asset rather than a Git-tracked binary. Its uploaded size is 169,851,858 bytes. The local original and staged upload had identical SHA-256 values.

## Remaining operational validation

- Validate full macOS reboot and power-loss recovery if stronger operational availability claims are needed.
- Keep the demo's self-hosted availability and access constraints explicit. The host Mac, logged-in session, network, Tailscale Funnel, PostgreSQL, Ollama and API must remain available.

The published media and portfolio page are now part of the project evidence; no claim of guaranteed uptime or arbitrary-query accuracy is made.
# Mosaic — Self-Hosted Multi-Agent AI Data Analyst

Mosaic is a local-first, self-hosted analytics application that turns natural-language business questions into read-only SQL, executes the analysis against PostgreSQL, and returns evidence-backed findings with SQL provenance and an auditable agent trace.

It is built around a practical engineering principle: language models provide flexible reasoning, while independently enforced controls validate SQL scope, execution provenance, and evidence before an answer is approved.

## Live demonstration

**[Open the Mosaic application](https://mosaic-analyst-demo.tail54a501.ts.net)**

The demo is self-hosted on an Apple Silicon Mac and protected by HTTP Basic authentication. Access credentials are not published in this repository. Availability depends on the host Mac, its logged-in session, network connection, and local model/database services.

## Current verified release snapshot — 29 November 2026

| Area | Verified result |
|---|---:|
| Qwen Text-to-SQL benchmark | **9/9 end-to-end cases passed** |
| SQL generation / execution / result accuracy / value accuracy / table scope / workflow completion | **9/9 each** |
| Model calls across benchmark | 99 |
| MCP tool calls across benchmark | 18 |
| Mean end-to-end workflow duration | 77.877 seconds per case |
| Mean model inference duration | 7.045 seconds per model call |
| Mean database execution duration | 39.998 ms per case |
| Backend regression suite | **265 passed** |
| Frontend test suite | **6 passed** |
| Ruff / ESLint / TypeScript / production build | Passed |
| Live all-status monthly trend | 23 groups; 2,618 orders reconciled |
| Public production browser acceptance | Passed |

The nine-case benchmark is recorded in **artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json**. It evaluates a defined set of questions on a synthetic dataset, using the local Qwen model and the recorded Mac runtime. These results are not a claim of 100% accuracy on arbitrary business questions, schemas, or production workloads.

### Live monthly-trend acceptance

A separate live Qwen + LangGraph + MCP stdio + PostgreSQL run verified an all-status monthly order-count request:

- 23 monthly groups from January 2025 through November 2026.
- 2,618 orders reconciled across all returned groups.
- Peak: June 2026, 220 orders.
- Minimum: March and April 2025, tied at 71 orders.
- No status or date predicate in the submitted SQL.
- Deterministic monthly contract passed; independent model review approved; SQL provenance validated.
- Zero unsupported claims, zero missing evidence items, and all 12 workflow events completed through the Finalizer.

The public production frontend subsequently completed the same monthly workflow and returned the same reconciled result.

## What Mosaic does

1. Accepts a natural-language analytical question.
2. Plans the investigation and retrieves schema/business context.
3. Generates SQL with a locally hosted language model.
4. Validates the SQL independently before execution.
5. Executes through a restricted PostgreSQL reader role using an MCP tool.
6. Interprets the returned rows and records supporting evidence.
7. Checks the analysis with deterministic contracts and an independent Verification Agent.
8. Builds the final response from verified workflow state.

## Agent architecture

LangGraph coordinates six LLM-driven roles and a deterministic Finalizer:

| Component | Responsibility |
|---|---|
| Supervisor | Routes work between specialists and controls bounded workflow progression |
| Planner | Converts the question into a structured analytical plan |
| Schema Researcher | Retrieves database schema and business context |
| SQL Specialist | Produces analytical SQL for validation and execution |
| Business Analyst | Interprets database results and states limitations |
| Verification Agent | Independently checks claims, evidence, result structure, and SQL provenance |
| Finalizer | Constructs the response from verified workflow state; it is not a seventh LLM role |

The MCP server exposes controlled tools for business-knowledge retrieval, read-only SQL execution, and the sales-analysis workflow.

## Safety and evidence controls

- **SQL parsing and policy:** SQLGlot parses and validates submitted SQL before it reaches PostgreSQL.
- **Database least privilege:** analytical queries use the dedicated analytics_reader role, not the database bootstrap administrator.
- **Read-only execution:** PostgreSQL role privileges and transaction settings provide database-side enforcement in addition to application validation.
- **Execution limits:** the executor enforces a statement timeout and a maximum returned-row limit of 500.
- **SQL provenance:** the system preserves submitted SQL separately from executed SQL, and records whether a LIMIT was explicit or applied by the executor.
- **Fail-closed verification:** missing or contradictory execution evidence prevents approval.
- **Deterministic monthly contract:** the explicit all-status monthly order-count request is narrowly recognized; the contract rejects status/date predicates and extra grouping dimensions, validates monthly keys and counts, reconciles the total, and derives extrema from validated rows. A model approval cannot override a failed deterministic contract.
- **Production authentication:** the public API requires HTTP Basic authentication over HTTPS.
- **Bounded admission:** the API permits one analysis at a time; a concurrent analysis request is rejected rather than queued without bound.

The deterministic monthly contract is intentionally narrow. It does not imply that every possible natural-language request has a bespoke deterministic contract.

## Technology stack

| Layer | Technology |
|---|---|
| Language/runtime | Python 3.12 |
| Dependency management | uv |
| Agent orchestration | LangGraph |
| Local inference | Ollama — Qwen3.5 2B Q4_K_M |
| Tool protocol | MCP over stdio |
| Database | PostgreSQL 18 |
| Vector retrieval | pgvector 0.8.7; Nomic embedding model |
| Database access | SQLAlchemy, Psycopg |
| SQL validation | SQLGlot |
| API | FastAPI |
| Frontend | React 19, TypeScript, Vite 8 |
| Testing/quality | pytest, Vitest, Ruff, ESLint, TypeScript |

The dataset is synthetic e-commerce data generated with seed **20261125**. The reference database contains 2,618 orders, of which 2,429 are completed. No real-company or customer data is represented.

## Repository layout

- **src/** — API, agent workflow, SQL safety, database access, MCP tools, retrieval, and synthetic-data generation.
- **frontend/** — React analyst workspace and frontend tests.
- **database/** — PostgreSQL DDL, seed loader, and database instructions.
- **artifacts/seed_data/** — versioned synthetic CSV fixture and evaluator-only ground truth.
- **artifacts/evaluation-reports/** — benchmark and validation reports.
- **scripts/** — setup, validation, live workflow, and deployment helpers.
- **tests/** — backend unit, integration-contract, security, and workflow tests.
- **docs/** — architecture, data model, engineering decisions, test evidence, recruiter walkthrough, and recording runbook.

## Local development setup

### Prerequisites

The verified deployment target is an Apple Silicon Mac. A fresh environment needs Python 3.12, uv, Node.js/npm, Homebrew, Ollama, and the local Docker/Compose runtime supplied through Colima. The project does not require a paid model API.

### Clone and install dependencies

\`\`\`bash
git clone https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst.git
cd mosaic-self-hosted-multi-agent-ai-data-analyst
uv sync
npm ci --prefix frontend
\`\`\`

### Prepare PostgreSQL

The repository includes the deterministic seed CSV files, so a separate data-generation step is not required for the reference fixture.

\`\`\`bash
bash scripts/install_local_container_tools.sh
uv run python scripts/create_local_env.py
bash scripts/start_database.sh
bash scripts/apply_database_schema.sh
bash scripts/load_synthetic_seed.sh
bash scripts/create_analytics_reader.sh
bash scripts/test_analytics_reader_permissions.sh
\`\`\`

The environment-creation script generates private local PostgreSQL credentials in .env and refuses to overwrite an existing file. Keep .env out of version control.

### Install local models

With Ollama installed and running:

\`\`\`bash
ollama pull qwen3.5:2b-q4_K_M
ollama pull nomic-embed-text:v1.5
\`\`\`

### Run the API and frontend in development

Start the API in one terminal from the repository root:

\`\`\`bash
APP_ENV=development APP_AUTH_REQUIRED=false uv run uvicorn multi_agent_ai_data_analyst.api:app --host 127.0.0.1 --port 51368
\`\`\`

Start the Vite development server in a second terminal:

\`\`\`bash
cd frontend
npm run dev
\`\`\`

Open **http://127.0.0.1:5173**. The Vite development proxy forwards /api requests to the loopback API on port 51368. Development mode above deliberately binds to loopback and disables application authentication; do not expose this development server to an untrusted network. The public deployment uses a separate authenticated production configuration.

### Fresh-install knowledge-index note

The development instructions above prepare the business schema, synthetic records, and reader role. The clean-install RAG-index limitation below still applies: the API process may start before the knowledge store is provisioned, but analysis requests that depend on schema/business retrieval are not fully reproducible until the dedicated knowledge tables and role have been created and populated.

The validated deployed instance has a populated pgvector knowledge index. The repository includes the ingestion implementation, but a fully empty database still requires the dedicated knowledge_ingester role, its private KNOWLEDGE_INGESTER_PASSWORD, and the knowledge.documents/chunks tables to be provisioned before scripts/ingest_knowledge.py can rebuild the index. Those objects are not currently created by the general analytics-reader bootstrap script. Do not treat the CSV/database setup commands above as a complete one-command rebuild of the deployed RAG index. This boundary is documented rather than hidden.

## Validation commands

From the repository root:

\`\`\`bash
uv run ruff check src tests scripts
uv run pytest -q
\`\`\`

For the frontend:

\`\`\`bash
cd frontend
npm ci
npm run lint
npm test
npm run build
\`\`\`

The recorded release results are 265 backend tests and 6 frontend tests, with Ruff, ESLint, TypeScript compilation, and the Vite production build passing. Re-running tests on another machine produces that machine's actual result; the historical counts are not a guarantee for an untested environment.

The dedicated live monthly verification can be run on the configured local instance:

\`\`\`bash
uv run python scripts/validate_monthly_trend_qwen.py
\`\`\`

This command invokes the local model, LangGraph workflow, stdio MCP server, and PostgreSQL. It is not a mock-only test and may take substantially longer than the unit suite.

## Deployment model and limitations

The public demonstration is self-hosted. FastAPI serves the compiled React frontend and API from the same origin. A macOS user LaunchAgent supervises the API through a private Unix socket, and Tailscale Funnel provides HTTPS ingress. PostgreSQL and Ollama remain on the host Mac.

Known operational limitations:

- The host Mac must remain powered, awake, logged in, and connected.
- Full macOS reboot and power-loss recovery have not been demonstrated.
- This is not a replicated cloud service and has no uptime guarantee.
- One analysis runs at a time; local inference latency dominates database execution time.
- The benchmark covers nine defined questions and one synthetic seed, not arbitrary schemas or adversarial production traffic.
- The clean-install path for rebuilding the separate pgvector knowledge index still requires dedicated role/table provisioning, as noted above.

## Documentation

- [Architecture](docs/architecture.md)
- [Data model](docs/data-model.md)
- [Database setup](database/README.md)
- [Engineering notes and validation history](docs/engineering-notes.md)
- [Engineering decisions](docs/engineering-decisions/)
- [Recruiter walkthrough and case study](docs/recruiter-walkthrough.md)
- [Demo recording and evidence runbook](docs/demo-recording-runbook.md)

## Project status

The authenticated public demo, core multi-agent workflow, backend/frontend test suites, nine-case benchmark, and all-status monthly verification have been validated. The final recording, actual unedited screenshots, and portfolio website integration remain outstanding.

# System Architecture

**Project:** Mosaic — Self-Hosted Multi-Agent AI Data Analyst
**Architecture snapshot:** 29 November 2026
**Status:** Core application implemented; authenticated public monthly-trend acceptance passed.
**Runtime:** FastAPI serves the compiled React application and API; LangGraph coordinates local Ollama agents and stdio MCP tools; PostgreSQL 18/pgvector remains on the self-hosted Mac.

> This document contains both the as-built architecture and dated design/implementation notes. Where an older section describes a capability as planned, interpret it as the state at that historical checkpoint. The current release snapshot and acceptance evidence are recorded below and in docs/engineering-notes.md.

---

## 1. Project Overview

The Self-Hosted Multi-Agent AI Data Analyst is a local-first agentic analytics system designed to translate natural-language business questions into validated SQL queries, execute controlled analytical workflows, verify results, and generate evidence-backed business insights.

The system is intended to handle both straightforward analytical questions and multi-step business investigations.

### Example business question

"Our revenue dropped last quarter. Investigate why, identify the products and customer segments responsible, compare the results with the previous quarter, and explain your findings with charts."

This question requires multiple analytical operations, including:

- Understanding the business objective.
- Identifying the relevant metrics and time periods.
- Retrieving database schema and business definitions.
- Decomposing the investigation into analytical tasks.
- Generating and validating SQL queries.
- Executing queries against approved database objects.
- Comparing actual results across reporting periods.
- Verifying findings.
- Producing visualizations and explanations.

The system must not treat an LLM-generated explanation as verified business evidence. Analytical claims must be supported by executed queries and independently checked results.

---

## 2. Engineering Objectives

The system is designed around the following objectives:

1. Support natural-language business analytics.
2. Orchestrate specialized analytical tasks through a stateful multi-agent workflow.
3. Retrieve database metadata and business knowledge through RAG.
4. Generate PostgreSQL queries using a locally hosted language model.
5. Validate generated SQL independently of the LLM.
6. Execute approved analytical queries using restricted database permissions.
7. Verify numerical calculations and analytical conclusions.
8. Generate structured findings and visualizations.
9. Support reusable tool integrations through MCP.
10. Provide reproducible testing, evaluation and observability.

---

## 3. Architectural Principles

### 3.1 Local-first execution

The validated system runs locally on an Apple Silicon Mac. The public HTTPS endpoint is an authenticated tunnel to the self-hosted application; inference and database execution remain on the host.

Development constraints:

- 8 GB unified memory.
- Strict INR 0 budget.
- No paid model APIs.
- No paid cloud infrastructure.
- No external inference services.
- Local database and model execution.

### 3.2 Deterministic controls

Critical operations must not depend exclusively on LLM instructions.

Examples:

- Date-boundary calculations use deterministic Python logic.
- SQL permissions are enforced by application validation and PostgreSQL.
- Database execution limits are enforced independently.
- Numerical comparisons are computed and tested using Python.
- Chart specifications are validated before rendering.

### 3.3 Modular architecture

Application components should have clear responsibilities and explicit interfaces.

We will avoid unnecessary frameworks, duplicated functionality and independent services that do not provide measurable value.

### 3.4 Evidence-based engineering

Performance and quality improvements must be measured against a documented baseline.

All benchmark results must be reproducible and distinguish actual implementation results from planned or simulated capabilities.

---

## 4. High-Level Architecture

The proposed system contains the following layers:

### 4.1 User Interface

Planned technology: Streamlit.

Responsibilities:

- Accept business questions.
- Display analytical findings.
- Display generated charts.
- Show SQL queries and relevant execution information.
- Support approval workflows when required.

### 4.2 API Layer

Planned technology: FastAPI.

Responsibilities:

- Expose application endpoints.
- Validate request and response schemas.
- Coordinate application-level execution.
- Handle errors and API responses.
- Provide a boundary between the interface and analytical workflow.

### 4.3 Agent Orchestration Layer

Planned technology: LangGraph.

Responsibilities:

- Maintain shared workflow state.
- Route tasks between specialized nodes.
- Control execution order.
- Handle conditional branches.
- Manage bounded retries.
- Support human approval and workflow resumption.
- Record execution outcomes.

The initial design uses a supervisor-based graph.

Agents will primarily be specialized graph nodes sharing one application state. They do not need to be separate processes or separate model instances.

### 4.4 Tool and Service Layer

Responsibilities:

- Retrieve database schema.
- Search business definitions.
- Search SQL examples.
- Validate SQL.
- Execute approved read-only queries.
- Return structured query results.
- Generate validated chart specifications.

The same application services should be reusable by LangGraph and the MCP server.

### 4.5 Data Layer

Planned technologies:

- PostgreSQL for business data and application persistence.
- pgvector for vector retrieval.

Responsibilities:

- Store synthetic business data.
- Store database metadata.
- Store business definitions and KPI documentation.
- Store SQL examples.
- Store vector embeddings.
- Support application persistence and workflow checkpoints when implemented.

### 4.6 Model Inference Layer

Technology: Ollama.

Selected primary model candidate: Qwen3.5 2B Q4_K_M.

The model is intended to support:

- Business-question interpretation.
- Analytical planning.
- SQL generation.
- Structured responses.
- Tool selection.
- Analytical explanation.

This model has passed initial local smoke tests for basic SQL generation, JSON Schema-constrained output and a simulated tool-calling round trip.

These tests do not establish production readiness or complex Text-to-SQL accuracy. Broader evaluation and real database execution remain pending.

---

## 5. Proposed Agent Responsibilities

### 5.1 Supervisor Agent

Responsibilities:

- Coordinate the analytical workflow.
- Route work to appropriate nodes.
- Track the overall task state.
- Manage conditional transitions.
- Enforce workflow limits.
- Handle failure and recovery paths.

### 5.2 Planner Agent

Responsibilities:

- Interpret the user's business objective.
- Identify required metrics.
- Break complex requests into analytical tasks.
- Determine dependencies between tasks.
- Produce a structured investigation plan.

### 5.3 Schema Research Agent

Responsibilities:

- Retrieve actual database schema information.
- Identify relevant tables and columns.
- Retrieve business definitions.
- Retrieve KPI definitions.
- Retrieve relevant SQL examples.
- Provide evidence for SQL generation.

Database metadata is authoritative for actual schema information. Vector retrieval is used to identify potentially relevant business knowledge and documentation.

### 5.4 SQL Generation Agent

Responsibilities:

- Convert analytical tasks into PostgreSQL queries.
- Use retrieved schema and business definitions.
- Produce structured SQL proposals.
- Respect the supported SQL dialect.
- Avoid inventing tables, columns and relationships.

The agent proposes queries. It does not independently authorize their execution.

### 5.5 SQL Validation and Execution Services

These are deterministic application components, not LLM-controlled security boundaries.

Responsibilities:

- Parse SQL.
- Enforce statement-type restrictions.
- Enforce table and column policies.
- Reject multiple statements where unsupported.
- Reject prohibited operations.
- Enforce execution limits.
- Execute approved queries using a restricted database role.
- Return structured results and metadata.

### 5.6 Data Analyst Agent

Responsibilities:

- Interpret query results.
- Compare reporting periods.
- Identify trends and anomalies.
- Identify contributing products and customer segments.
- Produce evidence-linked analytical observations.

### 5.7 Verification Agent

Responsibilities:

- Check findings against actual query results.
- Verify numerical consistency.
- Identify unsupported conclusions.
- Detect contradictions.
- Request additional analysis when evidence is insufficient.

### 5.8 Visualization Component

Responsibilities:

- Select an appropriate chart type.
- Produce structured chart specifications.
- Validate chart data references.
- Render charts using Plotly.

Chart rendering is a deterministic application operation. The model may propose chart specifications but cannot independently validate their correctness.

---

## 6. Proposed End-to-End Workflow

The initial analytical workflow is:

1. Receive a business question.
2. Validate the request.
3. Send the question to the planner.
4. Produce a structured investigation plan.
5. Retrieve relevant database schema and business definitions.
6. Generate SQL for the required analytical task.
7. Validate the SQL independently.
8. Reject unsafe SQL or request a bounded correction.
9. Request human approval when the configured policy requires it.
10. Execute approved SQL using restricted database permissions.
11. Return structured results.
12. Verify calculations and findings.
13. Generate evidence-backed business explanations.
14. Produce validated visualization specifications.
15. Return the final analytical report.

A failed validation must never be bypassed automatically.

Retries must be bounded. Repeated failures must produce a controlled error rather than an endless agent loop.

---

## 7. SQL Security Architecture

SQL security is a primary system requirement.

We will enforce multiple independent layers.

### 7.1 Application-level SQL validation

Planned technology: SQLGlot.

Validation responsibilities include:

- SQL parsing.
- PostgreSQL dialect enforcement.
- Single-statement enforcement.
- Allowed statement-type enforcement.
- Table and column allowlists.
- Prohibited operation detection.
- Query policy enforcement.

Parsing successfully does not prove that a query is semantically correct or executable.

### 7.2 Database permissions

PostgreSQL will use a dedicated analytical database role.

The execution role must receive only the necessary SELECT permissions on approved analytical objects.

It must not receive permission to modify data, change schema or administer the database.

### 7.3 Execution controls

Planned controls include:

- Read-only transactions.
- Statement timeouts.
- Lock timeouts.
- Result-size limits.
- Controlled connection settings.
- Query execution error handling.

Database permissions and transaction restrictions are independent of the LLM's generated instructions.

Human approval cannot override a hard security rejection.

---

## 8. RAG and Knowledge Retrieval

Planned technologies:

- PostgreSQL.
- pgvector.
- Local embedding model.
- Hybrid retrieval where justified.
- Optional reranking after baseline evaluation.

The initial retrieval knowledge base will contain:

1. Database schema documentation.
2. Table and column descriptions.
3. Business terminology.
4. KPI definitions.
5. Business calculation rules.
6. Approved SQL examples.

Actual database metadata will be retrieved from PostgreSQL rather than inferred from embeddings.

The retrieval system will be evaluated using a fixed benchmark containing relevant and irrelevant retrieval cases.

Retrieval accuracy and its contribution to SQL execution accuracy will be measured separately.

---

## 9. MCP Integration

Planned technology: Python MCP SDK.

The MCP server will expose reusable analytical tools.

Proposed tools:

| Tool | Responsibility |
|---|---|
| get_database_schema | Retrieve actual database metadata |
| search_business_definitions | Search KPI and business documentation |
| search_sql_examples | Retrieve relevant SQL examples |
| execute_readonly_sql | Execute policy-approved SQL |
| get_query_metadata | Return execution metadata |
| generate_chart_spec | Produce validated chart specifications |

MCP is a tool interoperability protocol, not a database security mechanism.

MCP tools must call the same protected application services used by the LangGraph workflow.

Database security logic must not be duplicated or weakened in MCP handlers.

---

## 10. State, Checkpointing and Memory

Planned technology: LangGraph state and checkpointing.

The workflow state will contain only information required to complete and audit the current analytical task.

Potential state fields include:

- Request identifier.
- Original business question.
- Investigation plan.
- Retrieved schema information.
- Retrieved business definitions.
- Generated SQL.
- SQL validation results.
- Query execution metadata.
- Query results.
- Verification findings.
- Chart specifications.
- Workflow status and errors.

Checkpoint persistence will be introduced after the basic graph works.

Long-term memory and sophisticated agent memory are deferred until they demonstrate measurable value.

---

## 11. Evaluation and Observability

The system must be evaluated against a versioned benchmark dataset.

Evaluation categories:

- Basic SQL generation.
- Joins and aggregations.
- Date and time filters.
- Business KPI questions.
- Ambiguous requests.
- Multi-step investigations.
- Schema retrieval.
- Tool selection.
- SQL safety.
- Failure handling.

Planned metrics:

- SQL execution accuracy.
- Result correctness.
- Task completion rate.
- Retrieval recall and precision.
- Tool-call correctness.
- Verification accuracy.
- Safety violation rate.
- End-to-end latency.
- Model inference time.
- Memory consumption.
- Failure and retry rates.

Baseline measurements must be recorded before optimization.

Proposed observability direction:

- Structured local JSON logs.
- Trace identifiers.
- Tool execution records.
- OpenTelemetry-compatible instrumentation.
- Langfuse integration, subject to local hardware and budget feasibility.

No observability feature will be described as implemented until it has actually been integrated and tested.

---

## 12. Deployment and Resource Constraints

The initial target environment is:

- Apple Silicon Mac.
- 8 GB unified memory.
- Local Ollama inference.
- Local PostgreSQL and pgvector.
- Docker-based database infrastructure, subject to resource validation.
- Python application services running natively on macOS.

Resource policies:

- Load one language model at a time.
- Keep inference context conservative.
- Prefer sequential model requests initially.
- Avoid unnecessary background services.
- Monitor memory pressure and swap usage.
- Use small synthetic datasets before scaling experiments.

No paid cloud resources, hosted inference APIs or paid infrastructure are permitted under the current project budget.

AWS deployment configuration, if prepared later, will remain unexecuted unless the budget constraints explicitly change.

---

## 13. Failure Handling

The system must handle:

- Invalid or ambiguous business questions.
- Missing schema information.
- Retrieval failures.
- Invalid generated SQL.
- SQL security violations.
- Database connection failures.
- Query timeouts.
- Oversized results.
- Model inference failures.
- Invalid structured responses.
- Verification failures.
- Visualization failures.
- Workflow interruption.

Each failure must have a controlled path and an informative error response.

The system must not fabricate results when a database query fails.

---

## 14. Original Proposal-Era Implementation Status (Historical; Superseded by Section 15)

This document describes the proposed architecture. It does not claim that all components have been implemented.

### Existing verified work

- Python 3.12.16 environment established.
- uv project and dependency lockfile created.
- pytest and Ruff configured.
- Initial package-import test passed.
- Initial Qwen3.5 basic SQL-generation test passed.
- JSON Schema-constrained response test passed.
- Simulated native tool-calling round trip passed.

### Pending implementation

- PostgreSQL and pgvector.
- Synthetic business data and data dictionary.
- Secure SQL validation and execution.
- RAG retrieval pipeline.
- LangGraph supervisor and analytical nodes.
- MCP server.
- Workflow persistence.
- Visualization.
- Comprehensive evaluation.
- Observability integration.
- Final demonstration.

### Architecture acceptance criteria

Before declaring the architecture implementation complete, we must:

1. Finalize component responsibilities.
2. Define typed interfaces and shared workflow state.
3. Establish database schema and access-control boundaries.
4. Define SQL validation and execution policies.
5. Define error and recovery behavior.
6. Establish evaluation metrics and acceptance criteria.
7. Verify that the implementation fits the local resource budget.

Architecture decisions may be revised when testing or measured evidence demonstrates that a different design is more appropriate.

---

**Document status:** Original proposal retained as design history. Current implementation status is documented in Section 15, dated 2026-11-26.

## 15. As-built Architecture — 2026-11-26

This section records the implementation that has been built and validated locally. Section 14 remains as historical proposal context.

### 15.1 Agent orchestration

The runtime uses a LangGraph `StateGraph`, typed `AgentState` and `AgentContext`, and six LLM-driven roles:

1. Supervisor — conditional routing, handoffs and workflow progression.
2. Planner — decomposes the business question into an investigation plan.
3. Schema Researcher — retrieves relevant schema and business definitions.
4. SQL Specialist — generates analytical SQL.
5. Business Analyst — interprets returned evidence without inventing unsupported causes.
6. Verification Agent — independently checks claims, execution evidence, result structure and SQL provenance.

A deterministic Finalizer constructs the final response. It is a graph node, not an additional LLM role.

Runtime clients are passed through graph runtime context. The current graph uses an in-memory checkpointer; durable cross-process persistence is not implemented.

### 15.2 Local inference and retrieval

- Inference runtime: Ollama.
- Language model: `qwen3.5:2b-q4_K_M`.
- Embedding model: `nomic-embed-text:v1.5`.
- Embedding dimensionality: 768.
- Knowledge corpus: nine documents and 33 chunks.
- Vector storage: PostgreSQL with pgvector.

The initial retrieval evaluation covers ten schema questions: Recall@3 1.00, Precision@3 0.40 and MRR@3 0.70. These are retrieval baseline measurements, not end-to-end Text-to-SQL accuracy.

### 15.3 MCP integration

The MCP server exposes three tools:

- `search_business_knowledge`
- `execute_readonly_sql`
- `analyze_sales_decline`

The live Qwen acceptance runner starts the MCP server as a real stdio subprocess. Tool discovery, knowledge retrieval and SQL execution therefore cross the actual MCP boundary rather than relying on simulated tool responses.

### 15.4 Database and access boundaries

The local analytical database uses PostgreSQL 18 and pgvector 0.8.7 in an ARM64 container. Compose binds PostgreSQL to `127.0.0.1:54329`, uses a named persistent volume and configures conservative memory, connection and worker settings for the local development target.

The business schema contains customers, categories, products, marketing campaigns, orders, order items, payments and return events. Separate identities support analytical reading, knowledge ingestion and administration. The analytical reader is restricted to read-only business queries. Permission tests exercise negative DML, DDL and privilege-escalation cases.

### 15.5 SQL validation and execution provenance

SQL generated by the SQL Specialist is treated as untrusted input. SQLGlot parses and validates the statement before execution. The application uses a restricted reader role, approved business-table access and database-side execution controls.

Execution evidence preserves four distinct fields:

- `submitted_sql`: original model-submitted SQL.
- `executed_sql`: validated SQL sent to PostgreSQL.
- `sql_has_explicit_limit`: whether submitted SQL contained an explicit LIMIT.
- `applied_row_limit`: enforced result-row cap.

The maximum result-row limit is 500. The automatically appended `LIMIT 500` restricts returned result rows, not source records counted by aggregate `COUNT(*)`.

The provenance validator parses submitted and executed SQL and checks that the only permitted transformation is the expected row-limit handling. Missing or contradictory provenance fails closed.

The Verification Agent also requires successful execution, consistent result columns and rows, a matching row count, and an independent model review without unsupported claims or missing evidence.

### 15.6 Finalization and evidence scope

The general SQL Finalizer derives result values from MCP execution evidence. It labels submitted SQL and executed SQL separately. It does not treat an unconstrained analyst narrative as authoritative database evidence.

The final answer describes the query-time scope and does not claim to establish source-table completeness or individual-record validity.

### 15.7 Synthetic analytical dataset

The deterministic ecommerce seed contains 12,334 records across eight entities, including 2,618 orders, 5,670 order items, 2,857 payments and 439 return events.

The synthetic dataset deliberately plants a Q2-to-Q3 2026 sales contraction. Reference net merchandise sales are $2,032,623.76 for Q2 and $1,105,289.11 for Q3, a 45.6225% decrease. These are controlled synthetic fixture results, not real-company findings.

The live sales-analysis MCP tool passed four reconciliation checks.

### 15.8 Verified implementation evidence — 2026-11-26

Automated validation:
- Full regression suite: 155 passed.
- LangGraph workflow tests: 15 passed.
- Repository-wide Ruff lint and formatting checks passed.

Live MCP and PostgreSQL:
- All three MCP tools discovered.
- Three knowledge documents retrieved.
- Safe SQL returned 2,618 orders.
- Unsafe SQL was rejected without changing database state.
- Four sales-analysis reconciliation checks passed.

Real Qwen acceptance:
- All six LLM roles participated.
- The real MCP stdio subprocess discovered all three tools.
- Knowledge retrieval and read-only SQL execution used real MCP calls.
- Submitted SQL had no explicit LIMIT; executed SQL contained the automatic LIMIT 500.
- Independent SQL provenance validation passed.
- PostgreSQL returned one aggregate row containing 2,618.
- Result structure, independent Verification Agent approval and deterministic evidence checks passed.
- The Finalizer retained query-scope limitations.

Acceptance result: `LIVE QWEN LANGGRAPH + MCP + POSTGRESQL: PASS`.

This is evidence for the tested aggregate-count question. It is not a broad Text-to-SQL accuracy benchmark or production-readiness claim.

### 15.9 Remaining architecture work

The following remain outside the verified implementation:

- Interactive visualization and a complete user-facing dashboard.
- A validated FastAPI application interface.
- Broad Text-to-SQL accuracy and adversarial failure-mode evaluation.
- Durable workflow checkpoint persistence across process restarts.
- Production-grade telemetry, deployment and multi-user operations.
- Measured latency, throughput and memory benchmarks across workloads.

The validated workflow targets an Apple Silicon Mac with 8 GB unified memory and a strict ₹0 infrastructure budget. This does not establish performance on other hardware or across untested workloads.

### 15.10 Architecture evolution

The implemented system prioritizes local inference, specialist agent orchestration, controlled MCP execution, least-privilege database access, deterministic SQL validation and independently verified evidence. Future changes should be supported by measured evidence and recorded as engineering decisions.

## 16. Failure-aware SQL validation recovery — 2026-11-26

The general SQL path handles pre-execution validator failures separately from successful query evidence.

- Planner research queries must be natural-language descriptions. Missing, empty, or SQL-shaped output falls back to the original user question.
- The Schema Researcher repeats this defensive check before calling `search_business_knowledge`.
- The SQL Specialist is instructed to qualify every base-table reference as `business.<table_name>`, including tables in joins and subqueries. CTE references remain unqualified.
- A SQLValidationError permits one direct SQL Specialist repair. The repair prompt receives the previous SQL and exact validator feedback.
- The separate `sql_repair_attempts` counter preserves the existing independent verification retry.
- If repair is rejected, the workflow finalizes with an explicit failure. It does not invoke the Business Analyst or Verification Agent on nonexistent query results.
- Successful execution continues through the existing analyst, independent verifier, provenance checks, and finalizer.
- The Qwen evaluation trace records each SQL attempt and structured MCP outcome, including validator error messages.

The SQL validator, approved-table catalog, PostgreSQL read-only execution, timeout, row cap, and response-size controls remain unchanged. Recovery is improved without weakening the execution boundary.

Implementation validation at the 2026-11-26 checkpoint: 165 tests passed; Ruff lint and format checks, Python compilation, and `git diff --check` passed. A post-fix live Qwen pilot was still required at that checkpoint. The subsequent generation-control implementation, tracing integration, 189-test validation, and live T2SQL-001 results are recorded in Section 17.

## 17. SQL-Specialist-specific generation controls and live reproducibility — 2026-11-27

### Motivation

The SQL Specialist prompt already required descriptive output aliases and explicitly gave `COUNT(*) AS total_orders` as the order-count example. Two live T2SQL-001 runs nevertheless generated different aliases. Both SQL statements executed and returned `2618`, but only `total_orders` satisfied the benchmark's exact output-column contract.

The evaluator's strict column comparison was retained. Positional equality alone is insufficient for an application that depends on stable result schemas.

### Implemented generation controls

- `OllamaMCPAgent.generate_json` accepts optional validated generation overrides for `temperature` and `seed`.
- The general-SQL SQL Specialist call uses `temperature=0.0` and `seed=42`.
- The override is conditional on general SQL. Other agent roles retain their previous defaults, and the dedicated sales-decline tool-selection path is not changed.
- The evaluator, live runner, and simulation runner tracing wrappers forward optional generation settings.
- Regression tests cover defaults, option validation, forwarding, role scoping, and the evaluator tracing integration.
- Gold SQL, expected rows, and benchmark-only aliases are not passed into the model. No generated-SQL alias rewriting or evaluator relaxation was added.

### Live T2SQL-001 evidence

Configuration:

- Model: `qwen3.5:2b-q4_K_M`.
- Qwen benchmark version: `1.0.1`.
- Synthetic dataset seed: `20261125`.
- Case: `T2SQL-001`, an easy aggregate record-count query.

Three independent live processes completed the real LangGraph, Ollama, MCP stdio, PostgreSQL, analyst, and verification path.

| Measure | Observed result |
|---|---:|
| Strict passes | 3/3 |
| Identical generated SQL | 3/3 |
| Exact columns, values, and table scope | 3/3 |
| Model calls per workflow | 11 |
| Mean workflow time | 42.57 s |
| Mean database execution time | 27.01 ms |

All three runs generated:

`SELECT COUNT(*) AS total_orders FROM business.orders;`

All three returned `total_orders = 2618`. PostgreSQL executed the query with the automatic `LIMIT 500`; the row cap limits returned rows and does not limit source rows counted by the aggregate.

Successful run reports:

- `artifacts/evaluation-reports/text-to-sql-qwen-20261126T185913Z.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-20261126T185955Z.json`
- `artifacts/evaluation-reports/text-to-sql-qwen-20261126T190041Z.json`

The full repository regression suite passed **189 tests** after the generation and tracing changes. Ruff, Python compilation, and `git diff --check` also passed.

### Baseline comparison and limitations

The initial nine-case Qwen-generated SQL baseline remains preserved at `artifacts/evaluation-reports/text-to-sql-qwen-20261126T145424Z.json` with **0/9 strict passes**. That run predates the current benchmark-mode and SQL-specific generation configuration. The new 3/3 result covers one question only and is not a replacement for, or a directly comparable rerun of, the nine-case baseline.

Temperature zero and a fixed seed improve repeatability in the tested configuration but do not guarantee semantic correctness or identical outputs across Ollama versions, hardware, or runtime environments. Complex SQL, broad query coverage, ambiguous questions, adversarial cases, and production readiness remain unvalidated.

### Next validation milestone

Re-run all nine Qwen-generated SQL cases with the current benchmark-only general-SQL override and SQL-specific generation settings. Inspect strict per-case results, SQL attempts, execution failures, output schemas, and report-level provenance before making broader accuracy claims.

## 18. As-built Text-to-SQL evaluation and evidence handling — 2026-11-28

### 18.1 Evaluation architecture

The implemented evaluation path exercises the actual local application flow:

1. A benchmark case supplies a natural-language analytical question.
2. The LangGraph Supervisor routes work through the Planner and Schema Researcher.
3. The SQL Specialist generates a read-only SQL statement.
4. The MCP client invokes the local knowledge-retrieval and PostgreSQL execution tools.
5. The Business Analyst interprets returned evidence.
6. The Verification Agent independently evaluates material claims and deterministic evidence checks.
7. The Finalizer returns the workflow result.

The evaluator stores SQL correctness and end-to-end workflow correctness as separate outcomes. SQL correctness requires the expected result and table scope. End-to-end success additionally requires successful workflow finalization and verifier approval.

### 18.2 Deterministic financial comparisons

For grouped Q2/Q3 comparisons, the workflow calculates period differences from database-returned values with decimal arithmetic rather than relying on model-generated subtraction.

The derived evidence includes Q2 and Q3 values, signed Q3-minus-Q2 movement, absolute change, percentage change, and direction. The analyst output is normalized to those values before independent verification.

The implementation preserves the distinction between descriptive sales movement and causal drivers. Sales values alone do not establish changes in demand, churn, discount strategy, fulfillment, or profitability.

### 18.3 SQL result-limit provenance

The workflow validates the relationship between submitted SQL, executed SQL, explicit query limits, and the applied execution limit. An automatic response-row cap is not treated as a source-population filter, aggregate-count restriction, or ranking operation.

A below-cap result can establish that the verified automatic cap did not truncate that query result. It cannot establish completeness beyond the SQL statement's own filters and joins.

### 18.4 Structured-output recovery and verification

The Business Analyst has a bounded deterministic recovery path for a length-truncated structured response. It is limited to a verified ordered top-five product query with the required columns, five returned rows, valid SQL-limit provenance, and consistent ranking values.

The fallback does not bypass the Verification Agent. Its use and reason are retained as workflow metadata. In the final November 28 nine-case run, the fallback was not invoked; T2SQL-009 completed through the normal model response.

### 18.5 Verified performance and benchmark evidence

On November 28, 2026, the local Qwen benchmark version `1.0.1` completed all nine cases with:

- SQL generation, execution, result correctness, and table-scope checks: 9/9.
- Completed and verifier-approved agent workflows: 9/9.
- Total model calls: 99, or 11 per case.
- Mean model inference per call: approximately 6.696 seconds.
- Mean workflow duration: approximately 74.015 seconds.
- Mean PostgreSQL execution duration: approximately 46.823 milliseconds.

The full report is preserved in `artifacts/evaluation-reports/text-to-sql-qwen-final-end-to-end-20261128.json`.

These values are local benchmark measurements, not service-level objectives or production performance guarantees. The evaluation covers nine predefined cases on one seeded synthetic dataset and does not establish arbitrary-query accuracy or production readiness.

### 18.6 Remaining system work

The Text-to-SQL benchmark milestone is complete for its defined scope. The overall product is not complete. The remaining required milestones include:

- A polished, accessible, recruiter-ready frontend.
- A validated application/API deployment that other people can access.
- Secure and reproducible deployment under the strict ₹0 infrastructure budget.
- Integration of the deployed project into the existing portfolio website.
- A recorded demonstration, selected screenshots, and a recruiter-facing case study.
- Additional security, usability, and operational validation before making production-readiness claims.

## 19. HTTP API boundary and request lifecycle

FastAPI exposes GET /api/v1/health and POST /api/v1/analyze. Each analysis request validates its question, acquires the single-request inference semaphore, creates a request-scoped MCP client, discovers required tools, and executes the full LangGraph workflow with a unique thread ID.

The response separates business analysis, submitted and executed SQL, execution-limit provenance, result preview, verification, and agent trace. The API returns at most 50 data rows while preserving the actual result row count. The automatic SQL result limit must not be confused with source rows evaluated by aggregate queries.

A local HTTP boundary separates the React client from orchestration and tool execution. Compared with direct browser-to-agent coupling, this centralizes validation, MCP lifecycle, and error handling. The current synchronous request lifecycle favors implementation simplicity over streaming and concurrent local inference.

Deployment status: locally running and live-request validated. Authentication, persistence, streaming, and public deployment hardening remain outstanding.

## 20. React frontend and HTTP integration

The React 19 and TypeScript frontend is served by Vite 8.4 and communicates with FastAPI using a configurable VITE_API_BASE_URL. It presents the question composer, API health, analysis summary, findings, limitations, result preview, SQL provenance, verification state, and agent trace.

The UI treats workflow completion and verification approval as separate conditions. It does not label a completed-but-rejected analysis as verified. SQL submitted by the SQL Specialist and SQL executed by the tool are displayed separately to preserve execution provenance.

The first interface uses request/response HTTP rather than streaming. The backend serializes local inference, so the UI communicates that analysis can take time and prevents duplicate submissions while a request is in progress.

Validation includes four Vitest/React Testing Library tests, ESLint, TypeScript production checking, and a successful Vite production build. A separate live browser smoke test completed the full workflow against the local database.

The frontend is locally functional. Authentication, streaming, persistent history, public deployment, and portfolio integration remain outstanding.

## 21. Production frontend serving and same-origin routing

FastAPI serves the Vite production build from frontend/dist. The root route returns index.html, and a constrained asset route serves files beneath the resolved build directory. Missing builds return HTTP 503; missing or out-of-root assets return HTTP 404. The existing /api/v1 endpoints remain unchanged.

The production frontend uses relative same-origin API paths. Vite development uses a separate local environment file, which is not included in the production bundle. This removes the browser dependency on the developer's localhost API address for externally accessed production builds.

Validation covers static route behavior, missing assets/builds, the complete Python test suite, frontend tests, lint, TypeScript, and a production browser analysis against the local PostgreSQL database. External tunnel access and portfolio integration remain outstanding.

## 22. Protected external access

A Cloudflare Quick Tunnel publishes the production FastAPI origin on the loopback interface through an outbound tunnel. Email One-Time PIN access restricts entry before requests reach the local application. The production React client and API share the same origin, so the browser does not need direct access to localhost or separate CORS origins.

The external browser successfully completed a live business.orders count request and received 2,618 records with deterministic and independent verification approval. PostgreSQL, Ollama, and MCP are not intentionally published as separate tunnel origins.

Operational limitation: Quick Tunnels are temporary, have no uptime guarantee, and stop serving when the cloudflared process or local host stops. The current recipient policy is restricted to one authorized address. This is an externally validated demonstration, not a 24/7 hosted service.

## 23. Deployment admission and response hardening

The API rejects a new analysis request with HTTP 429 and a Retry-After hint when its single local-inference semaphore is already occupied. This avoids unbounded waiting requests in the constrained local runtime. Baseline HTTP response headers include X-Content-Type-Options, X-Frame-Options, Referrer-Policy, and Permissions-Policy.

These controls are defense-in-depth, not a replacement for edge access control. The public demonstration remains protected by the configured Cloudflare email One-Time PIN policy. PostgreSQL and Ollama are not intended to be directly exposed. The latest full validation reported 243 Python tests and four frontend tests passing, alongside lint and production-build checks.

## 19. HTTP API layer

- FastAPI exposes GET /api/v1/health and POST /api/v1/analyze.
- The analysis endpoint validates incoming questions and returns analysis, SQL provenance, tabular data, verification outcomes, and agent traces.
- MCP client lifecycle is scoped to an individual request; model execution is serialized to protect local resources.
- Result previews are bounded to 50 rows. The SQL execution layer retains its independent server-side row cap.
- The API exposes deterministic aggregate-count verification separately from general deterministic evidence validation.
- The live COUNT(*) integration check returned 2,618 records with both verification contracts passing.
- The API currently binds to localhost. Authentication, public ingress, request rate limiting, and deployment hardening remain future production requirements.

## 2026-11-28 — Browser-to-API integration

The React/Vite frontend uses same-origin `/api` requests during development. Vite proxies these requests to the FastAPI service, avoiding a separate browser-facing API origin and unnecessary development CORS dependencies.

The frontend sends `force_general_sql` explicitly when the user selects General SQL mode. The FastAPI request model validates this field and passes it into the LangGraph workflow.

The live browser validation exercised both SQL modes against PostgreSQL. Both returned the same verified unfiltered order count of 2,618, exposed the submitted and executed SQL, and displayed the complete 12-event agent trace.

The Vite development proxy is not the production serving architecture. Production work must serve the compiled React assets and API from a deliberate origin, apply authentication at the public edge, and preserve the self-hosted model and database boundaries.

## Runtime authentication and production serving

### Request authentication
When APP_AUTH_REQUIRED=true, protected API routes require HTTP Basic credentials. The username is compared in constant time and the supplied password is checked against a PBKDF2-HMAC-SHA256 hash stored in the local environment configuration. The configured production hash uses a random 16-byte salt and 600,000 iterations. Production startup refuses to run if authentication is disabled or if the credential configuration is invalid.

The React application reads the authentication-required status, presents a login form, and sends the Authorization header to the login-verification and analysis endpoints. Credentials remain in application memory and are cleared from that state on sign-out. This is stateless HTTP Basic authentication, not a cookie-backed session.

### Abuse control and deployment boundary
Failed authentication attempts are throttled in process memory by client address, with five failures allowed in a 15-minute window. This is a single-process safeguard, not a distributed rate limiter. A future multi-worker or replicated deployment must move throttling to a shared store or trusted edge.

The production-mode API was validated on 127.0.0.1:51369. It remained bound to loopback; the previous local API on port 51368 was not stopped. Unauthenticated analysis returned HTTP 401. Valid credentials authenticated successfully, and the built React application completed a real analysis of business.orders with a verified count of 2,618. The verification contract confirmed that LIMIT 500 applies to returned rows after COUNT(*) evaluation and does not cap the source rows counted.

### Transport and runtime assumptions
HTTP Basic must be carried over HTTPS for any public deployment. The intended public-access design is a TLS tunnel forwarding to the loopback-only application. The application depends on the Mac-hosted Ollama runtime, PostgreSQL, and MCP services; public availability therefore depends on the Mac remaining powered, awake, connected, and healthy.

<!-- deployment-recovery-2026-11-29 -->
## Runtime supervision and recovery

### API lifecycle
The public API runs under the macOS user LaunchAgent `com.mosaic-analyst.api`. The service uses `RunAtLoad` and `KeepAlive` with a 30-second throttle interval. Its startup script waits for a healthy PostgreSQL container and a responding local Ollama endpoint before launching Uvicorn from the project virtual environment.

The API listens on a Unix socket at `~/.mosaic-analyst/run/api.sock`. Its parent directories have owner-only permissions (`0700`). Tailscale Funnel forwards HTTPS requests to this socket.

### Database and model runtime
Colima is registered as a Homebrew service and was verified running and loaded. PostgreSQL uses the `unless-stopped` restart policy and was verified healthy. Ollama continues to run through its existing macOS application service.

### Recovery evidence
A controlled restart was initiated against the API LaunchAgent using `launchctl kickstart -k`. The service returned to running state, its run count advanced to 2, and the API worker PID changed from 61766 to 64338.

Following the restart:
- Local API health returned OK.
- Authentication remained enabled.
- Unauthenticated analysis returned HTTP 401.
- Public HTTPS health returned OK.
- The public application was confirmed working externally from an iPhone over mobile data.

### Availability boundaries
The controlled API restart validates process recovery, not full operating-system reboot or power-loss recovery. The user LaunchAgent requires an active logged-in session. Public availability depends on the Mac, internet connection, Tailscale Funnel, Colima, PostgreSQL, Ollama, and MCP services remaining available.

## Deterministic all-status monthly trend contract — 29 November 2026

### Request classification and SQL construction

An explicit all-date monthly order-count request covering every order status is recognized by a narrowly scoped intent predicate. The Planner is normalized to a general SQL monthly aggregation objective.

Before MCP execution, the SQL Specialist's model-generated query is replaced by canonical PostgreSQL SQL using `DATE_TRUNC('month', order_ts)` and `COUNT(*)` over `business.orders`, grouped by the same month expression and ordered chronologically.

This contract permits no `WHERE` clause, joins, or extra grouping dimensions. Completed-only, date-bounded, and status-segmented questions are outside its recognition scope.

### Deterministic evidence and verification

The evidence validator inspects submitted SQL separately from the executor's automatically appended row limit. It requires one SELECT over only `business.orders`, the expected month and count projections, month grouping, ascending month order, valid SQL-limit provenance, unique chronological month keys, nonnegative integer counts, and consistent returned-row metadata.

The Business Analyst's monthly counts, total, peak, and minimum are calculated from validated rows. The Verification Agent cannot approve the report unless the deterministic monthly contract passes; a positive model review cannot override a scope failure.

The Finalizer renders the reconciled analysis rather than truncating the report to the generic raw-result presentation.

### Validation evidence

- Regression tests reject status filters, date filters, and extra grouping dimensions.
- Backend suite: 265 tests passed.
- Live Qwen + LangGraph + stdio MCP + PostgreSQL monthly validation: passed.
- The live query returned 23 months and reconciled to 2,618 orders.
- June 2026 was highest at 220; March and April 2025 tied at 71.
- Nine-case Text-to-SQL benchmark: 9/9 end-to-end.
- Frontend: 6 tests passed; ESLint, TypeScript, and Vite production build passed.

### Public release acceptance — 29 November 2026

The updated public production frontend completed the all-status monthly-order workflow. It returned 23 monthly groups from January 2025 through November 2026, reconciled to 2,618 orders, identified June 2026 (220) as the peak and March/April 2025 (71 each) as the minimum tie, and completed all 12 workflow events through Finalizer. Deterministic contract checks passed, independent model review was approved, SQL provenance was validated, and unsupported claims and missing evidence were both empty.

The public API's HTTPS health check returned HTTP 200, authentication remained required, and unauthenticated analysis returned HTTP 401. The application remains self-hosted and depends on the Mac, logged-in session, network, Tailscale Funnel, Colima/PostgreSQL, Ollama, MCP, and API. Full operating-system reboot and power-loss recovery have not been demonstrated. At the 29 November acceptance checkpoint, the final media and portfolio integration were still pending; those items were published on 30 November 2026 (see the media publication record below).


### Demo media and portfolio publication — 30 November 2026

The edited 9:46 H.264/AAC walkthrough was uploaded as the `mosaic-final-demo.mp4` asset in the [Mosaic demo release](https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/tag/mosaic-demo-2026-11-30). The local original and staged upload had matching SHA-256 value `892737ce755843082a8c3c8340aba194d215e7f51bca680b49457cd76bf0669f`.

Eleven PNG evidence screenshots are committed under `artifacts/demo/screenshots/`. The same 11 images are published in the personal portfolio repository. The recruiter-facing [Mosaic case study](https://rahulkesarkar.github.io/projects/mosaic.html) presents the video first, followed by the system story, benchmark results, operational limitations and screenshot gallery.

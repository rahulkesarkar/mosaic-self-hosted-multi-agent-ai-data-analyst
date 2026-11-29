
# ADR-0004: PostgreSQL and pgvector Database Architecture

- **Status:** Accepted for initial architecture; implementation validation pending
- **Decision date:** 2026-11-25
- **Decision owner:** Project engineering
- **Scope:** Relational database, vector retrieval and data access

---

## 1. Context

The Self-Hosted Multi-Agent AI Data Analyst requires a reliable database foundation for:

- Synthetic business data.
- Relational business entities and transactions.
- Analytical queries.
- Database schema metadata.
- Business definitions and KPI documentation.
- Approved SQL examples.
- Semantic retrieval and vector embeddings.
- Application persistence and workflow checkpoints.

The database must support both traditional relational analytics and retrieval-augmented generation (RAG).

The target development environment is an Apple Silicon MacBook Air with 8 GB unified memory and a strict INR 0 budget.

The initial implementation must therefore balance database capabilities, security, compatibility, reproducibility and resource consumption without introducing unnecessary infrastructure.

## 2. Decision

Select the following initial database stack:

| Component | Selection |
|---|---|
| Relational database | PostgreSQL 18.7 |
| Vector extension | pgvector 0.8.7 |
| Container image | pgvector/pgvector:0.8.7-pg18-bookworm |
| Container architecture | linux/arm64 |
| Python database toolkit | SQLAlchemy 2.x |
| PostgreSQL driver | Psycopg 3 |
| Schema migration tool | Alembic |
| Container runtime | Colima |
| Container interface | Docker CLI and Docker Compose |

The Python application dependencies are planned selections. They have not yet been installed or integration-tested.

### 2.1 PostgreSQL version rationale

PostgreSQL 19 was released on November 19, 2026.

PostgreSQL 18.7 is the selected version for the initial implementation because PostgreSQL 19 is a very recent major release at the time of this decision.

We prefer the established PostgreSQL 18 integration baseline while retaining access to a supported PostgreSQL release.

This is a maturity and compatibility decision, not a claim that PostgreSQL 19 is unsupported.

PostgreSQL 18 is supported through November 14, 2030, according to the published versioning policy.

### 2.2 pgvector version rationale

Select pgvector 0.8.7.

This release includes a security fix for a buffer overflow in IVFFlat index builds.

We will use the published PostgreSQL 18 Bookworm image, which supports the Linux ARM64 architecture required by the target Apple Silicon machine.

The image digest will be recorded after the image is pulled and verified. A mutable tag alone will not be treated as a permanent image identity.

## 3. Alternatives Considered

### Alternative A: PostgreSQL without pgvector

Advantages:

- Simpler database installation.
- Relational analytics without additional extensions.
- No vector storage or indexing overhead.

Disadvantages:

- Semantic retrieval would require a separate vector database or retrieval service.
- Additional infrastructure would increase deployment complexity.
- Relational metadata and embeddings would be harder to manage together.

Decision: Rejected because semantic retrieval is part of the planned RAG architecture.

### Alternative B: PostgreSQL with pgvector

Advantages:

- Relational and vector data in one database.
- Transactional consistency.
- SQL-based joins and metadata filtering.
- Exact vector similarity search.
- Optional approximate vector indexes.
- Reduced infrastructure service count.

Disadvantages:

- Embedding dimensions must be managed correctly.
- Vector storage and indexing consume memory.
- Approximate indexes introduce recall and tuning trade-offs.
- Retrieval workloads share resources with relational queries.

Decision: Selected.

### Alternative C: Separate vector database

A dedicated vector database could be considered for larger semantic-search workloads.

Advantages:

- Specialized vector-search functionality.
- Independent resource scaling.
- Retrieval-specific operational controls.

Disadvantages:

- Another service to install and maintain.
- Additional memory and storage consumption.
- More complex data consistency and deployment.
- Unnecessary infrastructure for the initial knowledge base.

Decision: Not selected for the initial implementation.

### Alternative D: SQLite

Advantages:

- Lightweight.
- Easy local setup.
- Useful for isolated application tests.

Disadvantages:

- Does not provide the PostgreSQL execution environment required by the project.
- Does not replace PostgreSQL role and permission testing.
- Does not provide the selected pgvector integration.
- Could conceal PostgreSQL-specific SQL and transaction behavior during testing.

Decision: Not selected as the primary database.

SQLite may be used for isolated unit tests only when it does not substitute for required PostgreSQL integration tests.

### Alternative E: PostgreSQL 19

PostgreSQL 19 is a supported stable major release as of the decision date.

Advantages:

- Latest major-version features.
- Current PostgreSQL development direction.
- Official pgvector image tags are available for PostgreSQL 19.

Disadvantages for our immediate implementation:

- The release is only several days old.
- We have no project-specific requirement for PostgreSQL 19 features.
- The project benefits more from a deliberately conservative integration baseline.

Decision: Defer PostgreSQL 19 and select PostgreSQL 18.7 initially.

This decision can be revisited after compatibility and integration testing.

## 4. Logical Database Architecture

Use one PostgreSQL database named:

`analyst_db`

Organize database objects into separate logical schemas.

### 4.1 business schema

Contains normalized synthetic business data.

Planned tables:

- customers
- orders
- order_items
- products
- categories
- payments
- returns
- marketing_campaigns

Additional attribution or bridge tables may be introduced when required by the final data model.

Every table must have a documented grain, primary key, foreign-key relationships and appropriate constraints.

### 4.2 analytics schema

Contains approved analytical views and reporting structures.

Potential examples:

- Revenue by reporting period.
- Revenue by product.
- Revenue by customer segment.
- Completed-order metrics.
- Return and refund metrics.
- Marketing campaign performance.

Every business metric must have an explicit definition and calculation rule.

### 4.3 knowledge schema

Contains information used by the RAG system:

- Business glossary.
- KPI definitions.
- Table documentation.
- Column descriptions.
- Approved SQL examples.
- Knowledge documents.
- Document chunks.
- Embeddings.
- Retrieval metadata.

### 4.4 app schema

Reserved for application-specific persistence.

Potential future objects:

- Application metadata.
- Workflow records.
- Evaluation execution metadata.
- Supporting persistence structures.

LangGraph checkpoint persistence will be introduced when required.

The application will not use the public schema as its general data namespace. Unnecessary schema-creation permissions will be removed.

## 5. Business Data Modeling Principles

The initial database will represent a synthetic e-commerce business.

Data modeling must be based on explicit entity relationships and table grain.

Expected relationships include:

- One customer can place multiple orders.
- One order can contain multiple order items.
- Each order item refers to a product.
- Products belong to product categories.
- Orders may have payment transactions.
- Returns refer to the relevant order and returned items.
- Marketing campaigns may have attributable customer or order interactions.

The detailed entity relationship diagram and DDL will be produced as a separate database-design milestone.

The model must distinguish order-level, order-item-level, payment-level and return-level data.

We must avoid incorrect joins that multiply revenue or other measures.

### Synthetic data requirements

The seed process must:

- Use a documented random seed.
- Produce reproducible records.
- Respect primary and foreign keys.
- Respect valid transaction relationships.
- Include realistic date distributions.
- Include completed, cancelled and returned transactions.
- Include meaningful product and customer variation.
- Support known analytical questions with verifiable expected results.

Synthetic data will not be presented as real business performance.

Revenue, gross revenue, net revenue, refunds and returns must have clearly documented calculation definitions.

## 6. Database Access and Role Separation

Database credentials must be separated by responsibility.

### 6.1 Database owner and migration role

Responsibilities:

- Create database schemas and objects.
- Apply migrations.
- Manage database permissions.
- Load synthetic data.
- Perform controlled maintenance.

These credentials must never be provided to the LLM-facing SQL execution component.

### 6.2 analytics_reader

Responsibilities:

- Connect to the analytical database.
- Read approved business and analytics objects.
- Access explicitly approved metadata where required.

Required permissions:

- CONNECT to the database.
- USAGE on approved schemas.
- SELECT on approved tables and views.

Prohibited permissions:

- INSERT.
- UPDATE.
- DELETE.
- TRUNCATE.
- CREATE.
- ALTER.
- DROP.
- Ownership privileges.
- Administrative privileges.
- Permission escalation.

The reader must not own the tables it queries.

### 6.3 Knowledge ingestion role

A separate role will be used for controlled knowledge ingestion.

Its permissions will be limited to the knowledge objects it must maintain.

The LLM-facing analytical reader must not inherit ingestion permissions.

### 6.4 Credential handling

- Credentials must not be committed to Git.
- Local environment files must be ignored.
- Connection strings must not be included in prompts.
- Credentials must not be stored in agent state.
- Logs must not expose database passwords.

An `.env.example` may document variable names without containing real credentials.

## 7. SQL Execution Security

SQL security will be enforced independently of LLM behavior.

### 7.1 Application-level validation

Planned technology: SQLGlot.

Validation responsibilities:

- PostgreSQL dialect parsing.
- Single-statement enforcement.
- Allowed statement-type enforcement.
- Table and column allowlists.
- Prohibited operation detection.
- Unexpected statement and query-structure rejection.
- Parameter handling and execution policy enforcement.

Successful parsing does not establish semantic correctness or guarantee executable SQL.

### 7.2 Database-level enforcement

The SQL execution connection will use `analytics_reader`.

Database permissions provide the primary authorization boundary.

Read-only transaction settings provide an additional execution safeguard.

### 7.3 Execution controls

Planned controls include:

- Default read-only transaction settings.
- Statement timeouts.
- Lock timeouts.
- Idle-in-transaction timeouts.
- Connection limits.
- Result-size limits.
- Controlled transaction lifecycle.

Exact values will be selected through workload testing rather than guessed.

The execution service must not keep a database transaction open while an LLM performs unrelated reasoning.

A hard security rejection cannot be bypassed through model retries or human approval.

Read-only transaction settings are additional controls, not substitutes for least-privilege database permissions.

## 8. pgvector Retrieval Architecture

The pgvector extension will be enabled in the application database using:

`CREATE EXTENSION vector;`

The knowledge schema will store:

- Document identifiers.
- Source document references.
- Chunk content.
- Metadata.
- Embedding vectors.
- Embedding model identifiers.
- Embedding version information.

### 8.1 Embedding dimension

The embedding column dimension must be determined from the selected embedding model's actual output.

Before defining a fixed `vector(N)` column, we must:

1. Inspect the selected embedding model metadata.
2. Generate an actual embedding.
3. Verify the output dimension programmatically.
4. Test embedding storage and retrieval.
5. Record the model and dimension in project configuration.

We must not assume that the language model's reported embedding length is appropriate for the dedicated RAG embedding model.

### 8.2 Initial retrieval strategy

Begin with exact vector similarity search.

Exact search provides a measurable retrieval baseline without introducing approximate-index recall trade-offs.

### 8.3 Approximate indexing

HNSW and IVFFlat will be considered later.

HNSW offers a favorable speed-recall trade-off but requires additional memory and index-build resources.

IVFFlat has different index-build, memory and retrieval characteristics.

An approximate index will be introduced only if measured retrieval latency justifies its complexity and its recall is evaluated against exact search.

### 8.4 Retrieval evaluation

Evaluation will include:

- Recall at K.
- Precision at K.
- Relevant-document ranking.
- Retrieval latency.
- Metadata-filter correctness.
- Retrieval contribution to SQL execution accuracy.

Actual schema information remains authoritative. Vector similarity is used to retrieve relevant knowledge, not to prove that a database table or column exists.

## 9. Indexing and Query Performance

Relational indexes will be introduced according to observed query patterns.

Potential index candidates:

- Primary-key indexes.
- Foreign-key lookup indexes.
- Order-date indexes.
- Customer lookup indexes.
- Product lookup indexes.
- Status-filter indexes where data distribution justifies them.

Indexes must be supported by query-plan or benchmark evidence.

We will inspect execution plans using EXPLAIN.

EXPLAIN ANALYZE executes the statement being analyzed. It must only be used under appropriate test conditions.

We will not add indexes merely to increase the apparent complexity of the project.

## 10. Schema Migration and Reproducibility

Alembic will manage database schema migrations.

Migration requirements:

- Versioned schema changes.
- Reproducible fresh database initialization.
- Consistent migration application.
- Reviewable schema evolution.
- Explicit upgrade and downgrade behavior where appropriate.
- No silent alteration of an existing database.

Synthetic data seeding must be reproducible.

The seed process will use a documented random seed and versioned generation configuration.

We will test initialization from an empty database using the committed migrations and seed scripts.

The following must be version-controlled:

- Database DDL through migrations.
- Migration scripts.
- Seed-generation code.
- Data dictionary.
- Documented relationships.
- Synthetic benchmark fixtures.

Local database credentials and database volume contents must not be committed.

## 11. Container and Resource Strategy

The initial PostgreSQL and pgvector service will run in a local Colima-managed Docker environment.

Initial infrastructure:

- One Colima virtual machine.
- Docker CLI and Compose.
- One PostgreSQL/pgvector container.
- One persistent named volume.

The target machine has 8 GB unified memory.

Initial resource planning:

- Approximately two CPU cores for the container environment.
- Approximately 2 GB container memory allocation, subject to actual macOS memory pressure.
- One active database service.
- Small synthetic datasets.
- Conservative PostgreSQL memory settings.
- Low database connection limits.

The final settings must be validated on the actual Mac.

The application and Ollama inference will initially run natively on macOS where practical.

A persistent named volume will preserve database files across ordinary container recreation.

Database volumes must not be deleted as routine troubleshooting.

Any destructive database reset must be explicit and preceded by verification of data and backup requirements.

## 12. Connection Management

The Python application will use:

- SQLAlchemy 2.x.
- Psycopg 3.

Connection management must:

- Use separate credentials for separate responsibilities.
- Avoid excessive concurrent connections.
- Apply connection and execution timeouts.
- Handle failed connections.
- Close sessions and transactions correctly.
- Avoid holding transactions open during LLM inference.
- Separate SQL execution from analytical result processing.

The LLM must never receive database connection credentials.

## 13. Backup and Recovery

The initial project will use local PostgreSQL backup and restoration procedures.

Logical backups will use PostgreSQL tools such as pg_dump and pg_restore where appropriate.

We will document:

- Backup creation.
- Backup verification.
- Fresh database restoration.
- Schema migration behavior after restoration.
- Synthetic dataset recovery.

A backup is not considered validated merely because a file exists.

At least one restoration test must succeed.

## 14. Deferred Infrastructure

The following services are intentionally excluded from the initial architecture:

- Redis.
- ClickHouse.
- MinIO.
- Separate vector databases.
- Distributed PostgreSQL deployments.
- Kubernetes.
- Cloud-managed database services.

They may be reconsidered only when an independently measurable requirement justifies their inclusion.

## 15. Validation Strategy

Database infrastructure acceptance requires the following tests.

### 15.1 Installation and compatibility

1. Colima starts successfully on Apple Silicon.
2. Docker CLI communicates with the local runtime.
3. The selected image supports Linux ARM64.
4. PostgreSQL reports the expected server version.
5. pgvector extension creation succeeds.
6. Installed extension version is verified from pg_extension.
7. The container image digest is recorded.

### 15.2 Data model

1. Fresh migrations succeed.
2. Tables contain the expected columns.
3. Primary keys are enforced.
4. Foreign keys are enforced.
5. Check constraints reject invalid records.
6. Seed data is deterministic.
7. Documented table grains match actual records.
8. Business metrics can be independently verified.

### 15.3 Security

1. analytics_reader can execute approved SELECT queries.
2. INSERT is rejected.
3. UPDATE is rejected.
4. DELETE is rejected.
5. TRUNCATE is rejected.
6. CREATE is rejected.
7. ALTER is rejected.
8. DROP is rejected.
9. Unauthorized schemas and tables are inaccessible.
10. Execution timeouts are effective.
11. Oversized results are controlled.
12. Application logs do not expose credentials.

### 15.4 Retrieval

1. The vector extension loads successfully.
2. Embedding dimensions match the selected model.
3. Exact retrieval returns expected results.
4. Metadata filters work correctly.
5. Retrieval benchmarks are reproducible.
6. Approximate indexes, if introduced, are compared against exact search.

### 15.5 Recovery

1. Database backup succeeds.
2. Backup integrity is checked.
3. Restoration into a fresh database succeeds.
4. Restored schema is verified.
5. Restored synthetic data is verified.

All acceptance tests must be executed and their actual results documented before the database infrastructure is declared complete.

## 16. Consequences

### Positive consequences

- One database platform for relational and vector workloads.
- Strong relational integrity.
- Real PostgreSQL SQL execution.
- Native vector retrieval.
- Clear logical data separation.
- Independent database security boundaries.
- Reproducible migrations and seed data.
- Reduced infrastructure service count.
- A realistic database engineering demonstration.

### Negative consequences

- Database roles and permissions require careful configuration.
- Vector workloads share database resources with relational analytics.
- Local container infrastructure adds memory overhead.
- SQL security requires extensive negative testing.
- Approximate retrieval indexes may require additional tuning.

### Engineering responses

- Begin with one small database instance.
- Use schema and role separation.
- Start with exact vector retrieval.
- Add indexes based on query evidence.
- Restrict database connection pools.
- Measure memory pressure.
- Test database recovery.
- Keep migrations and seed generation reproducible.

## 17. Review Conditions

Reconsider this decision if:

- PostgreSQL compatibility becomes a material blocker.
- pgvector fails the required retrieval benchmarks.
- Local memory or performance constraints become unacceptable.
- Database measurements justify separating workloads.
- Another supported database demonstrates a material, validated advantage.

Any change must document its context, alternatives, trade-offs, consequences and reproducible evidence.

---

## 18. References

1. PostgreSQL supported versions and release policy:
   https://www.postgresql.org/support/versioning/

2. PostgreSQL 18 documentation:
   https://www.postgresql.org/docs/18/

3. PostgreSQL 19 release announcement:
   https://www.postgresql.org/about/news/postgresql-19-released-3449/

4. PostgreSQL schemas:
   https://www.postgresql.org/docs/18/ddl-schemas.html

5. PostgreSQL transaction access modes:
   https://www.postgresql.org/docs/18/sql-set-transaction.html

6. PostgreSQL client connection settings:
   https://www.postgresql.org/docs/18/runtime-config-client.html

7. PostgreSQL GRANT:
   https://www.postgresql.org/docs/18/sql-grant.html

8. pgvector source repository:
   https://github.com/pgvector/pgvector

9. pgvector changelog:
   https://github.com/pgvector/pgvector/blob/master/CHANGELOG.md

10. pgvector 0.8.7 PostgreSQL 18 Bookworm image:
    https://hub.docker.com/r/pgvector/pgvector/tags

11. Colima installation:
    https://colima.run/docs/installation/

12. Colima getting started:
    https://colima.run/docs/getting-started/

---

**Decision:** Use PostgreSQL 18.7 with pgvector 0.8.7 as the initial database platform.

**Evidence status:** Official version information and published Linux ARM64 image availability verified. Local installation, database initialization, security, SQL execution, retrieval and resource testing remain pending.

**Document version:** 0.1

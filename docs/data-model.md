# Synthetic E-Commerce Database — Logical Data Model

- **Project:** Self-Hosted Multi-Agent AI Data Analyst
- **Document version:** 0.4
- **Status:** Logical model version 0.4; physical business schema and synthetic fixture implemented
- **Database target:** PostgreSQL 18
- **Vector extension target:** pgvector 0.8.7
- **Business domain:** Synthetic e-commerce and online retail
- **Implementation status:** Eight business tables, seeded fixture, restricted analytics_reader access, and live PostgreSQL analytics have been validated in the project instance. See database/README.md and docs/engineering-notes.md for current evidence and fresh-install boundaries.

---

## 1. Purpose

This document defines the logical business data model for the synthetic e-commerce database used by the Self-Hosted Multi-Agent AI Data Analyst.

The database must support realistic, independently verifiable analysis of:

- Merchandise sales and net merchandise sales.
- Quarter-over-quarter performance.
- Product and category performance.
- Customer and geographic segments.
- Discounts and gross profit.
- Payment attempts and successful collections.
- Returns and refunds.
- Campaign-attributed orders.

The model will also provide realistic workloads for Text-to-SQL, schema retrieval, RAG, agent tools and evaluation.

This is the selected logical model. Initial PostgreSQL schema DDL, deterministic seed-generation code, CSV loading instructions and static contract tests have been prepared. The DDL, database role grants and seed loader have not yet been executed against a PostgreSQL server. Versioned Alembic migrations, database-backed benchmark queries and integration tests remain pending.

## 2. Modeling principles

1. Every table has a documented grain: the business meaning of one row.
2. Primary keys, foreign keys, uniqueness and row-level checks enforce relational integrity.
3. Historical transaction attributes are snapshotted where current master data could otherwise rewrite history.
4. Financial values use exact decimal types, not binary floating-point types.
5. Sales, payments, refunds and campaign budgets are distinct measures with distinct time dimensions.
6. Queries must account for one-to-many relationships to prevent join fan-out and double counting.
7. Synthetic data generation must be deterministic, versioned and independently validated.
8. Business metrics must have explicit formulas, eligibility rules, currency treatment and reporting dates.
9. The schema should be realistic without creating unnecessary services or premature complexity.

## 3. Database organization

The PostgreSQL database will be named `analyst_db` and will use four logical schemas:

| Schema | Responsibility |
|---|---|
| `business` | Synthetic source business entities and transactions |
| `analytics` | Approved analytical views and reporting structures |
| `knowledge` | Business definitions, SQL examples, document chunks and embeddings |
| `app` | Application metadata and workflow persistence when implemented |

This document defines the logical `business` schema. The physical bootstrap also creates the `analytics`, `knowledge`, `app`, and `extensions` namespaces. The current application uses the knowledge namespace for schema/business retrieval; the analytics and app namespaces remain available for future structures as requirements are validated.

## 4. Entities and relationships

The initial business model contains eight tables:

1. `customers`
2. `categories`
3. `products`
4. `marketing_campaigns`
5. `orders`
6. `order_items`
7. `payments`
8. `return_events`

### 4.1 Relationship cardinality

| Parent | Child | Cardinality |
|---|---|---|
| customers | orders | One customer can place zero or many orders; each order has one customer |
| marketing_campaigns | orders | One campaign can be attributed to zero or many orders; an order has zero or one campaign |
| orders | order_items | An order must contain one or more items; each item belongs to one order |
| products | order_items | One product can appear in zero or many order items; each item references one product |
| categories | products | One category can contain zero or many products; each product has one current category |
| categories | order_items | One category can be referenced by zero or many historical order items |
| orders | payments | One order can have zero or many payment attempts/transactions |
| order_items | return_events | One order item can have zero or many return-line records |

**Important enforcement note:** ordinary foreign keys enforce that each order item references an existing order, but they do not enforce that every order has at least one item. The minimum-one-item invariant must be enforced by the order-creation transaction/service and by post-load integrity validation. We will not claim that a simple foreign key enforces it.

### 4.2 Mermaid ER diagram

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    MARKETING_CAMPAIGNS o|--o{ ORDERS : attributes
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : sold_as
    CATEGORIES ||--o{ PRODUCTS : current_category
    CATEGORIES ||--o{ ORDER_ITEMS : category_at_sale
    ORDERS ||--o{ PAYMENTS : has_attempts
    ORDER_ITEMS ||--o{ RETURN_EVENTS : may_have

    CUSTOMERS {
        BIGINT customer_id PK
        VARCHAR customer_name
        VARCHAR country_code
        VARCHAR customer_segment
        TIMESTAMPTZ created_at
    }
    CATEGORIES {
        BIGINT category_id PK
        VARCHAR category_name UK
    }
    PRODUCTS {
        BIGINT product_id PK
        VARCHAR sku UK
        VARCHAR product_name
        BIGINT category_id FK
        BOOLEAN is_active
    }
    MARKETING_CAMPAIGNS {
        BIGINT campaign_id PK
        VARCHAR campaign_name
        VARCHAR campaign_channel
        TIMESTAMPTZ starts_at
        TIMESTAMPTZ ends_at
        NUMERIC budget_usd
    }
    ORDERS {
        BIGINT order_id PK
        BIGINT customer_id FK
        BIGINT campaign_id FK
        TIMESTAMPTZ order_ts
        TIMESTAMPTZ completed_at
        VARCHAR order_status
        VARCHAR customer_segment_at_order
        VARCHAR customer_country_at_order
        VARCHAR currency_code
        NUMERIC fx_rate_to_usd
    }
    ORDER_ITEMS {
        BIGINT order_item_id PK
        BIGINT order_id FK
        BIGINT product_id FK
        BIGINT category_id_at_order FK
        SMALLINT line_number
        INTEGER quantity
        NUMERIC unit_price
        NUMERIC discount_amount
        NUMERIC unit_cost
    }
    PAYMENTS {
        BIGINT payment_id PK
        BIGINT order_id FK
        VARCHAR payment_reference UK
        VARCHAR payment_method
        VARCHAR payment_status
        NUMERIC amount
        TIMESTAMPTZ attempted_at
        TIMESTAMPTZ processed_at
    }
    RETURN_EVENTS {
        BIGINT return_id PK
        BIGINT order_item_id FK
        INTEGER quantity_requested
        INTEGER quantity_received
        VARCHAR return_status
        VARCHAR refund_status
        NUMERIC refund_amount
        TIMESTAMPTZ requested_at
        TIMESTAMPTZ received_at
        TIMESTAMPTZ refunded_at
    }
```

The diagram describes logical relationships. Detailed nullability, checks, indexes and cross-row constraints will be specified in physical DDL and migration tests.

## 5. Table grain and specifications

### 5.1 `customers`

**Grain:** One row per customer.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `customer_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `customer_name` | VARCHAR(120) | Required synthetic display name |
| `country_code` | VARCHAR(2) | Required uppercase ISO 3166-1 alpha-2 code; validate against an approved code list in the application/seed validator |
| `customer_segment` | VARCHAR(24) | `consumer`, `small_business` or `enterprise` |
| `created_at` | TIMESTAMPTZ | Required customer creation instant |

This table stores the current customer profile. Historical reporting uses order-time snapshots rather than silently applying today's profile to older orders.

Only synthetic identities are permitted. No real personal information, credentials or sensitive user data will be generated.

### 5.2 `categories`

**Grain:** One row per product category.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `category_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `category_name` | VARCHAR(80) | Required, unique category name |

The initial category structure is flat. A hierarchy is deferred until a real analytical requirement justifies it.

### 5.3 `products`

**Grain:** One row per product/SKU.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `product_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `sku` | VARCHAR(40) | Required, unique SKU |
| `product_name` | VARCHAR(160) | Required product name |
| `category_id` | BIGINT | Required foreign key to `categories` |
| `is_active` | BOOLEAN | Required current catalogue status |

The current product catalogue is not the source for historical selling price or unit cost. Those values are snapshotted in `order_items`.

### 5.4 `marketing_campaigns`

**Grain:** One row per marketing campaign.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `campaign_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `campaign_name` | VARCHAR(120) | Required name |
| `campaign_channel` | VARCHAR(32) | Controlled channel value |
| `starts_at` | TIMESTAMPTZ | Required start instant |
| `ends_at` | TIMESTAMPTZ | Required end instant; later than start |
| `budget_usd` | NUMERIC(14,2) | Non-negative planned budget in USD |

Initial channels: `paid_search`, `paid_social`, `email`, `affiliate` and `display`.

`budget_usd` is a planned budget, not actual campaign expenditure. Attributed order sales divided by planned budget must not be presented as true marketing ROI. Actual spend and multi-touch attribution are outside the initial scope.

### 5.5 `orders`

**Grain:** One row per order header.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `order_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `customer_id` | BIGINT | Required foreign key to `customers` |
| `campaign_id` | BIGINT | Nullable foreign key to `marketing_campaigns` |
| `order_ts` | TIMESTAMPTZ | Required order-placement instant |
| `completed_at` | TIMESTAMPTZ | Nullable until completion; required when status is completed |
| `order_status` | VARCHAR(24) | Controlled values: `pending`, `processing`, `completed`, `cancelled` |
| `sales_channel` | VARCHAR(32) | Controlled channel: `web`, `mobile_app`, `marketplace`, `sales_assisted` |
| `customer_segment_at_order` | VARCHAR(24) | Required historical segment snapshot |
| `customer_country_at_order` | VARCHAR(2) | Required historical country snapshot |
| `currency_code` | VARCHAR(3) | Required uppercase ISO 4217 code, validated against supported currencies |
| `fx_rate_to_usd` | NUMERIC(18,8) | Required positive USD-per-one-unit-of-order-currency rate |

Constraints and invariants:

- The customer must exist.
- The campaign must exist when supplied.
- `fx_rate_to_usd` must be greater than zero.
- A USD-denominated order must have an exchange rate of exactly 1.
- A completed order must have `completed_at`.
- `completed_at` must not precede `order_ts`.
- Controlled status, segment, sales-channel and currency values must be validated.

The exchange rate is captured at transaction time. It is not fetched dynamically during historical reporting.

### 5.6 `order_items`

**Grain:** One product line within one order.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `order_item_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `order_id` | BIGINT | Required foreign key to `orders` |
| `product_id` | BIGINT | Required foreign key to `products` |
| `category_id_at_order` | BIGINT | Required foreign key to `categories`; historical category snapshot |
| `line_number` | SMALLINT | Positive line number, unique within an order |
| `quantity` | INTEGER | Positive purchased quantity |
| `unit_price` | NUMERIC(14,2) | Non-negative per-unit selling price in order currency |
| `discount_amount` | NUMERIC(14,2) | Non-negative total discount for the entire line |
| `unit_cost` | NUMERIC(14,2) | Non-negative historical per-unit cost in order currency |

Constraints:

- All referenced records must exist.
- `(order_id, line_number)` must be unique.
- `quantity` must be greater than zero.
- `unit_price`, `unit_cost` and `discount_amount` must be non-negative.
- `discount_amount` must not exceed `quantity * unit_price`.

`discount_amount` is the total line discount, not a per-unit discount. The line's category, price and cost are snapshots so later product-catalogue edits do not rewrite historical results.

### 5.7 `payments`

**Grain:** One payment attempt or payment transaction.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `payment_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `order_id` | BIGINT | Required foreign key to `orders` |
| `payment_reference` | VARCHAR(100) | Required unique synthetic reference |
| `payment_method` | VARCHAR(32) | Controlled payment-method value |
| `payment_status` | VARCHAR(24) | `pending`, `succeeded`, `failed` or `cancelled` |
| `amount` | NUMERIC(14,2) | Positive attempted/processed amount in order currency |
| `attempted_at` | TIMESTAMPTZ | Required time of attempt creation |
| `processed_at` | TIMESTAMPTZ | Nullable until processing has completed |

A pending attempt must have a NULL `processed_at`. Succeeded, failed and cancelled attempts must have a non-NULL `processed_at` representing the recorded outcome. This is why `attempted_at` and `processed_at` are separate fields and `processed_at` is nullable. The database CHECK constraint and generator validator enforce this lifecycle.

An order may have several attempts, including failed attempts followed by a successful attempt. Payment values are not interchangeable with merchandise sales.

### 5.8 `return_events`

**Grain:** One return-line request/record for one order item. Multiple records may represent separate partial returns of the same item.

| Column | Proposed PostgreSQL type | Meaning and constraint |
|---|---|---|
| `return_id` | BIGINT GENERATED ... AS IDENTITY | Primary key |
| `order_item_id` | BIGINT | Required foreign key to `order_items` |
| `quantity_requested` | INTEGER | Positive quantity requested for return |
| `quantity_received` | INTEGER | Non-negative quantity actually received; no greater than requested |
| `return_status` | VARCHAR(24) | `requested`, `approved`, `rejected` or `received` |
| `refund_status` | VARCHAR(24) | `not_applicable`, `pending`, `refunded` or `failed` |
| `reason_code` | VARCHAR(40) | `damaged`, `wrong_item`, `not_as_described`, `changed_mind` or `size_or_fit` |
| `refund_amount` | NUMERIC(14,2) | Nullable until a refund amount is determined; original order currency |
| `requested_at` | TIMESTAMPTZ | Required request time |
| `received_at` | TIMESTAMPTZ | Required when quantity_received is positive; otherwise NULL |
| `refunded_at` | TIMESTAMPTZ | Required when refund status is refunded; otherwise NULL |

Return lifecycle and refund lifecycle are deliberately separate. The allowed initial lifecycle combinations are: requested/not_applicable, approved/pending, rejected/not_applicable, and received with not_applicable, pending, refunded or failed. An item can be received while its refund is still pending; a rejected return is not the same state as a failed refund.

Rules:

- `quantity_requested` must be positive.
- `quantity_received` must be between zero and `quantity_requested`.
- A return with positive `quantity_received` must have `received_at`, and it cannot precede `requested_at`.
- A return with zero `quantity_received` must have a NULL `received_at`.
- A refunded event must have a positive refund amount and `refunded_at`; the refund timestamp cannot precede `received_at`. A non-refunded event must have NULL `refund_amount` and `refunded_at`.
- A non-refunded event must not be counted as an issued refund.
- A rejected return must not be counted as received quantity.
- Total received quantity across all return records for an order item must not exceed its purchased quantity.

The total-quantity rule spans multiple rows. It requires transaction-level/application validation or a carefully designed database mechanism; an ordinary row-level CHECK constraint cannot enforce it.

Refund amounts are denominated in the original order currency and use the original order's exchange-rate snapshot for USD reporting.

## 6. Currency and financial precision policy

The initial reporting currency is USD. Orders may use a documented subset of ISO 4217 transaction currencies.

`orders.fx_rate_to_usd` means USD received for one unit of the transaction currency. All monetary amounts on an order and its items inherit that order currency.

Conversion formula:

`USD amount = transaction-currency amount * fx_rate_to_usd`

Financial calculations use PostgreSQL `NUMERIC` and Python `Decimal`. Binary floating-point types are prohibited for financial measures.

**Rounding policy:** retain decimal precision through intermediate calculations and aggregation; round final reported USD display amounts to two decimal places. If a later accounting requirement needs line-level posting/rounding, it must be defined as a separate metric policy and tested. Do not silently mix rounding methods.

Synthetic exchange rates are deterministic and versioned. No live FX service is required.

## 7. Date and reporting policy

All event timestamps use `TIMESTAMPTZ`. The initial reporting timezone is UTC and will be configurable through application settings.

Reporting-period boundaries are calculated by deterministic Python date/time utilities, not guessed by the LLM.

All reporting intervals use half-open boundaries:

`[period_start, next_period_start)`

The start is inclusive; the next period's start is exclusive.

### Sales period

Sales are assigned to the period containing `orders.order_ts`. Only orders with `order_status = 'completed'` are eligible for the defined completed-order sales measures. `completed_at` is retained for lifecycle analysis and does not silently replace the selected sales cohort date.

### Refund period

Refund-flow reporting uses `return_events.refunded_at` and includes only `refund_status = 'refunded'`. Refunds issued in one period are not automatically assigned to the period in which the original order was placed.

Sales-cohort analysis and refund-flow analysis are separate analytical perspectives.

## 8. Business metric definitions

Metric names, definitions, time dimensions and eligibility rules must be explicit. The application must not treat ambiguous terms such as "revenue" as universally defined.

### 8.1 Gross Merchandise Sales (USD)

Total merchandise selling value of eligible completed order items before discounts and refunds; excludes shipping and taxes.

`SUM(quantity * unit_price * fx_rate_to_usd)`

Period assignment: order placement timestamp.

### 8.2 Discounts (USD)

Total line discounts on eligible completed orders.

`SUM(discount_amount * fx_rate_to_usd)`

### 8.3 Net Merchandise Sales (USD)

The initial primary sales-performance metric: gross merchandise sales less line discounts, before returns/refunds.

`SUM((quantity * unit_price - discount_amount) * fx_rate_to_usd)`

Eligibility: completed orders whose `order_ts` is in the reporting period. Shipping and taxes are excluded. Returns are analyzed separately. The report must use the explicit label **Net Merchandise Sales (USD)** rather than an undefined accounting term.

### 8.4 Cost of Goods Sold (USD)

Historical product cost associated with eligible completed order items.

`SUM(quantity * unit_cost * fx_rate_to_usd)`

### 8.5 Gross Profit Before Returns (USD)

`Net Merchandise Sales - Cost of Goods Sold`

This initial measure excludes the accounting treatment of returned inventory.

### 8.6 Refunds Issued (USD)

Refund amounts for records with `refund_status = 'refunded'`, grouped by `refunded_at` within the requested period. Convert using the original order's exchange rate.

### 8.7 Net Merchandise Sales After Cohort Refunds (USD)

Net merchandise sales for orders placed in a selected cohort, less refunds issued for those orders up to an explicitly supplied evaluation cutoff timestamp. Reports must disclose that as-of timestamp because some orders may not have completed their return window.

This cohort measure is distinct from refunds issued during a reporting period.

### 8.8 Successful Payments Collected (USD)

Successful payment transaction amounts grouped by payment processing time. This is a payment-flow measure, not a substitute for merchandise sales.

### 8.9 Marketing budget

`budget_usd` is planned budget. Without actual spend data, the system cannot calculate actual return on ad spend or claim true campaign ROI.

## 9. Join-grain and aggregation safety

The model contains one-to-many relationships:

- Orders to order items.
- Orders to payments.
- Order items to return records.

Joining these relations together without controlling grain can multiply rows. For example, three order items joined to two payments can produce six rows and duplicate item-level sales.

Required query-design rules:

1. Identify the grain of every measure before joining.
2. Aggregate independent one-to-many child tables to a compatible grain before combining them.
3. Do not sum order-level values after a join that duplicates order rows.
4. Validate joins against known synthetic ground truth.
5. Include fan-out traps in the Text-to-SQL benchmark.
6. Reconcile sales, payments and refunds as separate measures.

## 10. Historical attribute policy

The following values are transaction-time snapshots:

- Customer segment at order time.
- Customer country at order time.
- Product category at order-item time.
- Product selling price at order-item time.
- Product unit cost at order-item time.
- Exchange rate at order time.

This prevents updates to current customer or product master data from rewriting past transaction analysis.

## 11. Synthetic data strategy

All business data will be synthetic, deterministic and reproducible.

The generator will use:

- A fixed random seed.
- A versioned configuration.
- Deterministic identifiers and stable generation order.
- Valid primary and foreign keys.
- Documented date distributions.
- Multiple customer segments and countries.
- Multiple product categories and SKUs.
- A documented subset of transaction currencies.
- Discounts and varying order sizes.
- Successful, pending and failed payment attempts.
- Partial and complete returns.
- Campaign-attributed and unattributed orders.

The dataset will span multiple quarters. The Q4 2026 partial period contains event timestamps strictly before November 26, 2026 00:00:00 UTC; that instant is the exclusive data cutoff. Event timestamps are capped at November 25, 2026 23:59:59 UTC so payment and return events cannot leak beyond the documented reporting window.

### Controlled analytical scenario

The generator will include a documented analytical pattern in which Q3 2026 Net Merchandise Sales are lower than Q2 2026, with identifiable product and customer-segment contributors. Exact ground-truth values will be produced by the seed-generation process and stored in benchmark fixtures. The model will not be given those expected answers in the benchmark prompt.

Dataset row counts will be chosen after measuring seed-generation time, query behavior and memory use on the target Mac. They will not be invented in advance.

## 12. Data integrity requirements

### Row-level constraints

- Required attributes are NOT NULL.
- Status, segment, channel and method values are constrained to documented sets.
- Monetary amounts are non-negative or positive as appropriate.
- Exchange rates are positive.
- USD exchange rate is exactly 1.
- Discounts do not exceed gross line sales.
- Order completion timestamps obey lifecycle chronology.
- Campaign end is later than campaign start.
- Order line number is unique within an order.
- Received return quantity does not exceed requested quantity.
- Refunded records have refund amount and timestamp.

### Cross-row invariants

- Every order has at least one order item.
- Total received return quantity for an order item does not exceed purchased quantity.
- Total refunds for an order item do not exceed the defined refundable net line amount, subject to the explicit synthetic refund policy.

These invariants require service-level transactional validation, post-load integrity checks or carefully designed database mechanisms. They must not be misrepresented as simple row-level constraints.

### Reproducibility

- Identical generator version, seed and configuration must produce identical logical records.
- Seed output counts and validation results must be recorded.
- Benchmark fixtures and ground truth must be version-controlled.
- Data-quality validation must run after seeding.

## 13. Initial index candidates

Candidate indexes include:

- `orders(order_ts)`
- `orders(customer_id, order_ts)`
- `orders(order_status, order_ts)`
- `order_items(order_id)`
- `order_items(product_id)`
- `order_items(category_id_at_order)`
- `payments(order_id)`
- `return_events(order_item_id)`
- `return_events(refund_status, refunded_at)`

These are candidates, not an instruction to create every index. Primary-key and unique constraints create their required indexes. Additional indexes must be justified by representative query plans and benchmark measurements. `EXPLAIN ANALYZE` executes the statement and must be used only under controlled test conditions.

## 14. Migration, seeding and recovery

Alembic will manage schema migrations. Migrations must be versioned, reproducible on a fresh database and reviewable. Upgrade/downgrade behavior will be tested where applicable.

The seed process will be versioned and deterministic. It must validate row counts, references, statuses, financial invariants and the controlled analytical scenario.

Local credentials, `.env` files, database data directories and persistent volume contents must not be committed to Git.

Logical backup and restore procedures will use PostgreSQL tools such as `pg_dump` and `pg_restore`. A backup is not considered validated until restoration into a fresh database succeeds and schema/data checks pass.

## 15. Database access model

Separate credentials and roles will be used:

- **Migration/owner role:** creates schemas, applies migrations and loads controlled seed data. Never supplied to the LLM-facing executor.
- **`analytics_reader`:** CONNECT, USAGE on approved schemas and SELECT on approved analytical objects only. No INSERT, UPDATE, DELETE, TRUNCATE, CREATE, ALTER, DROP, ownership or role-escalation privileges.
- **Knowledge ingestion role:** narrowly scoped write access to approved knowledge objects, separate from the analytical reader.

SQL execution also uses application validation, read-only transaction settings, statement/lock timeouts and result limits. Read-only transactions are defense in depth, not a replacement for least-privilege grants. Hard security rejections cannot be bypassed by model retries or human approval.

## 16. Local infrastructure and resource constraints

The initial database is planned to run in one Colima-managed PostgreSQL/pgvector container with a persistent named volume. The Python application and Ollama will initially run natively on macOS where practical.

The host has 8 GB unified memory. Initial container allocation will be conservative (planning estimate: approximately two CPU cores and up to 2 GB for the Colima VM, subject to measurement). PostgreSQL settings and pool size will be tuned only after observing memory pressure and actual workloads.

Redis, ClickHouse, MinIO, Kubernetes, a separate vector database and cloud-managed databases are deferred unless measurable requirements justify them.

## 17. Validation and acceptance plan

### Installation and compatibility

1. Colima starts on Apple Silicon.
2. Docker CLI reaches the local runtime.
3. The selected image supports `linux/arm64`.
4. PostgreSQL reports the expected server version.
5. `CREATE EXTENSION vector` succeeds.
6. The installed pgvector version is read from PostgreSQL catalog metadata.
7. The pulled image digest is recorded.

### Data model

1. Fresh migrations succeed.
2. Expected tables, columns and constraints exist.
3. Primary and foreign keys reject invalid records.
4. Order line uniqueness is enforced.
5. Cross-row invariants are validated.
6. Repeated seed runs with the same version/seed/config produce identical logical data.
7. Documented grains match actual records.
8. Metric SQL matches independently computed ground truth.

### Security

1. `analytics_reader` can run approved SELECT queries.
2. INSERT, UPDATE, DELETE and TRUNCATE are rejected.
3. CREATE, ALTER and DROP are rejected.
4. Unauthorized schemas/tables are inaccessible.
5. Timeouts and result limits work.
6. Credentials do not appear in prompts or logs.

### Retrieval

1. The extension loads.
2. Actual embedding dimensions match the vector column.
3. Exact similarity search returns expected neighbors.
4. Metadata filters work.
5. Recall@K, precision@K and latency are recorded.
6. Any approximate index is compared with exact-search results.

### Recovery

1. A logical backup succeeds.
2. Restoration into a fresh database succeeds.
3. Restored schema and data are verified.

No database component will be described as complete until its relevant acceptance tests have actually passed.

## 18. Known limitations

- Marketing attribution is single-touch.
- USD is the initial reporting currency.
- Exchange rates are synthetic transaction-time snapshots.
- Shipping and taxes are excluded from primary merchandise-sales metrics.
- Return reporting focuses on returns and refunds, not inventory restocking.
- Full accounting revenue recognition is out of scope.
- Actual marketing spend is not modeled at granular event level.
- Customer and product history is represented through transaction-time snapshots, not a complete slowly changing dimension framework.

These limitations are explicit and may be revised when a demonstrated analytical requirement justifies doing so.

---

**Document status:** Logical data model version 0.4, retained as the reference design for the synthetic e-commerce schema.

**Implementation status:** The physical PostgreSQL 18 schema, deterministic seed fixture, restricted read-only analytics role, and live application query path have been exercised in the project environment. The reference dataset contains 2,618 orders. The deployed knowledge index contains nine source documents and 33 chunks. Fresh-clone instructions and the separate knowledge-ingestion bootstrap limitation are documented in database/README.md.

**Validation boundary:** These results describe the validated local project instance. Re-run the database bootstrap and integrity checks when provisioning a different host; do not assume a fresh clone already contains a provisioned database.

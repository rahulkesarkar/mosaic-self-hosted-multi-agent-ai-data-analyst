# Synthetic E-Commerce Database — Logical Data Model

**Project:** Self-Hosted Multi-Agent AI Data Analyst
**Document version:** 0.1
**Status:** Proposed design
**Database:** PostgreSQL 18
**Vector extension:** pgvector 0.8.7
**Business domain:** Synthetic e-commerce and online retail
**Implementation status:** Design only; database not yet provisioned.

---

## 1. Purpose

This document defines the proposed logical data model for the synthetic e-commerce database used by the Self-Hosted Multi-Agent AI Data Analyst.

The database will support realistic analytical investigations, including:

- Revenue and sales analysis.
- Quarter-over-quarter comparisons.
- Product and category performance.
- Customer segmentation.
- Geographic analysis.
- Discount analysis.
- Payment performance.
- Returns and refunds.
- Marketing campaign attribution.
- Gross profit analysis.

The database will also serve as the foundation for Text-to-SQL generation, RAG retrieval, tool integration, evaluation and analytical verification.

This document defines the logical data model. Physical PostgreSQL DDL, migrations, indexes, database roles and seed-generation scripts will be implemented in subsequent milestones.

## 2. Data Modeling Objectives

The database must follow these principles:

1. Every table has an explicitly documented grain.
2. Primary keys and foreign keys enforce relational integrity.
3. Historical business attributes are preserved where necessary.
4. Financial values use exact decimal types rather than floating-point types.
5. Revenue, discounts, payments and refunds have distinct definitions.
6. One-to-many relationships must not accidentally multiply analytical measures.
7. Synthetic data must be deterministic and reproducible.
8. Business metrics must have independently verifiable definitions.
9. The schema must support realistic SQL complexity without unnecessary infrastructure.
10. All relevant limitations and assumptions must be documented.

## 3. Database Organization

The database will be named `analyst_db`.

It will contain four logical schemas:

| Schema | Responsibility |
|---|---|
| `business` | Synthetic e-commerce source data |
| `analytics` | Approved analytical views and reporting structures |
| `knowledge` | Business definitions, SQL examples, documents and embeddings |
| `app` | Application metadata and workflow persistence |

This document primarily defines the `business` schema.

The other schemas will be implemented as their respective application components are developed.

## 4. Entity Relationship Model

The initial business model contains eight entities:

1. Customers
2. Categories
3. Products
4. Marketing campaigns
5. Orders
6. Order items
7. Payments
8. Return events

### 4.1 Relationships

| Parent entity | Child entity | Relationship |
|---|---|---|
| Customers | Orders | One-to-many |
| Marketing campaigns | Orders | One-to-many, optional campaign per order |
| Orders | Order items | One-to-many |
| Products | Order items | One-to-many |
| Categories | Products | One-to-many |
| Categories | Order items | One-to-many historical category references |
| Orders | Payments | One-to-many |
| Order items | Return events | One-to-many |

### 4.2 Relationship rules

- One customer can place multiple orders.
- Every order belongs to exactly one customer.
- An order may optionally be attributed to one marketing campaign.
- One campaign may be attributed to multiple orders.
- Every order contains one or more order items.
- One product may appear in many order items.
- Every product belongs to one category in the current product catalogue.
- An order can have multiple payment attempts or transactions.
- An order item can have multiple partial return events.

The initial marketing attribution model is single-touch attribution. Multi-touch attribution is outside the first implementation scope.

## 5. Table Grain

Table grain defines precisely what one row represents.

| Table | Grain |
|---|---|
| `customers` | One customer |
| `categories` | One product category |
| `products` | One product or SKU |
| `marketing_campaigns` | One marketing campaign |
| `orders` | One order header |
| `order_items` | One product line within an order |
| `payments` | One payment attempt or transaction |
| `return_events` | One return event for one order item |

The distinction between order-level and order-item-level records is essential.

For example, an order containing three products must have one order record and three order-item records.

Revenue calculations must use the correct grain to avoid duplicated totals.

## 6. Table Specifications

### 6.1 `customers`

**Purpose:** Stores customer profile information and current customer segmentation.

**Grain:** One row per customer.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `customer_id` | BIGINT | Primary key, generated identity |
| `customer_name` | VARCHAR(120) | Required synthetic name |
| `country_code` | CHAR(2) | ISO 3166-1 alpha-2 country code |
| `customer_segment` | VARCHAR(24) | consumer, small_business or enterprise |
| `created_at` | TIMESTAMPTZ | Customer creation timestamp |

Customer country and segment represent the current profile.

Historical values relevant to a transaction will also be stored on the order record.

No real personal information will be included in the synthetic data.

### 6.2 `categories`

**Purpose:** Stores product category definitions.

**Grain:** One row per category.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `category_id` | BIGINT | Primary key, generated identity |
| `category_name` | VARCHAR(80) | Required and unique |

The initial model uses a flat category hierarchy. Nested categories may be introduced later if an analytical requirement justifies them.

### 6.3 `products`

**Purpose:** Stores the current product catalogue.

**Grain:** One row per product or SKU.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `product_id` | BIGINT | Primary key, generated identity |
| `sku` | VARCHAR(40) | Required and unique |
| `product_name` | VARCHAR(160) | Required product name |
| `category_id` | BIGINT | Foreign key to categories |
| `is_active` | BOOLEAN | Current product availability |

Historical product selling prices, cost and category attribution will be stored in order items rather than inferred from the current product catalogue.

### 6.4 `marketing_campaigns`

**Purpose:** Stores marketing campaign metadata.

**Grain:** One row per marketing campaign.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `campaign_id` | BIGINT | Primary key, generated identity |
| `campaign_name` | VARCHAR(120) | Required campaign name |
| `campaign_channel` | VARCHAR(32) | Acquisition channel |
| `starts_at` | TIMESTAMPTZ | Campaign start timestamp |
| `ends_at` | TIMESTAMPTZ | Campaign end timestamp |
| `budget_usd` | NUMERIC(14,2) | Non-negative planned budget |

Proposed channels:

- paid_search
- paid_social
- email
- affiliate
- display

Campaign budget is not equivalent to actual campaign expenditure. We will not claim to calculate true marketing ROI from budget and attributed sales alone.

Actual campaign spend analysis is deferred until a sufficiently granular spend model is designed.

### 6.5 `orders`

**Purpose:** Stores order-level transaction information and historical customer context.

**Grain:** One row per order.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `order_id` | BIGINT | Primary key, generated identity |
| `customer_id` | BIGINT | Required foreign key to customers |
| `campaign_id` | BIGINT | Nullable foreign key to marketing_campaigns |
| `order_ts` | TIMESTAMPTZ | Required order placement timestamp |
| `completed_at` | TIMESTAMPTZ | Completion timestamp, nullable until completed |
| `order_status` | VARCHAR(24) | pending, processing, completed or cancelled |
| `sales_channel` | VARCHAR(32) | web, mobile_app, marketplace or sales_assisted |
| `customer_segment_at_order` | VARCHAR(24) | Historical segment snapshot |
| `customer_country_at_order` | CHAR(2) | Historical country snapshot |
| `currency_code` | CHAR(3) | ISO 4217 transaction currency |
| `fx_rate_to_usd` | NUMERIC(18,8) | Exchange rate snapshot |

Constraints:

- Customer must exist.
- Campaign must exist when provided.
- Exchange rate must be positive.
- USD orders must use an exchange rate of 1.
- Completed orders must have a completion timestamp.
- Completion timestamps must not precede the order timestamp.
- Currency and segment values must be validated.

The exchange rate represents USD per one unit of the transaction currency.

This exchange rate is captured for the original transaction and retained for historical calculations.

### 6.6 `order_items`

**Purpose:** Stores product-level transaction details and historical financial information.

**Grain:** One product line within one order.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `order_item_id` | BIGINT | Primary key, generated identity |
| `order_id` | BIGINT | Foreign key to orders |
| `product_id` | BIGINT | Foreign key to products |
| `category_id_at_order` | BIGINT | Historical category snapshot |
| `line_number` | SMALLINT | Positive line number within order |
| `quantity` | INTEGER | Positive purchased quantity |
| `unit_price` | NUMERIC(14,2) | Per-unit selling price in order currency |
| `discount_amount` | NUMERIC(14,2) | Total discount for the complete line |
| `unit_cost` | NUMERIC(14,2) | Historical per-unit product cost |

Constraints:

- All referenced entities must exist.
- Line number must be unique within each order.
- Quantity must be positive.
- Unit price and unit cost must be non-negative.
- Discount must be non-negative.
- Discount must not exceed gross line sales.

The discount amount represents the total discount for the line, not a per-unit discount.

The category snapshot preserves the category assigned at the transaction time.

Historical unit cost and selling price prevent changes to the current product catalogue from rewriting past profitability.

This table is the primary source for merchandise sales calculations.

### 6.7 `payments`

**Purpose:** Stores payment attempts and transactions.

**Grain:** One payment attempt or transaction.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `payment_id` | BIGINT | Primary key, generated identity |
| `order_id` | BIGINT | Foreign key to orders |
| `payment_reference` | VARCHAR(100) | Required unique synthetic reference |
| `payment_method` | VARCHAR(32) | Payment method |
| `payment_status` | VARCHAR(24) | pending, succeeded, failed or cancelled |
| `amount` | NUMERIC(14,2) | Positive amount in order currency |
| `processed_at` | TIMESTAMPTZ | Transaction processing timestamp |

An order can have multiple payment attempts or partial transactions.

Payment information is used for:

- Payment success rates.
- Failed payment analysis.
- Collection analysis.
- Order-to-payment reconciliation.

Payment amounts are not automatically equivalent to merchandise sales.

The transaction currency is inherited from the associated order.

### 6.8 `return_events`

**Purpose:** Records returns and refunds associated with order items.

**Grain:** One return event for one order item.

| Column | PostgreSQL type | Constraints and meaning |
|---|---|---|
| `return_id` | BIGINT | Primary key, generated identity |
| `order_item_id` | BIGINT | Foreign key to order_items |
| `quantity_returned` | INTEGER | Positive returned quantity |
| `return_status` | VARCHAR(24) | requested, approved, rejected or refunded |
| `reason_code` | VARCHAR(40) | Return reason |
| `refund_amount` | NUMERIC(14,2) | Refund in original order currency |
| `requested_at` | TIMESTAMPTZ | Return request timestamp |
| `refunded_at` | TIMESTAMPTZ | Refund timestamp, nullable |

Constraints:

- The referenced order item must exist.
- Returned quantity must be positive.
- Refund amount must be non-negative.
- Refunded events must have a refund timestamp.
- Non-refunded events must not be treated as issued refunds.
- Total returned quantity must not exceed the purchased quantity.

The final returned-quantity rule spans multiple records. It requires transactional or application-level validation rather than an ordinary row-level CHECK constraint.

Multiple partial return events are allowed for the same order item.

Refunds use the exchange-rate snapshot associated with the original order.

## 7. Monetary and Currency Policy

The initial reporting currency is USD.

Orders may be placed in different transaction currencies.

The original currency is stored in `orders.currency_code`.

The exchange-rate snapshot is stored in `orders.fx_rate_to_usd`.

All monetary values in order items and payment records use the currency of their parent order.

### Conversion formula

USD amount = transaction-currency amount × order exchange rate.

Example:

- Unit price: 100 transaction-currency units.
- Quantity: 2.
- Exchange rate: 0.75 USD per transaction-currency unit.

Gross converted sales = 100 × 2 × 0.75 = USD 150.00.

All financial calculations must use PostgreSQL NUMERIC or an equivalent exact-decimal representation in Python.

Floating-point arithmetic must not be used for financial totals.

The initial exchange-rate dataset will be synthetic and deterministic. No live FX service is required.

## 8. Date and Reporting Policy

All event timestamps use TIMESTAMPTZ.

The initial reporting timezone is UTC, configurable through application settings.

Reporting boundaries will be calculated through deterministic Python logic.

All analytical period filters will use half-open intervals:

`[period_start, next_period_start)`

The start is inclusive and the next-period boundary is exclusive.

### Sales period assignment

Sales performance is assigned using `orders.order_ts`.

Eligibility for merchandise-sales reporting also requires a completed order.

`completed_at` supports lifecycle analysis but does not silently replace the order-placement date for sales cohort reporting.

### Refund period assignment

Refund-flow reporting uses `return_events.refunded_at`.

Refunds issued during a quarter must not automatically be assigned to the quarter of the original sale.

Sales cohort analysis and refund-flow analysis are separate analytical perspectives.

## 9. Business Metric Definitions

All business metrics must have explicit definitions.

### 9.1 Gross Merchandise Sales

Definition:

Total merchandise selling value for eligible completed order items before discounts and refunds.

Formula:

SUM(quantity × unit_price × fx_rate_to_usd)

Shipping and taxes are excluded.

Period assignment: order placement timestamp.

### 9.2 Discounts

Definition:

Total discount value applied to eligible completed order lines.

Formula:

SUM(discount_amount × fx_rate_to_usd)

### 9.3 Net Merchandise Sales

This is the initial primary sales-performance measure.

Definition:

Gross merchandise sales less line-level discounts, before returns and refunds.

Formula:

SUM((quantity × unit_price - discount_amount) × fx_rate_to_usd)

Eligibility:

- Order status must be completed.
- Order placement timestamp must belong to the reporting period.
- Shipping and taxes are excluded.
- Returns are reported separately.

The output must use the explicit label **Net Merchandise Sales (USD)** rather than presenting it as an undefined accounting revenue figure.

### 9.4 Cost of Goods Sold

Definition:

Historical product cost associated with eligible completed order items.

Formula:

SUM(quantity × unit_cost × fx_rate_to_usd)

The historical unit cost is stored on order items.

### 9.5 Gross Profit Before Returns

Definition:

Net merchandise sales less cost of goods sold.

Formula:

Net Merchandise Sales - Cost of Goods Sold

This initial metric does not attempt full accounting treatment of returned inventory.

### 9.6 Refunds Issued

Definition:

Amounts belonging to return events with refunded status and a refunded_at timestamp inside the reporting period.

Refunds are converted to USD using the original order exchange-rate snapshot.

### 9.7 Net Merchandise Sales After Cohort Refunds

Definition:

Net merchandise sales for orders placed during a reporting period, less refunds issued for those orders by an explicitly documented evaluation cutoff timestamp.

The result must disclose the as-of timestamp because some orders may not have completed their return window.

This is a cohort measure, distinct from refunds issued during a reporting period.

### 9.8 Payments Collected

Definition:

Successful payment transaction amounts grouped by payment processing time.

This is a payment-flow measure and must not be confused with merchandise sales.

## 10. Join and Aggregation Safety

The database contains several one-to-many relationships:

- Orders to order items.
- Orders to payments.
- Order items to return events.

Joining all these relationships together without controlling their grain can multiply rows and overstate analytical totals.

Example:

An order with three order items and two payment records can produce six joined rows.

Each item may then be counted twice.

Implementation requirements:

- Identify the grain of each analytical measure.
- Aggregate one-to-many relationships before combining them with unrelated measures.
- Avoid summing duplicated order-level values after multi-table joins.
- Validate joins against known synthetic results.
- Include join fan-out cases in the SQL benchmark.
- Test reconciliation between sales, payments and refunds.

This is a critical area for both Text-to-SQL evaluation and verification.

## 11. Historical Attribute Policy

The following values are preserved as transaction-time snapshots:

- Customer segment at order time.
- Customer country at order time.
- Product category at order-item time.
- Product selling price at order-item time.
- Product unit cost at order-item time.
- Exchange rate at order time.

This prevents changes in current customer or product records from silently rewriting historical analytical results.

## 12. Synthetic Data Generation Strategy

The dataset will be fully synthetic and reproducible.

The generation process will use:

- A fixed random seed.
- Versioned generation configuration.
- Deterministic identifiers.
- Valid primary and foreign keys.
- Documented date distributions.
- Multiple customer segments.
- Geographic variation.
- Multiple product categories.
- Multiple transaction currencies.
- Discounts and variable order sizes.
- Successful and unsuccessful payment attempts.
- Partial and complete returns.
- Marketing campaign attribution.

The data will cover multiple quarters.

### Controlled analytical scenarios

The synthetic dataset will include documented analytical patterns, including a decline in Q3 2026 net merchandise sales relative to Q2 2026.

The decline will have identifiable contributing products and customer segments.

The exact ground-truth values will be stored in benchmark fixtures and the seed-generation configuration.

The model will not receive the expected answers as part of the benchmark questions.

The objective is to test whether the application discovers and explains the patterns through actual database analysis.

### Dataset size

The initial record counts will be selected after considering memory consumption, query complexity and execution time on the target Mac.

We will not invent dataset volumes before measuring the generation and execution workload.

## 13. Data Integrity Requirements

### Referential integrity

- Every order references an existing customer.
- Every order item references an existing order and product.
- Every product references an existing category.
- Every payment references an existing order.
- Every return references an existing order item.
- Every campaign reference points to an existing campaign.

### Financial integrity

- Prohibited negative financial values are rejected.
- Exchange rates must be positive.
- USD orders must use an exchange rate of 1.
- Discounts cannot exceed gross line sales.
- Monetary calculations use exact-decimal types.
- Refund status must agree with refund timestamps and amounts.

### Transaction integrity

- Completed orders must have a completion timestamp.
- Completion must not precede order placement.
- Returned quantities cannot exceed purchased quantities.
- Payment references must be unique.
- Order line numbers must be unique within an order.

### Reproducibility

- Identical seed and configuration must generate identical logical records.
- Seed output counts must be recorded.
- Data-quality validation must run after seeding.
- Benchmark fixtures must be version-controlled.

Cross-row financial and quantity invariants must be validated transactionally or through suitable application/database procedures.

They must not be incorrectly implemented as ordinary row-level CHECK constraints.

## 14. Initial Indexing Candidates

Potential indexes include:

- orders(order_ts)
- orders(customer_id, order_ts)
- orders(order_status, order_ts)
- order_items(order_id)
- order_items(product_id)
- order_items(category_id_at_order)
- payments(order_id)
- return_events(order_item_id)
- return_events(return_status, refunded_at)

These are candidates, not a requirement to create every index immediately.

Primary-key and unique constraints provide their necessary indexes.

Additional indexing must be justified through actual query plans and measured workload performance.

## 15. Implementation Sequence

The data model will be implemented in this order:

1. Review and approve logical entities and relationships.
2. Complete the ER diagram.
3. Finalize physical PostgreSQL types and constraints.
4. Prepare versioned Alembic migrations.
5. Configure database roles and permissions.
6. Implement deterministic synthetic data generation.
7. Validate seeded data against documented invariants.
8. Create the data dictionary.
9. Build benchmark SQL and expected-result fixtures.
10. Validate important business metrics against PostgreSQL.
11. Measure actual query performance.
12. Introduce additional indexes only when justified.

## 16. Known Scope Limitations

The initial model has explicit limitations:

- Single-touch campaign attribution.
- USD reporting currency.
- Deterministic synthetic exchange rates.
- Shipping and taxes excluded from the primary merchandise-sales metric.
- Return reporting focuses on returned quantities and refunds rather than inventory restocking.
- Current and historical customer segmentation are separate.
- Product category attribution is snapshotted at order-item level.
- Full accounting revenue recognition is outside the initial project scope.
- Actual campaign expenditure is not yet modeled at a granular level.

These limitations may be expanded when a genuine analytical requirement justifies it.

---

**Document status:** Proposed logical data model, version 0.1.

**Implementation status:** Design only. No database DDL, migrations, tables or seed scripts have been implemented.

**Next milestone:** Review the ER diagram, validate business metric definitions, finalize physical constraints and prepare PostgreSQL DDL.

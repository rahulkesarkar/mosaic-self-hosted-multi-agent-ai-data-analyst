\set ON_ERROR_STOP on

-- Read-only, post-load integrity checks for the synthetic e-commerce fixture.
-- Run after schema creation and seed loading. This file does not modify data.

BEGIN READ ONLY;

DO $verify$
DECLARE
    v_count BIGINT;
    v_failures TEXT[] := ARRAY[]::TEXT[];
BEGIN
    SELECT COUNT(*)
    INTO v_count
    FROM business.orders AS o
    WHERE NOT EXISTS (
        SELECT 1
        FROM business.order_items AS oi
        WHERE oi.order_id = o.order_id
    );
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s order(s) have no order items', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM business.orders AS o
    WHERE o.order_status = 'completed'
      AND NOT EXISTS (
          SELECT 1
          FROM business.payments AS p
          WHERE p.order_id = o.order_id
            AND p.payment_status = 'succeeded'
      );
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s completed order(s) have no successful payment', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM business.payments AS p
    JOIN business.orders AS o ON o.order_id = p.order_id
    WHERE p.attempted_at < o.order_ts
       OR (p.processed_at IS NOT NULL AND p.processed_at < p.attempted_at)
       OR (p.payment_status = 'succeeded' AND o.order_status <> 'completed');
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s payment record(s) violate order/payment chronology or state', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM (
        SELECT oi.order_item_id
        FROM business.order_items AS oi
        JOIN business.return_events AS re
          ON re.order_item_id = oi.order_item_id
        GROUP BY oi.order_item_id, oi.quantity
        HAVING SUM(re.quantity_received) > oi.quantity
    ) AS over_returned;
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s order item(s) have more received return quantity than purchased quantity', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM (
        SELECT oi.order_item_id
        FROM business.order_items AS oi
        JOIN business.return_events AS re
          ON re.order_item_id = oi.order_item_id
        WHERE re.refund_status = 'refunded'
        GROUP BY oi.order_item_id, oi.quantity, oi.unit_price, oi.discount_amount
        HAVING SUM(re.refund_amount) > (oi.quantity * oi.unit_price - oi.discount_amount)
    ) AS over_refunded;
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s order item(s) have refunds above their net line amount', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM business.orders AS o
    JOIN business.marketing_campaigns AS mc
      ON mc.campaign_id = o.campaign_id
    WHERE o.order_ts < mc.starts_at
       OR o.order_ts >= mc.ends_at;
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s attributed order(s) fall outside their campaign period', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM business.orders AS o
    JOIN business.customers AS c ON c.customer_id = o.customer_id
    WHERE c.created_at > o.order_ts;
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s order(s) predate customer creation', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM business.return_events AS re
    JOIN business.order_items AS oi ON oi.order_item_id = re.order_item_id
    JOIN business.orders AS o ON o.order_id = oi.order_id
    WHERE re.requested_at < o.order_ts;
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s return request(s) predate their order', v_count)
        );
    END IF;

    SELECT COUNT(*)
    INTO v_count
    FROM (
        SELECT event_key
        FROM (
            SELECT order_ts AS event_ts, 'orders.order_ts' AS event_key
            FROM business.orders
            UNION ALL
            SELECT completed_at, 'orders.completed_at'
            FROM business.orders
            WHERE completed_at IS NOT NULL
            UNION ALL
            SELECT created_at, 'customers.created_at'
            FROM business.customers
            UNION ALL
            SELECT attempted_at, 'payments.attempted_at'
            FROM business.payments
            UNION ALL
            SELECT processed_at, 'payments.processed_at'
            FROM business.payments
            WHERE processed_at IS NOT NULL
            UNION ALL
            SELECT requested_at, 'return_events.requested_at'
            FROM business.return_events
            UNION ALL
            SELECT received_at, 'return_events.received_at'
            FROM business.return_events
            WHERE received_at IS NOT NULL
            UNION ALL
            SELECT refunded_at, 'return_events.refunded_at'
            FROM business.return_events
            WHERE refunded_at IS NOT NULL
        ) AS event_times(event_ts, event_key)
        WHERE event_ts >= TIMESTAMPTZ '2026-11-26 00:00:00+00'
    ) AS events_after_cutoff;
    IF v_count > 0 THEN
        v_failures := array_append(
            v_failures,
            format('%s event timestamp(s) are at or after the exclusive data cutoff', v_count)
        );
    END IF;

    IF cardinality(v_failures) > 0 THEN
        RAISE EXCEPTION USING
            MESSAGE = 'Synthetic business data failed post-load integrity validation',
            DETAIL = array_to_string(v_failures, E'\n');
    END IF;

    RAISE NOTICE 'All post-load cross-row integrity checks passed.';
END;
$verify$;

\echo '===== LOADED TABLE COUNTS ====='
SELECT 'customers' AS table_name, COUNT(*) AS row_count FROM business.customers
UNION ALL
SELECT 'categories', COUNT(*) FROM business.categories
UNION ALL
SELECT 'products', COUNT(*) FROM business.products
UNION ALL
SELECT 'marketing_campaigns', COUNT(*) FROM business.marketing_campaigns
UNION ALL
SELECT 'orders', COUNT(*) FROM business.orders
UNION ALL
SELECT 'order_items', COUNT(*) FROM business.order_items
UNION ALL
SELECT 'payments', COUNT(*) FROM business.payments
UNION ALL
SELECT 'return_events', COUNT(*) FROM business.return_events
ORDER BY table_name;

\echo '===== QUARTERLY NET MERCHANDISE SALES — USD ====='
SELECT
    date_trunc('quarter', o.order_ts AT TIME ZONE 'UTC')::DATE AS quarter_start_utc,
    ROUND(
        SUM((oi.quantity * oi.unit_price - oi.discount_amount) * o.fx_rate_to_usd),
        2
    ) AS net_merchandise_sales_usd,
    COUNT(DISTINCT o.order_id) AS completed_order_count
FROM business.orders AS o
JOIN business.order_items AS oi ON oi.order_id = o.order_id
WHERE o.order_status = 'completed'
  AND o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00'
  AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00'
GROUP BY 1
ORDER BY 1;

\echo '===== Q2 TO Q3 2026 NET SALES BY CUSTOMER SEGMENT ====='
WITH segment_sales AS (
    SELECT
        o.customer_segment_at_order,
        SUM((oi.quantity * oi.unit_price - oi.discount_amount) * o.fx_rate_to_usd)
            FILTER (
                WHERE o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00'
                  AND o.order_ts < TIMESTAMPTZ '2026-07-01 00:00:00+00'
            ) AS q2_net_sales_usd,
        SUM((oi.quantity * oi.unit_price - oi.discount_amount) * o.fx_rate_to_usd)
            FILTER (
                WHERE o.order_ts >= TIMESTAMPTZ '2026-07-01 00:00:00+00'
                  AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00'
            ) AS q3_net_sales_usd
    FROM business.orders AS o
    JOIN business.order_items AS oi ON oi.order_id = o.order_id
    WHERE o.order_status = 'completed'
      AND o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00'
      AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00'
    GROUP BY o.customer_segment_at_order
)
SELECT
    customer_segment_at_order,
    ROUND(q2_net_sales_usd, 2) AS q2_net_sales_usd,
    ROUND(q3_net_sales_usd, 2) AS q3_net_sales_usd,
    ROUND(q3_net_sales_usd - q2_net_sales_usd, 2) AS change_usd,
    ROUND(
        100 * (q3_net_sales_usd - q2_net_sales_usd) / NULLIF(q2_net_sales_usd, 0),
        4
    ) AS percentage_change
FROM segment_sales
ORDER BY change_usd, customer_segment_at_order;

COMMIT;

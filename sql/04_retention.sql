-- sql/04_retention.sql
-- Repeat purchase and return visits after a buyer's first purchase.
-- Dates are computed in UTC (the timezone of the source CSV).
--
-- Definitions used in both queries:
--   * Only buyers with a full 30-day follow-up window are counted (first purchase at least
--     30 days before the last event in the data). Later buyers are right-censored.
--     The data covers only Oct-Nov 2019, so a longer window leaves too few buyers.
--   * "First purchase" means first purchase seen in the data. A buyer who purchased before
--     Oct 1, 2019 is counted as first-time (left-censoring).
--   * "Repeat" and "return" mean activity in a DIFFERENT session than the first purchase that
--     starts at least 24 hours after it. Extra purchase rows inside the first session are the
--     same order, not a repeat. The 24-hour minimum exists because the source splits one
--     shopping trip into several sessions: about 20% of buyers have another session within an
--     hour of their first purchase (investigated on this sample; see docs/results.md).
--   * Each buyer gets one band: the band of the most expensive item bought at first purchase
--     (ties broken by product_id), so buyers are not double-counted across bands.
SET TIME ZONE 'UTC';

-- ---------------------------------------------------------------------------
-- Query 1: Repeat purchase rate (new session, within 30 days, 24h or more after the first purchase) by first-purchase price band
-- ---------------------------------------------------------------------------
WITH bounds AS (
    SELECT MAX(event_time) AS max_event_time FROM fct_events
),
first_purchase_events AS (
    SELECT DISTINCT ON (u.user_id)
        u.user_id,
        u.first_purchase,
        e.user_session AS first_session,
        p.price_band AS first_purchase_band
    FROM dim_users u
    INNER JOIN fct_events e
        ON e.user_id = u.user_id
        AND e.event_type = 'purchase'
        AND e.event_time = u.first_purchase
    INNER JOIN dim_products p ON p.product_id = e.product_id
    CROSS JOIN bounds b
    WHERE u.first_purchase IS NOT NULL
      AND u.first_purchase <= b.max_event_time - INTERVAL '30 days'
    ORDER BY u.user_id, e.price DESC, e.product_id, e.user_session
),
repeat_buyers AS (
    SELECT DISTINCT fp.user_id
    FROM first_purchase_events fp
    INNER JOIN fct_events e
        ON e.user_id = fp.user_id
        AND e.event_type = 'purchase'
        AND e.user_session <> fp.first_session
        AND e.event_time >= fp.first_purchase + INTERVAL '24 hours'
        AND e.event_time <= fp.first_purchase + INTERVAL '30 days'
)
SELECT
    fp.first_purchase_band,
    COUNT(*) AS first_time_buyers,
    COUNT(rb.user_id) AS returned_buyers,
    ROUND(100.0 * COUNT(rb.user_id) / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct
FROM first_purchase_events fp
LEFT JOIN repeat_buyers rb ON rb.user_id = fp.user_id
GROUP BY fp.first_purchase_band
ORDER BY repeat_rate_pct DESC;

-- ---------------------------------------------------------------------------
-- Query 2: Return visits after first purchase (any event, new session)
-- Share of buyers with any event in a different session, 24h or more after the first purchase,
-- within 7 / 30 days.
-- ---------------------------------------------------------------------------
WITH bounds AS (
    SELECT MAX(event_time) AS max_event_time FROM fct_events
),
buyers AS (
    SELECT DISTINCT ON (u.user_id)
        u.user_id,
        u.first_purchase,
        e.user_session AS first_session
    FROM dim_users u
    INNER JOIN fct_events e
        ON e.user_id = u.user_id
        AND e.event_type = 'purchase'
        AND e.event_time = u.first_purchase
    CROSS JOIN bounds b
    WHERE u.first_purchase IS NOT NULL
      AND u.first_purchase <= b.max_event_time - INTERVAL '30 days'
    ORDER BY u.user_id, e.price DESC, e.product_id, e.user_session
),
activity AS (
    SELECT
        b.user_id,
        MIN(e.event_time - b.first_purchase) AS time_to_return
    FROM buyers b
    INNER JOIN fct_events e
        ON e.user_id = b.user_id
        AND e.user_session <> b.first_session
        AND e.event_time >= b.first_purchase + INTERVAL '24 hours'
    GROUP BY b.user_id
)
SELECT
    COUNT(*) AS first_time_buyers,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE a.time_to_return <= INTERVAL '7 days')
        / NULLIF(COUNT(*), 0),
        2
    ) AS active_d7_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE a.time_to_return <= INTERVAL '30 days')
        / NULLIF(COUNT(*), 0),
        2
    ) AS active_d30_pct
FROM buyers b
LEFT JOIN activity a ON a.user_id = b.user_id;

-- sql/05_segments.sql
-- Revenue segments: revenue per buyer, average item price, and concentration (quintiles).
-- Revenue uses purchase events with price > 0 only.
-- Dates are computed in UTC (the timezone of the source CSV).
SET TIME ZONE 'UTC';

-- ---------------------------------------------------------------------------
-- Query 1: Revenue per buyer by price_band
-- revenue_per_buyer = total revenue / distinct buyers in that band (non-buyers excluded).
-- ---------------------------------------------------------------------------
SELECT
    p.price_band,
    COUNT(DISTINCT e.user_id) AS buyers,
    ROUND(SUM(e.price), 2) AS total_revenue,
    ROUND(SUM(e.price) / NULLIF(COUNT(DISTINCT e.user_id), 0), 2) AS revenue_per_buyer
FROM fct_events e
INNER JOIN dim_products p ON p.product_id = e.product_id
WHERE e.event_type = 'purchase'
  AND e.price > 0
GROUP BY p.price_band
ORDER BY revenue_per_buyer DESC;

-- ---------------------------------------------------------------------------
-- Query 2: Revenue per buyer by category (top-level category on dim_products)
-- ---------------------------------------------------------------------------
SELECT
    COALESCE(p.category, '(no category)') AS category,
    COUNT(DISTINCT e.user_id) AS buyers,
    ROUND(SUM(e.price), 2) AS total_revenue,
    ROUND(SUM(e.price) / NULLIF(COUNT(DISTINCT e.user_id), 0), 2) AS revenue_per_buyer
FROM fct_events e
INNER JOIN dim_products p ON p.product_id = e.product_id
WHERE e.event_type = 'purchase'
  AND e.price > 0
GROUP BY COALESCE(p.category, '(no category)')
ORDER BY total_revenue DESC;

-- ---------------------------------------------------------------------------
-- Query 3: Average item price by price_band.
-- Each purchase event is one item, not one order; a purchase session averages more.
-- ---------------------------------------------------------------------------
SELECT
    p.price_band,
    COUNT(*) AS purchase_events,
    ROUND(SUM(e.price), 2) AS total_revenue,
    ROUND(SUM(e.price) / NULLIF(COUNT(*), 0), 2) AS avg_item_price
FROM fct_events e
INNER JOIN dim_products p ON p.product_id = e.product_id
WHERE e.event_type = 'purchase'
  AND e.price > 0
GROUP BY p.price_band
ORDER BY avg_item_price DESC;

-- ---------------------------------------------------------------------------
-- Query 4: Revenue concentration by spend quintile
-- Quintile 1 = highest spenders. Shows share of revenue in each fifth.
-- ---------------------------------------------------------------------------
WITH user_revenue AS (
    SELECT user_id, SUM(price) AS total_spend
    FROM fct_events
    WHERE event_type = 'purchase'
      AND price > 0
    GROUP BY user_id
),
ranked AS (
    SELECT
        user_id,
        total_spend,
        NTILE(5) OVER (ORDER BY total_spend DESC) AS quintile
    FROM user_revenue
)
SELECT
    quintile,
    COUNT(*) AS users,
    ROUND(SUM(total_spend), 2) AS revenue,
    ROUND(
        100.0 * SUM(total_spend) / SUM(SUM(total_spend)) OVER (),
        2
    ) AS revenue_pct
FROM ranked
GROUP BY quintile
ORDER BY quintile;

-- sql/06_experiment_baseline.sql
-- Baseline for the proposed re-engagement test (see docs/experiment_design.md).
-- Dates are computed in UTC.
--
-- Unit: a user. Eligible moment: the end of the user's FIRST view-only session
-- (at least one view, no cart, no purchase). Outcome: the user adds to cart between 1 hour
-- and 7 days after that session's end. The 1-hour minimum stands for the delay before a nudge
-- could be delivered: the source splits one shopping trip into several sessions, and a cart add
-- minutes after the session ended could not be caused by a nudge (without the minimum the
-- baseline reads 5.61% instead of 4.84%). Only sessions that ended at least 7 days before the
-- last event in the data are used, so every user has a full 7-day follow-up.
--
-- This is an observational baseline (nobody was nudged); it sizes the test, it is not an effect.
SET TIME ZONE 'UTC';

WITH bounds AS (
    SELECT MIN(event_time) AS min_event_time, MAX(event_time) AS max_event_time
    FROM fct_events
),
sessions AS (
    SELECT
        user_id,
        user_session,
        MAX(event_time) AS session_end,
        BOOL_OR(event_type = 'view') AS has_view,
        BOOL_OR(event_type = 'cart') AS has_cart,
        BOOL_OR(event_type = 'purchase') AS has_purchase
    FROM fct_events
    GROUP BY user_id, user_session
),
eligible AS (
    SELECT DISTINCT ON (s.user_id)
        s.user_id,
        s.session_end
    FROM sessions s
    CROSS JOIN bounds b
    WHERE s.has_view
      AND NOT s.has_cart
      AND NOT s.has_purchase
      AND s.session_end <= b.max_event_time - INTERVAL '7 days'
    ORDER BY s.user_id, s.session_end, s.user_session
),
converted AS (
    SELECT DISTINCT el.user_id
    FROM eligible el
    INNER JOIN fct_events e
        ON e.user_id = el.user_id
        AND e.event_type = 'cart'
        AND e.event_time >= el.session_end + INTERVAL '1 hour'
        AND e.event_time <= el.session_end + INTERVAL '7 days'
)
SELECT
    COUNT(*) AS eligible_users,
    COUNT(c.user_id) AS converted_users,
    ROUND(100.0 * COUNT(c.user_id) / NULLIF(COUNT(*), 0), 2) AS baseline_rate_pct,
    ROUND(
        COUNT(*) / (EXTRACT(EPOCH FROM (MAX(b.max_event_time) - MIN(b.min_event_time))) / 604800.0)::numeric,
        0
    ) AS eligible_users_per_week
FROM eligible el
LEFT JOIN converted c ON c.user_id = el.user_id
CROSS JOIN bounds b;

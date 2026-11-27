-- sql/03_cohorts.sql
-- Weekly cohorts from dim_users.cohort_week (week of first event, UTC).
-- Metric: share of the cohort with a purchase on day 1..N after the user's first-seen day.
-- This is purchase conversion after the first visit day, NOT repeat purchase: the purchase
-- can be the user's first ever. A window is reported only when every user in the cohort
-- could be observed for the full N days; otherwise the rate is NULL (right-censored).
SET TIME ZONE 'UTC';

-- ---------------------------------------------------------------------------
-- Cohort table: size and purchase counts on day 1..7, 1..30, 1..60 after first-seen day
-- Denominator is all users in the cohort, not just buyers.
-- ---------------------------------------------------------------------------
WITH bounds AS (
    SELECT MAX(event_time)::date AS max_event_date FROM fct_events
),
user_purchases AS (
    SELECT
        u.user_id,
        u.cohort_week,
        (e.event_time::date - u.first_seen::date) AS days_since_first
    FROM dim_users u
    INNER JOIN fct_events e
        ON e.user_id = u.user_id
        AND e.event_type = 'purchase'
        AND e.event_time > u.first_seen
),
cohort_sizes AS (
    SELECT cohort_week, COUNT(*) AS cohort_size
    FROM dim_users
    GROUP BY cohort_week
),
cohort_returns AS (
    SELECT
        cohort_week,
        COUNT(DISTINCT user_id) FILTER (
            WHERE days_since_first BETWEEN 1 AND 7
        ) AS returned_d7,
        COUNT(DISTINCT user_id) FILTER (
            WHERE days_since_first BETWEEN 1 AND 30
        ) AS returned_d30,
        COUNT(DISTINCT user_id) FILTER (
            WHERE days_since_first BETWEEN 1 AND 60
        ) AS returned_d60
    FROM user_purchases
    GROUP BY cohort_week
),
flagged AS (
    -- The last user in a cohort first appears on cohort_week + 6 days.
    SELECT
        cs.cohort_week,
        cs.cohort_size,
        COALESCE(cr.returned_d7, 0) AS returned_d7,
        COALESCE(cr.returned_d30, 0) AS returned_d30,
        COALESCE(cr.returned_d60, 0) AS returned_d60,
        (cs.cohort_week + 6 + 7 <= b.max_event_date) AS d7_complete,
        (cs.cohort_week + 6 + 30 <= b.max_event_date) AS d30_complete,
        (cs.cohort_week + 6 + 60 <= b.max_event_date) AS d60_complete
    FROM cohort_sizes cs
    CROSS JOIN bounds b
    LEFT JOIN cohort_returns cr USING (cohort_week)
)
SELECT
    cohort_week,
    cohort_size,
    returned_d7,
    returned_d30,
    returned_d60,
    CASE WHEN d7_complete THEN ROUND(100.0 * returned_d7 / cohort_size, 2) END AS d7_rate_pct,
    CASE WHEN d30_complete THEN ROUND(100.0 * returned_d30 / cohort_size, 2) END AS d30_rate_pct,
    CASE WHEN d60_complete THEN ROUND(100.0 * returned_d60 / cohort_size, 2) END AS d60_rate_pct,
    d7_complete,
    d30_complete,
    d60_complete
FROM flagged
ORDER BY cohort_week;

-- ---------------------------------------------------------------------------
-- Data boundary: cohorts that cannot complete a full 60-day window
-- Compare the cohort's last possible first-seen day + 60 days to the latest event in the dataset.
-- ---------------------------------------------------------------------------
WITH bounds AS (
    SELECT MAX(event_time)::date AS max_event_date FROM fct_events
)
SELECT
    u.cohort_week,
    COUNT(*) AS cohort_size,
    b.max_event_date,
    (u.cohort_week + 6 + 60) AS d60_eligible_through,
    CASE
        WHEN (u.cohort_week + 6 + 60) > b.max_event_date
            THEN 'incomplete_d60'
        ELSE 'complete_d60'
    END AS d60_status
FROM dim_users u
CROSS JOIN bounds b
GROUP BY u.cohort_week, b.max_event_date
ORDER BY u.cohort_week;

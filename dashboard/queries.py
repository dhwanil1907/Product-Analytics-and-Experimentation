"""
Data access layer for the Streamlit dashboard.
Queries the live Postgres DB when DB_URL is set; falls back to pre-exported
CSVs in dashboard/data/ when the DB is unavailable (e.g. Streamlit Cloud).
"""

import os
from pathlib import Path

import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(__file__).resolve().parent / "data"

load_dotenv(ROOT / ".env")


def _conn():
    # Force UTC so weekdays and cohort weeks do not depend on the server's timezone.
    return psycopg2.connect(os.environ["DB_URL"], options="-c TimeZone=UTC")


def _run(sql: str) -> pd.DataFrame:
    with _conn() as conn:
        return pd.read_sql(sql, conn)


# Which sources served data in this process ("db" / "csv"), and which DB queries failed.
# Module-level so the banner still works when st.cache_data skips _load on a cache hit.
_SOURCES: set[str] = set()
_FAILURES: dict[str, str] = {}

# When True (set by export_data.py) there is no CSV fallback: errors propagate.
STRICT = False


def data_status() -> tuple[set[str], dict[str, str]]:
    """Return (sources used so far, {query name: error message} for failed DB queries)."""
    return set(_SOURCES), dict(_FAILURES)


def _load(name: str, sql: str) -> pd.DataFrame:
    """Try DB first, fall back to CSV (never in STRICT mode)."""
    if STRICT and not os.getenv("DB_URL"):
        raise RuntimeError("DB_URL is not set; refusing to fall back to CSV in strict mode.")
    if os.getenv("DB_URL"):
        try:
            df = _run(sql)
            _SOURCES.add("db")
            _FAILURES.pop(name, None)
            return df
        except Exception as exc:
            if STRICT:
                raise
            _FAILURES[name] = f"{type(exc).__name__}: {str(exc).strip()[:200]}"
    csv_path = DATA_DIR / f"{name}.csv"
    if csv_path.exists():
        _SOURCES.add("csv")
        return pd.read_csv(csv_path)
    raise RuntimeError(
        f"DB_URL not set and no cached CSV at {csv_path}. "
        "Run: python dashboard/export_data.py"
    )


# ---------------------------------------------------------------------------
# Overview KPIs
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600)
def get_overview() -> pd.DataFrame:
    return _load(
        "overview",
        """
        SELECT
            (SELECT COUNT(DISTINCT user_id) FROM fct_events)                      AS total_users,
            (SELECT COUNT(DISTINCT user_id) FROM fct_events
             WHERE event_type = 'purchase')                                        AS buyers,
            (SELECT ROUND(SUM(price)::numeric, 2) FROM fct_events
             WHERE event_type = 'purchase' AND price > 0)                         AS total_revenue,
            (SELECT COUNT(*) FROM fct_events)                                     AS total_events,
            (SELECT COUNT(*) FROM fct_sessions)                                   AS total_sessions,
            (SELECT COUNT(DISTINCT product_id) FROM fct_events)                  AS products
        """,
    )


# ---------------------------------------------------------------------------
# Funnel
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600)
def get_funnel_overall() -> pd.DataFrame:
    return _load(
        "funnel_overall",
        """
        WITH user_stages AS (
            SELECT
                user_id,
                BOOL_OR(event_type = 'view') AS viewed,
                BOOL_OR(event_type = 'cart') AS carted,
                BOOL_OR(event_type = 'purchase') AS purchased
            FROM fct_events
            GROUP BY user_id
        ),
        stage_users AS (
            SELECT
                COUNT(*) FILTER (WHERE viewed) AS viewers,
                COUNT(*) FILTER (WHERE carted) AS cart_adders,
                COUNT(*) FILTER (WHERE purchased) AS purchasers,
                COUNT(*) FILTER (WHERE carted AND purchased) AS purchasers_from_cart
            FROM user_stages
        )
        SELECT
            viewers,
            cart_adders,
            purchasers,
            purchasers_from_cart,
            ROUND(100.0 * cart_adders / NULLIF(viewers, 0), 2) AS view_to_cart_pct,
            ROUND(100.0 * purchasers_from_cart / NULLIF(cart_adders, 0), 2) AS cart_to_purchase_pct,
            ROUND(100.0 * purchasers / NULLIF(cart_adders, 0), 2) AS cart_to_purchase_unnested_pct,
            ROUND(100.0 * purchasers / NULLIF(viewers, 0), 2) AS overall_conversion_pct
        FROM stage_users
        """,
    )


@st.cache_data(ttl=3600)
def get_funnel_by_price_band() -> pd.DataFrame:
    return _load(
        "funnel_by_price_band",
        """
        WITH user_band AS (
            SELECT
                p.price_band,
                e.user_id,
                BOOL_OR(e.event_type = 'view') AS viewed,
                BOOL_OR(e.event_type = 'cart') AS carted,
                BOOL_OR(e.event_type = 'purchase') AS purchased
            FROM fct_events e
            INNER JOIN dim_products p ON p.product_id = e.product_id
            GROUP BY p.price_band, e.user_id
        ),
        funnel AS (
            SELECT
                price_band,
                COUNT(*) FILTER (WHERE viewed) AS viewers,
                COUNT(*) FILTER (WHERE carted) AS cart_adders,
                COUNT(*) FILTER (WHERE purchased) AS purchasers,
                COUNT(*) FILTER (WHERE carted AND purchased) AS purchasers_from_cart
            FROM user_band
            GROUP BY price_band
        )
        SELECT
            price_band,
            viewers,
            cart_adders,
            purchasers,
            purchasers_from_cart,
            ROUND(100.0 * cart_adders / NULLIF(viewers, 0), 2) AS view_to_cart_pct,
            ROUND(100.0 * purchasers_from_cart / NULLIF(cart_adders, 0), 2) AS cart_to_purchase_pct
        FROM funnel
        ORDER BY viewers DESC
        """,
    )


@st.cache_data(ttl=3600)
def get_funnel_by_dow() -> pd.DataFrame:
    return _load(
        "funnel_by_dow",
        """
        WITH f AS (
            SELECT
                EXTRACT(DOW FROM event_time)::int                               AS dow,
                COUNT(DISTINCT user_id) FILTER (WHERE event_type = 'view')     AS viewers,
                COUNT(DISTINCT user_id) FILTER (WHERE event_type = 'cart')     AS cart_adders,
                COUNT(DISTINCT user_id) FILTER (WHERE event_type = 'purchase') AS purchasers
            FROM fct_events
            GROUP BY EXTRACT(DOW FROM event_time)
        )
        SELECT
            dow, viewers, cart_adders, purchasers,
            ROUND(100.0 * purchasers / NULLIF(viewers, 0), 2) AS view_to_purchase_pct
        FROM f
        ORDER BY dow
        """,
    )


# ---------------------------------------------------------------------------
# Cohorts
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600)
def get_cohorts() -> pd.DataFrame:
    return _load(
        "cohorts",
        """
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
        ORDER BY cohort_week
        """,
    )


# ---------------------------------------------------------------------------
# Retention
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600)
def get_repeat_rates() -> pd.DataFrame:
    return _load(
        "repeat_rates",
        """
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
              AND u.first_purchase <= b.max_event_time - INTERVAL '60 days'
            ORDER BY u.user_id, e.price DESC, e.product_id, e.user_session
        ),
        repeat_buyers AS (
            SELECT DISTINCT fp.user_id
            FROM first_purchase_events fp
            INNER JOIN fct_events e
                ON e.user_id = fp.user_id
                AND e.event_type = 'purchase'
                AND e.user_session <> fp.first_session
                AND e.event_time > fp.first_purchase
                AND e.event_time <= fp.first_purchase + INTERVAL '60 days'
        )
        SELECT
            fp.first_purchase_band,
            COUNT(*) AS first_time_buyers,
            COUNT(rb.user_id) AS returned_buyers,
            ROUND(100.0 * COUNT(rb.user_id) / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct
        FROM first_purchase_events fp
        LEFT JOIN repeat_buyers rb ON rb.user_id = fp.user_id
        GROUP BY fp.first_purchase_band
        ORDER BY repeat_rate_pct DESC
        """,
    )


@st.cache_data(ttl=3600)
def get_buyer_activity() -> pd.DataFrame:
    return _load(
        "buyer_activity",
        """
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
              AND u.first_purchase <= b.max_event_time - INTERVAL '60 days'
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
                AND e.event_time > b.first_purchase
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
            ) AS active_d30_pct,
            ROUND(
                100.0 * COUNT(*) FILTER (WHERE a.time_to_return <= INTERVAL '60 days')
                / NULLIF(COUNT(*), 0),
                2
            ) AS active_d60_pct
        FROM buyers b
        LEFT JOIN activity a ON a.user_id = b.user_id
        """,
    )


# ---------------------------------------------------------------------------
# Revenue segments
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600)
def get_arpu_by_band() -> pd.DataFrame:
    return _load(
        "arpu_by_band",
        """
        SELECT
            p.price_band,
            COUNT(DISTINCT e.user_id)                                              AS buyers,
            ROUND(SUM(e.price), 2)                                                 AS total_revenue,
            ROUND(SUM(e.price) / NULLIF(COUNT(DISTINCT e.user_id), 0), 2)         AS revenue_per_buyer,
            ROUND(SUM(e.price) / NULLIF(COUNT(*), 0), 2)                          AS avg_item_price
        FROM fct_events e
        JOIN dim_products p ON p.product_id = e.product_id
        WHERE e.event_type = 'purchase' AND e.price > 0
        GROUP BY p.price_band
        ORDER BY revenue_per_buyer DESC
        """,
    )


@st.cache_data(ttl=3600)
def get_arpu_by_category() -> pd.DataFrame:
    return _load(
        "arpu_by_category",
        """
        SELECT
            COALESCE(p.category, '(no category)') AS category,
            COUNT(DISTINCT e.user_id)              AS buyers,
            ROUND(SUM(e.price), 2)                 AS total_revenue,
            ROUND(SUM(e.price) / NULLIF(COUNT(DISTINCT e.user_id), 0), 2) AS revenue_per_buyer
        FROM fct_events e
        JOIN dim_products p ON p.product_id = e.product_id
        WHERE e.event_type = 'purchase' AND e.price > 0
        GROUP BY COALESCE(p.category, '(no category)')
        ORDER BY total_revenue DESC
        """,
    )


@st.cache_data(ttl=3600)
def get_quintiles() -> pd.DataFrame:
    return _load(
        "quintiles",
        """
        WITH user_revenue AS (
            SELECT user_id, SUM(price) AS total_spend
            FROM fct_events
            WHERE event_type = 'purchase' AND price > 0
            GROUP BY user_id
        ),
        ranked AS (
            SELECT user_id, total_spend,
                   NTILE(5) OVER (ORDER BY total_spend DESC) AS quintile
            FROM user_revenue
        )
        SELECT
            quintile,
            COUNT(*) AS users,
            ROUND(SUM(total_spend), 2) AS revenue,
            ROUND(100.0 * SUM(total_spend) / SUM(SUM(total_spend)) OVER (), 2) AS revenue_pct
        FROM ranked
        GROUP BY quintile
        ORDER BY quintile
        """,
    )

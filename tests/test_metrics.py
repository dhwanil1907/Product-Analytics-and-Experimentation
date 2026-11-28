"""Lock the metric definitions and the saved dashboard exports.

Layers (a layer is skipped when its input is missing):
  1. Definitions: tiny synthetic frames, always run.
  2. Exports: dashboard/data/*.csv hold the published numbers, always run.
  3. Independent recompute: pandas straight from data/events.csv, no SQL.
  4. SQL: dashboard/queries.py against Postgres (needs DB_URL).
"""

import math
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT_DIR = ROOT / "dashboard" / "data"
EVENTS_CSV = ROOT / "data" / "events.csv"

REPEAT_WINDOW_DAYS = 30
# A repeat or return must start this long after the first purchase: the source splits one
# shopping trip into several sessions (see analysis/session_gaps.py).
MIN_GAP = pd.Timedelta(hours=24)


# ---------------------------------------------------------------------------
# Reference implementation of the metric definitions (pandas, no SQL)
# ---------------------------------------------------------------------------

def clean_events(raw: pd.DataFrame) -> pd.DataFrame:
    """Mirror etl/build_dims.py: drop null sessions, 1-second duplicates, unpriced products."""
    events = raw[raw["user_session"].notna()].sort_values("event_time").copy()
    events["second"] = events["event_time"].dt.floor("s")
    events = events.drop_duplicates(["user_id", "product_id", "event_type", "second"])
    priced_products = events.loc[events["price"] > 0, "product_id"].unique()
    return events[events["product_id"].isin(priced_products)].drop(columns="second")


def funnel(events: pd.DataFrame) -> dict[str, int]:
    """User-level funnel. purchasers_from_cart counts only buyers who also added to cart."""
    viewers = set(events.loc[events["event_type"] == "view", "user_id"])
    carters = set(events.loc[events["event_type"] == "cart", "user_id"])
    purchasers = set(events.loc[events["event_type"] == "purchase", "user_id"])
    return {
        "viewers": len(viewers),
        "cart_adders": len(carters),
        "purchasers": len(purchasers),
        "purchasers_from_cart": len(purchasers & carters),
    }


def first_purchases(events: pd.DataFrame, window_days: int) -> pd.DataFrame:
    """First purchase (time, session) per buyer whose full follow-up window is observable.

    Ties on time are broken by the most expensive item, as in sql/04_retention.sql.
    """
    purchases = events[events["event_type"] == "purchase"].sort_values(
        ["user_id", "event_time", "price"], ascending=[True, True, False]
    )
    first = purchases.groupby("user_id").first()[["event_time", "user_session"]]
    first.columns = ["first_time", "first_session"]
    cutoff = events["event_time"].max() - pd.Timedelta(days=window_days)
    return first[first["first_time"] <= cutoff]


def repeat_buyers(events: pd.DataFrame, first: pd.DataFrame, window_days: int) -> set:
    """Buyers with a purchase in a DIFFERENT session, MIN_GAP to window_days after the first purchase."""
    purchases = events[events["event_type"] == "purchase"].merge(
        first, left_on="user_id", right_index=True
    )
    in_window = (
        (purchases["user_session"] != purchases["first_session"])
        & (purchases["event_time"] >= purchases["first_time"] + MIN_GAP)
        & (purchases["event_time"] <= purchases["first_time"] + pd.Timedelta(days=window_days))
    )
    return set(purchases.loc[in_window, "user_id"])


def return_visit_share(events: pd.DataFrame, first: pd.DataFrame, days: int) -> float:
    """Percent of buyers with ANY event in a different session, MIN_GAP to `days` after first purchase."""
    later = events.merge(first, left_on="user_id", right_index=True)
    later = later[
        (later["user_session"] != later["first_session"])
        & (later["event_time"] >= later["first_time"] + MIN_GAP)
    ]
    time_to_return = (later["event_time"] - later["first_time"]).groupby(later["user_id"]).min()
    return 100 * (time_to_return <= pd.Timedelta(days=days)).sum() / len(first)


def pct(part: float, whole: float) -> float:
    return round(100 * part / whole, 2)


# ---------------------------------------------------------------------------
# Layer 1: definitions on synthetic data
# ---------------------------------------------------------------------------

DAY0 = pd.Timestamp("2019-10-01", tz="UTC")


def make_events(rows: list[tuple]) -> pd.DataFrame:
    """rows: (user_id, day_offset, event_type, session, price)."""
    return pd.DataFrame(
        [
            {
                "user_id": user,
                "event_time": DAY0 + pd.Timedelta(days=day),
                "event_type": event_type,
                "user_session": session,
                "price": price,
                "product_id": 1,
            }
            for user, day, event_type, session, price in rows
        ]
    )


def test_funnel_counts_only_buyers_who_also_carted():
    events = make_events([
        (1, 0, "view", "a", 10), (1, 0, "cart", "a", 10), (1, 0, "purchase", "a", 10),
        (2, 0, "view", "b", 10), (2, 0, "purchase", "b", 10),  # bought without a cart event
        (3, 0, "view", "c", 10), (3, 0, "cart", "c", 10),
    ])
    assert funnel(events) == {
        "viewers": 3, "cart_adders": 2, "purchasers": 2, "purchasers_from_cart": 1,
    }


def test_repeat_purchase_needs_a_new_session_inside_the_window():
    events = make_events([
        # A: second item in the SAME session is the same order, not a repeat
        (10, 0, "purchase", "a1", 10), (10, 0, "purchase", "a1", 5),
        # B: new session 10 days later is a repeat
        (11, 0, "purchase", "b1", 10), (11, 10, "purchase", "b2", 10),
        # C: new session 40 days later is outside the 30-day window
        (12, 0, "purchase", "c1", 10), (12, 40, "purchase", "c2", 10),
        # D: first purchase 10 days before the data ends, window not observable -> excluded
        (13, 50, "purchase", "d1", 10), (13, 60, "view", "d1", 10),
        # E: new session only 2 hours later is the same shopping trip, not a repeat
        (14, 0, "purchase", "e1", 10), (14, 2 / 24, "purchase", "e2", 10),
    ])
    first = first_purchases(events, window_days=30)
    assert set(first.index) == {10, 11, 12, 14}
    assert repeat_buyers(events, first, window_days=30) == {11}


def test_return_visit_is_any_event_in_a_new_session():
    events = make_events([
        (20, 0, "purchase", "a1", 10), (20, 3, "view", "a2", 10),   # back in 3 days
        (21, 0, "purchase", "b1", 10), (21, 10, "view", "b2", 10),  # back in 10 days
        (22, 0, "purchase", "c1", 10), (22, 2, "view", "c1", 10),   # same session, not a return
        (24, 0, "purchase", "e1", 10), (24, 2 / 24, "view", "e2", 10),  # new session after 2 hours: too soon
        (23, 60, "view", "z", 10),                                  # pushes the data end out
    ])
    first = first_purchases(events, window_days=30)
    assert return_visit_share(events, first, days=7) == pytest.approx(25.0)
    assert return_visit_share(events, first, days=30) == pytest.approx(50.0)


def test_clean_events_drops_null_sessions_duplicates_and_unpriced_products():
    raw = pd.DataFrame({
        "user_id": [1, 1, 1, 2, 3],
        "product_id": [1, 1, 1, 2, 3],
        "event_type": ["view"] * 5,
        "event_time": [DAY0, DAY0, DAY0 + pd.Timedelta(seconds=5), DAY0, DAY0],
        "user_session": ["a", "a", None, "b", "c"],
        "price": [10.0, 10.0, 10.0, 0.0, 5.0],
    })
    # row 2 duplicates row 1 (same second), row 3 has no session, product 2 never has a price > 0
    assert list(clean_events(raw)["user_id"]) == [1, 3]


# ---------------------------------------------------------------------------
# Layer 2: saved exports pin the published numbers
# ---------------------------------------------------------------------------

def export(name: str) -> pd.DataFrame:
    return pd.read_csv(EXPORT_DIR / f"{name}.csv")


def test_export_overview():
    row = export("overview").iloc[0]
    assert row["total_users"] == 52_715
    assert row["buyers"] == 6_885
    assert row["total_events"] == 1_090_849
    assert row["total_sessions"] == 228_041
    assert row["products"] == 81_280
    assert row["total_revenue"] == pytest.approx(4_744_898.89, abs=0.01)


def test_export_funnel_overall():
    row = export("funnel_overall").iloc[0]
    assert (row["viewers"], row["cart_adders"], row["purchasers"]) == (52_712, 10_435, 6_885)
    assert row["purchasers_from_cart"] == 5_621
    assert row["view_to_cart_pct"] == pytest.approx(19.80)
    assert row["cart_to_purchase_pct"] == pytest.approx(53.87)
    assert row["cart_to_purchase_unnested_pct"] == pytest.approx(65.98)
    assert row["overall_conversion_pct"] == pytest.approx(13.06)


def test_export_buyer_activity_uses_a_30_day_window():
    frame = export("buyer_activity")
    assert "active_d60_pct" not in frame.columns
    row = frame.iloc[0]
    assert row["first_time_buyers"] == 3_496
    assert row["active_d7_pct"] == pytest.approx(44.68)
    assert row["active_d30_pct"] == pytest.approx(70.57)


def test_export_repeat_rates():
    frame = export("repeat_rates")
    assert frame["first_time_buyers"].sum() == 3_496
    assert frame["returned_buyers"].sum() == 1_176
    assert pct(1_176, 3_496) == 33.64
    by_band = frame.set_index("first_purchase_band")["repeat_rate_pct"]
    assert by_band["over_500"] == pytest.approx(38.63)
    assert by_band["under_50"] == pytest.approx(30.56)


def test_export_cohorts_have_no_d60_and_flag_the_first_cohort():
    frame = export("cohorts")
    assert not any("d60" in column for column in frame.columns)
    assert len(frame) == 9
    assert frame["left_censored"].tolist() == [True] + [False] * 8
    # a rate is blank exactly when the window is not fully observable
    assert frame["d7_rate_pct"].isna().tolist() == (~frame["d7_complete"]).tolist()
    assert frame["d30_rate_pct"].isna().tolist() == (~frame["d30_complete"]).tolist()
    assert int((~frame["d30_complete"]).sum()) == 5


def test_export_revenue_totals_are_consistent():
    total = export("overview").iloc[0]["total_revenue"]
    assert export("arpu_by_band")["total_revenue"].sum() == pytest.approx(total, abs=0.05)
    assert export("arpu_by_category")["total_revenue"].sum() == pytest.approx(total, abs=0.05)
    quintiles = export("quintiles")
    assert quintiles["revenue"].sum() == pytest.approx(total, abs=0.05)
    assert quintiles.loc[quintiles["quintile"] == 1, "revenue_pct"].iloc[0] == pytest.approx(70.62)


def test_export_price_band_funnel():
    frame = export("funnel_by_price_band").set_index("price_band")
    assert frame.loc["50_to_200", "cart_to_purchase_pct"] == pytest.approx(52.90)
    assert frame.loc["under_50", "cart_to_purchase_pct"] == pytest.approx(44.90)
    # not monotonic in price: the middle band beats the cheapest and the dearest
    assert frame["cart_to_purchase_pct"].idxmax() == "50_to_200"


# ---------------------------------------------------------------------------
# Layer 3: independent pandas recompute from the sampled CSV
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def events() -> pd.DataFrame:
    if not EVENTS_CSV.is_file():
        pytest.skip("data/events.csv not present")
    raw = pd.read_csv(EVENTS_CSV, parse_dates=["event_time"])
    return clean_events(raw)


def test_recompute_row_count(events):
    assert len(events) == export("overview").iloc[0]["total_events"]


def test_recompute_funnel_matches_export(events):
    row = export("funnel_overall").iloc[0]
    counts = funnel(events)
    assert counts["viewers"] == row["viewers"]
    assert counts["cart_adders"] == row["cart_adders"]
    assert counts["purchasers"] == row["purchasers"]
    assert counts["purchasers_from_cart"] == row["purchasers_from_cart"]
    assert pct(counts["purchasers_from_cart"], counts["cart_adders"]) == pytest.approx(
        row["cart_to_purchase_pct"]
    )


def test_recompute_repeat_and_return_match_export(events):
    first = first_purchases(events, REPEAT_WINDOW_DAYS)
    repeaters = repeat_buyers(events, first, REPEAT_WINDOW_DAYS)
    repeat_export = export("repeat_rates")
    assert len(first) == repeat_export["first_time_buyers"].sum()
    assert len(repeaters) == repeat_export["returned_buyers"].sum()

    activity = export("buyer_activity").iloc[0]
    assert round(return_visit_share(events, first, 7), 2) == pytest.approx(activity["active_d7_pct"])
    assert round(return_visit_share(events, first, 30), 2) == pytest.approx(
        activity["active_d30_pct"]
    )


# ---------------------------------------------------------------------------
# Layer 4: SQL (dashboard/queries.py) against Postgres equals the exports
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def queries():
    sys.path.insert(0, str(ROOT / "dashboard"))
    import queries as module  # imports streamlit; loads DB_URL from .env if set

    if not os.getenv("DB_URL"):
        pytest.skip("DB_URL not set")
    module.STRICT = True  # no silent CSV fallback
    try:
        module.get_overview.clear()
        module.get_overview()
    except Exception as exc:  # unreachable DB or tables not built
        pytest.skip(f"database not usable: {type(exc).__name__}")
    return module


def test_sql_funnel_matches_export(queries):
    live = queries.get_funnel_overall().iloc[0]
    saved = export("funnel_overall").iloc[0]
    for column in saved.index:
        assert math.isclose(float(live[column]), float(saved[column]), abs_tol=0.01), column


def test_sql_buyer_activity_matches_export(queries):
    live = queries.get_buyer_activity().iloc[0]
    saved = export("buyer_activity").iloc[0]
    for column in saved.index:
        assert math.isclose(float(live[column]), float(saved[column]), abs_tol=0.01), column


def test_sql_repeat_rates_match_export(queries):
    key = "first_purchase_band"
    live = queries.get_repeat_rates().sort_values(key)
    saved = export("repeat_rates").sort_values(key)
    assert live["first_time_buyers"].tolist() == saved["first_time_buyers"].tolist()
    assert live["returned_buyers"].tolist() == saved["returned_buyers"].tolist()


def test_sql_cohorts_match_export(queries):
    live = queries.get_cohorts()
    saved = export("cohorts")
    assert list(live.columns) == list(saved.columns)
    assert live["cohort_size"].tolist() == saved["cohort_size"].tolist()
    assert live["returned_d30"].tolist() == saved["returned_d30"].tolist()


def test_sql_experiment_baseline_matches_pandas_check(queries):
    """sql/06_experiment_baseline.sql; figures confirmed with an independent pandas script."""
    sql = (ROOT / "sql" / "06_experiment_baseline.sql").read_text(encoding="utf-8")
    with queries._conn() as conn, conn.cursor() as cur:
        cur.execute(sql)
        eligible, converted, rate, per_week = cur.fetchone()
    assert (eligible, converted) == (46_564, 2_256)
    assert float(rate) == pytest.approx(4.84)
    assert float(per_week) == 5_343

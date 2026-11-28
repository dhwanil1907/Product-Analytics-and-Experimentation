"""Why are return-visit rates high? Check how the source splits visits into sessions.

Prints (1) idle gaps inside sessions, (2) gaps between a user's consecutive sessions,
(3) how soon eligible buyers show activity in a different session, and (4) how the
return-visit and repeat-purchase rates change with a minimum gap after the first purchase.

Usage: python analysis/session_gaps.py [path/to/events.csv]
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "events.csv"
WINDOW = pd.Timedelta(days=30)


def load_clean(path: Path) -> pd.DataFrame:
    """Same cleaning as etl/build_dims.py: no null sessions, no 1-second duplicates, priced products."""
    events = pd.read_csv(path, parse_dates=["event_time"])
    events = events[events["user_session"].notna()].sort_values("event_time")
    events["second"] = events["event_time"].dt.floor("s")
    events = events.drop_duplicates(["user_id", "product_id", "event_type", "second"])
    priced = events.loc[events["price"] > 0, "product_id"].unique()
    return events[events["product_id"].isin(priced)].drop(columns="second")


def eligible_buyers(events: pd.DataFrame) -> pd.DataFrame:
    """First purchase (time, session) of buyers with a full 30-day follow-up window."""
    purchases = events[events["event_type"] == "purchase"].sort_values(
        ["user_id", "event_time", "price"], ascending=[True, True, False]
    )
    first = purchases.groupby("user_id").first()[["event_time", "user_session"]]
    first.columns = ["first_time", "first_session"]
    return first[first["first_time"] <= events["event_time"].max() - WINDOW]


def print_share(gaps: pd.Series, thresholds: list[tuple[str, str]], below: bool) -> None:
    for name, delta in thresholds:
        share = (gaps < pd.Timedelta(delta)) if below else (gaps > pd.Timedelta(delta))
        print(f"  {name:9s}: {share.mean() * 100:6.2f}%")


def other_session_events(events: pd.DataFrame, first: pd.DataFrame) -> pd.DataFrame:
    """Events of eligible buyers in a different session than their first purchase, after it."""
    merged = events.merge(first, left_on="user_id", right_index=True)
    later = merged[
        (merged["user_session"] != merged["first_session"]) & (merged["event_time"] > merged["first_time"])
    ].copy()
    later["delay"] = later["event_time"] - later["first_time"]
    return later


def main(path: Path) -> None:
    events = load_clean(path)

    inside = events.sort_values(["user_session", "event_time"]).groupby("user_session")["event_time"].diff().dropna()
    print(f"1. Idle gaps inside a session (n={len(inside):,})")
    print_share(inside, [("> 5 min", "5min"), ("> 30 min", "30min"), ("> 1 h", "1h"), ("> 1 day", "1D")], below=False)

    sessions = (
        events.groupby(["user_id", "user_session"])["event_time"].agg(start="min", end="max").reset_index()
        .sort_values(["user_id", "start"])
    )
    sessions["gap"] = sessions["start"] - sessions.groupby("user_id")["end"].shift()
    between = sessions["gap"].dropna()
    print(f"\n2. Gaps between a user's consecutive sessions (n={len(between):,}); concurrent: "
          f"{(between < pd.Timedelta(0)).mean() * 100:.2f}%")
    print_share(between, [("< 1 min", "1min"), ("< 30 min", "30min"), ("< 1 h", "1h"), ("< 1 day", "1D")], below=True)

    first = eligible_buyers(events)
    total = len(first)
    later = other_session_events(events, first)
    first_return = later.groupby("user_id")["delay"].min()
    print(f"\n3. Time to the FIRST event in a different session, eligible buyers (n={total:,})")
    cumulative = 0
    for label, low, high in [("< 1 h", "0s", "1h"), ("1-6 h", "1h", "6h"), ("6-24 h", "6h", "24h"),
                             ("1-3 d", "24h", "72h"), ("3-7 d", "72h", "168h"), ("7-30 d", "168h", "720h")]:
        count = ((first_return >= pd.Timedelta(low)) & (first_return < pd.Timedelta(high))).sum()
        cumulative += count
        print(f"  {label:7s}: {count:5d}  {100 * count / total:5.2f}%   cumulative {100 * cumulative / total:5.2f}%")

    print("\n4. Rates by minimum gap after the first purchase (filter first, then take the earliest event)")
    print("  min gap | return 7d | return 30d | repeat purchase 30d")
    for gap in ["0s", "1h", "6h", "24h"]:
        qualifying = later[later["delay"] >= pd.Timedelta(gap)]
        earliest = qualifying.groupby("user_id")["delay"].min()
        repeaters = qualifying[(qualifying["event_type"] == "purchase") & (qualifying["delay"] <= WINDOW)]["user_id"].nunique()
        print(f"  {gap:>7s} | {100 * (earliest <= pd.Timedelta('7D')).sum() / total:8.2f}% "
              f"| {100 * (earliest <= WINDOW).sum() / total:9.2f}% | {100 * repeaters / total:18.2f}%")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV)

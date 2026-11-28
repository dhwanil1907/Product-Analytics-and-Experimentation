# Product Analytics and Experimentation

Postgres star schema, SQL, and a Streamlit dashboard built on a 1% user sample of an e-commerce events dataset (Oct-Nov 2019). This is observational analysis only: no experiment was run. The "Experimentation" in the title refers to the pre-registered test design in [docs/experiment_design.md](docs/experiment_design.md), which has not been run (see Limitations).

![Dashboard](docs/screenshot.png)

Live dashboard: https://ecommerce--analytics.streamlit.app/ (saved exports, no database connected). Short version of the results: [docs/findings.md](docs/findings.md).

## Quick start

**A. Dashboard only (no database, no network).** Shows saved sample exports from `dashboard/data/` with a banner saying so.

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && streamlit run dashboard/app.py
```

**B. Full pipeline.** Needs PostgreSQL 16 and the two raw monthly CSVs (about 15 GB).

```bash
createdb ecommerce
cp .env.example .env                 # DB_URL=postgresql://localhost/ecommerce
# download 2019-Oct.csv and 2019-Nov.csv from Kaggle (see Dataset) into data/
python etl/sample.py data/2019-Oct.csv data/2019-Nov.csv   # 1% of users -> data/events.csv (~146 MB)
python etl/load.py                   # CSV -> raw_events
python etl/profile.py                # optional data-quality checks
python etl/build_dims.py             # runs sql/01_schema.sql, builds dims and facts
export DB_URL="$(grep '^DB_URL=' .env | cut -d= -f2-)"
for f in 02_funnel 03_cohorts 04_retention 05_segments 06_experiment_baseline; do psql "$DB_URL" -f sql/$f.sql; done
python dashboard/export_data.py      # refresh dashboard/data/*.csv
streamlit run dashboard/app.py
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest tests
```

`tests/test_metrics.py` pins the metric definitions (synthetic cases), the numbers in `dashboard/data/*.csv`, a pandas recompute from `data/events.csv` (skipped if the file is absent) and the SQL results (skipped if `DB_URL` is unset or the database is not built). It also covers the sample-size calculator (`tests/test_sample_size.py`: textbook values and a seeded power simulation) and the experiment baseline query. Last run: 25 passed.

## Dataset

Source: "eCommerce behavior data from multi category store", REES46 / Michael Kechinov, on Kaggle: https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store. REES46's own page lists it as "Multi-category, behavior events": https://rees46.com/en/datasets. **Licence:** Kaggle lists it as "Data files © Original Authors" (not a Creative Commons licence). The dataset description says: "You can use this dataset for free. Just mention the source of it: link to this page and link to REES46 Marketing Platform" (https://rees46.com). This README gives both links. It says nothing about commercial use, redistribution or derivatives, so neither the raw nor the sampled data is committed here. Read from Kaggle's public API on 2026-11-27. This project uses the October and November 2019 files only.

The raw files hold 109,950,743 events (Oct 42,448,764; Nov 67,501,979). `etl/sample.py` keeps every event of a hash-selected 1% of users (`crc32(user_id) % 100 == 0`), which keeps each user's sessions and history whole. Rates should be close to the full data, but absolute counts are about 1% of the store. The sample is deterministic.

| Item | Value |
|------|-------|
| Raw rows (`data/events.csv`) | 1,093,329 (Oct 422,430; Nov 670,899) |
| `data/events.csv` SHA-256 | `6232d64f5b4a3dfca00bbe2ec092aa32a9fb6cc8f81de36dc69bf79754ac2db4` |
| Rows in `fct_events` after cleaning | 1,090,849 |
| Date range (UTC) | 2019-10-01 00:00:16 to 2019-11-30 23:59:26 |
| Users in `dim_users` | 52,720 (52,715 have an event in `fct_events`) |
| Products | 81,280 |
| Sessions | 228,041 |
| Purchase events / purchase sessions | 16,134 / 13,693 |
| Total revenue | $4,744,898.89 |

Event types are view, cart and purchase only. All dates and weekdays are computed in UTC. Each product has one price in the data. Price bands: `under_50` (<50), `50_to_200` (50 to <200), `200_to_500` (200 to <500), `over_500` (>=500).

### Data cleaning

2,480 raw rows are dropped when building `fct_events`:

| Reason | Rows |
|--------|------|
| `user_session` is null | 1 |
| Duplicate: same user, product, event type, second | 1,653 |
| Product has no positive price anywhere, so it gets no `dim_products` row | 826 |

5 users appear only in dropped rows. Dimension counts (users) come from all raw rows. The 826 dropped rows are views and carts; no purchase has a price of 0, so revenue is unaffected.

## Findings

### Funnel

Distinct users, whole period, not time-ordered.

| Stage | Users | Rate |
|-------|-------|------|
| Viewed | 52,712 | - |
| Added to cart | 10,435 | 19.80% of viewers |
| Purchased | 6,885 | 13.06% of viewers |
| Purchased and carted | 5,621 | 53.87% of carters |

The funnel is not strictly nested: 1,264 of 6,885 purchasers (18.4%) have no cart event and 1 has no view event. The 53.87% counts only purchasers who also carted; the naive purchasers/carters ratio is 65.98%.

**By price band** (users are counted once per band they touch, so bands overlap and do not sum; cart-to-purchase uses purchasers who also carted):

| Band | Viewers | Cart adders | Purchasers | View to cart | Cart to purchase |
|------|---------|-------------|------------|--------------|------------------|
| under_50 | 22,782 | 2,512 | 1,682 | 11.03% | 44.90% |
| 50_to_200 | 34,151 | 5,284 | 3,567 | 15.47% | 52.90% |
| 200_to_500 | 28,678 | 3,606 | 2,246 | 12.57% | 48.86% |
| over_500 | 21,993 | 2,350 | 1,355 | 10.69% | 46.43% |

Cart-to-purchase is highest in 50_to_200 and lowest in under_50. It does not move steadily with price, and bands are not adjusted for product category.

**By weekday** (UTC; purchasers / viewers):

| Day | Viewers | Cart adders | Purchasers | View to purchase |
|-----|---------|-------------|------------|------------------|
| Mon | 15,018 | 1,597 | 1,261 | 8.40% |
| Tue | 16,073 | 1,765 | 1,345 | 8.37% |
| Wed | 16,111 | 1,699 | 1,339 | 8.31% |
| Thu | 15,905 | 1,861 | 1,288 | 8.10% |
| Fri | 16,810 | 3,251 | 1,338 | 7.96% |
| Sat | 17,111 | 3,049 | 1,596 | 9.33% |
| Sun | 15,765 | 2,825 | 2,191 | 13.90% |

Sat-Sun pooled 11.52% vs Tue-Thu pooled 8.26%: +3.26pp. The same users appear on several days, so the interval below is too narrow. The window contains Black Friday (Fri 2019-11-29) and the weekend after it, which are not separated out. Why Sunday is so high is not explained by this data (unverified).

### Cohorts

Weekly cohort = Monday of the user's first-event week (UTC). The rate is the share of the cohort with a purchase on day 1..N after the user's first-seen day. This is purchase conversion after the first visit, not repeat purchase: of the 3,885 users who purchased on day 1-30, 3,000 (77.2%) made their first-ever purchase on that later day. A 60-day window is not observable in two months of data, so only D7 and D30 are reported.

A rate is blank when not every user in the cohort could be observed for the full N days (right-censored).

| Cohort week | Size | D7 | D30 |
|-------------|------|----|-----|
| 2019-09-30 (left-censored) | 8,512 | 5.83% | 12.97% |
| 2019-10-07 | 7,549 | 3.99% | 9.35% |
| 2019-10-14 | 6,142 | 3.19% | 7.98% |
| 2019-10-21 | 5,413 | 2.62% | 7.09% |
| 2019-10-28 | 4,522 | 2.63% | blank |
| 2019-11-04 | 5,533 | 2.49% | blank |
| 2019-11-11 | 5,879 | 5.09% | blank |
| 2019-11-18 | 5,451 | blank | blank |
| 2019-11-25 | 3,719 | blank | blank |

D30 is blank for the last 5 cohorts (2019-10-28 onward); D7 is blank for the last 2. The first cohort holds only 6 days of data (data starts Tuesday 2019-10-01) and is left-censored: every user already active on Oct 1 looks new, so its size and rates are inflated by returning customers (magnitude unverified). The same applies, with decreasing strength, to the next few cohorts. Cohort sizes come from `dim_users` (all raw rows), so they differ by a few users from counts built on cleaned events.

### Repeat purchase and return visits

Population: 3,496 first-time buyers whose first purchase was at least 30 days before the end of the data (later buyers are excluded, right-censored). "First-time" means first purchase seen in the data; buyers who purchased before Oct 1 are counted as first-time. A repeat is a purchase in a different session that starts at least 24 hours after the first purchase and within 30 days of it (see "Why a 24-hour minimum" below). 1,176 repeat buyers = 33.64%.

By first-purchase band (one band per buyer: the most expensive item in the first purchase):

| First-purchase band | Buyers | Repeat buyers | Repeat rate |
|---------------------|--------|---------------|-------------|
| over_500 | 554 | 214 | 38.63% |
| 200_to_500 | 886 | 299 | 33.75% |
| 50_to_200 | 1,454 | 479 | 32.94% |
| under_50 | 602 | 184 | 30.56% |

Return visits, same 3,496 buyers: share with any event in a different session that starts at least 24 hours after the first purchase, within N days of it.

| 7 days | 30 days |
|--------|---------|
| 44.68% | 70.57% |

**Why a 24-hour minimum.** The first version of these rates (any new session) looked too high, so `analysis/session_gaps.py` checks how the source splits visits into sessions. Sessions themselves look sane: only 0.59% of gaps inside a session exceed 30 minutes and 0.31% of a user's sessions overlap. But 26.6% of the gaps between a user's consecutive sessions are under 30 minutes, and 20.19% of eligible buyers (706 of 3,496) have another session within an hour of their first purchase. That is the same shopping trip split into several sessions, not a return. Requiring a minimum gap after the first purchase moves the rates like this:

| Minimum gap after first purchase | Return, 7 days | Return, 30 days | Repeat purchase, 30 days |
|----------------------------------|----------------|-----------------|--------------------------|
| none | 60.96% | 78.80% | 40.70% |
| 1 hour | 55.26% | 75.69% | 37.44% |
| 6 hours | 51.54% | 73.80% | 35.84% |
| 24 hours (used here) | 44.68% | 70.57% | 33.64% |

Session splitting explains part of the high rates, about 16pp of the 7-day return and 8pp of the 30-day return, but most of the return behavior is real. The 24-hour threshold is a judgement; the table shows the sensitivity. The SQL (`sql/04_retention.sql`) and a separate pandas script give identical numbers.

### Revenue

`revenue_per_buyer` = total revenue / distinct buyers in the band (non-buyers excluded). `avg_item_price` = revenue / purchase events; each event is one item, not an order. Per purchase event the average is $294.09; per purchase session $346.52. Buyers overlap across bands (a buyer can buy in several).

| Band | Buyers | Revenue | Revenue per buyer | Avg item price |
|------|--------|---------|-------------------|----------------|
| over_500 | 1,355 | $2,545,668.63 | $1,878.72 | $954.15 |
| 200_to_500 | 2,246 | $1,268,444.43 | $564.76 | $318.15 |
| 50_to_200 | 3,567 | $843,206.82 | $236.39 | $126.91 |
| under_50 | 1,682 | $87,579.01 | $52.07 | $30.89 |

By category, sorted by revenue:

| Category | Buyers | Revenue | Revenue per buyer |
|----------|--------|---------|-------------------|
| electronics | 3,995 | $3,577,516.83 | $895.50 |
| (no category) | 2,330 | $499,356.32 | $214.32 |
| appliances | 1,126 | $293,659.31 | $260.80 |
| computers | 349 | $247,417.91 | $708.93 |
| furniture | 148 | $51,723.68 | $349.48 |
| auto | 134 | $23,714.67 | $176.98 |
| apparel | 156 | $19,168.60 | $122.88 |
| construction | 99 | $15,466.97 | $156.23 |
| kids | 76 | $10,457.03 | $137.59 |
| sport | 14 | $4,389.71 | $313.55 |
| accessories | 22 | $1,227.10 | $55.78 |
| medicine | 15 | $796.67 | $53.11 |
| stationery | 1 | $4.09 | $4.09 |

Electronics = 75.40% of revenue.

Buyer quintiles by revenue (6,885 buyers):

| Quintile | Buyers | Revenue | Share |
|----------|--------|---------|-------|
| 1 (top 20%) | 1,377 | $3,350,696.08 | 70.62% |
| 2 | 1,377 | $773,531.17 | 16.30% |
| 3 | 1,377 | $364,944.55 | 7.69% |
| 4 | 1,377 | $188,852.27 | 3.98% |
| 5 | 1,377 | $66,874.82 | 1.41% |

The top 20% of buyers account for 70.62% of revenue (bootstrap 95% CI [69.15, 72.10], 2,000 resamples, seed 42).

## How big is the noise?

Two-proportion Wald intervals from the counts in the tables above, groups treated as independent. They were computed in a one-off script that is not saved in the repo.

| Claim | Difference | 95% CI | Verdict |
|-------|-----------|--------|---------|
| Cart to purchase, 50_to_200 vs 200_to_500 | +4.03pp | [+1.92, +6.15], p=0.0002 | Real |
| Cart to purchase, 50_to_200 vs under_50 | +7.99pp | [+5.63, +10.36] | Real |
| Cart to purchase, 200_to_500 vs over_500 | +2.44pp | [-0.16, +5.03], p=0.066 | Not distinguishable |
| View to cart, 50_to_200 (15.47%) vs 200_to_500 (12.57%) | +2.90pp | [+2.36, +3.44] | Real, but bands share users so the interval is too narrow |
| View to purchase, Sat-Sun vs Tue-Thu | +3.26pp | [+2.84, +3.68] | Large, but CI too narrow (same users on several days) and includes Black Friday |
| Repeat rate (30d, 24h+), over_500 vs under_50 | +8.06pp | [+2.59, +13.54], p=0.004 | Real, wide interval |
| Repeat rate (30d, 24h+), over_500 vs 50_to_200 | +5.68pp | [+0.96, +10.40], p=0.017 | Real, wide interval |
| Repeat rate (30d, 24h+), 50_to_200 vs under_50 | +2.38pp | [-2.02, +6.78], p=0.29 | Not distinguishable |

"Real" means the interval excludes zero for the observed data; it says nothing about cause.

## Recommendation (a hypothesis, not a conclusion)

The biggest drop is view to cart: 80.2% of viewers never add to cart (100 - 19.80). Cart to purchase is highest in the 50_to_200 band (52.90%) and lowest in under_50 (44.90%), but it does not fall steadily with price. Nothing here shows why (price, category mix, or product type), and observational data cannot show that a nudge or discount would work.

Proposed test (design only, not run; full plan in [docs/experiment_design.md](docs/experiment_design.md)): randomize a re-engagement nudge for users whose first view-only session ended without a cart. The nudge is sent 1 hour after the session ends. Primary metric: add to cart between 1 hour and 7 days after the session ends. The observed baseline is 4.84% (2,256 of 46,564 eligible users). Detecting a +10% relative lift (4.84% to 5.32%) at 80% power and alpha 0.05 needs 32,324 users per arm (64,648 in total); the 1% sample enrols about 5,343 eligible users a week, so it is too small to run the test itself.

## Limitations

- Observational data; no experiment was run.
- One dataset, one 61-day period that includes Black Friday; one store, region unknown. Source terms: free use with attribution; nothing stated on redistribution.
- 1% user sample: rates are estimates, absolute counts are about 1% of the store.
- The user-level funnel is not time-ordered and not strictly nested.
- Right-censoring: D30 is blank for the last 5 cohorts and D7 for the last 2; repeat-purchase and return-visit rates exclude buyers whose first purchase was within 30 days of the end of the data. A 60-day window cannot be observed.
- Left-censoring: the data starts on Oct 1, so "first seen" and "first purchase" are only the first event in this window. The first cohort (week of 2019-09-30) is inflated by returning users.
- The cohort metric is purchase conversion after first visit, not repeat purchase.
- Revenue is dominated by one category (electronics, 75.40%).
- `revenue_per_buyer` excludes non-buyers; `avg_item_price` is per item, not per order.
- The weekday CI is too narrow because users repeat across days, and Black Friday is not separated out.
- Return-visit rates (44.68% in 7 days, 70.57% in 30) count any event in a new session at least 24 hours after the first purchase. The source splits shopping trips into several sessions, so a shorter minimum gap inflates them (60.96% and 78.80% with none). The 24-hour minimum is a judgement and the rates stay high even so.
- Ids are anonymised, so one person may have several user_ids (unverified).
- The dedup rule (same user, product, event type, second) may drop genuine double-quantity purchases.

## Project structure

```
data/                   # raw monthly CSVs and events.csv (gitignored)
etl/
  sample.py             # raw monthly CSVs -> 1% user sample (data/events.csv)
  load.py               # CSV -> raw_events
  profile.py            # data-quality checks
  build_dims.py         # cleaning, dims and facts (runs sql/01_schema.sql)
sql/
  01_schema.sql         # DDL
  02_funnel.sql         # funnel queries
  03_cohorts.sql        # weekly cohorts
  04_retention.sql      # repeat purchase and return visits
  05_segments.sql       # revenue segments
  06_experiment_baseline.sql  # baseline rate for the proposed test
analysis/
  sample_size.py        # sample size and duration for a two-arm conversion test
  session_gaps.py       # how the source splits visits into sessions; sensitivity of return rates
dashboard/
  app.py                # Streamlit app
  queries.py            # live Postgres queries, falls back to exports
  export_data.py        # writes dashboard/data/*.csv
  data/                 # saved sample exports
tests/
  test_metrics.py       # metric definitions, exports, pandas recompute, SQL
docs/                   # findings.md, experiment_design.md, schema.md, concepts.md, guide.md, design notes
requirements-dev.txt    # adds pytest
```

## Reproducibility

Sessions are forced to UTC. The sample is deterministic (hash of `user_id`, no randomness). The funnel and the repeat-purchase and return-visit figures were also recomputed from `data/events.csv` with a separate pandas script and matched the SQL output exactly. The old dataset used by earlier versions of this project is no longer on the web; none of its numbers appear here.

Environment: clean installs of `requirements.txt` verified on Python 3.13 and 3.14 (pandas 2.3.3, psycopg2-binary 2.9.13, streamlit 1.67.0, plotly 6.5.0, matplotlib 3.10.7, python-dotenv 1.2.2), PostgreSQL 16.15, macOS. Earlier pins used streamlit 1.51.0, which cannot be installed from scratch on Python 3.14 (it needs pyarrow<22, which has no 3.14 wheel).

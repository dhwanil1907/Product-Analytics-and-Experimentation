# Product Analytics and Experimentation

Postgres star schema, SQL, and a Streamlit dashboard built on an e-commerce events CSV (Sep 2020 - Feb 2021). This is observational analysis only: no experiment was run. The "Experimentation" in the title refers to the test design proposed under Recommendation, which has not been run (see Limitations).

![Dashboard](docs/screenshot.png)

## Quick start

**A. Dashboard only (no database, no network).** Shows saved sample exports from `dashboard/data/` with a banner saying so.

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && streamlit run dashboard/app.py
```

**B. Full pipeline.** Needs PostgreSQL 16 and the events CSV.

```bash
createdb ecommerce
cp .env.example .env                 # DB_URL=postgresql://localhost/ecommerce
# place the CSV at data/events.csv (gitignored, ~105 MB)
python etl/load.py                   # CSV -> raw_events
python etl/profile.py                # optional data-quality checks
python etl/build_dims.py             # runs sql/01_schema.sql, builds dims and facts
export DB_URL="$(grep '^DB_URL=' .env | cut -d= -f2-)"
for f in 02_funnel 03_cohorts 04_retention 05_segments; do psql "$DB_URL" -f sql/$f.sql; done
python dashboard/export_data.py      # refresh dashboard/data/*.csv
streamlit run dashboard/app.py
```

Dataset source: a Kaggle e-commerce events file. The exact name, URL and licence are not recorded in this repo (unverified).

## Dataset

| Item | Value |
|------|-------|
| Raw rows (`data/events.csv`) | 885,129 |
| Rows in `fct_events` after cleaning | 884,133 |
| Date range (UTC) | 2020-09-24 11:57:06 to 2021-02-28 23:59:09 |
| Users in `dim_users` | 407,283 (407,237 have an event in `fct_events`) |
| Products | 53,453 (53,452 appear in `fct_events`) |
| Sessions | 490,398 |
| Purchase events / purchase sessions | 37,343 / 24,344 |
| Total revenue | $5,125,113.92 |

All dates and weekdays are computed in UTC. Each product has one price in the data. Price bands: `under_50` (<50), `50_to_200` (50 to <200), `200_to_500` (200 to <500), `over_500` (>=500).

### Data cleaning

996 raw rows are dropped when building `fct_events`:

| Reason | Rows |
|--------|------|
| `user_session` is null | 165 |
| Duplicate: same user, product, event type, second | 831 |

46 users appear only in dropped rows. Dimension counts (users, products) come from all raw rows.

## Findings

### Funnel

Distinct users, whole period, not time-ordered.

| Stage | Users | Rate |
|-------|-------|------|
| Viewed | 406,817 | - |
| Added to cart | 36,948 | 9.08% of viewers |
| Purchased | 21,304 | 5.24% of viewers |
| Purchased and carted | 20,055 | 54.28% of carters |

The funnel is not strictly nested: 1,249 of 21,304 purchasers (5.9%) have no cart event and 420 have no view event. The 54.28% counts only purchasers who also carted; the naive purchasers/carters ratio is 57.66%.

**By price band** (users are counted once per band they touch, so bands overlap and do not sum; cart-to-purchase uses purchasers who also carted):

| Band | Viewers | Cart adders | Purchasers | View to cart | Cart to purchase |
|------|---------|-------------|------------|--------------|------------------|
| under_50 | 202,769 | 15,474 | 9,715 | 7.63% | 58.67% |
| 50_to_200 | 146,132 | 11,754 | 6,624 | 8.04% | 53.29% |
| 200_to_500 | 68,055 | 9,710 | 4,823 | 14.27% | 47.08% |
| over_500 | 19,378 | 1,870 | 950 | 9.65% | 46.74% |

Cart-to-purchase falls as price rises; 200_to_500 and over_500 are not distinguishable (see noise table).

**By weekday** (UTC; purchasers / viewers):

| Day | Viewers | Cart adders | Purchasers | View to purchase |
|-----|---------|-------------|------------|------------------|
| Mon | 68,079 | 6,234 | 3,525 | 5.18% |
| Tue | 66,290 | 6,057 | 3,465 | 5.23% |
| Wed | 65,717 | 5,966 | 3,423 | 5.21% |
| Thu | 65,176 | 5,885 | 3,353 | 5.14% |
| Fri | 65,528 | 5,728 | 3,257 | 4.97% |
| Sat | 59,995 | 5,364 | 3,008 | 5.01% |
| Sun | 62,531 | 5,491 | 3,076 | 4.92% |

Tue-Thu pooled 5.19% vs Sat-Sun pooled 4.97%: +0.23pp. The same users appear on several days, so the interval below is too narrow. Treat this as a small effect.

### Cohorts

Weekly cohort = Monday of the user's first-event week (UTC). The rate is the share of the cohort with a purchase on day 1..N after the user's first-seen day. This is purchase conversion after the first visit, not repeat purchase: of the 3,771 users who purchased on day 1-60, 2,546 (67.5%) made their first-ever purchase on that later day.

A rate is blank when not every user in the cohort could be observed for the full N days (right-censored).

| Cohort week | Size | D7 | D30 | D60 |
|-------------|------|----|-----|-----|
| 2020-09-21 | 7,691 | 0.53% | 0.96% | 1.14% |
| 2020-09-28 | 16,563 | 0.54% | 0.78% | 0.85% |
| 2020-10-05 | 15,982 | 0.48% | 0.68% | 0.79% |
| 2020-10-12 | 19,143 | 0.44% | 0.65% | 0.68% |
| 2020-10-19 | 21,095 | 0.51% | 0.69% | 0.80% |
| 2020-10-26 | 20,860 | 0.52% | 0.70% | 0.76% |
| 2020-11-02 | 22,133 | 0.68% | 0.87% | 0.93% |
| 2020-11-09 | 22,667 | 0.67% | 0.83% | 0.87% |
| 2020-11-16 | 23,540 | 0.57% | 0.75% | 0.83% |
| 2020-11-23 | 16,596 | 0.66% | 0.86% | 0.95% |
| 2020-11-30 | 14,997 | 0.59% | 0.73% | 0.81% |
| 2020-12-07 | 16,042 | 0.61% | 0.84% | 0.94% |
| 2020-12-14 | 16,567 | 0.82% | 1.03% | 1.12% |
| 2020-12-21 | 16,577 | 0.80% | 1.00% | 1.07% |
| 2020-12-28 | 13,520 | 0.57% | 0.87% | blank |
| 2021-01-04 | 17,244 | 0.87% | 1.21% | blank |
| 2021-01-11 | 18,963 | 0.81% | 1.11% | blank |
| 2021-01-18 | 18,550 | 0.82% | 1.18% | blank |
| 2021-01-25 | 17,722 | 0.71% | blank | blank |
| 2021-02-01 | 19,270 | 0.66% | blank | blank |
| 2021-02-08 | 17,900 | 0.83% | blank | blank |
| 2021-02-15 | 17,308 | 0.81% | blank | blank |
| 2021-02-22 | 16,353 | blank | blank | blank |

D60 is blank for the 9 cohorts 2020-12-28 to 2021-02-22; D30 is also blank for the last 4 (2021-01-25 onward); D7 is blank for 2021-02-22. The first cohort holds only 4 days of data (data starts Thursday 2020-09-24). The earliest cohorts likely include returning customers because "first seen" is only the first event in this data window (magnitude unverified). Cohort sizes come from `dim_users` (all raw rows), so they differ by a few users from counts built on cleaned events.

### Repeat purchase and return visits

Population: 12,382 first-time buyers whose first purchase was at least 60 days before the end of the data (later buyers are excluded, right-censored). A repeat is a purchase in a different session than the first purchase, within 60 days. 1,367 repeat buyers = 11.04%.

By first-purchase band (one band per buyer: the most expensive item in the first purchase):

| First-purchase band | Buyers | Repeat buyers | Repeat rate |
|---------------------|--------|---------------|-------------|
| 200_to_500 | 1,921 | 284 | 14.78% |
| 50_to_200 | 3,967 | 488 | 12.30% |
| over_500 | 231 | 26 | 11.26% |
| under_50 | 6,263 | 569 | 9.09% |

Return visits, same 12,382 buyers: share with any event in a different session within N days after the first purchase.

| 7 days | 30 days | 60 days |
|--------|---------|---------|
| 22.40% | 24.92% | 25.68% |

### Revenue

`revenue_per_buyer` = total revenue / distinct buyers in the band (non-buyers excluded). `avg_item_price` = revenue / purchase events; each event is one item, not an order. Per purchase event the average is $137.24; per purchase session $210.53. Buyers overlap across bands (a buyer can buy in several).

| Band | Buyers | Revenue | Revenue per buyer | Avg item price |
|------|--------|---------|-------------------|----------------|
| over_500 | 950 | $959,271.15 | $1,009.76 | $675.07 |
| 200_to_500 | 4,823 | $2,561,827.32 | $531.17 | $313.76 |
| 50_to_200 | 6,624 | $1,220,356.13 | $184.23 | $103.56 |
| under_50 | 9,715 | $383,659.32 | $39.49 | $24.02 |

By category, sorted by revenue:

| Category | Buyers | Revenue | Revenue per buyer |
|----------|--------|---------|-------------------|
| computers | 9,423 | $3,728,835.55 | $395.72 |
| (no category) | 4,779 | $493,896.91 | $103.35 |
| electronics | 4,141 | $450,348.57 | $108.75 |
| auto | 628 | $117,312.54 | $186.80 |
| stationery | 1,559 | $109,670.38 | $70.35 |
| construction | 560 | $108,682.40 | $194.08 |
| appliances | 554 | $105,299.99 | $190.07 |
| country_yard | 18 | $4,339.47 | $241.08 |
| furniture | 75 | $2,090.82 | $27.88 |
| accessories | 33 | $2,084.41 | $63.16 |
| sport | 2 | $1,706.40 | $853.20 |
| medicine | 10 | $454.00 | $45.40 |
| kids | 4 | $322.38 | $80.60 |
| jewelry | 4 | $70.10 | $17.53 |

Computers = 72.76% of revenue.

Buyer quintiles by revenue (21,304 buyers):

| Quintile | Buyers | Revenue | Share |
|----------|--------|---------|-------|
| 1 (top 20%) | 4,261 | $3,473,192.81 | 67.77% |
| 2 | 4,261 | $1,003,141.79 | 19.57% |
| 3 | 4,261 | $406,696.37 | 7.94% |
| 4 | 4,261 | $172,406.83 | 3.36% |
| 5 | 4,260 | $69,676.12 | 1.36% |

The top 20% of buyers account for 67.77% of revenue (bootstrap 95% CI [67.16, 68.40]).

## How big is the noise?

| Claim | Difference | 95% CI | Verdict |
|-------|-----------|--------|---------|
| Cart to purchase, 200_to_500 vs 50_to_200 | -6.22pp | [-7.56, -4.88] | Real |
| Cart to purchase, 200_to_500 vs over_500 | +0.34pp | [-2.13, +2.81], p=0.79 | Not distinguishable |
| View to cart, 200_to_500 (14.27%) vs over_500 (9.65%) | +4.62pp | [+4.13, +5.11] | Real |
| View to purchase, Tue-Thu vs Sat-Sun | +0.23pp | [+0.07, +0.38], p=0.004 | Small; CI too narrow (same users on several days) |
| Repeat rate, 200_to_500 vs 50_to_200 | +2.48pp | [+0.59, +4.37], p=0.008 | Real |
| Repeat rate, 200_to_500 vs under_50 | +5.70pp | [+3.96, +7.44] | Real |
| Repeat rate, 200_to_500 vs over_500 | +3.53pp | [-0.85, +7.90], p=0.15 | Not distinguishable (231 buyers in over_500) |

"Real" means the interval excludes zero for the observed data; it says nothing about cause.

## Recommendation (a hypothesis, not a conclusion)

The biggest drop is view to cart: 90.9% of viewers never add to cart (100 - 9.08). Cart to purchase falls as price rises (58.67% to 46.74%), but 200_to_500 and over_500 are not distinguishable. Nothing here shows why (price, category mix, or product type), and observational data cannot show that a nudge or discount would work.

Proposed test design (not run; no sample size has been calculated): randomize a re-engagement nudge for viewers with no cart event. Primary metric: view-to-cart conversion. Guardrail: cart-to-purchase and refunds, if refund data is available.

## Limitations

- Observational data; no experiment was run.
- One dataset, one period (Sep 2020 - Feb 2021, includes holidays); store and region unknown; source licence unverified.
- The user-level funnel is not time-ordered and not strictly nested.
- Right-censoring: D60 is blank for the last 9 cohorts, D30 for the last 4, D7 for the last 1; repeat-purchase and return-visit rates exclude buyers whose first purchase was within 60 days of the end of the data.
- The cohort metric is purchase conversion after first visit, not repeat purchase.
- The first cohorts are partial (first cohort has 4 days) and left-censored ("first seen" is only the first event in this window).
- Revenue is dominated by one category (computers, 72.76%).
- `revenue_per_buyer` excludes non-buyers; `avg_item_price` is per item, not per order.
- The weekday CI is too narrow because users repeat across days.
- Ids are anonymised, so one person may have several user_ids (unverified).
- The dedup rule (same user, product, event type, second) may drop genuine double-quantity purchases.

## Project structure

```
data/events.csv         # raw CSV (gitignored)
etl/
  load.py               # CSV -> raw_events
  profile.py            # data-quality checks
  build_dims.py         # cleaning, dims and facts (runs sql/01_schema.sql)
sql/
  01_schema.sql         # DDL
  02_funnel.sql         # funnel queries
  03_cohorts.sql        # cohorts and repeat purchase
  04_retention.sql      # buyer activity windows
  05_segments.sql       # revenue segments
dashboard/
  app.py                # Streamlit app
  queries.py            # live Postgres queries, falls back to exports
  export_data.py        # writes dashboard/data/*.csv
  data/                 # saved sample exports
docs/                   # schema.md, concepts.md, guide.md, design notes
```

## Reproducibility

Sessions are forced to UTC. Two full rebuilds of the derived tables from `raw_events` gave identical table contents and identical SQL output. There is no randomness and no model, so there are no seeds.

Environment: Python 3.14.0, pandas 2.3.3, psycopg2-binary 2.9.13, streamlit 1.51.0, plotly 6.5.0, matplotlib 3.10.7, python-dotenv 1.2.2, PostgreSQL 16.15, macOS.

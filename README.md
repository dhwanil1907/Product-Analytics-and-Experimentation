# Product Analytics and Experimentation

Measures where shoppers drop off in an online store and whether buyers come back, using SQL on a
PostgreSQL star schema and a Streamlit dashboard.

**In simple terms:** an online store records every time someone looks at a product, adds it to
their cart or buys it. This project takes about a million of those records and answers everyday
business questions: how many people who look end up buying, at which step most of them leave, how
many buyers return, and which customers and products bring in the money. The answers are shown as
charts on a dashboard. It also includes a plan for a test the store could run to win back people
who looked but didn't add anything to their cart. That test was planned, not run.

**Live demo:** [ecommerce--analytics.streamlit.app](https://ecommerce--analytics.streamlit.app/)
(shows saved exports, with no database behind it; may take a minute to wake up)

![Dashboard](docs/screenshot.png)

## Why it exists

I built this on my own to find out where shoppers drop off and whether buyers come back. I also
wanted to learn how a product analyst works, and to practice SQL on messy, real event data
instead of a clean tutorial dataset.

## Results

From a 1% sample of the store's users, October to November 2019: 1,093,329 events, 52,715 users,
6,885 buyers and $4.74M in revenue. Rates should be close to the full data; counts are about 1%
of the store.

| Question | Answer |
| --- | --- |
| Where is the biggest drop? | Only 19.80% of viewers add anything to their cart |
| Do people who add to cart buy? | 53.87% of them do (65.98% if every buyer is counted) |
| Do first-time buyers buy again? | 33.64% do within 30 days (1,176 of 3,496) |
| Do first-time buyers come back at all? | 44.68% return within 7 days, 70.57% within 30 days |
| How concentrated is revenue? | The top 20% of buyers bring in 70.62% (95% CI 69.15 to 72.10) |
| Which category matters most? | Electronics, with 75.40% of revenue |

First-time buyers who spent over $500 repeat more often than those who spent under $50: +8.06
percentage points (95% CI +2.59 to +13.54).

More detail: [one-page summary](docs/findings.md) and [full tables](docs/results.md).

### The experiment I designed (not run)

The idea is to send a reminder to users whose first session ended with views but no add to cart,
and compare them with a random group who don't get it.

- **Primary metric:** add to cart between 1 hour and 7 days after the session ends
- **Baseline:** 4.84% (2,256 of 46,564 eligible users)
- **Sample size:** 32,324 users per group to detect a 10% relative lift (80% power, alpha 0.05)
- **Why it wasn't run:** this is a historical dataset, so there are no live users to test on. The
  1% sample would also be too small, at about 5,343 eligible users a week.

Full plan: [docs/experiment_design.md](docs/experiment_design.md)

## Quickstart

**Prerequisites:** Python 3.13 or 3.14. The dashboard reads the saved exports in
`dashboard/data/`, so it needs no database or download.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run dashboard/app.py
```

Open http://localhost:8501.

**Run the tests:**

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

Sample output without the raw data or a database:

```
17 passed, 8 skipped
```

Of the 25 tests, 3 need `data/events.csv` and 5 need the PostgreSQL database.

**Run the full pipeline.** This needs PostgreSQL 16 and the two raw monthly CSVs from Kaggle
(about 15 GB, see Data). Save them as `data/2019-Oct.csv` and `data/2019-Nov.csv`, then:

```bash
createdb ecommerce
cp .env.example .env                 # DB_URL=postgresql://localhost/ecommerce
python etl/sample.py data/2019-Oct.csv data/2019-Nov.csv   # 1% of users -> data/events.csv
python etl/load.py                   # CSV -> raw_events
python etl/profile.py                # optional data-quality checks
python etl/build_dims.py             # builds the star schema
export DB_URL="$(grep '^DB_URL=' .env | cut -d= -f2-)"
for f in 02_funnel 03_cohorts 04_retention 05_segments 06_experiment_baseline; do psql "$DB_URL" -f sql/$f.sql; done
python dashboard/export_data.py      # refresh dashboard/data/*.csv
```

## Data

- **Source:** [eCommerce behavior data from multi category store](https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store)
  on Kaggle, by Michael Kechinov and [REES46 Marketing Platform](https://rees46.com). The October
  and November 2019 files hold 109,950,743 events.
- **Sampling:** keeps every event for 1% of users, chosen by a hash of the user ID
  (`crc32(user_id) % 100 == 0`). Each user's history stays whole and the sample is repeatable.
- **Cleaning:** drops 2,480 of the sampled rows: 1,653 duplicates, 826 for products with no
  positive price and 1 with no session. All dates are UTC.
- **Terms:** Kaggle lists the files as "© Original Authors" and the description asks users to
  credit the source. It doesn't mention redistribution, so no raw or sampled data is committed.

## How it works

```
raw CSVs → 1% user sample → PostgreSQL → star schema → SQL analysis → dashboard
           etl/sample.py    etl/load.py  etl/build_dims.py  sql/*.sql   dashboard/app.py
```

The star schema has two dimension tables (`dim_products`, `dim_users`) and two fact tables
(`fct_sessions`, `fct_events`). See [docs/schema.md](docs/schema.md).

**Key design decision: a return only counts after 24 hours.** My first return rates looked too
high. Checking the gaps between sessions showed why: the source often splits one shopping trip
into several sessions, and 20.19% of eligible buyers had another session within an hour of their
first purchase. Counting those as return visits would be wrong, so a return or repeat purchase
must start at least 24 hours after the first purchase:

| Rate within 30 days | Any new session | After 24+ hours |
| --- | --- | --- |
| Repeat purchase | 40.70% | 33.64% |
| Return visit | 78.80% | 70.57% |

The 24-hour cut-off is a judgement call. [docs/results.md](docs/results.md) shows the rates for
other gaps.

## Limitations

- **Observational only.** It shows what users did, not why.
- **One store, 61 days, including Black Friday,** so the results may not hold at other times.
- **The funnel isn't strictly ordered.** It counts users at each step, and 18.4% of buyers have
  no cart event.
- **The data starts on October 1.** Buyers from before then count as first-time, and the last
  cohorts can't be followed for a full 30 days.
- **IDs are anonymised,** so one person may appear as several users.
- **Removing duplicates may drop real purchases,** such as two of the same item bought in the
  same second.

## What I'd do next

- Run the same SQL on a larger user sample to narrow the confidence intervals.
- Add more months, to separate normal behavior from the Black Friday period.

## Project structure

| Path | What it does |
| --- | --- |
| `etl/` | Samples, loads and checks the data, then builds the star schema |
| `sql/` | Schema, funnel, cohorts, retention, segments and experiment baseline |
| `analysis/sample_size.py` | Sample-size calculator for the experiment |
| `analysis/session_gaps.py` | Checks how the source splits visits into sessions |
| `dashboard/` | Streamlit app, its queries and the saved exports |
| `docs/` | Findings, full results, experiment design and schema |
| `tests/` | Metric definitions, exported numbers, SQL results and sample-size tests |

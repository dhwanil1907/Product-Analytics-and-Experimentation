# Product Analytics and Experimentation

What do shoppers do on an online store, where do they drop off, and do they come back? This project answers those questions with SQL on a Postgres star schema and shows the results in a Streamlit dashboard.

**Live dashboard:** https://ecommerce--analytics.streamlit.app/ (it shows saved exports and has no database behind it)

![Dashboard](docs/screenshot.png)

**Two things to know up front:**
- The data is a 1% user sample of a real store's events (Oct-Nov 2019). Rates should be close to the full data. Absolute counts are about 1% of the store.
- This is observational analysis. No experiment was run. The "Experimentation" in the title means a test *design* ([docs/experiment_design.md](docs/experiment_design.md)) that was never run.

## What I found

The sample has 1,093,329 events, 52,715 users, 6,885 buyers and $4.74M in revenue.

| Question | Answer |
|----------|--------|
| Where is the biggest funnel drop? | Only 19.80% of viewers add anything to their cart. The other 80.2% never do. |
| Do people who add to cart buy? | 53.87% of carters buy (65.98% if every buyer is counted). |
| Do first-time buyers buy again? | 33.64% buy again in a new session 24+ hours later, within 30 days (1,176 of 3,496). |
| Do buyers come back at all? | 44.68% return within 7 days and 70.57% within 30 days (same 24-hour rule). |
| How concentrated is revenue? | The top 20% of buyers bring in 70.62% of revenue (bootstrap 95% CI 69.15 to 72.10). |
| Which category matters most? | Electronics makes up 75.40% of revenue. |

Also worth knowing:
- Cart-to-purchase does not fall steadily as price rises. Repeat rates by first-purchase price band differ only at the extremes (over $500 vs under $50: +8.06 percentage points, 95% CI +2.59 to +13.54).
- The source data splits one shopping trip into several sessions. Return rates therefore need a minimum gap between visits. Without the 24-hour rule they read 40.70% repeat and 78.80% return in 30 days.

More detail: [one-page summary](docs/findings.md) and [full tables](docs/results.md).

## The experiment I designed (not run)

**Idea:** Send a re-engagement nudge to users whose first session ended with views but no add to cart. Randomize who gets it and compare.

- **Send time:** 1 hour after the session ends
- **Primary metric:** add to cart between 1 hour and 7 days later
- **Baseline:** 4.84% (2,256 of 46,564 eligible users)
- **Sample size:** detecting a +10% relative lift at 80% power and alpha 0.05 needs 32,324 users per arm
- **Why it was not run:** the 1% sample enrols about 5,343 eligible users a week, which is too small

Full plan: [docs/experiment_design.md](docs/experiment_design.md)

## How it works

```
raw CSVs  ->  1% user sample  ->  Postgres  ->  star schema  ->  SQL analysis  ->  dashboard
(Kaggle)      etl/sample.py       etl/load.py   etl/build_dims.py   sql/*.sql       dashboard/app.py
```

The sample keeps every event of a hash-selected 1% of users (`crc32(user_id) % 100 == 0`). That keeps each user's history whole and makes the sample repeatable.

The SQL files, in order:

| File | Covers |
|------|--------|
| `01_schema.sql` | Tables for the star schema |
| `02_funnel.sql` | View, cart, purchase funnel |
| `03_cohorts.sql` | Cohorts by first-visit week |
| `04_retention.sql` | Repeat purchase and return visits |
| `05_segments.sql` | Revenue by category, price band and buyer group |
| `06_experiment_baseline.sql` | Baseline rate for the experiment design |

## Run it yourself

**Option A: dashboard only.** No database or network. It reads the saved exports in `dashboard/data/` and shows a banner saying so.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run dashboard/app.py
```

**Option B: full pipeline.** Needs PostgreSQL 16 and the two raw monthly CSVs (about 15 GB, from Kaggle, see Dataset below).

```bash
createdb ecommerce
cp .env.example .env                 # DB_URL=postgresql://localhost/ecommerce
# put 2019-Oct.csv and 2019-Nov.csv in data/
python etl/sample.py data/2019-Oct.csv data/2019-Nov.csv   # 1% of users -> data/events.csv (~146 MB)
python etl/load.py                   # CSV -> raw_events
python etl/profile.py                # optional data-quality checks
python etl/build_dims.py             # runs sql/01_schema.sql, builds dims and facts
export DB_URL="$(grep '^DB_URL=' .env | cut -d= -f2-)"
for f in 02_funnel 03_cohorts 04_retention 05_segments 06_experiment_baseline; do psql "$DB_URL" -f sql/$f.sql; done
python dashboard/export_data.py      # refresh dashboard/data/*.csv
streamlit run dashboard/app.py
```

**Tests** (25):

```bash
pip install -r requirements-dev.txt
pytest tests
```

They check the metric definitions on synthetic cases, the numbers in `dashboard/data/*.csv`, a pandas recompute from `data/events.csv`, the SQL results, the sample-size calculator and the experiment baseline query. The recompute test is skipped if `data/events.csv` is absent. The SQL test is skipped if `DB_URL` is unset or the database is not built.

## Limitations

- **Observational only.** Nothing here shows *why* users behave as they do.
- **One store, 61 days, including Black Friday.** The weekday pattern is mixed up with it.
- **1% sample.** Rates are estimates.
- **The funnel is user-level.** It is not time-ordered and not strictly nested: 18.4% of buyers have no cart event.
- **Censoring.** The data starts on Oct 1, so the first cohort is inflated by returning users. The last cohorts cannot be watched for a full 30 days. A 60-day window cannot be observed at all.
- **The 24-hour gap is a judgement call.** Return rates stay high even with it.
- **Ids are anonymised.** One person may have several user_ids (not verified).
- **The dedup rule may drop real purchases.** It treats the same user, product, event type and second as one event, so a genuine double-quantity purchase could be lost.

## Dataset

"eCommerce behavior data from multi category store" by REES46 / Michael Kechinov, on [Kaggle](https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store) (also at https://rees46.com/en/datasets). This project uses the October and November 2019 files only: 109,950,743 events.

**Licence:** Kaggle lists "Data files © Original Authors", which is not a Creative Commons licence. The description says: "You can use this dataset for free. Just mention the source of it: link to this page and link to REES46 Marketing Platform" (https://rees46.com). It says nothing about commercial use, redistribution or derivatives, so neither the raw nor the sampled data is committed here. Read from Kaggle's public API on 2026-11-27.

**Cleaning:** drops 2,480 of the 1,093,329 sampled rows (details in [docs/results.md](docs/results.md)). All dates are UTC. The sampled `data/events.csv` has SHA-256 `6232d64f5b4a3dfca00bbe2ec092aa32a9fb6cc8f81de36dc69bf79754ac2db4`.

## Project structure

```
data/         raw CSVs and events.csv (gitignored)
etl/          sample.py, load.py, profile.py, build_dims.py
sql/          01_schema to 06_experiment_baseline
analysis/     sample_size.py (test sizing), session_gaps.py (session-splitting check)
dashboard/    app.py, queries.py (Postgres, falls back to exports), export_data.py, data/
tests/        test_metrics.py, test_sample_size.py
docs/         findings.md, results.md, experiment_design.md, schema.md
```

## Reproducibility

Sessions are forced to UTC and the sample has no randomness. The funnel, repeat and return figures were recomputed from `data/events.csv` with a separate pandas script and match the SQL exactly.

Verified with clean installs of `requirements.txt` on Python 3.13 and 3.14 (pandas 2.3.3, psycopg2-binary 2.9.13, streamlit 1.67.0, plotly 6.5.0, matplotlib 3.10.7, python-dotenv 1.2.2), PostgreSQL 16.15, macOS.

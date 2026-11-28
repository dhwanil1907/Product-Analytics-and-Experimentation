# Data Schema

Tables, relationships, column definitions, and every cleaning decision made during profiling.

---

## Entity-Relationship Diagram

```
raw_events
├── event_time       (timestamptz)
├── event_type       (text)
├── product_id  ─────────────────────────── dim_products.product_id
├── category_id      (bigint)
├── category_code    (text, nullable)
├── brand            (text, nullable)
├── price            (numeric)
├── user_id     ─────────────────────────── dim_users.user_id
└── user_session ────────────────────────── fct_sessions.session_id


dim_products                    dim_users
├── product_id (PK)             ├── user_id (PK)
├── brand                       ├── first_seen
├── category                    ├── first_purchase (nullable)
└── price_band                  └── cohort_week
         │                               │
         └──────────┬────────────────────┘
                    │
               fct_events
               ├── (all raw_events columns)
               ├── FK → dim_products.product_id
               ├── FK → dim_users.user_id
               └── FK → fct_sessions.session_id


fct_sessions
├── session_id (PK)   = user_session from raw_events
├── user_id
├── session_start
├── session_duration  (interval)
├── event_count
└── converted         (boolean)
```

**Relationship summary:**
- One `dim_products` row → many `raw_events` / `fct_events` rows
- One `dim_users` row → many `raw_events` / `fct_events` rows, one `fct_sessions` row per session
- One `fct_sessions` row → many `fct_events` rows
- `fct_events` is `raw_events` cleaned and FK-linked — the table you query for analysis

---

## Table Definitions

### raw_events

Loaded directly from `data/events.csv`, a 1% user sample of the REES46 multi-category store files (Oct-Nov 2019; see README). No transformations applied.

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| event_time | timestamptz | NO | UTC timestamps |
| event_type | text | NO | 'view', 'cart', or 'purchase' |
| product_id | bigint | NO | |
| category_id | bigint | NO | opaque identifier |
| category_code | text | YES | dot-separated hierarchy e.g. `electronics.telephone.telephone` |
| brand | text | YES | lowercase brand name |
| price | numeric | NO | in USD; some values are 0 |
| user_id | bigint | NO | |
| user_session | text | NO | pre-defined session identifier |

---

### dim_products

One row per `product_id`. Derived from `raw_events`.

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| product_id | bigint | NO | PK |
| brand | text | YES | from raw_events; NULL if never observed with a brand |
| category | text | YES | first segment of category_code (e.g. 'electronics'); NULL if category_code always null for this product |
| price_band | text | NO | derived — see price band logic below |

**Price band logic:**

| Band | Condition |
|------|-----------|
| `under_50` | price < 50 |
| `50_to_200` | 50 ≤ price < 200 |
| `200_to_500` | 200 ≤ price < 500 |
| `over_500` | price ≥ 500 |

Price band is assigned using the latest positive price observed for each product. Each product has exactly one price in this data, so the band is stable. Products with only zero-price events are excluded from `dim_products`.

---

### dim_users

One row per `user_id`. Fully derived from `raw_events` — none of these columns exist in the source data.

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| user_id | bigint | NO | PK |
| first_seen | timestamptz | NO | `MIN(event_time)` across all events for this user |
| first_purchase | timestamptz | YES | `MIN(event_time)` where `event_type = 'purchase'`; NULL if user never purchased |
| cohort_week | date | NO | `DATE_TRUNC('week', first_seen)` — the Monday of the user's first week |

**Derivation note:** `cohort_week` uses `DATE_TRUNC('week', ...)` which returns the Monday. This means all users who first appeared Mon–Sun of the same week share a cohort. This is the standard weekly cohort definition.

---

### fct_sessions

One row per `user_session`. Derived from `raw_events`.

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| session_id | text | NO | PK — same as `user_session` in raw_events |
| user_id | bigint | NO | FK → dim_users |
| session_start | timestamptz | NO | `MIN(event_time)` in the session |
| session_duration | interval | NO | `MAX(event_time) - MIN(event_time)` in the session |
| event_count | integer | NO | total events in the session |
| converted | boolean | NO | TRUE if any event in the session has `event_type = 'purchase'` |

---

### fct_events

Cleaned version of `raw_events` with FK columns added. This is the primary table for analysis queries.

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| event_time | timestamptz | NO | |
| event_type | text | NO | |
| product_id | bigint | NO | FK → dim_products |
| category_id | bigint | NO | |
| category_code | text | YES | |
| brand | text | YES | |
| price | numeric | NO | |
| user_id | bigint | NO | FK → dim_users |
| user_session | text | NO | FK → fct_sessions |

Rows excluded from `fct_events`: duplicate events and rows with no session id (see cleaning decisions below).

---

## Cleaning Decisions Log

One row per decision.

| # | Column / Issue | What you found | Count / % affected | Decision | Reason |
|---|---------------|---------------|-------------------|---------|--------|
| 1 | `category_code` nulls | Many products have no category_code | 349,047 rows · 31.9% | Keep rows — brand and price still usable for segmentation | Dropping these rows would remove valid funnel and revenue data |
| 2 | `brand` nulls | Some products have no brand | 149,259 rows · 13.7% | Keep rows | Product_id and price are still valid |
| 3 | `price = 0` | Some events have zero price | 2,511 raw rows · 0.23%; none are purchases | Rows of products with no positive price anywhere (826 rows) are dropped with `dim_products`; the other 1,683 zero-price view/cart rows stay | A product needs a positive price to get a price band; revenue is unaffected because no purchase has price 0 |
| 4 | Duplicate events | Same user + product + event_type within 1 second | `profile.py`: 1,653 extra rows in 972 groups · 0.15% | Remove duplicates; keep one row | Likely double-fire from the tracking system; `fct_events` drops 1,653 duplicate rows, 1 row with no session id (see #7) and 826 rows of products with no positive price (see #3): 2,480 in total (1,093,329 → 1,090,849) |
| 5 | Sessions spanning midnight | Sessions where MIN(event_time)::date ≠ MAX(event_time)::date | 650 sessions (UTC, from `profile.py`) | Keep as single session | Splitting would misattribute the session's purchase to a different calendar day; the user_session id already defines the boundary |
| 6 | `price < 0` | Negative prices (if any) | 0 rows · 0% | N/A — no negative-price rows found | No action needed |
| 7 | `user_session` nulls | Sessions with no session id | 1 row | Excluded from fct_events (FK constraint) | Cannot be linked to a session; row count too small to affect analysis |

**Timezone note:** all dates and weekdays are computed in UTC. `dim_users.cohort_week` is the UTC Monday of the user's first event.

---

## FK Relationship Table

| From table | Column | To table | Column | Relationship |
|-----------|--------|---------|--------|-------------|
| fct_events | product_id | dim_products | product_id | many-to-one |
| fct_events | user_id | dim_users | user_id | many-to-one |
| fct_events | user_session | fct_sessions | session_id | many-to-one |
| fct_sessions | user_id | dim_users | user_id | many-to-one |

Note: `raw_events` has no FK constraints by design — it is the raw source table. FKs are enforced on `fct_events` only.

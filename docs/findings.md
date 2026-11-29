# Findings summary

One page. Every number is in the tables in [results.md](results.md) and is checked by `tests/test_metrics.py`. This is observational analysis of a 1% user sample (REES46 multi-category store, Oct-Nov 2019: 52,715 users, 6,885 buyers, $4.74M revenue). It shows what happened, not why.

## What the data shows

| # | Finding | Evidence |
|---|---------|----------|
| 1 | The biggest leak is view to cart. | 19.80% of viewers add to cart, so 80.2% never do. Of users who cart, 53.87% buy (buyers who also carted; 65.98% if every buyer is counted). 1,264 of 6,885 buyers (18.4%) have no cart event. |
| 2 | Cart to purchase does not fall steadily with price. | 52.90% in $50-$200, 48.86% in $200-$500, 46.43% over $500, 44.90% under $50. $50-$200 vs $200-$500: +4.03pp [+1.92, +6.15]. $200-$500 vs over $500 is not distinguishable. Not adjusted for product category. |
| 3 | Many first-time buyers come back. | 33.64% buy again in a new session at least 24 hours later, within 30 days (1,176 of 3,496); 44.68% return within 7 days and 70.57% within 30. Repeat rate by first-purchase band runs 30.56% to 38.63%; over $500 beats under $50 (+8.06pp [+2.59, +13.54]) and $50-$200 (+5.68pp [+0.96, +10.40]). Without the 24-hour minimum the rates look higher (40.70% repeat, 78.80% return in 30 days) because the source splits shopping trips into several sessions. |
| 4 | Revenue is concentrated. | The top 20% of buyers bring 70.62% of revenue (bootstrap 95% CI [69.15, 72.10]). Electronics is 75.40% of revenue. |
| 5 | Weekend conversion is higher, but do not read it as a weekly pattern. | Sat-Sun 11.52% vs Tue-Thu 8.26% view to purchase. The window contains Black Friday, Sunday alone is 13.90%, and the interval is too narrow because users repeat across days. |

## What not to conclude

- No cause. Price, category mix and product type are all confounded with each other.
- A 60-day window cannot be observed in two months of data, so there is no D60 metric.
- The first cohort (week of 2019-09-30) is inflated: the data starts on Oct 1, so users already active look new.
- The cohort table measures purchase after first visit, not repeat purchase.
- Absolute counts are about 1% of the store; rates are estimates.

## What I would do next

Run the test designed in [experiment_design.md](experiment_design.md): randomize a re-engagement nudge for users whose first view-only session ended without a cart. Primary metric: add to cart between 1 hour and 7 days after the session ends (baseline 4.84%). Detecting a +10% relative lift at 80% power needs 32,324 users per arm. No experiment has been run.

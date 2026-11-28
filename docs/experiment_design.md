# Experiment design: re-engagement nudge

**Status: design only. No experiment has been run and no nudge was ever sent.** The dataset is observational and contains no treatment data. The baseline below sizes the test; it is not an effect.

## Question

Does a re-engagement nudge raise the share of browsing-only users who add to cart within 7 days?

Why this lever: the funnel's biggest drop is view to cart (80.2% of viewers never add to cart, see README).

## Design

| Item | Choice |
|------|--------|
| Unit | User |
| Eligible moment | End of the user's first view-only session (at least one view, no cart, no purchase), enrolled once per user |
| Treatment | One re-engagement message after the eligible session. Channel is not fixed: the data has no contact details, so deliverability is unverified |
| Control | No message |
| Randomisation | 50/50 at the user level, assigned at the eligible moment from a salted hash of `user_id` |
| Primary metric | User adds to cart in a later session within 7 days of the eligible session's end (binary) |
| Guardrails | Purchase within 7 days must not fall; unsubscribe and complaint rate (not measurable in this data); refunds, if available |
| Test | Two-sided two-proportion z-test, alpha 0.05, fixed horizon, intention-to-treat |

## Baseline (observed, nobody nudged)

From `sql/06_experiment_baseline.sql` on the 1% user sample (Oct-Nov 2019), UTC. Only eligible sessions ending at least 7 days before the last event are used.

| Eligible users | Added to cart within 7 days | Baseline rate | Eligible users per week (1% sample) |
|----------------|-----------------------------|---------------|--------------------------------------|
| 46,564 | 2,613 | 5.61% | 5,343 |

The SQL result matches an independent pandas computation from `data/events.csv` exactly.

## Sample size

`python analysis/sample_size.py --baseline 0.0561 --weekly 5343 --scale 1`. Equal arms, alpha 0.05 two-sided. The formula reproduces textbook values (1,565 per arm for 50% to 55%; 3,841 for 10% to 12%), and a seeded simulation in `tests/test_sample_size.py` confirms the power target and the false-positive rate.

| Relative lift | Treated rate | Power | Users per arm | Total users |
|---------------|--------------|-------|---------------|-------------|
| +5% | 5.89% | 80% | 108,127 | 216,254 |
| +5% | 5.89% | 90% | 144,751 | 289,502 |
| +10% | 6.17% | 80% | 27,649 | 55,298 |
| +10% | 6.17% | 90% | 37,014 | 74,028 |
| +15% | 6.45% | 80% | 12,562 | 25,124 |
| +15% | 6.45% | 90% | 16,816 | 33,632 |
| +20% | 6.73% | 80% | 7,219 | 14,438 |
| +20% | 6.73% | 90% | 9,664 | 19,328 |

**Pre-registered target:** detect a +10% relative lift (5.61% to 6.17%, +0.56pp) at 80% power: **27,649 users per arm, 55,298 in total.** The +10% threshold is a placeholder judgement. The right threshold depends on what the nudge costs, which this data cannot say.

## Duration

- At the sample's own traffic (5,343 eligible users per week) enrolling 55,298 users takes about 10.3 weeks, so the 1% sample is too small to run this test. A full store would enrol faster, but its real traffic is unknown (unverified; do not just multiply by 100).
- Whatever the traffic, run at least 2 full weeks to cover the weekly cycle, plus the 7-day outcome window after the last enrolment.
- Avoid holiday peaks. Black Friday sits inside the observed data and was not separated out in the findings.

## Analysis plan (fixed before running)

1. Check the arm split (sample-ratio mismatch): a chi-square test on arm sizes with p < 0.001 invalidates the run.
2. Primary: difference in add-to-cart rate, treated minus control, with a 95% confidence interval; report absolute and relative difference.
3. Guardrails: the same comparison for purchase within 7 days; stop and review if it is lower in the treated arm.
4. No interim looks and no early stopping on the primary metric.
5. Subgroups (first-session price band) are exploratory only and are labelled that way.

## Threats

- Novelty: a first message may work better than later ones; the test measures one message only.
- Anonymised ids: one person may have several `user_id`s and could land in both arms (unverified how often).
- Seasonality: weekday and holiday effects (the weekday finding is confounded with Black Friday).
- Deliverability and opt-outs are not observable here.
- The baseline comes from two months of one store; a different period or store may differ.

## What this baseline does not tell you

The size of any effect, the cost of the nudge, or whether the channel can reach these users.

# Experiment design: re-engagement nudge

**Status: design only. No experiment has been run and no nudge was ever sent.** The dataset is observational and contains no treatment data. The baseline below sizes the test; it is not an effect.

## Question

Does a re-engagement nudge raise the share of browsing-only users who add to cart within 7 days?

Why this lever: the funnel's biggest drop is view to cart (80.2% of viewers never add to cart, see [results.md](results.md)).

## Design

| Item | Choice |
|------|--------|
| Unit | User |
| Eligible moment | End of the user's first view-only session (at least one view, no cart, no purchase), enrolled once per user |
| Treatment | One re-engagement message sent 1 hour after the eligible session ends. Channel is not fixed: the data has no contact details, so deliverability is unverified |
| Control | No message |
| Randomisation | 50/50 at the user level, assigned at the eligible moment from a salted hash of `user_id` |
| Primary metric | User adds to cart between 1 hour and 7 days after the eligible session's end (binary). The 1-hour minimum is the nudge delay: cart adds before a nudge could arrive cannot be caused by it |
| Guardrails | Purchase within 7 days must not fall; unsubscribe and complaint rate (not measurable in this data); refunds, if available |
| Test | Two-sided two-proportion z-test, alpha 0.05, fixed horizon, intention-to-treat |

## Baseline (observed, nobody nudged)

From `sql/06_experiment_baseline.sql` on the 1% user sample (Oct-Nov 2019), UTC. Only eligible sessions ending at least 7 days before the last event are used.

| Eligible users | Added to cart 1 h to 7 days after session end | Baseline rate | Eligible users per week (1% sample) |
|----------------|-----------------------------------------------|---------------|--------------------------------------|
| 46,564 | 2,256 | 4.84% | 5,343 |

The SQL result matches an independent pandas computation from `data/events.csv` exactly.

**Why the 1-hour minimum.** The source splits one shopping trip into several sessions (see [results.md](results.md), "Why a 24-hour minimum"), so cart adds that begin minutes after a session ends are mostly the same visit continuing, and a nudge could not cause them. Baseline by minimum delay: none 5.61%, 1 hour 4.84%, 6 hours 4.30%, 24 hours 3.51%. The 1-hour delay is a judgement: it is the nudge delivery time this design assumes, and a longer delay would lower the baseline and raise the sample size.

## Sample size

`python analysis/sample_size.py --baseline 0.0484 --weekly 5343 --scale 1`. Equal arms, alpha 0.05 two-sided. The formula reproduces textbook values (1,565 per arm for 50% to 55%; 3,841 for 10% to 12%), and a seeded simulation in `tests/test_sample_size.py` confirms the power target and the false-positive rate.

| Relative lift | Treated rate | Power | Users per arm | Total users |
|---------------|--------------|-------|---------------|-------------|
| +5% | 5.08% | 80% | 126,379 | 252,758 |
| +5% | 5.08% | 90% | 169,185 | 338,370 |
| +10% | 5.32% | 80% | 32,324 | 64,648 |
| +10% | 5.32% | 90% | 43,272 | 86,544 |
| +15% | 5.57% | 80% | 14,689 | 29,378 |
| +15% | 5.57% | 90% | 19,664 | 39,328 |
| +20% | 5.81% | 80% | 8,444 | 16,888 |
| +20% | 5.81% | 90% | 11,303 | 22,606 |

**Pre-registered target:** detect a +10% relative lift (4.84% to 5.32%, +0.48pp) at 80% power: **32,324 users per arm, 64,648 in total.** The +10% threshold is a placeholder judgement. The right threshold depends on what the nudge costs, which this data cannot say.

## Duration

- At the sample's own traffic (5,343 eligible users per week) enrolling 64,648 users takes about 12.1 weeks, so the 1% sample is too small to run this test. A full store would enrol faster, but its real traffic is unknown (unverified; do not just multiply by 100).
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

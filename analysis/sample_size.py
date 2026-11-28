"""Sample size and duration for a two-arm test on a conversion rate.

Two-sided two-proportion z-test, equal arms, fixed horizon (no peeking).
Usage: python analysis/sample_size.py --baseline 0.0561 --weekly 5343 --scale 100
"""

import argparse
import math
from statistics import NormalDist

NORMAL = NormalDist()

RELATIVE_LIFTS = (0.05, 0.10, 0.15, 0.20)
POWERS = (0.80, 0.90)


def n_per_arm(baseline: float, relative_lift: float, alpha: float = 0.05, power: float = 0.80) -> int:
    """Users needed in EACH arm to detect baseline -> baseline * (1 + relative_lift)."""
    if not 0 < baseline < 1:
        raise ValueError(f"baseline must be between 0 and 1, got {baseline}")
    if relative_lift <= 0:
        raise ValueError(f"relative_lift must be positive, got {relative_lift}")
    treated = baseline * (1 + relative_lift)
    if treated >= 1:
        raise ValueError("baseline * (1 + relative_lift) must stay below 1")
    pooled = (baseline + treated) / 2
    z_alpha = NORMAL.inv_cdf(1 - alpha / 2)
    z_power = NORMAL.inv_cdf(power)
    spread = z_alpha * math.sqrt(2 * pooled * (1 - pooled)) + z_power * math.sqrt(
        baseline * (1 - baseline) + treated * (1 - treated)
    )
    return math.ceil(spread**2 / (treated - baseline) ** 2)


def weeks_needed(users_per_arm: int, eligible_per_week: float) -> float:
    """Weeks to enrol both arms if eligible users arrive at a steady rate."""
    if eligible_per_week <= 0:
        raise ValueError("eligible_per_week must be positive")
    return 2 * users_per_arm / eligible_per_week


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=float, required=True, help="baseline rate, e.g. 0.0561")
    parser.add_argument("--weekly", type=float, required=True, help="eligible users per week in the data")
    parser.add_argument("--scale", type=float, default=1.0, help="multiply weekly users (e.g. 100 for a 1%% sample)")
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args()

    weekly = args.weekly * args.scale
    print(f"baseline {args.baseline:.2%}, alpha {args.alpha}, eligible users/week {weekly:,.0f}")
    print("| Relative lift | Treated rate | Power | Users per arm | Total users | Weeks to enrol |")
    print("|---|---|---|---|---|---|")
    for lift in RELATIVE_LIFTS:
        for power in POWERS:
            n = n_per_arm(args.baseline, lift, args.alpha, power)
            print(
                f"| +{lift:.0%} | {args.baseline * (1 + lift):.2%} | {power:.0%} | {n:,} | {2 * n:,} "
                f"| {weeks_needed(n, weekly):.1f} |"
            )


if __name__ == "__main__":
    main()

"""Sample-size calculator: textbook values, input checks and a simulated power check."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from sample_size import n_per_arm, weeks_needed  # noqa: E402


def test_matches_textbook_values():
    # Pooled-variance two-proportion formula, alpha 0.05 two-sided, power 80%.
    assert n_per_arm(0.50, 0.10) == 1565   # 50% -> 55%
    assert n_per_arm(0.10, 0.20) == 3841   # 10% -> 12%


def test_bigger_effects_and_lower_power_need_fewer_users():
    assert n_per_arm(0.0561, 0.20) < n_per_arm(0.0561, 0.10) < n_per_arm(0.0561, 0.05)
    assert n_per_arm(0.0561, 0.10, power=0.80) < n_per_arm(0.0561, 0.10, power=0.90)


def test_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        n_per_arm(0.0, 0.10)
    with pytest.raises(ValueError):
        n_per_arm(0.05, -0.10)
    with pytest.raises(ValueError):
        n_per_arm(0.95, 0.10)  # treated rate would exceed 100%
    with pytest.raises(ValueError):
        weeks_needed(1000, 0)


def test_weeks_needed_enrols_both_arms():
    assert weeks_needed(1000, 500) == 4.0


def test_simulated_power_matches_the_target():
    baseline, lift, target_power = 0.0561, 0.20, 0.80
    n = n_per_arm(baseline, lift, power=target_power)
    rng = np.random.default_rng(42)
    trials = 4000
    control = rng.binomial(n, baseline, trials) / n
    treated = rng.binomial(n, baseline * (1 + lift), trials) / n
    pooled = (control + treated) / 2
    z = (treated - control) / np.sqrt(2 * pooled * (1 - pooled) / n)
    assert (z > 1.96).mean() == pytest.approx(target_power, abs=0.03)


def test_simulated_false_positive_rate_is_about_alpha():
    baseline, n = 0.0561, 7219
    rng = np.random.default_rng(7)
    trials = 4000
    a = rng.binomial(n, baseline, trials) / n
    b = rng.binomial(n, baseline, trials) / n
    pooled = (a + b) / 2
    z = (b - a) / np.sqrt(2 * pooled * (1 - pooled) / n)
    assert (np.abs(z) > 1.96).mean() == pytest.approx(0.05, abs=0.015)

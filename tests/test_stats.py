"""Unit tests for statistical helpers (Wilson intervals, Rule of Three, Bootstrap CI)."""

import math
import numpy as np
import pytest

from frs.eval.stats import bootstrap_ci, fmt_rate, rule_of_three, wilson


def test_wilson_examples():
    """Verify test values from specification."""
    # wilson(6, 40) is about (0.0706, 0.2907)
    lo, hi = wilson(6, 40)
    assert lo == pytest.approx(0.0706, abs=0.002)
    assert hi == pytest.approx(0.2907, abs=0.002)

    # wilson(2, 40) is about (0.0138, 0.1650)
    lo, hi = wilson(2, 40)
    assert lo == pytest.approx(0.0138, abs=0.002)
    assert hi == pytest.approx(0.1650, abs=0.002)

    # wilson(1, 50) is about (0.0035, 0.1050)
    lo, hi = wilson(1, 50)
    assert lo == pytest.approx(0.0035, abs=0.002)
    assert hi == pytest.approx(0.1050, abs=0.002)

    # wilson(0, 10000)[1] is about 0.000384 (tolerance 1e-5)
    lo, hi = wilson(0, 10000)
    assert lo == 0.0
    assert hi == pytest.approx(0.000384, abs=1e-5)


def test_rule_of_three():
    """rule_of_three(10000) == 0.0003."""
    assert rule_of_three(10000) == pytest.approx(0.0003, abs=1e-6)
    with pytest.raises(ValueError):
        rule_of_three(0)


def test_wilson_boundaries():
    """wilson(0, n)[0] == 0.0 and wilson(n, n)[1] == 1.0."""
    for n in [10, 50, 100, 10000]:
        lo_0, _ = wilson(0, n)
        assert lo_0 == 0.0
        _, hi_n = wilson(n, n)
        assert hi_n == 1.0


def test_wilson_invalid_inputs():
    """Verify bounds and parameter checking."""
    with pytest.raises(ValueError):
        wilson(0, 0)
    with pytest.raises(ValueError):
        wilson(0, -10)
    with pytest.raises(ValueError):
        wilson(-1, 10)
    with pytest.raises(ValueError):
        wilson(11, 10)


def test_fmt_rate():
    """Verify fmt_rate output string format."""
    s = fmt_rate(6, 40)
    assert "6/40 = 15.0%" in s
    assert "95% CI" in s
    assert "7.1-29.1%" in s or "7.0-29.0%" in s or "7.1" in s


def test_bootstrap_ci():
    """Verify bootstrap confidence interval calculation."""
    data = [10.0] * 50
    lo, hi = bootstrap_ci(data, stat=np.mean, n_boot=500, seed=42)
    assert lo == pytest.approx(10.0)
    assert hi == pytest.approx(10.0)

    # Distributed data
    rng = np.random.default_rng(123)
    sample = rng.normal(loc=5.0, scale=1.0, size=200)
    lo, hi = bootstrap_ci(sample, stat=np.mean, n_boot=1000, seed=123)
    assert lo < 5.0 < hi
    assert 4.5 < lo < 5.2
    assert 4.8 < hi < 5.5

    with pytest.raises(ValueError):
        bootstrap_ci([])


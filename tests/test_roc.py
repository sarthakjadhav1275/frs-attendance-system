"""Unit tests for verification metrics and d-prime calculation (frs/eval/roc.py)."""

import numpy as np
import pytest

from frs.eval.roc import (
    compute_d_prime,
    d_prime_bootstrap_ci,
    compute_roc_curve,
    compute_eer,
)


def test_compute_d_prime():
    # Perfectly separated distributions
    genuine = np.array([0.8, 0.85, 0.9, 0.95], dtype=np.float32)
    impostor = np.array([0.1, 0.15, 0.2, 0.25], dtype=np.float32)

    dp = compute_d_prime(genuine, impostor)
    assert dp > 5.0  # High separation

    # Identical distributions
    dp_zero = compute_d_prime(impostor, impostor)
    assert abs(dp_zero) < 1e-5


def test_d_prime_bootstrap_ci():
    rng = np.random.default_rng(42)
    gen = rng.normal(loc=0.8, scale=0.1, size=50)
    imp = rng.normal(loc=0.2, scale=0.1, size=50)

    dp = compute_d_prime(gen, imp)
    lo, hi = d_prime_bootstrap_ci(gen, imp, n_boot=200, seed=42)

    assert lo <= dp <= hi
    assert lo > 3.0


def test_compute_roc_and_eer():
    genuine = np.array([0.7, 0.8, 0.9, 0.95], dtype=np.float32)
    impostor = np.array([0.1, 0.2, 0.3, 0.4], dtype=np.float32)

    fars, tars, taus, auc = compute_roc_curve(genuine, impostor)
    assert auc == 1.0  # Perfect separation

    eer, tau_eer = compute_eer(fars, tars, taus)
    assert eer == 0.0


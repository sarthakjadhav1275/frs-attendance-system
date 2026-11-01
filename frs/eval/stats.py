"""Statistical helpers for evaluation metrics and confidence intervals.

Provides:
- Wilson score interval for binomial proportions (with continuity handling at boundaries).
- Rule of three for zero-error observations.
- Consistent string formatter (fmt_rate).
- Bootstrap confidence interval for arbitrary scalar statistics (e.g., d-prime, mean).
"""

from __future__ import annotations

from math import sqrt
from typing import Callable, Sequence, Tuple
import numpy as np


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n."""
    if n <= 0:
        raise ValueError("n must be positive")
    if k < 0 or k > n:
        raise ValueError(f"k must be in range [0, {n}], got {k}")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    lo = max(0.0, c - h)
    hi = min(1.0, c + h)
    if k == 0:
        lo = 0.0
    if k == n:
        hi = 1.0
    return lo, hi


def rule_of_three(n: int) -> float:
    """95% upper bound on a rate when 0 errors were seen in n trials."""
    if n <= 0:
        raise ValueError("n must be positive")
    return 3.0 / n


def fmt_rate(k: int, n: int) -> str:
    """Format count, sample size, percentage, and 95% Wilson confidence interval."""
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.1f}% (95% CI {100 * lo:.1f}-{100 * hi:.1f}%)"


def bootstrap_ci(
    x: Sequence[float] | np.ndarray,
    stat: Callable[[np.ndarray], float] = np.mean,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float]:
    """Compute empirical bootstrap confidence interval for stat(x)."""
    rng = np.random.default_rng(seed)
    arr = np.asarray(x)
    if len(arr) == 0:
        raise ValueError("Array must not be empty")
    vals = [stat(rng.choice(arr, size=len(arr), replace=True)) for _ in range(n_boot)]
    return float(np.quantile(vals, alpha / 2)), float(np.quantile(vals, 1 - alpha / 2))

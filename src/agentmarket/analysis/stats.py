"""Bootstrap CI + paired comparison (spec §10.5)."""

from __future__ import annotations

import statistics
from typing import Any

from agentmarket.core.rng import SeededRNG

try:
    from scipy.stats import wilcoxon as _wilcoxon  # type: ignore
except ImportError:
    _wilcoxon = None
wilcoxon: Any = _wilcoxon


def bootstrap_ci(
    xs: list[float], n_boot: int = 1000, seed: int = 1, alpha: float = 0.05
) -> tuple[float, float]:
    """Percentile bootstrap CI for the mean."""
    rng = SeededRNG(seed=seed)
    n = len(xs)
    means: list[float] = []
    for _ in range(n_boot):
        sample = [xs[rng.randint(0, n)] for _ in range(n)]
        means.append(statistics.mean(sample))
    means.sort()
    lo_i = int((alpha / 2) * n_boot)
    hi_i = int((1 - alpha / 2) * n_boot) - 1
    return means[lo_i], means[hi_i]


def compare_paired(a: list[float], b: list[float]) -> float:
    """Wilcoxon signed-rank p-value stub (exact for tiny n via normal approx)."""
    if wilcoxon is not None:
        try:
            return float(wilcoxon(a, b).pvalue)
        except Exception:
            pass
    diffs = [x - y for x, y in zip(a, b, strict=False) if x != y]
    if not diffs:
        return 1.0
    pos = sum(1 for d in diffs if d > 0)
    return min(1.0, 2 * min(pos, len(diffs) - pos) / len(diffs))

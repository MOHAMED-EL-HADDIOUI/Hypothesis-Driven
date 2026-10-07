"""Anomaly detectors (spend, latency, quality drops)."""

from __future__ import annotations

import statistics


def zscore_flag(values: list[float], latest: float, threshold: float = 3.0) -> bool:
    """Flag if latest deviates beyond threshold stds."""
    if len(values) < 3:
        return False
    m = statistics.mean(values)
    sd = statistics.pstdev(values) or 1e-9
    return abs(latest - m) / sd > threshold

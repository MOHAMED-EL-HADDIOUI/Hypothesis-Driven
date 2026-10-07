"""Baselines B0/B1/B2b/B3."""

from __future__ import annotations


def baseline_assign(
    method: str,
    task_idx: int,
    agents: list[str],
    qualities: dict[str, float] | None = None,
) -> str:
    """Deterministic assignment per baseline."""
    if not agents:
        raise ValueError("no agents")
    if method in ("B0", "B1"):
        return agents[task_idx % len(agents)]
    if method in ("B2b", "B3") and qualities:
        return max(agents, key=lambda a: qualities.get(a, 0.5))
    return agents[0]

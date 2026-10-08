"""Deterministic pricing resolution: provider+model+version -> prices.

Unknown pricing FAILS CLOSED (never $0).
"""

from __future__ import annotations

from typing import Any


class UnknownPricingError(Exception):
    """No price definition: live execution BLOCKED."""


def resolve(provider: str, model: str, version: str, table: dict[str, Any]) -> dict[str, float]:
    """Look up {usd_per_input_k, usd_per_output_k}; raise if unknown."""
    entry = ((table.get(provider, {}) or {}).get(model, {}) or {}).get(version)
    if not entry or "usd_per_input_k" not in entry or "usd_per_output_k" not in entry:
        raise UnknownPricingError(f"no pricing for {provider}/{model}@{version}")
    return {
        "usd_per_input_k": float(entry["usd_per_input_k"]),
        "usd_per_output_k": float(entry["usd_per_output_k"]),
    }


def estimate_cost(input_tokens: int, output_tokens: int, price: dict[str, float]) -> float:
    """Pre-request estimate from token counts."""
    return (max(0, input_tokens) / 1000) * price["usd_per_input_k"] + (
        max(0, output_tokens) / 1000
    ) * price["usd_per_output_k"]

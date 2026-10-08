"""Tier -> model -> adapter -> pricing -> budget resolution (unambiguous or reject)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agentmarket.experiments.catalog import require_available
from agentmarket.experiments.pricing import UnknownPricingError, resolve


class ResolutionError(Exception):
    """Ambiguous or unapproved mapping: execution refused."""


@dataclass(frozen=True)
class ResolvedTier:
    """Exact binding for one tier."""

    tier: str
    provider: str
    model: str
    adapter: str
    price: dict[str, float]
    pricing_version: str


_ADAPTERS = {"openai": "OpenAIAdapter", "anthropic": "AnthropicAdapter", "google": "GoogleAdapter"}


def resolve_tier(tier: str, cfg: dict[str, Any], approved_tiers: dict[str, bool]) -> ResolvedTier:
    """Resolve tier -> (provider, model, adapter, pricing); reject ambiguity."""
    if not approved_tiers.get(tier, False):
        raise ResolutionError(f"tier {tier} not approved")
    entry = (cfg.get("tiers", {}) or {}).get(tier, {}) or {}
    provider, model = entry.get("provider"), entry.get("model")
    if not provider or not model:
        raise ResolutionError(f"tier {tier} has no provider/model mapping")
    require_available(provider, model)
    adapter = _ADAPTERS.get(provider)
    if adapter is None:
        raise ResolutionError(f"no adapter for provider {provider}")
    pricing = cfg.get("pricing", {}) or {}
    version = pricing.get("version")
    if not version:
        raise ResolutionError("pricing version missing")
    try:
        price = resolve(
            provider, model, version, {k: v for k, v in pricing.items() if k != "version"}
        )
    except UnknownPricingError as e:
        raise ResolutionError(str(e)) from e
    return ResolvedTier(
        tier=tier,
        provider=provider,
        model=model,
        adapter=adapter,
        price=price,
        pricing_version=version,
    )


def check_judge_separation(
    workers: dict[str, tuple[str, str]], judge: tuple[str, str], allow_same: bool = False
) -> None:
    """Forbid worker-model-as-judge unless explicitly configured."""
    if not allow_same and judge in set(workers.values()):
        raise ValueError(f"judge {judge} collides with a worker model identity")

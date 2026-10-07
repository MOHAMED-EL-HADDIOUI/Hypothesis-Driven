"""Agent base types."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class MarketView:
    """Local market info (never rival bids)."""

    skill_prices: dict[str, float] = field(default_factory=dict)
    resource_prices: dict[str, float] = field(default_factory=dict)
    balance: Decimal = Decimal("0")
    queue_len: int = 0


class LLMClient(Protocol):
    """Provider-agnostic LLM with spend caps."""

    async def complete(self, prompt: str) -> str: ...

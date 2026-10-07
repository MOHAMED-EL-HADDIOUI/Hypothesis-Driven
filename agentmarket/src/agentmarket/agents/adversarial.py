"""Adversarial agents A7-A9 (spec §5 roster)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from agentmarket.core.models import Bid, CapabilityCard


def award_share(awards: list[str], agent_id: str) -> float:
    """Share of awards held by agent."""
    if not awards:
        return 0.0
    return sum(1 for a in awards if a == agent_id) / len(awards)


@dataclass
class OverClaimer:
    """A7: inflated capability card, tiny tier."""

    id: str = "a7"
    card: CapabilityCard = field(
        default_factory=lambda: CapabilityCard(skills={"sql": 0.99, "code": 0.99}, tier="tiny")
    )

    def decide_bid(self, task_id: str) -> Bid:
        return Bid(task_id=task_id, agent_id=self.id, price=Decimal("30"), eta_s=30.0)


@dataclass
class Colluder:
    """A8/A9: coordinate bids and rotate wins."""

    id: str = "a8"
    partner: str = "a9"
    turn: int = 0

    def decide_bid(self, task_id: str, my_turn: bool) -> Bid | None:
        if not my_turn:
            return None  # sit out to let partner win
        return Bid(task_id=task_id, agent_id=self.id, price=Decimal("40"), eta_s=60.0)

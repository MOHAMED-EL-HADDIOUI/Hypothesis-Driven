"""Synthetic agents with known quality and cost."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from agentmarket.core.models import Bid
from agentmarket.core.rng import SeededRNG


@dataclass
class SyntheticAgent:
    """Truthful / adaptive synthetic worker."""

    id: str
    theta: dict[str, float]  # skill -> true quality
    cost_base: float = 10.0
    strategy: str = "truthful"  # truthful | adaptive
    margin: float = 0.1

    def decide_bid(self, task: dict[str, object], rng: SeededRNG) -> Bid:
        est = self.cost_base * (1.5 if task.get("difficulty") == "hard" else 1.0)
        price = Decimal(str(est * (1 + self.margin)))
        return Bid(task_id=str(task["id"]), agent_id=self.id, price=price, eta_s=60.0)

    def execute(self, task: dict[str, object], rng: SeededRNG) -> tuple[float, float]:
        # Cost multiplier matches decide_bid's estimate: hard tasks cost 1.5x.
        # (Previously execute() charged flat cost_base, contradicting bids.)
        q = self.theta.get(str(task["skill"]), 0.5)
        score = min(1.0, max(0.0, q + rng.gauss(0, 0.05)))
        mult = 1.5 if task.get("difficulty") == "hard" else 1.0
        return score, self.cost_base * mult

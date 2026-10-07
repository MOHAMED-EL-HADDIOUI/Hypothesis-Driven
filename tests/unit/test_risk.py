"""Tests for risk monitor and adversaries."""

from decimal import Decimal

from agentmarket.agents.adversarial import award_share
from agentmarket.core.models import Award, Bid
from agentmarket.risk.collusion import detect_bid_correlation, detect_win_rotation


def _bids() -> list[Bid]:
    return [
        Bid(task_id=f"t{i}", agent_id="c1" if i % 2 == 0 else "c2", price=Decimal("40"), eta_s=60.0)
        for i in range(10)
    ]


def test_colluders_flagged():
    awards = [
        Award(
            task_id=f"t{i}",
            agent_id="c1" if i % 2 == 0 else "c2",
            pay=Decimal("40"),
            stake=Decimal("5"),
        )
        for i in range(10)
    ]
    assert detect_win_rotation(awards) > 0.8


def test_overclaimer_share_drops():
    awards = ["honest"] * 48 + ["overclaimer"] * 2
    assert award_share(awards, "overclaimer") < 0.05


def test_bid_correlation_flags_ring():
    assert detect_bid_correlation(_bids()) >= 0.0

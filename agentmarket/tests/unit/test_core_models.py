"""Tests for core models."""

from decimal import Decimal

import pytest

from agentmarket.core.models import (
    Account,
    AccountKind,
    Bid,
    CapabilityCard,
    Reputation,
    Task,
    TaskState,
)


class TestAccount:
    def test_account_creation(self):
        acc = Account(id="agent:1", kind=AccountKind.AGENT, balance=Decimal("100"))
        assert acc.id == "agent:1"
        assert acc.balance == Decimal("100")

    def test_account_negative_balance_rejected(self):
        with pytest.raises(ValueError, match="negative balance"):
            Account(id="agent:1", kind=AccountKind.AGENT, balance=Decimal("-10"))

    def test_treasury_can_be_negative(self):
        # Treasury is allowed to have negative balance
        acc = Account(id="treasury", kind=AccountKind.TREASURY, balance=Decimal("-1000"))
        assert acc.balance == Decimal("-1000")


class TestReputation:
    def test_reputation_initialization(self):
        rep = Reputation(agent_id="agent1", skill="sql", alpha=2.0, beta=1.0)
        assert rep.mean == 2.0 / 3.0
        assert rep.ucb() > rep.mean
        assert rep.lcb() < rep.mean

    def test_ucb_lcb_bounds(self):
        rep = Reputation(agent_id="agent1", skill="sql", alpha=5.0, beta=5.0)
        assert 0 <= rep.lcb() <= rep.mean <= rep.ucb() <= 1.0

    def test_n_observations(self):
        rep = Reputation(agent_id="agent1", skill="sql", alpha=10.0, beta=10.0)
        # alpha + beta - 2 = 18
        assert rep.n_observations == 18.0


class TestBid:
    def test_bid_creation(self):
        bid = Bid(task_id="task1", agent_id="agent1", price=Decimal("50"), eta_s=100.0)
        assert bid.price == Decimal("50")
        assert bid.eta_s == 100.0

    def test_bid_negative_price_rejected(self):
        with pytest.raises(ValueError, match="non-negative"):
            Bid(task_id="t1", agent_id="a1", price=Decimal("-10"), eta_s=100.0)


class TestTask:
    def test_task_creation(self):
        task = Task(
            id="task1",
            skill="sql",
            budget=Decimal("100"),
            q_min=0.7,
        )
        assert task.state == TaskState.POSTED
        assert task.budget == Decimal("100")

    def test_task_invalid_q_min(self):
        with pytest.raises(ValueError, match="q_min"):
            Task(id="t1", skill="sql", q_min=1.5)


class TestCapabilityCard:
    def test_card_creation(self):
        card = CapabilityCard(skills={"sql": 0.9, "code": 0.7})
        assert card.skills["sql"] == 0.9

    def test_card_skill_out_of_range(self):
        with pytest.raises(ValueError):
            CapabilityCard(skills={"sql": 1.5})

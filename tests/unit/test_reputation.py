"""Tests for reputation system."""

import pytest

from agentmarket.core.models import CapabilityCard, Reputation
from agentmarket.reputation.reputation import (
    ReputationEngine,
    ReputationStore,
    initialize_from_card,
    update_reputation,
)


class TestReputationUpdate:
    def test_update_increases_alpha(self):
        rep = Reputation(agent_id="a1", skill="sql", alpha=2.0, beta=1.0)
        new_rep = update_reputation(rep, 0.8, gamma=0.98)

        # alpha' = 0.98 * 2.0 + 0.8 = 1.96 + 0.8 = 2.76
        assert new_rep.alpha == pytest.approx(2.76, 0.01)
        # beta' = 0.98 * 1.0 + 0.2 = 0.98 + 0.2 = 1.18
        assert new_rep.beta == pytest.approx(1.18, 0.01)

    def test_update_increases_beta_for_low_score(self):
        rep = Reputation(agent_id="a1", skill="sql", alpha=2.0, beta=1.0)
        new_rep = update_reputation(rep, 0.2, gamma=0.98)

        # Low score should grow beta more than alpha (prior was skewed high)
        assert (new_rep.beta - rep.beta) > (new_rep.alpha - rep.alpha)

    def test_ucb_greater_than_mean(self):
        rep = Reputation(agent_id="a1", skill="sql", alpha=2.0, beta=2.0)
        assert rep.ucb() > rep.mean

    def test_lcb_less_than_mean(self):
        rep = Reputation(agent_id="a1", skill="sql", alpha=2.0, beta=2.0)
        assert rep.lcb() < rep.mean

    def test_uncertainty_decreases_with_evidence(self):
        # With more observations, uncertainty should decrease
        rep1 = Reputation(agent_id="a1", skill="sql", alpha=2.0, beta=2.0)

        # Add 10 more observations with score 0.8
        rep2 = rep1
        for _ in range(10):
            rep2 = update_reputation(rep2, 0.8, gamma=1.0)  # No decay for this test

        ucb1 = rep1.ucb()
        ucb2 = rep2.ucb()
        lcb1 = rep1.lcb()
        lcb2 = rep2.lcb()

        # Range should shrink
        assert (ucb2 - lcb2) < (ucb1 - lcb1)


class TestReputationEngine:
    def test_initialize_from_card(self):
        engine = ReputationEngine(prior_strength_k=4.0)
        card = CapabilityCard(skills={"sql": 0.9}, tier="small")

        rep = engine.initialize_from_card("agent1", "sql", card)

        # alpha = 4 * 0.9 = 3.6, beta = 4 * 0.1 = 0.4
        assert rep.alpha == pytest.approx(3.6, 0.01)
        assert rep.beta == pytest.approx(0.4, 0.01)

    def test_initialize_unknown_skill(self):
        card = CapabilityCard(skills={"code": 0.7})
        rep = initialize_from_card("agent1", "sql", card, prior_strength_k=4.0)

        # Unknown skill gets 0.5 prior
        assert rep.alpha == pytest.approx(2.0, 0.01)  # 4 * 0.5
        assert rep.beta == pytest.approx(2.0, 0.01)  # 4 * 0.5


class TestReputationStore:
    def test_get_or_create(self):
        store = ReputationStore()
        rep = store.get_or_default("agent1", "sql")

        assert rep is not None
        assert rep.agent_id == "agent1"
        assert rep.skill == "sql"

    def test_update_stores_reputation(self):
        store = ReputationStore()
        rep = store.update("agent1", "sql", 0.8)

        assert rep.mean > 0.5  # Should have moved up

        retrieved = store.get("agent1", "sql")
        assert retrieved is not None
        assert retrieved.mean == rep.mean

    def test_quality_estimate_with_ucb(self):
        store = ReputationStore()

        # Update with some scores
        store.update("agent1", "sql", 0.8)
        store.update("agent1", "sql", 0.9)

        mean_q = store.get_quality("agent1", "sql", use_ucb=False)
        ucb_q = store.get_quality("agent1", "sql", use_ucb=True)

        assert ucb_q > mean_q

    def test_cold_start_returns_default(self):
        store = ReputationStore()

        # Unknown agent returns optimistic cold-start value
        q = store.get_quality("unknown", "sql", use_ucb=True)
        assert q == 0.7

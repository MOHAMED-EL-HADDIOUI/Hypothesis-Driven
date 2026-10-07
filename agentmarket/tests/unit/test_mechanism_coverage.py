"""Coverage-focused unit tests for mechanism edge cases (spec §15 coverage ≥90%).

Targets the branches not reached by the primary unit tests: supply == 0,
oscillation-guard reset, ledger error paths, demurrage rounding, transfer
service edge cases, and reputation store lookups.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from agentmarket.core.models import CapabilityCard, Reputation
from agentmarket.ledger.ledger import Ledger, LedgerError
from agentmarket.ledger.transfers import TransferService
from agentmarket.market.pricing import (
    PricingController,
    check_stability,
    step_size_sweep,
    update_skill_price,
)
from agentmarket.reputation.reputation import (
    ReputationEngine,
    ReputationStore,
    q_bounds,
)

TS = datetime(2026, 1, 1, tzinfo=UTC)


class TestPricingEdges:
    def test_zero_supply_uses_demand_as_excess(self) -> None:
        controller = PricingController(eta=0.15, ema=0.7)
        price = controller.update_skill_price(1.0, demand=5.0, supply=0.0, skill="s")
        assert price > 1.0

    def test_pure_zero_supply(self) -> None:
        price = update_skill_price(1.0, demand=3.0, supply=0.0)
        assert price > 1.0

    def test_reset_oscillation_guard_all_and_specific(self) -> None:
        controller = PricingController()
        controller.update_skill_price(1.0, demand=10.0, supply=1.0, skill="s")
        controller.reset_oscillation_guard("s")
        assert "s" not in controller._excess_history
        controller.update_skill_price(1.0, demand=10.0, supply=1.0, skill="s2")
        controller.reset_oscillation_guard()
        assert controller._excess_history == {}

    def test_check_stability_defaults(self) -> None:
        metrics = check_stability(update_skill_price, initial_price=1.0)
        assert "cv" in metrics and "oscillation_count" in metrics

    def test_step_size_sweep_defaults(self) -> None:
        results = step_size_sweep()
        assert len(results) > 0
        assert all("stable" in r for r in results)


class TestLedgerEdges:
    def test_get_account_unknown_returns_none(self) -> None:
        assert Ledger(total_supply=Decimal("1000")).get_account("ghost") is None

    def test_transfer_rejects_non_positive(self) -> None:
        ledger = Ledger(total_supply=Decimal("1000"))
        with pytest.raises(LedgerError):
            ledger.transfer("a", "b", Decimal("0"), "x", TS)

    def test_transfer_rejects_same_account(self) -> None:
        ledger = Ledger(total_supply=Decimal("1000"))
        with pytest.raises(LedgerError):
            ledger.transfer("a", "a", Decimal("1"), "x", TS)

    def test_release_escrow_mismatch_raises(self) -> None:
        ledger = Ledger(total_supply=Decimal("1000"))
        ledger = ledger.grant("p", Decimal("100"), TS)
        ledger = ledger.create_escrow("t", "p", Decimal("100"), TS)
        with pytest.raises(LedgerError):
            ledger.release_escrow("t", "a", Decimal("30"), Decimal("30"), TS)

    def test_slash_without_stake_raises(self) -> None:
        ledger = Ledger(total_supply=Decimal("1000"))
        with pytest.raises(LedgerError):
            ledger.slash_stake("t", TS)

    def test_return_without_stake_raises(self) -> None:
        ledger = Ledger(total_supply=Decimal("1000"))
        with pytest.raises(LedgerError):
            ledger.return_stake("t", "a", TS)

    def test_demurrage_tiny_tax_rounds_to_zero(self) -> None:
        ledger = Ledger(total_supply=Decimal("1000000"))
        ledger = ledger.grant("a", Decimal("5001"), TS)
        new, tax = ledger.apply_demurrage("a", Decimal("0.0000001"), Decimal("5000"), TS)
        assert tax == Decimal("0")
        assert new is ledger

    def test_account_kind_detection_and_summary(self) -> None:
        ledger = Ledger(total_supply=Decimal("10000"))
        ledger = ledger.grant("poster1", Decimal("100"), TS)
        ledger = ledger.create_escrow("t", "poster1", Decimal("50"), TS)
        ledger = ledger.grant("agent1", Decimal("100"), TS)
        ledger = ledger.stake("t", "agent1", Decimal("10"), TS)
        assert ledger.get_account("poster1").kind.value == "agent"
        assert ledger.get_account("escrow:t").kind.value == "escrow"
        assert ledger.get_account("stake:t").kind.value == "stake"
        summary = ledger.summary()
        assert summary["treasury"] + summary["agent"] + summary["escrow"] + summary[
            "stake"
        ] == Decimal("10000")


class TestTransferServiceEdges:
    def test_payment_factor_below_min(self) -> None:
        svc = TransferService()
        assert svc.calculate_payment_factor(0.5, 0.7, 0.9) == 0.0

    def test_payment_factor_q_target_equals_min(self) -> None:
        svc = TransferService()
        assert svc.calculate_payment_factor(0.7, 0.7, 0.7) == 1.0

    def test_bootstrap_agent(self) -> None:
        ledger = Ledger(total_supply=Decimal("10000"))
        ledger = TransferService().bootstrap_agent(ledger, "a", Decimal("1000"), TS)
        assert ledger.get_balance("a") == Decimal("1000")

    def test_apply_epoch_demurrage(self) -> None:
        ledger = Ledger(total_supply=Decimal("100000"))
        ledger = ledger.grant("a", Decimal("10000"), TS)
        ledger = ledger.grant("b", Decimal("1000"), TS)
        svc = TransferService()
        new, total_tax = svc.apply_epoch_demurrage(
            ledger, ["a", "b"], Decimal("0.01"), Decimal("5000"), TS
        )
        assert total_tax == Decimal("50")
        assert new.get_balance("a") == Decimal("9950")


class TestReputationEdges:
    def test_quality_estimate_lcb_and_uncertainty(self) -> None:
        engine = ReputationEngine()
        rep = Reputation(agent_id="a", skill="sql", alpha=8.0, beta=2.0)
        assert engine.get_quality_estimate(rep, use_lcb=True) < rep.mean
        assert engine.get_uncertainty(rep) >= 0

    def test_q_bounds(self) -> None:
        rep = Reputation(agent_id="a", skill="sql", alpha=8.0, beta=2.0)
        lcb, ucb = q_bounds(rep)
        assert 0 <= lcb <= rep.mean <= ucb <= 1

    def test_store_initializes_from_card(self) -> None:
        store = ReputationStore()
        card = CapabilityCard(skills={"sql": 0.9}, tier="small")
        rep = store.get_or_default("a", "sql", card=card, ts=TS)
        assert rep.alpha > rep.beta

    def test_store_all_lookups(self) -> None:
        store = ReputationStore()
        store.update("a", "sql", 0.8, TS)
        store.update("b", "code", 0.6, TS)
        assert set(store.get_all_for_agent("a")) == {"sql"}
        assert set(store.get_all_for_skill("sql")) == {"a"}

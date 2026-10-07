"""Tests for ledger functionality."""

from datetime import datetime
from decimal import Decimal

import pytest

from agentmarket.ledger.ledger import InsufficientFundsError, Ledger


class TestLedger:
    def test_ledger_initialization(self):
        ledger = Ledger(total_supply=Decimal("1000000"))
        assert ledger.total_supply == Decimal("1000000")
        assert ledger.get_balance("treasury") == Decimal("1000000")

    def test_transfer(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ts = datetime.now()

        new_ledger = ledger.grant("agent1", Decimal("100"), ts)

        assert new_ledger.get_balance("agent1") == Decimal("100")
        assert new_ledger.get_balance("treasury") == Decimal("900")

    def test_insufficient_funds(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ledger = ledger.grant("agent1", Decimal("100"), datetime.now())

        with pytest.raises(InsufficientFundsError):
            ledger.transfer("agent1", "agent2", Decimal("200"), "test", datetime.now())

    def test_escrow_creation(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ts = datetime.now()

        # Bootstrap poster
        ledger = ledger.grant("poster1", Decimal("500"), ts)

        # Create escrow
        ledger = ledger.create_escrow("task1", "poster1", Decimal("100"), ts)

        assert ledger.get_escrow_balance("task1") == Decimal("100")
        assert ledger.get_balance("poster1") == Decimal("400")

    def test_escrow_release(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ts = datetime.now()

        ledger = ledger.grant("poster1", Decimal("500"), ts)
        ledger = ledger.grant("agent1", Decimal("100"), ts)
        ledger = ledger.create_escrow("task1", "poster1", Decimal("100"), ts)

        # Release: 80 to agent, 20 to poster
        ledger = ledger.release_escrow("task1", "agent1", Decimal("80"), Decimal("20"), ts)

        assert ledger.get_balance("agent1") == Decimal("180")
        assert ledger.get_escrow_balance("task1") == Decimal("0")

    def test_stake_and_slash(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ts = datetime.now()

        ledger = ledger.grant("agent1", Decimal("100"), ts)
        ledger = ledger.stake("task1", "agent1", Decimal("15"), ts)

        assert ledger.get_stake_balance("task1") == Decimal("15")
        assert ledger.get_balance("agent1") == Decimal("85")

        # Slash stake
        ledger = ledger.slash_stake("task1", ts)

        assert ledger.get_stake_balance("task1") == Decimal("0")
        assert ledger.get_balance("treasury") == Decimal("915")  # 1000 - 100 (grant) + 15 (slash)

    def test_demurrage(self):
        ledger = Ledger(total_supply=Decimal("10000"))
        ts = datetime.now()

        ledger = ledger.grant("agent1", Decimal("10000"), ts)

        new_ledger, tax = ledger.apply_demurrage("agent1", Decimal("0.01"), Decimal("5000"), ts)

        # Taxable = 10000 - 5000 = 5000, tax = 1% = 50
        assert tax == Decimal("50")
        assert new_ledger.get_balance("agent1") == Decimal("9950")

    def test_idempotency(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ts = datetime.now()

        # First transfer
        ledger1 = ledger.grant("agent1", Decimal("100"), ts, idem_key="grant_1")

        # Second transfer with same key - should be no-op
        ledger2 = ledger1.grant("agent1", Decimal("100"), ts, idem_key="grant_1")

        assert ledger1.get_balance("agent1") == ledger2.get_balance("agent1")
        assert len(ledger2.entries) == len(ledger1.entries)

    def test_conservation_invariant(self):
        ledger = Ledger(total_supply=Decimal("10000"))
        ts = datetime.now()

        # Multiple operations
        ledger = ledger.grant("agent1", Decimal("100"), ts)
        ledger = ledger.grant("agent2", Decimal("200"), ts)
        ledger = ledger.create_escrow("task1", "agent1", Decimal("50"), ts)

        # Check conservation
        total = sum(acc.balance for acc in ledger.accounts.values())
        assert total == Decimal("10000")

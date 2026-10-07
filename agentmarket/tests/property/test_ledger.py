"""Hypothesis property tests for ledger invariants (spec §15 step 3).

Invariants under test:
    - Conservation: sum of all balances == total supply after any valid sequence.
    - Non-negativity: no non-treasury account ever goes negative.
    - Idempotency: replaying the same idem_key does not change state.
    - Escrow drains to zero after a matching release.
"""

from __future__ import annotations

from contextlib import suppress
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentmarket.core.models import AccountKind
from agentmarket.ledger.ledger import Ledger, LedgerError

pytestmark = pytest.mark.property

TS = datetime(2026, 1, 1, tzinfo=UTC)
PARTIES = ("a", "b", "p", "t")  # t = treasury (may go negative)


def _conservation_holds(ledger: Ledger) -> bool:
    return sum(acc.balance for acc in ledger.accounts.values()) == ledger.total_supply


def _non_negative(ledger: Ledger) -> bool:
    return all(
        acc.balance >= 0 for acc in ledger.accounts.values() if acc.kind != AccountKind.TREASURY
    )


@given(
    st.lists(
        st.tuples(
            st.sampled_from(PARTIES),
            st.sampled_from(PARTIES),
            st.decimals(min_value=1, max_value=100_000, places=2),
        ),
        min_size=1,
        max_size=100,
    )
)
def test_random_transfer_sequences_conserve(pairs: list[tuple[str, str, Decimal]]) -> None:
    ledger = Ledger(total_supply=Decimal("1000000"))
    for party in ("a", "b", "p"):
        ledger = ledger.grant(party, Decimal("100000"), TS)
    for src, dst, amount in pairs:
        if src == dst:
            continue
        with suppress(LedgerError):
            ledger = ledger.transfer(src, dst, amount, "test", TS)
    assert _conservation_holds(ledger)
    assert _non_negative(ledger)


@given(
    st.lists(
        st.sampled_from(["escrow", "stake", "slash", "return", "demurrage"]),
        min_size=1,
        max_size=60,
    )
)
def test_mechanism_sequences_conserve(ops: list[str]) -> None:
    ledger = Ledger(total_supply=Decimal("1000000"))
    ledger = ledger.grant("p", Decimal("100000"), TS)
    ledger = ledger.grant("a", Decimal("100000"), TS)
    for i, op in enumerate(ops):
        try:
            if op == "escrow":
                ledger = ledger.create_escrow(f"t{i}", "p", Decimal("100"), TS)
            elif op == "stake":
                ledger = ledger.stake(f"t{i}", "a", Decimal("10"), TS)
            elif op == "slash":
                ledger = ledger.slash_stake(f"t{i}", TS)
            elif op == "return":
                ledger = ledger.return_stake(f"t{i}", "a", TS)
            else:
                ledger, _ = ledger.apply_demurrage("a", Decimal("0.01"), Decimal("5000"), TS)
        except LedgerError:
            pass
    assert _conservation_holds(ledger)
    assert _non_negative(ledger)


@given(st.integers(min_value=1, max_value=50))
def test_escrow_release_drains_escrow(n: int) -> None:
    ledger = Ledger(total_supply=Decimal("1000000"))
    ledger = ledger.grant("p", Decimal("100000"), TS)
    ledger = ledger.grant("a", Decimal("100000"), TS)
    amount = Decimal(n) * Decimal("10")
    ledger = ledger.create_escrow("t", "p", amount, TS)
    pay = amount // 2
    ledger = ledger.release_escrow("t", "a", pay, amount - pay, TS)
    assert ledger.get_escrow_balance("t") == Decimal("0")
    assert _conservation_holds(ledger)


def test_idempotency_replay_is_noop() -> None:
    ledger = Ledger(total_supply=Decimal("1000000"))
    ledger = ledger.grant("a", Decimal("1000"), TS, idem_key="grant_a")
    before = ledger.get_balance("a")
    ledger2 = ledger.grant("a", Decimal("1000"), TS, idem_key="grant_a")
    assert ledger2.get_balance("a") == before
    assert len(ledger2.entries) == len(ledger.entries)

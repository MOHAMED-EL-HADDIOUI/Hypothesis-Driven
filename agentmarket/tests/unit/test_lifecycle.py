"""Tests for market lifecycle + escrow refund fix."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

from agentmarket.core.models import Bid, Task
from agentmarket.ledger.ledger import Ledger
from agentmarket.market.lifecycle import MarketLifecycle


def _ts() -> datetime:
    return datetime.now(UTC)


class TestEscrowRefund:
    def test_release_refunds_poster_not_treasury(self):
        ledger = Ledger(total_supply=Decimal("1000"))
        ts = _ts()
        ledger = ledger.grant("poster1", Decimal("500"), ts)
        ledger = ledger.grant("agent1", Decimal("100"), ts)
        ledger = ledger.create_escrow("task1", "poster1", Decimal("100"), ts)
        ledger = ledger.release_escrow(
            task_id="task1",
            agent_id="agent1",
            poster_id="poster1",
            pay_amount=Decimal("80"),
            refund_amount=Decimal("20"),
            ts=ts,
        )
        assert ledger.get_balance("agent1") == Decimal("180")
        assert ledger.get_balance("poster1") == Decimal("420")
        assert ledger.get_escrow_balance("task1") == Decimal("0")


class TestLifecycle:
    def test_full_lifecycle_settles(self):
        lc = MarketLifecycle(total_supply=Decimal("1000000"))
        ts = _ts()
        lc.ledger = lc.ledger.grant("poster1", Decimal("1000"), ts)
        lc.ledger = lc.ledger.grant("agent1", Decimal("1000"), ts)
        task = Task(id="t1", skill="sql", budget=Decimal("100"), q_min=0.7, poster_id="poster1")

        asyncio.run(lc.post_task(task))
        asyncio.run(lc.open_auction("t1"))
        asyncio.run(
            lc.submit_bid(Bid(task_id="t1", agent_id="agent1", price=Decimal("40"), eta_s=60.0))
        )
        lc.reputation.get_or_default("agent1", "sql")
        lc.reputation.update("agent1", "sql", 0.9, ts)
        award = asyncio.run(lc.clear_auction("t1", seed=1))
        assert award is not None
        asyncio.run(lc.submit_result("t1", {"ok": True}))
        asyncio.run(lc.evaluate_and_settle("t1", 0.9))
        assert lc.tasks["t1"].state.value == "settled"
        assert lc.ledger.get_escrow_balance("t1") == Decimal("0")

    def test_failure_reauction_keeps_escrow(self):
        lc = MarketLifecycle(total_supply=Decimal("1000000"))
        ts = _ts()
        lc.ledger = lc.ledger.grant("poster1", Decimal("1000"), ts)
        lc.ledger = lc.ledger.grant("agent1", Decimal("1000"), ts)
        task = Task(id="t2", skill="sql", budget=Decimal("100"), q_min=0.7, poster_id="poster1")

        asyncio.run(lc.post_task(task))
        asyncio.run(lc.open_auction("t2"))
        asyncio.run(
            lc.submit_bid(Bid(task_id="t2", agent_id="agent1", price=Decimal("40"), eta_s=60.0))
        )
        lc.reputation.get_or_default("agent1", "sql")
        lc.reputation.update("agent1", "sql", 0.9, ts)
        asyncio.run(lc.clear_auction("t2", seed=1))
        asyncio.run(lc.submit_result("t2", {"ok": False}))
        asyncio.run(lc.evaluate_and_settle("t2", 0.2))
        assert lc.tasks["t2"].state.value == "failed"
        assert lc.ledger.get_escrow_balance("t2") == Decimal("100")

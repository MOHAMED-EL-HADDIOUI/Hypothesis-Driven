"""Tests for fast-path, churn (S4), epoch monetary policy."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

from agentmarket.core.models import Bid, Task
from agentmarket.market.lifecycle import MarketLifecycle


def _ts() -> datetime:
    return datetime.now(UTC)


def _lc() -> MarketLifecycle:
    lc = MarketLifecycle(total_supply=Decimal("1000000"))
    ts = _ts()
    lc.ledger = lc.ledger.grant("poster1", Decimal("10000"), ts)
    lc.ledger = lc.ledger.grant("agent1", Decimal("1000"), ts)
    lc.ledger = lc.ledger.grant("agent2", Decimal("1000"), ts)
    return lc


def test_fast_path_awards_at_posted_price():
    lc = _lc()
    task = Task(id="f1", skill="sql", budget=Decimal("100"), q_min=0.5, poster_id="poster1")
    asyncio.run(lc.post_task(task))
    award = asyncio.run(lc.fast_path_award("f1", "agent1", Decimal("25")))
    assert award.agent_id == "agent1"
    assert award.pay == Decimal("25")
    assert lc.tasks["f1"].state.value == "executing"


def test_freeze_and_register_churn():
    lc = _lc()
    lc.register_agent("newbie", {"sql": 0.8}, tier="small")
    assert lc.reputation.get_or_default("newbie", "sql").mean == 0.8
    lc.freeze_agent("agent1")
    assert lc.agent_status["agent1"] == "frozen"


def test_epoch_applies_demurrage_refill_cap():
    lc = _lc()
    ts = _ts()
    lc.ledger = lc.ledger.grant("whale", Decimal("20000"), ts)
    lc.apply_epoch(agent_ids=["whale", "agent1"], poster_ids=["poster1"], ts=ts)
    assert lc.ledger.get_balance("whale") <= Decimal("20000")
    assert lc.ledger.get_balance("poster1") > Decimal("10000")
    # conservation holds
    total = sum(a.balance for a in lc.ledger.accounts.values())
    assert total == Decimal("1000000")


def test_reauction_bump_and_limit():
    lc = _lc()
    task = Task(id="r1", skill="sql", budget=Decimal("100"), q_min=0.99, poster_id="poster1")
    asyncio.run(lc.post_task(task))
    asyncio.run(lc.open_auction("r1"))
    asyncio.run(
        lc.submit_bid(Bid(task_id="r1", agent_id="agent1", price=Decimal("40"), eta_s=60.0))
    )
    award = asyncio.run(lc.clear_auction("r1", seed=1))
    assert award is None  # q_min 0.99 unmet by UCB prior
    asyncio.run(lc.repost_with_bump("r1", bump=0.10))
    assert lc.tasks["r1"].budget == Decimal("110")

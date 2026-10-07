"""Replay tests: state is rebuildable from the append-only event log (spec §9)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from agentmarket.core.events import EventType
from agentmarket.core.models import Bid, Task
from agentmarket.market.lifecycle import MarketLifecycle

pytestmark = pytest.mark.replay


def _settled_lifecycle() -> MarketLifecycle:
    lc = MarketLifecycle(total_supply=Decimal("1000000"))
    ts = datetime.now(UTC)
    lc.ledger = lc.ledger.grant("poster", Decimal("1000"), ts)
    lc.ledger = lc.ledger.grant("agent1", Decimal("1000"), ts)
    task = Task(id="t1", skill="sql", budget=Decimal("100"), q_min=0.7, poster_id="poster")
    asyncio.run(lc.post_task(task))
    asyncio.run(lc.open_auction("t1"))
    asyncio.run(
        lc.submit_bid(Bid(task_id="t1", agent_id="agent1", price=Decimal("40"), eta_s=60.0))
    )
    lc.reputation.update("agent1", "sql", 0.9, ts)
    asyncio.run(lc.clear_auction("t1", seed=1))
    asyncio.run(lc.submit_result("t1", {"ok": True}))
    asyncio.run(lc.evaluate_and_settle("t1", 0.9))
    return lc


def test_full_lifecycle_emits_ordered_events() -> None:
    lc = _settled_lifecycle()
    events = lc.log.replay()
    seqs = [e.seq for e in events]
    assert seqs == sorted(seqs)
    types = {e.type for e in events}
    for expected in (
        EventType.TASK_POSTED,
        EventType.AUCTION_OPENED,
        EventType.BID_SUBMITTED,
        EventType.TASK_AWARDED,
        EventType.RESULT_SUBMITTED,
        EventType.PAYMENT_SETTLED,
    ):
        assert expected in types


def test_task_state_rebuildable_from_log() -> None:
    lc = _settled_lifecycle()
    state_from_log: dict[str, str] = {}
    for e in lc.log.replay():
        tid = e.payload.get("task_id")
        if not isinstance(tid, str):
            continue
        if e.type == EventType.TASK_POSTED:
            state_from_log[tid] = "posted"
        elif e.type == EventType.TASK_AWARDED:
            state_from_log[tid] = "executing"
        elif e.type == EventType.PAYMENT_SETTLED:
            state_from_log[tid] = "settled"
    assert state_from_log == {"t1": "settled"}
    assert lc.tasks["t1"].state.value == "settled"

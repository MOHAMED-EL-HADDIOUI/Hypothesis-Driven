"""Tests for deterministic replay reconstruction (SQLite file)."""

from decimal import Decimal

import pytest

from agentmarket.core.models import Bid, Task
from agentmarket.market.lifecycle import MarketLifecycle
from agentmarket.store.db import Database
from agentmarket.store.events import attach_sink
from agentmarket.store.replay import persist_log, rebuild, verify_consistency

pytestmark = pytest.mark.asyncio


async def _run_lifecycle():
    lc = MarketLifecycle(total_supply=Decimal("1000000"))
    lc.fund_poster("poster1", Decimal("1000"))
    lc.register_agent("agent1", {"sql": 0.9}, tier="small")
    lc.register_agent("agent2", {"sql": 0.5}, tier="small")
    task = Task(id="t1", skill="sql", budget=Decimal("100"), q_min=0.5, poster_id="poster1")
    await lc.post_task(task)
    await lc.open_auction("t1")
    await lc.submit_bid(Bid(task_id="t1", agent_id="agent1", price=Decimal("40"), eta_s=60.0))
    await lc.submit_bid(Bid(task_id="t1", agent_id="agent2", price=Decimal("30"), eta_s=90.0))
    award = await lc.clear_auction("t1", seed=1)
    assert award is not None
    await lc.submit_result("t1", {"rows": [[1]]})
    await lc.evaluate_and_settle("t1", 0.9)
    return lc


async def test_rebuild_matches_live_state(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{tmp_path}/r.db")
    await db.init()
    lc = await _run_lifecycle()
    sink = attach_sink(lc.log, db)
    # Re-emit the in-memory log through the sink (same order, same content).
    await persist_log(db, lc.log)
    sink.close()
    rebuilt = await rebuild(db, lc.run_id)
    diffs = verify_consistency(lc, rebuilt)
    assert diffs == [], diffs
    await db.close()


async def test_rebuild_is_idempotent(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{tmp_path}/r.db")
    await db.init()
    lc = await _run_lifecycle()
    await persist_log(db, lc.log)
    first = await rebuild(db, lc.run_id)
    second = await rebuild(db, lc.run_id)
    assert verify_consistency(first, second) == []
    await db.close()

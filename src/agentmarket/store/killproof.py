"""Kill-proof helper: run one phase per OS process.

Phase 1 writes a full lifecycle through the durable sink, then EXITS
(simulating a crash: interpreter shutdown, connections dropped).
Phase 2 starts cold, replays, and compares against phase-1 expectations
written to a sidecar file. No shared memory between phases by construction.
"""

from __future__ import annotations

import asyncio
import json
import sys
from decimal import Decimal
from pathlib import Path

from agentmarket.core.models import Bid, Task
from agentmarket.market.lifecycle import MarketLifecycle
from agentmarket.store.db import Database
from agentmarket.store.events import attach_sink
from agentmarket.store.replay import rebuild, verify_stream


async def _phase1(db_url: str, sidecar: Path) -> None:
    db = Database(db_url)
    await db.init()
    lc = MarketLifecycle(total_supply=Decimal("1000000"))
    sink = attach_sink(lc.log, db)
    lc.fund_poster("poster1", Decimal("1000"))
    lc.register_agent("agent1", {"sql": 0.9}, tier="small")
    task = Task(id="t1", skill="sql", budget=Decimal("100"), q_min=0.5, poster_id="poster1")
    await lc.post_task(task)
    await lc.open_auction("t1")
    await lc.submit_bid(Bid(task_id="t1", agent_id="agent1", price=Decimal("40"), eta_s=60.0))
    award = await lc.clear_auction("t1", seed=1)
    assert award is not None
    await lc.submit_result("t1", {"rows": [[1]]})
    await lc.evaluate_and_settle("t1", 0.9)
    expected = {
        "states": {tid: t.state.value for tid, t in lc.tasks.items()},
        "balances": {k: str(v.balance) for k, v in lc.ledger.accounts.items()},
        "award": {"agent": award.agent_id, "pay": str(award.pay)},
        "run_id": lc.run_id,
    }
    sidecar.write_text(json.dumps(expected, indent=1))
    sink.close()
    await db.close()


async def _phase2(db_url: str, sidecar: Path) -> None:
    expected = json.loads(sidecar.read_text())
    db = Database(db_url)
    count = await verify_stream(db, expected["run_id"])
    assert count > 0, "stream must be non-empty after restart"
    rebuilt = await rebuild(db, expected["run_id"])
    assert {tid: t.state.value for tid, t in rebuilt.tasks.items()} == expected["states"]
    assert {k: str(v.balance) for k, v in rebuilt.ledger.accounts.items()} == expected["balances"]
    award = rebuilt.awards["t1"]
    assert (
        award.agent_id == expected["award"]["agent"] and str(award.pay) == expected["award"]["pay"]
    )
    # Conservation must hold after reload: the ultimate ledger invariant.
    total = sum(v.balance for v in rebuilt.ledger.accounts.values())
    assert total == rebuilt.ledger.total_supply, f"conservation violated: {total}"
    await db.close()
    print(f"KILLPROOF OK: {count} events replayed, state matches, conservation holds")


def main(argv: list[str]) -> int:
    """Entry point: killproof [phase1|phase2] DB_URL SIDECAR."""
    mode, db_url, sidecar = argv[1], argv[2], Path(argv[3])
    asyncio.run(_phase1(db_url, sidecar) if mode == "phase1" else _phase2(db_url, sidecar))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

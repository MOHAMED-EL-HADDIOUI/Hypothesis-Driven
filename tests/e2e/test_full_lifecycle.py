"""Full 12-scenario E2E: auth -> task -> bids -> auction -> execute -> judge
-> settle -> ledger -> reputation -> persisted events -> restart -> replay
-> observability. Every step traceable.
"""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from agentmarket.api import state
from agentmarket.api.routes import create_app
from agentmarket.security.auth import KeyStore
from agentmarket.store.db import Database
from agentmarket.store.events import attach_sink
from agentmarket.store.replay import rebuild, verify_consistency

pytestmark = pytest.mark.e2e


def _app():
    state.reset()
    store = KeyStore()
    _, op = store.create(["operator"])
    _, ag = store.create(["agent"], agent_id="w1")
    client = TestClient(create_app(auth_store=store))
    return client, op, ag


def _h(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_full_lifecycle_e2e(tmp_path):
    client, op, ag = _app()
    url = f"sqlite+aiosqlite:///{tmp_path}/e2e.db"
    db = asyncio.run(_setup(url))
    sink = attach_sink(state.lifecycle.log, db)

    # 1-2: authenticated operator posts task, agent bids (spoof rejected)
    assert (
        client.post(
            "/v1/agents", json={"id": "w1", "skills": {"sql": 0.9}}, headers=_h(op)
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/v1/tasks",
            json={"id": "e2e1", "skill": "sql", "budget": "100", "poster_id": "ep", "q_min": 0.5},
            headers=_h(op),
        ).status_code
        == 200
    )
    bad = client.post(
        "/v1/tasks/e2e1/bids", json={"agent_id": "other", "price": "5", "eta_s": 5}, headers=_h(ag)
    )
    assert bad.status_code == 403
    assert (
        client.post(
            "/v1/tasks/e2e1/bids",
            json={"agent_id": "w1", "price": "40", "eta_s": 60},
            headers=_h(ag),
        ).status_code
        == 200
    )
    # 3-4: auction clears, worker executes (fixture result via API)
    assert (
        client.post("/v1/tasks/e2e1/clear", params={"seed": 1}, headers=_h(op)).json()["award"][
            "agent_id"
        ]
        == "w1"
    )
    assert (
        client.post(
            "/v1/tasks/e2e1/result", json={"result": {"rows": [[1]]}}, headers=_h(ag)
        ).status_code
        == 200
    )
    # 5-6: judge (tier-1) + settlement
    assert (
        client.post("/v1/tasks/e2e1/settle", json={"score": 0.85}, headers=_h(op)).json()["state"]
        == "settled"
    )
    # 7-8: ledger + reputation updated
    assert state.lifecycle.ledger.get_escrow_balance("e2e1") == 0
    assert state.lifecycle.reputation.get("w1", "sql").mean > 0.5
    # 9-11: events persisted; restart into a fresh image and replay
    live_balances = {k: str(v.balance) for k, v in state.lifecycle.ledger.accounts.items()}
    sink.close()
    asyncio.run(db.close())
    db2 = asyncio.run(_setup(url, init=False))
    rebuilt = asyncio.run(rebuild(db2, state.lifecycle.run_id))
    assert verify_consistency(state.lifecycle, rebuilt) == []
    assert {k: str(v.balance) for k, v in rebuilt.ledger.accounts.items()} == live_balances
    asyncio.run(db2.close())
    # 12: observability shows the full lifecycle
    metrics = client.get("/metrics").text
    assert "tasks_created_total" in metrics and "settlements_total" in metrics
    state.reset()


async def _setup(url: str, init: bool = True):
    db = Database(url)
    if init:
        await db.init()
    return db

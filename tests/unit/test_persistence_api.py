"""API durability: sqlite-backed run survives singleton reset via replay."""

import asyncio

from fastapi.testclient import TestClient

from agentmarket.api import state
from agentmarket.api.routes import create_app


def test_health_endpoints_no_db():
    state.reset()
    client = TestClient(create_app())
    assert client.get("/healthz").json() == {"status": "ok"}
    body = client.get("/readyz").json()
    assert body == {"ready": True, "mode": "memory"}


def test_api_state_survives_reset_via_replay(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path}/api.db"
    state.reset()
    assert state.configure_persistence(url) == "durable"
    client = TestClient(create_app())
    assert client.get("/readyz").json()["mode"] == "durable"
    client.post("/v1/agents", json={"id": "a1", "skills": {"sql": 0.9}})
    client.post("/v1/tasks", json={"id": "t1", "skill": "sql", "budget": "100",
                                   "poster_id": "p1", "q_min": 0.5})
    client.post("/v1/tasks/t1/bids", json={"agent_id": "a1", "price": "40", "eta_s": 60})
    assert client.post("/v1/tasks/t1/clear", params={"seed": 1}).json()["award"] is not None
    client.post("/v1/tasks/t1/result", json={"result": {"rows": [[1]]}})
    assert client.post("/v1/tasks/t1/settle", json={"score": 0.9}).json()["state"] == "settled"
    before = client.get("/v1/ledger/accounts/a1").json()["balance"]

    # Simulate process death: drop everything in memory, rebuild from disk.
    state.reset()
    assert state.configure_persistence(url) == "durable"
    assert asyncio.run(state.rebuild_default()) > 0
    client2 = TestClient(create_app())
    assert client2.get("/v1/tasks/t1").json()["state"] == "settled"
    assert client2.get("/v1/ledger/accounts/a1").json()["balance"] == before
    state.reset()

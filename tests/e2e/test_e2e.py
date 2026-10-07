"""End-to-end tests: full market flow via the API + a simulation run."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agentmarket.api import state
from agentmarket.api.routes import create_app
from agentmarket.sim.engine import run_simulation

pytestmark = pytest.mark.e2e


def test_end_to_end_market_via_api() -> None:
    state.reset()
    client = TestClient(create_app())

    for agent_id, skills in (("e1", {"sql": 0.9}), ("e2", {"sql": 0.5})):
        assert client.post("/v1/agents", json={"id": agent_id, "skills": skills}).status_code == 200

    assert (
        client.post(
            "/v1/tasks",
            json={"id": "et1", "skill": "sql", "budget": "100", "poster_id": "ep1", "q_min": 0.5},
        ).status_code
        == 200
    )
    assert state.lifecycle.ledger.get_escrow_balance("et1") == 100

    client.post("/v1/tasks/et1/bids", json={"agent_id": "e1", "price": "40", "eta_s": 60})
    client.post("/v1/tasks/et1/bids", json={"agent_id": "e2", "price": "50", "eta_s": 60})

    cleared = client.post("/v1/tasks/et1/clear", params={"seed": 1})
    assert cleared.status_code == 200 and cleared.json()["award"] is not None

    client.post("/v1/tasks/et1/result", json={"result": {"rows": []}})
    client.post("/v1/tasks/et1/settle", json={"score": 0.9})

    assert client.get("/v1/tasks/et1").json()["state"] == "settled"
    assert state.lifecycle.ledger.get_escrow_balance("et1") == 0

    lc = state.lifecycle
    total = sum(acc.balance for acc in lc.ledger.accounts.values())
    assert total == lc.ledger.total_supply


def test_simulation_end_to_end() -> None:
    out = run_simulation({"scenario": "S2", "methods": ["B1", "B2b", "M"], "tasks": 20}, seed=3)
    assert set(out["welfare"]) == {"B1", "B2b", "M"}
    assert out["events"]
    assert all("welfare" in e for e in out["events"])

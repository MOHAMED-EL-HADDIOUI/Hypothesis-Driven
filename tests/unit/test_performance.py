"""Performance smoke: measure, don't speculate (generous bounds)."""

import time

from fastapi.testclient import TestClient

from agentmarket.api import state
from agentmarket.api.routes import create_app


def test_api_latency_smoke():
    state.reset()
    client = TestClient(create_app())
    start = time.perf_counter()
    for i in range(20):
        r = client.post("/v1/tasks", json={"id": f"p{i}", "skill": "sql", "budget": "10",
                                           "poster_id": "p", "q_min": 0.5})
        assert r.status_code == 200
    elapsed = time.perf_counter() - start
    mean_ms = elapsed / 20 * 1000
    assert mean_ms < 500, f"task-post mean {mean_ms:.0f}ms exceeds smoke bound"
    print(f"\npost-task mean: {mean_ms:.1f}ms/req")
    state.reset()


def test_replay_time_smoke(tmp_path):
    import asyncio

    from agentmarket.store.db import Database
    from agentmarket.store.replay import persist_log, rebuild

    from tests.unit.test_replay_build import _run_lifecycle

    async def _go():
        db = Database(f"sqlite+aiosqlite:///{tmp_path}/perf.db")
        await db.init()
        lc = await _run_lifecycle()
        await persist_log(db, lc.log)
        start = time.perf_counter()
        rebuilt = await rebuild(db, lc.run_id)
        elapsed = time.perf_counter() - start
        assert rebuilt.tasks["t1"].state.value == "settled"
        await db.close()
        return elapsed

    elapsed = asyncio.run(_go())
    assert elapsed < 5.0, f"replay took {elapsed:.1f}s"
    print(f"\nreplay time: {elapsed * 1000:.0f}ms")

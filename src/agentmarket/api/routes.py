"""FastAPI routes per spec §7, wired to MarketLifecycle."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from fastapi import FastAPI, WebSocket
from pydantic import BaseModel

from agentmarket.api import state
from agentmarket.core.models import Bid, Task


class AgentIn(BaseModel):
    id: str
    skills: dict[str, float] = {}
    tier: str = "small"


class TaskIn(BaseModel):
    id: str
    skill: str
    budget: str = "100"
    poster_id: str = "poster"
    q_min: float = 0.7


class BidIn(BaseModel):
    agent_id: str
    price: str
    eta_s: float = 60.0


class ResultIn(BaseModel):
    result: dict[str, Any] = {}


class SettleIn(BaseModel):
    score: float


def _lc() -> Any:
    return state.lifecycle


def _ensure_poster(poster_id: str, budget: Decimal, ref_task: str | None = None) -> None:
    lc = _lc()
    if lc.ledger.get_balance(poster_id) < budget:
        lc.fund_poster(poster_id, budget, ref_task=ref_task)


def create_app(lifespan: Any | None = None) -> FastAPI:
    app = FastAPI(title="AgentMarket", lifespan=lifespan)

    @app.post("/v1/agents")
    def register(a: AgentIn) -> dict[str, object]:
        lc = _lc()
        if a.id not in lc.agent_status:
            lc.register_agent(a.id, a.skills, a.tier)
        return {"ok": True, "id": a.id}

    @app.post("/v1/tasks")
    def post_task(t: TaskIn) -> dict[str, object]:
        lc = _lc()
        budget = Decimal(t.budget)
        _ensure_poster(t.poster_id, budget, ref_task=t.id)
        task = Task(id=t.id, skill=t.skill, budget=budget, q_min=t.q_min, poster_id=t.poster_id)
        asyncio.run(lc.post_task(task))
        asyncio.run(lc.open_auction(t.id))
        return {"ok": True, "id": t.id}

    @app.get("/v1/tasks")
    def list_tasks(skill: str = "") -> dict[str, object]:
        lc = _lc()
        items = [
            {"id": tid, "skill": t.skill, "state": t.state.value}
            for tid, t in lc.tasks.items()
            if (not skill or t.skill == skill)
        ]
        return {"tasks": items}

    @app.get("/v1/tasks/{tid}")
    def get_task(tid: str) -> dict[str, Any]:
        lc = _lc()
        t = lc.tasks.get(tid)
        if t is None:
            return {}
        award = lc.awards.get(tid)
        return {
            "id": tid,
            "state": t.state.value,
            "award": (
                {"agent_id": award.agent_id, "pay": str(award.pay), "stake": str(award.stake)}
                if award
                else None
            ),
            "result": lc.results.get(tid),
        }

    @app.post("/v1/tasks/{tid}/bids")
    def submit_bid(tid: str, b: BidIn) -> dict[str, object]:
        lc = _lc()
        if b.agent_id not in lc.agent_status:
            skill = lc.tasks[tid].skill if tid in lc.tasks else "sql"
            lc.register_agent(b.agent_id, {skill: 0.7})
        asyncio.run(
            lc.submit_bid(
                Bid(task_id=tid, agent_id=b.agent_id, price=Decimal(b.price), eta_s=b.eta_s)
            )
        )
        return {"ok": True}

    @app.post("/v1/tasks/{tid}/clear")
    def clear(tid: str, seed: int = 0) -> dict[str, Any]:
        lc = _lc()
        award = asyncio.run(lc.clear_auction(tid, seed=seed))
        if award is None:
            return {"award": None}
        return {
            "award": {"agent_id": award.agent_id, "pay": str(award.pay), "stake": str(award.stake)}
        }

    @app.post("/v1/tasks/{tid}/result")
    def submit_result(tid: str, r: ResultIn) -> dict[str, object]:
        asyncio.run(_lc().submit_result(tid, r.result))
        return {"ok": True}

    @app.post("/v1/tasks/{tid}/settle")
    def settle(tid: str, s: SettleIn) -> dict[str, object]:
        lc = _lc()
        asyncio.run(lc.evaluate_and_settle(tid, s.score))
        return {"ok": True, "state": lc.tasks[tid].state.value}

    @app.get("/v1/market/prices")
    def prices() -> dict[str, float]:
        return dict(_lc().skill_prices)

    @app.get("/v1/agents/{aid}")
    def get_agent(aid: str) -> dict[str, Any]:
        lc = _lc()
        reps = lc.reputation.get_all_for_agent(aid)
        awards = sum(1 for a in lc.awards.values() if a.agent_id == aid)
        return {
            "id": aid,
            "status": lc.agent_status.get(aid, "unknown"),
            "balance": str(lc.ledger.get_balance(aid)),
            "reputation": {s: r.mean for s, r in reps.items()},
            "wins": awards,
        }

    @app.get("/v1/ledger/accounts/{aid}")
    def get_account(aid: str) -> dict[str, object]:
        lc = _lc()
        return {"id": aid, "balance": str(lc.ledger.get_balance(aid))}

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Liveness: process is alive (no dependency checks)."""
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz() -> dict[str, object]:
        """Readiness: verifies the configured database when durable."""
        database = state.db()
        if database is None:
            return {"ready": True, "mode": "memory"}
        try:
            async def _probe() -> None:
                assert database is not None
                async with database.session():
                    pass

            asyncio.run(_probe())
            return {"ready": True, "mode": "durable"}
        except Exception as exc:
            return {"ready": False, "mode": "durable", "error": str(exc)}

    @app.websocket("/v1/stream")
    async def stream(ws: WebSocket) -> None:
        await ws.accept()
        for e in _lc().log.replay():
            await ws.send_json(e.to_dict())
        queue: asyncio.Queue[Any] = asyncio.Queue()
        _lc().log.subscribe(queue.put_nowait)
        try:
            while True:
                event = await queue.get()
                await ws.send_json(event.to_dict())
        except Exception:
            pass
        finally:
            await ws.close()

    return app

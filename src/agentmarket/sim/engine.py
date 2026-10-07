"""Simulation engine (virtual clock, seeded RNG)."""

from __future__ import annotations

import hashlib
from decimal import Decimal

from agentmarket.core.rng import SeededRNG
from agentmarket.market.auction import ScoreWeights, calculate_score
from agentmarket.sim.baselines import baseline_assign
from agentmarket.sim.metrics import compute, welfare
from agentmarket.sim.scenarios import generate_tasks
from agentmarket.sim.synthetic import SyntheticAgent


def _task_rng(seed: int, task_id: object) -> SeededRNG:
    """Independent noise stream per (seed, task).

    Justification: position-indexed draws made identically-structured task
    pools (same skill/difficulty order) produce bit-identical outcomes, so a
    second task set could never constitute an independent sample. Keying the
    stream by task ID gives independent randomization per task while staying
    fully reproducible; all methods share the stream (paired design).
    """
    h = int(hashlib.sha256(f"{seed}:{task_id}".encode()).hexdigest()[:8], 16)
    return SeededRNG(seed ^ h)


def _default_agents() -> list[SyntheticAgent]:
    return [
        SyntheticAgent("a1", {"sql": 0.9, "code": 0.4}, cost_base=12.0),
        SyntheticAgent("a2", {"sql": 0.5, "extraction": 0.9}, cost_base=8.0),
        SyntheticAgent("a3", {"summarization": 0.9, "code": 0.8}, cost_base=15.0),
    ]


def _weights_from(cfg: dict[str, object]) -> ScoreWeights:
    """Auction weights from config; defaults preserve legacy behavior (spec §16).

    Threading these through (instead of hardcoded ScoreWeights()) changes
    nothing by default — it only makes the mandated sensitivity sweep possible.
    """
    raw = cfg.get("weights", {})
    w = raw if isinstance(raw, dict) else {}
    return ScoreWeights(
        quality=float(w.get("quality", 1.0)),
        cost=float(w.get("cost", 0.5)),
        time=float(w.get("time", 0.002)),
    )


def run_simulation(cfg: dict[str, object], seed: int = 1) -> dict[str, object]:
    """Run methods over generated tasks; returns welfare per method + events."""
    scenario = str(cfg.get("scenario", "S1"))
    n = int(str(cfg.get("tasks", 20)))
    raw_methods = cfg.get("methods", ["B1", "M"])
    methods: list[str] = (
        [str(m) for m in raw_methods] if isinstance(raw_methods, list) else ["B1", "M"]
    )
    q_min = float(str(cfg.get("q_min", 0.7)))
    sw = _weights_from(cfg)
    raw_pool = cfg.get("task_pool")
    if raw_pool is not None and isinstance(raw_pool, list):
        # Replication path: caller-supplied tasks (same dims, shared across
        # methods for a paired design). Defaults (generate_tasks) unchanged.
        tasks = [dict(t) for t in raw_pool if isinstance(t, dict)]
        n = len(tasks)
    else:
        tasks = generate_tasks(scenario, n, seed=seed)
    agents = _default_agents()
    ids = [a.id for a in agents]
    welfare_by: dict[str, float] = {}
    events: list[dict[str, object]] = []
    for m in methods:
        records: list[dict[str, float]] = []
        for idx, t in enumerate(tasks):
            skill = str(t["skill"])
            if m == "M":
                # Faithful market emulation: winner = argmax auction score
                # score = w_q*q_hat - w_c*price - w_t*eta with truthful bids.
                def m_score(
                    a: SyntheticAgent, _skill: str = skill, _sw: ScoreWeights = sw
                ) -> float:
                    price = a.cost_base * 1.1
                    return calculate_score(a.theta.get(_skill, 0.4), Decimal(str(price)), 60.0, _sw)

                pick = max(ids, key=lambda aid: m_score(next(a for a in agents if a.id == aid)))
            else:
                pick = baseline_assign(m, idx, ids)
            agent = next(a for a in agents if a.id == pick)
            score, cost = agent.execute(t, _task_rng(seed, t.get("id")))
            w = welfare(float(str(t.get("value", 1.0))), score, cost)
            records.append({"score": score, "q_min": q_min, "welfare": w})
            events.append(
                {
                    "method": m,
                    "task": t["id"],
                    "agent": pick,
                    "score": score,
                    "q_min": q_min,
                    "welfare": w,
                    "cost": cost,
                }
            )
        welfare_by[m] = compute(records)["welfare"]
    return {"welfare": welfare_by, "events": events, "tasks": tasks}

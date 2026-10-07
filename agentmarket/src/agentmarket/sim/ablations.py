"""Ablations of §10.5: each knob removed in isolation."""

from __future__ import annotations

from typing import Any

from agentmarket.core.rng import SeededRNG
from agentmarket.sim.engine import _default_agents
from agentmarket.sim.metrics import compute, welfare
from agentmarket.sim.scenarios import generate_tasks

ABLATIONS: list[str] = [
    "no_rep",
    "no_stake",
    "first_price",
    "fixed_price",
    "no_reserve",
    "no_demurrage",
]


def run_ablation(name: str, cfg: dict[str, Any], seed: int = 1) -> dict[str, Any]:
    """Run method M with one mechanism disabled.

    Transfer-only ablations (no_stake, first_price, fixed_price, no_reserve,
    no_demurrage) do not change synthetic quality/cost draws, so welfare is
    identical by construction — the delta appears in ledger-level runs.
    no_rep picks cheapest (ignores quality), which does move welfare.
    """
    if name not in ABLATIONS:
        raise ValueError(f"unknown ablation {name}")
    scenario = str(cfg.get("scenario", "S2"))
    n = int(str(cfg.get("tasks", 10)))
    tasks = generate_tasks(scenario, n, seed=seed)
    agents = _default_agents()
    ids = [a.id for a in agents]
    rng = SeededRNG(seed=seed)
    records: list[dict[str, float]] = []
    for t in tasks:
        if name == "no_rep":
            pick = min(ids, key=lambda aid: next(a for a in agents if a.id == aid).cost_base)
        else:
            skill = str(t["skill"])
            pick = max(
                ids, key=lambda aid: next(a for a in agents if a.id == aid).theta.get(skill, 0.4)
            )
        agent = next(a for a in agents if a.id == pick)
        score, cost = agent.execute(t, rng)
        records.append(
            {
                "score": score,
                "q_min": 0.7,
                "welfare": welfare(float(str(t["value"])), score, cost),
            }
        )
    agg = compute(records)
    return {"welfare": {"M": agg["welfare"]}, "ablation": name, "transfer_only": name != "no_rep"}

"""Weight-sensitivity sweep (spec §1.4 H1/H3, simulation-only).

Grid over auction weights + acceptance thresholds. Time weight is fixed:
all synthetic agents bid eta=60s, so w_t cannot affect allocation
(varying it would be vacuous — documented, not silently dropped).
q_target is recorded but inert in synthetic welfare: it only enters the
live-phase payment factor in TransferService (disclosed in SWEEP.md).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl

from agentmarket.analysis.stats import bootstrap_ci
from agentmarket.market.auction import ScoreWeights, check_truthful_bidding_incentive
from agentmarket.sim.engine import run_simulation

GRID_DEFAULTS = {
    "costs": [0.05, 0.1, 0.2, 0.3, 0.5, 0.8],
    "qualities": [0.5, 1.0, 2.0],
    "q_mins": [0.5, 0.6, 0.7],
    "q_targets": [0.8, 0.9],
}
METHODS = ["B0", "B1", "B2", "B2b", "B3", "M"]
TIME_W = 0.002


def build_grid(
    costs: list[float] | None = None,
    qualities: list[float] | None = None,
    q_mins: list[float] | None = None,
    q_targets: list[float] | None = None,
) -> list[dict[str, float]]:
    """Cartesian grid; returns list of {w_cost, w_quality, q_min, q_target}."""
    d = GRID_DEFAULTS
    grid = []
    for c in costs or d["costs"]:
        for q in qualities or d["qualities"]:
            for qm in q_mins or d["q_mins"]:
                for qt in q_targets or d["q_targets"]:
                    grid.append({"w_cost": c, "w_quality": q, "q_min": qm, "q_target": qt})
    return grid


def _summarize(events: list[dict[str, Any]], scenario: str, method: str) -> dict[str, float]:
    rows = [e for e in events if e["scenario"] == scenario and e["method"] == method]
    n = len(rows)
    succ = [e for e in rows if float(e["score"]) >= float(e["q_min"])]
    cost = sum(float(e["cost"]) for e in rows)
    return {
        "welfare": sum(float(e["welfare"]) for e in rows),
        "success_rate": len(succ) / n if n else 0.0,
        "mean_quality": sum(float(e["score"]) for e in rows) / n if n else 0.0,
        "mean_cost": cost / n if n else 0.0,
        "cost_per_success": cost / len(succ) if succ else float("inf"),
    }


def _h1_from(events: list[dict[str, Any]]) -> dict[str, Any]:
    per: dict[str, dict[int, float]] = {}
    for m in ("M", "B2", "B2b"):
        d: dict[int, float] = {}
        for e in events:
            if e["scenario"] == "S2" and e["method"] == m:
                d[int(e["seed"])] = d.get(int(e["seed"]), 0.0) + float(e["welfare"])
        per[m] = d
    present = [m for m in ("B2", "B2b") if per[m]]
    seeds = sorted(set.intersection(*(set(per[m]) for m in ["M", *present])))
    base = {s: max(per[m][s] for m in present) for s in seeds}
    deltas = [per["M"][s] - base[s] for s in seeds]
    ci_lo, ci_hi = bootstrap_ci(deltas, 2000, seed=1)
    mean_d = sum(deltas) / len(deltas)
    mean_b = sum(base.values()) / len(base)
    uplift = mean_d / abs(mean_b) if mean_b else 0.0
    return {
        "h1_delta": mean_d,
        "h1_uplift": uplift,
        "h1_ci_lo": ci_lo,
        "h1_ci_hi": ci_hi,
        "h1_pass": bool(ci_lo > 0 and uplift >= 0.05),
    }


def _h4_for(w_quality: float, w_cost: float) -> dict[str, Any]:
    utils = check_truthful_bidding_incentive(
        Decimal("40"),
        [Decimal("45"), Decimal("50")],
        0.8,
        60.0,
        ScoreWeights(quality=w_quality, cost=w_cost, time=TIME_W),
        Decimal("100"),
    )
    truthful = utils[Decimal("40")]
    best = max(u for b, u in utils.items() if b != Decimal("40"))
    gap = (best - truthful) / max(1e-9, abs(best))
    return {"h4_gap": gap, "h4_pass": bool(gap <= 0.01)}


def run_sweep(
    costs: list[float] | None = None,
    qualities: list[float] | None = None,
    q_mins: list[float] | None = None,
    q_targets: list[float] | None = None,
    seeds: tuple[int, ...] = (1, 2, 3, 4, 5),
    tasks: int = 40,
    outdir: str = "experiments/results/sweep-v1",
) -> tuple[list[dict[str, Any]], str]:
    """Run the full grid; writes sweep.csv + sweep.json + events parquet."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    grid = build_grid(costs, qualities, q_mins, q_targets)
    # q_target is inert in synthetic welfare: simulate each (cost, quality,
    # q_min) once, then fan out rows per q_target with identical outcomes.
    sim_keys = sorted({(g["w_cost"], g["w_quality"], g["q_min"]) for g in grid})
    sim_cache: dict[tuple[float, float, float], list[dict[str, Any]]] = {}
    for wc, wq, qm in sim_keys:
        evs: list[dict[str, Any]] = []
        for scenario in ("S1", "S2"):
            for seed in seeds:
                res = run_simulation(
                    {
                        "scenario": scenario,
                        "methods": METHODS,
                        "tasks": tasks,
                        "weights": {"quality": wq, "cost": wc, "time": TIME_W},
                        "q_min": qm,
                    },
                    seed=seed,
                )
                events = res["events"]
                assert isinstance(events, list)
                for e in events:
                    assert isinstance(e, dict)
                    evs.append({"scenario": scenario, "seed": seed, **e})
        sim_cache[(wc, wq, qm)] = evs
    rows: list[dict[str, Any]] = []
    all_events: list[dict[str, Any]] = []
    for i, g in enumerate(grid):
        evs = sim_cache[(g["w_cost"], g["w_quality"], g["q_min"])]
        cfg_id = f"c{i:03d}"
        for e in evs:
            all_events.append({"config_id": cfg_id, **e})
        m_s1 = _summarize(evs, "S1", "M")
        b1_s1 = _summarize(evs, "S1", "B1")
        m_s2 = _summarize(evs, "S2", "M")
        h1 = _h1_from(evs)
        h4 = _h4_for(g["w_quality"], g["w_cost"])
        rows.append(
            {
                "config_id": cfg_id,
                **g,
                "w_time": TIME_W,
                "h1_pass": h1["h1_pass"],
                "feasible_h1_h3": bool(h1["h1_pass"] and m_s1["success_rate"] > 0),
                **{k: v for k, v in h1.items() if k != "h1_pass"},
                **{f"m_s1_{k}": v for k, v in m_s1.items()},
                **{f"b1_s1_{k}": v for k, v in b1_s1.items()},
                **{f"m_s2_{k}": v for k, v in m_s2.items()},
                **h4,
            }
        )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    pl.DataFrame(all_events).write_parquet(out / f"sweep-events-{stamp}.parquet")
    with open(out / "sweep.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    meta = {
        "stamp": stamp,
        "seeds": list(seeds),
        "tasks_per_scenario": tasks,
        "methods": METHODS,
        "n_configs": len(rows),
        "grid": GRID_DEFAULTS,
        "time_weight_fixed": TIME_W,
        "q_target_note": "inert in synthetic welfare; affects live-phase payments only",
        "code_hash": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12],
    }
    with open(out / "sweep.json", "w") as f:
        json.dump({"meta": meta, "rows": rows}, f, indent=1, default=str)
    return rows, str(out)


def main(argv: list[str] | None = None) -> int:
    """CLI: python -m agentmarket.analysis.sweep --outdir ..."""
    p = argparse.ArgumentParser(description="Auction weight sensitivity sweep")
    p.add_argument("--outdir", default="experiments/results/sweep-v1")
    p.add_argument("--tasks", type=int, default=40)
    args = p.parse_args(argv)
    rows, path = run_sweep(tasks=args.tasks, outdir=args.outdir)
    print(f"sweep complete: {len(rows)} configs -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

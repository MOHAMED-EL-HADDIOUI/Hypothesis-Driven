"""Replication comparison: H1 effect on original vs replication pools.

Pools share dimensions (4 skills x 50, 20/20/10 difficulty) and protocol
(same methods, seeds, weights); only concrete instances differ.
Reproduce: python -m agentmarket.analysis.replicate
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentmarket.analysis.stats import bootstrap_ci
from agentmarket.core.rng import SeededRNG
from agentmarket.oracle.judge import generate_benchmark
from agentmarket.oracle.replication import (
    REPLICATION_SEED,
    REPLICATION_VERSION,
    generate_replication_benchmark,
    rep_to_sim_tasks,
)
from agentmarket.sim.engine import run_simulation

ORIGINAL_SEED = 1
POOL_DIFFICULTY = ["easy"] * 20 + ["medium"] * 20 + ["hard"] * 10


def build_original_pool(seed: int = ORIGINAL_SEED) -> list[dict[str, object]]:
    """Map original benchmark to sim dicts; difficulty by seeded protocol mix."""
    rng = SeededRNG(seed=seed)
    pool: list[dict[str, object]] = []
    by_skill: dict[str, list[Any]] = {}
    for t in generate_benchmark(50, seed=seed):
        by_skill.setdefault(t.skill, []).append(t)
    for skill, ts in by_skill.items():
        diffs = list(POOL_DIFFICULTY)
        rng.shuffle(diffs)
        for t, d in zip(ts, diffs, strict=True):
            pool.append({"id": t.id, "skill": skill, "difficulty": d, "value": 1.0})
    return pool


def h1_effect(
    pool: list[dict[str, object]],
    weights: dict[str, float],
    q_min: float,
    seeds: tuple[int, ...] = (1, 2, 3, 4, 5),
    label: str = "",
) -> dict[str, Any]:
    """H1 delta (M vs best B2/B2b) over seeds on a fixed pool; paired design."""
    deltas = []
    base_means = []
    for seed in seeds:
        out = run_simulation(
            {
                "scenario": "S2",
                "methods": ["B2", "B2b", "M"],
                "tasks": len(pool),
                "weights": weights,
                "q_min": q_min,
                "task_pool": pool,
            },
            seed=seed,
        )
        w: dict[str, float] = {}
        events = out["events"]
        assert isinstance(events, list)
        for e in events:
            assert isinstance(e, dict)
            w[str(e["method"])] = w.get(str(e["method"]), 0.0) + float(e["welfare"])
        base = max(w["B2"], w["B2b"])
        base_means.append(base)
        deltas.append(w["M"] - base)
    ci_lo, ci_hi = bootstrap_ci(deltas, 2000, seed=1)
    mean_d = sum(deltas) / len(deltas)
    mean_b = sum(base_means) / len(base_means)
    uplift = mean_d / abs(mean_b) if mean_b else 0.0
    return {
        "label": label,
        "delta_mean": mean_d,
        "uplift": uplift,
        "ci_lo": ci_lo,
        "ci_hi": ci_hi,
        "uplift_note": "uplift vs base reported in REPLICATION.md",
        "pass": bool(ci_lo > 0),
    }


def main(outdir: str = "experiments/results/replication-v1") -> int:
    """Run orig vs rep pools under default + selected configs; write report."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    orig = build_original_pool()
    rep = rep_to_sim_tasks(generate_replication_benchmark())
    configs = {
        "default": ({"quality": 1.0, "cost": 0.5}, 0.7),
        "selected-c079": ({"quality": 1.0, "cost": 0.5}, 0.5),
    }
    results = {}
    for cname, (w, qm) in configs.items():
        results[cname] = {
            "original": h1_effect(orig, w, qm, label=f"{cname}/original"),
            "replication": h1_effect(rep, w, qm, label=f"{cname}/replication"),
        }
    with open(out / "replication.json", "w") as f:
        json.dump(
            {
                "meta": {
                    "original_seed": ORIGINAL_SEED,
                    "replication": f"{REPLICATION_VERSION} seed={REPLICATION_SEED}",
                    "seeds": [1, 2, 3, 4, 5],
                    "pool_size": 200,
                },
                "results": results,
            },
            f,
            indent=1,
            default=str,
        )
    rep_sel, orig_sel = (
        results["selected-c079"]["replication"],
        results["selected-c079"]["original"],
    )
    rel_gap = abs(rep_sel["delta_mean"] - orig_sel["delta_mean"]) / max(
        1e-9, abs(orig_sel["delta_mean"])
    )
    replicated = bool(rep_sel["pass"] and orig_sel["pass"] and rel_gap < 0.5)
    lines = [
        "# Replication v1 (simulation)",
        "",
        f"Original pool: generate_benchmark seed={ORIGINAL_SEED} + protocol difficulty mix. "
        f"Replication pool: {REPLICATION_VERSION} seed={REPLICATION_SEED} (concrete disjoint instances).",
        "",
        "## H1 effect (M vs best B2/B2b), 5 seeds, 95% bootstrap CI",
        "",
    ]
    for cname, res in results.items():
        for pname, r in res.items():
            lines.append(
                f"- {cname}/{pname}: delta={r['delta_mean']:.1f} CI=[{r['ci_lo']:.1f},{r['ci_hi']:.1f}] pass={r['pass']}"
            )
    lines += [
        "",
        f"Replication verdict: {'REPLICATED' if replicated else 'NOT REPLICATED'} "
        f"(relative gap {rel_gap:.1%}; same-direction + same order of magnitude "
        "required, not just sign).",
        "",
        "Discrepancies: simulator outcomes depend only on (skill, difficulty, "
        "seed); concrete content differences bite only in the live phase. "
        "A sim-level match therefore confirms protocol robustness, not item "
        "generalizability — stated explicitly so the live replication keeps "
        "its meaning.",
    ]
    (out / "REPLICATION.md").write_text("\n".join(lines) + "\n")
    print(f"replication verdict: {'REPLICATED' if replicated else 'NOT REPLICATED'} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

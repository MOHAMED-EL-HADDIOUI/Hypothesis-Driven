"""Deterministic campaign budget estimator. Pure arithmetic — zero network.

Assumptions are explicit in ASSUMPTIONS and echoed in every output.
Reproduce: python -m agentmarket.experiments.budget_estimate --matrix B
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from agentmarket.experiments.catalog import BY_MODEL, MATRICES

ASSUMPTIONS = [
    "bid call: 150 input / 60 output tokens x 4 bidding agents per task",
    "worker execute expected: 1500 in / 800 out; worst-case: 4500 / 2400",
    "judge call expected: 2000 in / 300 out; worst-case: 6000 / 900",
    "retries expected: 10% of tasks x 1 worker retry; worst: 25% x 2",
    "failures: 10% of tasks billable at 50% partial usage",
    "tier mix expected: uniform across 4 tiers; worst-case: all tasks on large",
    "H3 boundary arms reuse S1 tasks from main runs (analysis-only, $0 extra)",
    "H5 run: 80 tasks (10 warm-up + 50 attack + 20 recovery)",
    "pilot: 10 tasks; campaign = pilot + original(200) + replication(200) + H5(80)",
]

BID_IN, BID_OUT, N_BIDDERS = 150, 60, 4
WORK_EXP, WORK_WORST = (1500, 800), (4500, 2400)
JUDGE_EXP, JUDGE_WORST = (2000, 300), (6000, 900)


def _call_cost(entry: dict[str, Any], n_in: int, n_out: int) -> float:
    return n_in / 1e6 * float(entry["usd_per_input_k"]) + n_out / 1e6 * float(
        entry["usd_per_output_k"]
    )


def _task_cost(tier_entry: dict[str, Any], judge_entry: dict[str, Any], worst: bool) -> float:
    w_in, w_out = WORK_WORST if worst else WORK_EXP
    j_in, j_out = JUDGE_WORST if worst else JUDGE_EXP
    bids = N_BIDDERS * _call_cost(tier_entry, BID_IN, BID_OUT)
    retry_mult = 1.5 if worst else 1.1  # 25%x2 / 10%x1 retries
    fail_mult = 1.05  # 10% partial-billable failures
    return (
        bids
        + _call_cost(tier_entry, w_in, w_out) * retry_mult
        + _call_cost(judge_entry, j_in, j_out)
    ) * fail_mult


def estimate_campaign(matrix: str = "B") -> dict[str, Any]:
    """Expected + worst-case campaign cost for a tier matrix."""
    mx = MATRICES[matrix]
    tiers = {t: BY_MODEL[pair] for t, pair in mx["tiers"].items()}
    judge = BY_MODEL[mx["judge"]]
    exp_per_tier = {t: _task_cost(e, judge, False) for t, e in tiers.items()}
    worst_per_tier = {t: _task_cost(e, judge, True) for t, e in tiers.items()}
    exp_task = sum(exp_per_tier.values()) / 4
    worst_task = max(worst_per_tier.values())
    n_bench, n_h5, n_pilot = 200, 80, 10
    out = {
        "matrix": matrix,
        "name": mx["name"],
        "expected_per_task_usd": round(exp_task, 4),
        "worst_per_task_usd": round(worst_task, 4),
        "expected_per_tier_usd": {k: round(v, 4) for k, v in exp_per_tier.items()},
        "pilot_10_expected_usd": round(exp_task * n_pilot, 2),
        "original_200_expected_usd": round(exp_task * n_bench, 2),
        "replication_200_expected_usd": round(exp_task * n_bench, 2),
        "h5_80_expected_usd": round(exp_task * n_h5, 2),
        "campaign_expected_usd": round(exp_task * (n_pilot + 2 * n_bench + n_h5), 2),
        "campaign_worst_usd": round(worst_task * (n_pilot + 2 * n_bench + n_h5), 2),
        "assumptions": ASSUMPTIONS,
        "tiers": {t: f"{e['provider']}/{e['model']}" for t, e in tiers.items()},
        "judge": f"{judge['provider']}/{judge['model']}",
    }
    return out


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    p = argparse.ArgumentParser(description="Deterministic budget estimator (offline)")
    p.add_argument("--matrix", default="B", choices=["A", "B", "C"])
    p.add_argument("--outdir", default="experiments/results/budget")
    args = p.parse_args(argv)
    est = estimate_campaign(args.matrix)
    dest = Path(args.outdir)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"budget-estimate-{args.matrix}.json").write_text(json.dumps(est, indent=1))
    print(
        f"matrix {args.matrix}: expected ${est['campaign_expected_usd']:.2f} / "
        f"worst ${est['campaign_worst_usd']:.2f} -> {dest}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

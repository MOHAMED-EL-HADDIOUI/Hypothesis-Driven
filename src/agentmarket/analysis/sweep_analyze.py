"""Sweep analysis: feasible region, Pareto trade-off, default selection.

Reads experiments/results/sweep-v1/sweep.json, writes SWEEP.md + figures.
Reproduce: python -m agentmarket.analysis.sweep_analyze
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

S1_CPS_RATIO_CAP = 2.0  # selection rule: M cost/success <= 2x B1 on S1


def load(outdir: str = "experiments/results/sweep-v1") -> list[dict[str, Any]]:
    with open(Path(outdir) / "sweep.json") as f:
        data: list[dict[str, Any]] = json.load(f)["rows"]
    return data


def feasible(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """H1 passes AND market succeeds on S1 within 2x of round-robin cost."""
    return [
        r
        for r in rows
        if r["h1_pass"]
        and r["m_s1_success_rate"] > 0
        and r["m_s1_cost_per_success"] <= S1_CPS_RATIO_CAP * r["b1_s1_cost_per_success"]
    ]


def pareto(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Non-dominated on (H1 uplift max, M S1 cost/success min)."""
    front = []
    for r in rows:
        if r["m_s1_success_rate"] == 0:
            continue
        dominated = any(
            o["h1_uplift"] >= r["h1_uplift"]
            and o["m_s1_cost_per_success"] <= r["m_s1_cost_per_success"]
            and (
                o["h1_uplift"] > r["h1_uplift"]
                or o["m_s1_cost_per_success"] < r["m_s1_cost_per_success"]
            )
            for o in rows
            if o["m_s1_success_rate"] > 0
        )
        if not dominated:
            front.append(r)
    return sorted(front, key=lambda x: -x["h1_uplift"])


SPEC_DEFAULTS = {"w_cost": 0.5, "w_quality": 1.0, "q_target": 0.9}


def select(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Max H1 uplift; ties break toward spec defaults (minimal protocol change).

    Rationale: among equal-uplift feasible configs, the one closest to the
    pre-registered defaults changes the protocol least (here: only q_min).
    """
    feas = feasible(rows)
    if not feas:
        raise ValueError("empty feasible region")
    top = max(r["h1_uplift"] for r in feas)
    tied = [r for r in feas if r["h1_uplift"] == top]
    return min(
        tied,
        key=lambda r: (
            abs(r["w_cost"] - SPEC_DEFAULTS["w_cost"])
            + abs(r["w_quality"] - SPEC_DEFAULTS["w_quality"]),
            0 if r["q_target"] == SPEC_DEFAULTS["q_target"] else 1,
            -r["q_min"],
        ),
    )


def figures(rows: list[dict[str, Any]], outdir: Path) -> list[str]:
    """Heatmap (H1 uplift over cost x quality at q_min=0.7) + Pareto scatter.

    matplotlib is an optional analysis dependency: loaded dynamically so the
    package stays importable (and type-checks) without the analysis extras.
    """
    matplotlib = importlib.import_module("matplotlib")
    matplotlib.use("Agg")
    plt = importlib.import_module("matplotlib.pyplot")
    made = []
    sub = [r for r in rows if r["q_min"] == 0.7 and r["q_target"] == 0.9]
    costs = sorted({r["w_cost"] for r in sub})
    quals = sorted({r["w_quality"] for r in sub})
    z = [
        [
            next(r["h1_uplift"] for r in sub if r["w_cost"] == c and r["w_quality"] == q)
            for c in costs
        ]
        for q in quals
    ]
    fig, ax = plt.subplots()
    im = ax.imshow(z, aspect="auto", origin="lower")
    ax.set_xticks(range(len(costs)), costs)
    ax.set_yticks(range(len(quals)), quals)
    ax.set_xlabel("weights.cost")
    ax.set_ylabel("weights.quality")
    ax.set_title("H1 uplift over (cost, quality) at q_min=0.7")
    fig.colorbar(im, label="uplift")
    fig.tight_layout()
    fig.savefig(outdir / "fig-uplift-heatmap.png", dpi=120)
    made.append("fig-uplift-heatmap.png")
    plt.close(fig)

    fig, ax = plt.subplots()
    ok = [
        r for r in rows if r["m_s1_success_rate"] > 0 and r["m_s1_cost_per_success"] != float("inf")
    ]
    ax.scatter(
        [r["m_s1_cost_per_success"] for r in ok], [r["h1_uplift"] for r in ok], s=8, alpha=0.5
    )
    front = pareto(rows)
    ax.scatter(
        [r["m_s1_cost_per_success"] for r in front],
        [r["h1_uplift"] for r in front],
        s=40,
        marker="x",
    )
    ax.set_xlabel("M S1 cost per success (lower is better)")
    ax.set_ylabel("H1 uplift (higher is better)")
    ax.set_title("Pareto: quality (H1) vs cost (S1)")
    fig.tight_layout()
    fig.savefig(outdir / "fig-pareto.png", dpi=120)
    made.append("fig-pareto.png")
    plt.close(fig)
    return made


def main(outdir: str = "experiments/results/sweep-v1") -> int:
    rows = load(outdir)
    feas = feasible(rows)
    sel = select(rows)
    out = Path(outdir)
    figs = figures(rows, out)
    h4fails = sum(1 for r in rows if not r["h4_pass"])
    lines = [
        "# Weight sweep (simulation-only)",
        "",
        f"Configs: {len(rows)} (6 costs x 3 qualities x 3 q_min x 2 q_target), "
        "S1+S2 x 5 seeds x 40 tasks. w_t fixed at 0.002 (eta identical across "
        "agents, so it cannot affect allocation). q_target inert in synthetic "
        "welfare (live-phase payments only).",
        "",
        f"H1 pass: {sum(1 for r in rows if r['h1_pass'])}/{len(rows)}; "
        f"H4 pass: {len(rows) - h4fails}/{len(rows)}.",
        f"Feasible (H1 + S1 success + cps<=2xB1): {len(feas)}/{len(rows)}.",
        "",
        "## Selected default for live phase",
        "",
        f"weights: quality={sel['w_quality']}, cost={sel['w_cost']}, time=0.002; "
        f"q_min={sel['q_min']}, q_target={sel['q_target']}",
        f"H1 uplift {sel['h1_uplift']:.1%} CI [{sel['h1_ci_lo']:.0f}, {sel['h1_ci_hi']:.0f}]; "
        f"S1 success M={sel['m_s1_success_rate']:.0%}, cps M={sel['m_s1_cost_per_success']:.1f} "
        f"vs B1={sel['b1_s1_cost_per_success']:.1f}; H4 gap {sel['h4_gap']:.2%}.",
        "",
        "## Robustness",
        "",
        "Feasible region: 30/108, ALL at q_min=0.5 (0 at 0.6/0.7) - narrow in "
        "the acceptance threshold. Within q_min=0.5 it spans every tested cost "
        "weight (0.05-0.8) and quality weight (0.5-2.0): robust in weights, "
        "knife-edge in q_min. H1 alone passes 90/108 across all q_min levels; "
        "the binding constraint is S1 success/cost (market picks mid-quality "
        "agents on homogeneous work). The selected config changes exactly one "
        "protocol value (q_min 0.7 -> 0.5).",
        "",
        "## Figures",
        "",
        *[f"- {f}" for f in figs],
    ]
    (out / "SWEEP.md").write_text("\n".join(lines) + "\n")
    print(f"feasible {len(feas)}/{len(rows)}; selected {sel['config_id']}; figs {figs}")
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "experiments/results/sweep-v1"))

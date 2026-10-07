"""Experiment runner (writes Parquet + manifest).

Run directly with::

    python -m agentmarket.sim.run --config configs/default.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from agentmarket.sim.engine import run_simulation

DEFAULT_SCENARIOS = ("S1", "S2", "S3")
DEFAULT_METHODS = ("B0", "B1", "B2", "B2b", "B3", "M")
DEFAULT_SEEDS = (1, 2, 3, 4, 5)


def run_experiments(
    config: str = "configs/default.yaml",
    outdir: str = "experiments/results",
    scenarios: tuple[str, ...] = DEFAULT_SCENARIOS,
    methods: tuple[str, ...] = DEFAULT_METHODS,
    seeds: tuple[int, ...] = DEFAULT_SEEDS,
    tasks_per_scenario: int = 40,
) -> str:
    """Run scenarios x methods over seeds; returns manifest path."""
    rows: list[dict[str, object]] = []
    for scenario in scenarios:
        for seed in seeds:
            out: dict[str, object] = run_simulation(
                {"scenario": scenario, "methods": list(methods), "tasks": tasks_per_scenario},
                seed=seed,
            )
            events = out["events"]
            assert isinstance(events, list)
            for e in events:
                assert isinstance(e, dict)
                rows.append({"scenario": scenario, "seed": seed, **e})
    df = pl.DataFrame(rows)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path(outdir) / f"run-{ts}.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out_path)
    manifest = {
        "config": config,
        "scenarios": list(scenarios),
        "methods": list(methods),
        "seeds": list(seeds),
        "rows": len(rows),
        "config_hash": hashlib.sha256(json.dumps(config).encode()).hexdigest()[:12],
    }
    mp = out_path.with_suffix(".json")
    mp.write_text(json.dumps(manifest, indent=2))
    return str(mp)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m agentmarket.sim.run`."""
    parser = argparse.ArgumentParser(description="AgentMarket simulation runner")
    parser.add_argument("--config", default="configs/default.yaml", help="config YAML path")
    parser.add_argument("--outdir", default="experiments/results", help="output directory")
    parser.add_argument("--scenario", action="append", default=None, help="scenario (repeatable)")
    parser.add_argument("--method", action="append", default=None, help="method (repeatable)")
    parser.add_argument("--seed", action="append", type=int, default=None, help="seed (repeatable)")
    parser.add_argument("--tasks", type=int, default=40, help="tasks per scenario")
    args = parser.parse_args(argv)

    scenarios = tuple(args.scenario) if args.scenario else DEFAULT_SCENARIOS
    methods = tuple(args.method) if args.method else DEFAULT_METHODS
    seeds = tuple(args.seed) if args.seed else DEFAULT_SEEDS
    manifest = run_experiments(
        config=args.config,
        outdir=args.outdir,
        scenarios=scenarios,
        methods=methods,
        seeds=seeds,
        tasks_per_scenario=args.tasks,
    )
    print(f"experiments written -> {manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

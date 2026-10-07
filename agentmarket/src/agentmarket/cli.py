"""Command-line interface (console script ``agentmarket``).

Subcommands::

    agentmarket sim        # run the simulation experiment suite
    agentmarket serve      # serve the FastAPI + MCP market API
    agentmarket evaluate   # evaluate H1-H5 from an experiment parquet
    agentmarket seed       # register the A1-A9 roster + generate the benchmark
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click
import uvicorn

from agentmarket.analysis.hypotheses import evaluate as evaluate_hypotheses
from agentmarket.seed import seed_market
from agentmarket.sim.run import run_experiments


@click.group()
def main() -> None:
    """AgentMarket: market-based multi-agent coordination."""


@main.command()
@click.option("--config", "config_path", default="configs/default.yaml", help="config YAML path")
@click.option("--outdir", default="experiments/results", help="output directory")
@click.option("--scenario", "scenarios", multiple=True, help="scenario (repeatable: S1/S2/S3)")
@click.option("--method", "methods", multiple=True, help="method (repeatable: B0/B1/B2/B2b/B3/M)")
@click.option("--seed", "seeds", multiple=True, type=int, help="seed (repeatable)")
@click.option("--tasks", type=int, default=40, help="tasks per scenario")
def sim(
    config_path: str,
    outdir: str,
    scenarios: tuple[str, ...],
    methods: tuple[str, ...],
    seeds: tuple[int, ...],
    tasks: int,
) -> None:
    """Run the simulation experiment suite (S1-S3 x baselines)."""
    manifest = run_experiments(
        config=config_path,
        outdir=outdir,
        scenarios=scenarios or ("S1", "S2", "S3"),
        methods=methods or ("B0", "B1", "B2", "B2b", "B3", "M"),
        seeds=seeds or (1, 2, 3, 4, 5),
        tasks_per_scenario=tasks,
    )
    click.echo(f"experiments written -> {manifest}")


@main.command()
@click.option("--host", default="0.0.0.0", help="bind host")
@click.option("--port", default=8000, type=int, help="bind port")
def serve(host: str, port: int) -> None:
    """Serve the FastAPI + MCP market API."""
    uvicorn.run("agentmarket.api.main:app", host=host, port=port)


@main.command()
@click.argument("parquet", required=False)
def evaluate(parquet: str | None) -> None:
    """Evaluate H1-H5 from an experiment parquet (latest if omitted)."""
    path = parquet
    if path is None:
        results = sorted(Path("experiments/results").glob("run-*.parquet"))
        if not results:
            raise click.ClickException("no experiment parquet found; run `agentmarket sim` first")
        path = str(results[-1])
    verdicts: dict[str, Any] = evaluate_hypotheses(path)
    click.echo(json.dumps(verdicts, indent=2, default=str))


@main.command()
@click.option("--seed", type=int, default=1, help="benchmark seed")
@click.option("--n", "n_per_skill", type=int, default=50, help="tasks per skill")
def seed(seed: int, n_per_skill: int) -> None:
    """Register the A1-A9 roster and generate the benchmark."""
    summary = seed_market(seed=seed, n_per_skill=n_per_skill)
    click.echo(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()

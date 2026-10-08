"""Command-line interface (console script ``agentmarket``).

Subcommands::

    agentmarket sim        # run the simulation experiment suite
    agentmarket serve      # serve the FastAPI + MCP market API
    agentmarket evaluate   # evaluate H1-H5 from an experiment parquet
    agentmarket seed       # register the A1-A9 roster + generate the benchmark
    agentmarket replay     # verify + rebuild a durable event stream
    agentmarket keys       # provision API keys (create/list/revoke)
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import click
import uvicorn

from agentmarket.analysis.hypotheses import evaluate as evaluate_hypotheses
from agentmarket.api.main import _key_store
from agentmarket.oracle.eval_harness import evaluate_version
from agentmarket.oracle.judge import generate_benchmark
from agentmarket.oracle.prompts import PROMPT_VERSIONS
from agentmarket.security.dbkeys import DbKeyStore
from agentmarket.seed import seed_market
from agentmarket.sim.run import run_experiments
from agentmarket.store.db import Database
from agentmarket.store.replay import rebuild, verify_consistency, verify_stream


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


@main.group()
def eval() -> None:
    """Prompt evaluation harness (structural regression, frozen dataset)."""


@eval.command("prompts")
@click.option("--skill", default=None, help="single skill (default: all)")
def eval_prompts(skill: str | None) -> None:
    """Render frozen benchmark tasks per prompt version; report metrics."""
    skills = [skill] if skill else [s for s in PROMPT_VERSIONS if s != "judge"]
    out = {}
    for sk in skills:
        tasks = [{"payload": t.payload} for t in generate_benchmark(5)]
        result = evaluate_version(sk, tasks)
        result.pop("spec", None)
        out[sk] = result
    click.echo(json.dumps(out, indent=2, default=str))


@main.group()
def keys() -> None:
    """Provision and manage API keys (raw keys are shown ONCE at creation)."""


@keys.command("create")
@click.option(
    "--role",
    "roles",
    multiple=True,
    required=True,
    help="role (repeatable: operator/researcher/agent/readonly/admin)",
)
@click.option("--agent-id", default=None, help="bound agent id (required for agent role)")
@click.option("--ttl-days", type=int, default=None, help="expiry in days (default: never)")
@click.option("--db", "db_url", default=None, help="database URL (default: local sqlite file)")
def keys_create(
    roles: tuple[str, ...], agent_id: str | None, ttl_days: int | None, db_url: str | None
) -> None:
    """Create an API key (prints the raw key once; only the hash is kept)."""
    if db_url:

        async def _go() -> tuple[str, str]:
            db = Database(db_url)
            await db.init()
            store = DbKeyStore(db)
            return await store.acreate(list(roles), agent_id=agent_id, ttl_days=ttl_days)

        key_id, raw = asyncio.run(_go())
    else:
        key_id, raw = _key_store.create(list(roles), agent_id=agent_id, ttl_days=ttl_days)
    click.echo(
        json.dumps(
            {
                "key_id": key_id,
                "api_key": raw,
                "warning": "store this key now; it cannot be recovered",
            }
        )
    )


@main.command()
@click.option("--run", "run_id", required=True, help="run ID to replay")
@click.option(
    "--db", "db_url", default=None, help="database URL (default: $DATABASE_URL or local sqlite)"
)
def replay(run_id: str, db_url: str | None) -> None:
    """Verify, rebuild, and summarize a durable event stream."""

    url = db_url or os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///./agentmarket.db")

    async def _go() -> None:
        db = Database(url)
        try:
            count = await verify_stream(db, run_id)
            rebuilt = await rebuild(db, run_id)
            states = {tid: t.state.value for tid, t in rebuilt.tasks.items()}
            total = sum(a.balance for a in rebuilt.ledger.accounts.values())
            click.echo(
                json.dumps(
                    {
                        "run_id": run_id,
                        "events": count,
                        "tasks": states,
                        "conservation_holds": bool(total == rebuilt.ledger.total_supply),
                        "self_consistent": verify_consistency(rebuilt, rebuilt) == [],
                    },
                    indent=2,
                    default=str,
                )
            )
        finally:
            await db.close()

    asyncio.run(_go())


if __name__ == "__main__":
    main()

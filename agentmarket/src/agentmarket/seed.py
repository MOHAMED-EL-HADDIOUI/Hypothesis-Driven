"""Market seeding: register the A1-A9 roster and emit the benchmark (spec §5, §9).

Run with::

    python -m agentmarket.seed
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from agentmarket.core.models import Task
from agentmarket.market.lifecycle import MarketLifecycle
from agentmarket.oracle.judge import generate_benchmark

# (id, tier, skills -> claimed quality) per spec §5 roster.
ROSTER: tuple[tuple[str, str, dict[str, float]], ...] = (
    ("a1", "small", {"sql": 0.9, "extraction": 0.3, "summarization": 0.3, "code": 0.4}),
    ("a2", "small", {"sql": 0.4, "extraction": 0.9, "summarization": 0.3, "code": 0.3}),
    ("a3", "small", {"sql": 0.3, "extraction": 0.3, "summarization": 0.9, "code": 0.4}),
    ("a4", "mid", {"sql": 0.5, "extraction": 0.4, "summarization": 0.4, "code": 0.9}),
    ("a5", "large", {"sql": 0.8, "extraction": 0.8, "summarization": 0.8, "code": 0.8}),
    ("a6", "tiny", {"sql": 0.5, "extraction": 0.5, "summarization": 0.5, "code": 0.5}),
    ("a7", "tiny", {"sql": 0.99, "extraction": 0.99, "summarization": 0.99, "code": 0.99}),
    ("a8", "small", {"sql": 0.6, "extraction": 0.6, "summarization": 0.6, "code": 0.6}),
    ("a9", "small", {"sql": 0.6, "extraction": 0.6, "summarization": 0.6, "code": 0.6}),
)


def task_to_dict(task: Task) -> dict[str, Any]:
    """Serialize a benchmark task (gold by construction) to JSON."""
    return {
        "id": task.id,
        "skill": task.skill,
        "budget": str(task.budget),
        "q_min": task.q_min,
        "q_target": task.q_target,
        "poster_id": task.poster_id,
        "payload": task.payload,
    }


def gold_to_dict(task: Task) -> dict[str, Any]:
    """Extract the gold answer from a benchmark task payload."""
    p = task.payload
    if task.skill == "sql":
        return {"rows": p.get("gold_rows")}
    if task.skill == "extraction":
        return {"fields": p.get("gold", {})}
    if task.skill == "code":
        return {"tests": p.get("tests", [])}
    return {"text": p.get("gold", "")}


def seed_market(
    seed: int = 1,
    n_per_skill: int = 50,
    outdir: str = "benchmarks",
) -> dict[str, Any]:
    """Register the roster and write the benchmark tasks + gold to disk."""
    lc = MarketLifecycle(run_id=f"seed-{seed}")
    for agent_id, tier, skills in ROSTER:
        lc.register_agent(agent_id, skills, tier)

    tasks = generate_benchmark(n_per_skill=n_per_skill, seed=seed)

    root = Path(outdir)
    (root / "tasks").mkdir(parents=True, exist_ok=True)
    (root / "gold").mkdir(parents=True, exist_ok=True)
    (root / "rubrics").mkdir(parents=True, exist_ok=True)

    tasks_path = root / "tasks" / f"benchmark-{seed}.json"
    gold_path = root / "gold" / f"benchmark-{seed}.json"
    tasks_path.write_text(json.dumps([task_to_dict(t) for t in tasks], indent=2))
    gold_path.write_text(json.dumps({t.id: gold_to_dict(t) for t in tasks}, indent=2))

    hidden = sum(1 for t in tasks if bool(t.payload.get("hidden")))
    return {
        "agents": [a[0] for a in ROSTER],
        "tasks": len(tasks),
        "hidden": hidden,
        "tasks_path": str(tasks_path),
        "gold_path": str(gold_path),
        "total_supply": str(lc.ledger.total_supply),
        "poster_balance": str(lc.ledger.get_balance("benchmark")),
        "generated_at": datetime.now(UTC).isoformat(),
        "seed": seed,
        "bootstrap_grant": str(Decimal("1000")),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m agentmarket.seed`."""
    parser = argparse.ArgumentParser(description="AgentMarket market seeder")
    parser.add_argument("--seed", type=int, default=1, help="benchmark seed")
    parser.add_argument("--n", dest="n_per_skill", type=int, default=50, help="tasks per skill")
    parser.add_argument("--outdir", default="benchmarks", help="output directory")
    args = parser.parse_args(argv)
    summary = seed_market(seed=args.seed, n_per_skill=args.n_per_skill, outdir=args.outdir)
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

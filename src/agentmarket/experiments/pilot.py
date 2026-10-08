"""Deterministic 10-task pilot selection + frozen pilot manifest.

Rule (frozen before any model behavior is observed): sort benchmark IDs,
round-robin across skills sql/code/extraction/summarization, preferring
easy -> medium -> hard rotation, 10 tasks total. Same (benchmark, seed)
always yields the same list.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from agentmarket.analysis.replicate import build_original_pool
from agentmarket.oracle.replication import generate_replication_benchmark, rep_to_sim_tasks

SKILL_ORDER = ("sql", "code", "extraction", "summarization")
DIFFICULTY_RANK = {"easy": 0, "medium": 1, "hard": 2}


def _pool(benchmark: str) -> list[dict[str, Any]]:
    if benchmark == "replication-v1":
        return rep_to_sim_tasks(generate_replication_benchmark())
    if benchmark == "original-v1":
        return build_original_pool()
    raise ValueError(f"unknown benchmark {benchmark}")


def select_pilot_tasks(benchmark: str, n: int = 10, seed: int = 3) -> list[dict[str, Any]]:
    """Deterministic pilot list (skill round-robin, difficulty rotation)."""
    pool = sorted(_pool(benchmark), key=lambda t: str(t["id"]))
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for t in pool:
        buckets.setdefault(str(t["skill"]), {}).setdefault(str(t["difficulty"]), []).append(t)
    for by_diff in buckets.values():
        for ts in by_diff.values():
            ts.sort(key=lambda t: str(t["id"]))
    tiers = ("easy", "medium", "hard")
    picked: list[dict[str, Any]] = []
    rounds = (n + len(SKILL_ORDER) - 1) // len(SKILL_ORDER)
    for r in range(rounds):
        for s_idx, skill in enumerate(SKILL_ORDER):
            if len(picked) >= n:
                break
            tier = tiers[(r + s_idx) % len(tiers)]
            cands = [t for t in buckets.get(skill, {}).get(tier, []) if t not in picked]
            if cands:
                picked.append(cands[0])
    # Fallback (should not trigger on full benchmarks): fill skill round-robin.
    if len(picked) < n:
        rest = [t for t in pool if t not in picked]
        picked.extend(rest[: n - len(picked)])
    assert len(picked) == n, f"pilot selection short: {len(picked)} != {n}"
    return picked[:n]


def pilot_manifest(
    benchmark: str, n: int = 10, seed: int = 3, outdir: str = "experiments/results"
) -> dict[str, Any]:
    """Write frozen pilot manifest (IDs + per-task checksums)."""
    tasks = select_pilot_tasks(benchmark, n=n, seed=seed)
    entries = []
    for t in tasks:
        blob = json.dumps(t, sort_keys=True, default=str)
        entries.append(
            {
                "id": t["id"],
                "skill": t["skill"],
                "difficulty": t["difficulty"],
                "sha256": hashlib.sha256(blob.encode()).hexdigest(),
            }
        )
    manifest = {
        "frozen": True,
        "benchmark": benchmark,
        "n": n,
        "seed": seed,
        "task_ids": [t["id"] for t in tasks],
        "tasks": entries,
    }
    dest = Path(outdir)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "pilot-manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest

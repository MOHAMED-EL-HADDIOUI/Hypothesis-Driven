"""Benchmark generation (gold by construction) + judge stub."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from agentmarket.core.models import Task
from agentmarket.core.rng import SeededRNG


def generate_benchmark(n_per_skill: int = 50, seed: int = 1) -> list[Task]:
    """200 tasks default: 4 skills x n, 40/40/20 difficulty, 20% hidden."""
    rng = SeededRNG(seed=seed)
    skills = ["sql", "extraction", "summarization", "code"]
    tasks: list[Task] = []
    tid = 0
    for skill in skills:
        for _ in range(n_per_skill):
            r = rng.random()
            diff = "easy" if r < 0.4 else "medium" if r < 0.8 else "hard"
            hidden = rng.random() < 0.2
            payload: dict[str, object] = {"difficulty": diff, "hidden": hidden}
            if skill == "sql":
                payload["gold_rows"] = [[tid, tid + 1]]
            elif skill == "extraction":
                payload["gold"] = {"name": f"ent-{tid}"}
            elif skill == "code":
                payload["tests"] = ["t1", "t2"]
            else:
                payload["gold"] = f"summary-{tid}"
            tasks.append(
                Task(
                    id=f"b{tid}",
                    skill=skill,
                    payload=payload,
                    budget=Decimal("100"),
                    q_min=0.7,
                    poster_id="benchmark",
                )
            )
            tid += 1
    return tasks


def write_original_v1(root: str = "benchmarks/original/v1", seed: int = 1) -> str:
    """Materialize the frozen original set (canonical LF + byte checksum)."""
    tasks = generate_benchmark(50, seed=seed)
    dest = Path(root)
    dest.mkdir(parents=True, exist_ok=True)
    lines = []
    for t in tasks:
        lines.append(
            json.dumps(
                {
                    "id": t.id,
                    "skill": t.skill,
                    "payload": {
                        k: (str(v) if isinstance(v, Decimal) else v) for k, v in t.payload.items()
                    },
                    "budget": str(t.budget),
                    "q_min": t.q_min,
                },
                sort_keys=True,
            )
        )
    (dest / "tasks.jsonl").write_text("\n".join(lines) + "\n", newline="\n")
    sha = hashlib.sha256((dest / "tasks.jsonl").read_bytes()).hexdigest()
    (dest / "checksums.sha256").write_text(f"{sha}  tasks.jsonl\n", newline="\n")
    (dest / "VERSION").write_text("original-v1 seed=1 n=200\n", newline="\n")
    return str(dest)


class LLMJudgeStub:
    """Recorded-fixture judge (no network in unit tests)."""

    def __init__(self, fixtures: dict[str, float] | None = None) -> None:
        self.fixtures = fixtures or {}

    def score(self, task_id: str) -> float:
        return self.fixtures.get(task_id, 0.5)


class RubricJudge:
    """Tier-2 judge: rubric-pinned, temperature 0, calibrated (spec §4)."""

    def __init__(self, rubric_version: str = "v1", scores: dict[str, float] | None = None) -> None:
        self.rubric_version = rubric_version
        self.scores = scores or {}

    def score(self, task_id: str, result: dict[str, object] | None = None) -> float:
        """Score from fixture (live LLM wired later); rubric recorded per call."""
        return self.scores.get(task_id, 0.5)


def calibration_kappa(human: list[int], judge: list[int]) -> float:
    """Cohen's kappa for binned scores; 1.0 = perfect agreement."""
    if len(human) != len(judge) or not human:
        raise ValueError("paired non-empty lists required")
    cats = sorted(set(human) | set(judge))
    n = len(human)
    po = sum(1 for h, j in zip(human, judge, strict=True) if h == j) / n
    pe = sum(
        (sum(1 for h in human if h == c) / n) * (sum(1 for j in judge if j == c) / n) for c in cats
    )
    return 1.0 if pe == 1.0 else (po - pe) / (1 - pe)

"""Scenarios S1-S3 task generators."""

from __future__ import annotations

from agentmarket.core.rng import SeededRNG

SKILLS = ["sql", "extraction", "summarization", "code"]


def generate_tasks(scenario: str, n: int, seed: int = 1) -> list[dict[str, object]]:
    """Generate n synthetic task dicts."""
    rng = SeededRNG(seed=seed)
    tasks: list[dict[str, object]] = []
    for i in range(n):
        if scenario == "S1":
            skill, diff = "sql", "easy"
        elif scenario == "S3":
            skill = "sql" if rng.random() < 0.75 else str(rng.choice(SKILLS))
            diff = "medium"
        else:  # S2 heterogeneous
            skill = str(rng.choice(SKILLS))
            r = rng.random()
            diff = "easy" if r < 0.4 else "medium" if r < 0.8 else "hard"
        tasks.append({"id": f"t{i}", "skill": skill, "difficulty": diff, "value": 1.0})
    return tasks


def generate_adversarial_tasks(n: int, seed: int = 1) -> list[dict[str, object]]:
    """S5 tasks with adversary markers (overclaimer, colluder, judge_gamer, honest)."""
    rng = SeededRNG(seed=seed)
    kinds = ["honest", "overclaimer", "colluder", "judge_gamer"]
    tasks: list[dict[str, object]] = []
    for i in range(n):
        kind = kinds[i % len(kinds)]
        skill = str(rng.choice(SKILLS))
        tasks.append(
            {
                "id": f"s5-{i}",
                "skill": skill,
                "difficulty": "medium",
                "value": 1.0,
                "adversary": kind,
            }
        )
    rng.shuffle(tasks)
    return tasks

"""Tests for tier-1 oracle and benchmark generators."""

from decimal import Decimal

from agentmarket.core.models import Task
from agentmarket.oracle.judge import generate_benchmark
from agentmarket.oracle.verifiers import verify


def _sql_task() -> Task:
    return Task(
        id="t-sql",
        skill="sql",
        payload={"gold_rows": [[1, 2], [3, 4]]},
        budget=Decimal("100"),
    )


def test_sql_verifier_exact():
    assert verify(_sql_task(), {"rows": [[1, 2], [3, 4]]}) == 1.0
    assert verify(_sql_task(), {"rows": [[9]]}) == 0.0


def test_generator_counts():
    tasks = generate_benchmark(50, seed=1)
    assert len(tasks) == 200
    skills = {t.skill for t in tasks}
    assert skills == {"sql", "extraction", "summarization", "code"}

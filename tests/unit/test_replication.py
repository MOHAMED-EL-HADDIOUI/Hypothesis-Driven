"""Tests for the independent replication benchmark (v1)."""

from agentmarket.oracle.judge import generate_benchmark
from agentmarket.oracle.replication import (
    REPLICATION_VERSION,
    generate_replication_benchmark,
    rep_to_sim_tasks,
)
from agentmarket.oracle.verifiers import verify


def test_counts_and_dimensions():
    tasks = generate_replication_benchmark(seed=7)
    assert len(tasks) == 200
    by_skill = {}
    for t in tasks:
        by_skill.setdefault(t.skill, []).append(t)
    assert set(by_skill) == {"sql", "extraction", "summarization", "code"}
    for skill, ts in by_skill.items():
        assert len(ts) == 50, skill
        diffs = [t.payload["difficulty"] for t in ts]
        assert (
            diffs.count("easy") == 20 and diffs.count("medium") == 20 and diffs.count("hard") == 10
        )
        assert sum(1 for t in ts if t.payload["hidden"]) == 10


def test_ids_unique_and_versioned():
    tasks = generate_replication_benchmark(seed=7)
    ids = [t.id for t in tasks]
    assert len(set(ids)) == 200
    assert all(i.startswith("rep-") for i in ids)
    assert REPLICATION_VERSION == "rep-v1"


def test_no_overlap_with_original():
    orig = generate_benchmark(50, seed=1)
    rep = generate_replication_benchmark(seed=7)
    assert {t.id for t in orig}.isdisjoint({t.id for t in rep})
    orig_gold = {repr(sorted(t.payload.items())) for t in orig}
    rep_gold = {repr(sorted(t.payload.items())) for t in rep}
    assert orig_gold.isdisjoint(rep_gold)


def test_gold_verifies_and_sim_mapping():
    tasks = generate_replication_benchmark(seed=7)
    sql = next(t for t in tasks if t.skill == "sql" and t.payload["difficulty"] == "easy")
    assert verify(sql, {"rows": sql.payload["gold_rows"]}) == 1.0
    assert verify(sql, {"rows": [["wrong"]]}) == 0.0
    sim = rep_to_sim_tasks(tasks)
    assert len(sim) == 200
    assert {d["difficulty"] for d in sim} == {"easy", "medium", "hard"}

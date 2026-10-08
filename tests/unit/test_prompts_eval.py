"""Tests for prompt registry, eval harness, cost reconciliation."""

from agentmarket.analysis.reconcile import reconcile_audit
from agentmarket.oracle.eval_harness import compare_versions, evaluate_version
from agentmarket.oracle.judge import generate_benchmark
from agentmarket.oracle.prompts import get_version, render, spec
from agentmarket.oracle.replication import generate_replication_benchmark


def _rep_tasks():

    return [{"payload": t.payload} for t in generate_replication_benchmark()[:20]]


def test_prompt_spec_pinned_and_render_stable():
    s = spec("sql")
    assert s.version == "SQL-v1" and s.owner == "research"
    assert set(s.input_schema) >= {"question", "table"}
    assert len(s.template_hash) == 16 and s.changelog
    t1 = render("sql", {"question": "Q", "table": "T"})
    assert t1 == render("sql", {"question": "Q", "table": "T"})
    assert get_version("judge") == "JUDGE-v1"


def test_eval_harness_structural_metrics():
    tasks = [{"payload": t.payload} for t in generate_benchmark(5)[:10]]
    out = evaluate_version("sql", tasks)
    assert out["render_failures"] == 0 and out["n"] == 10
    assert out["est_input_tokens"] >= 0
    same = compare_versions("sql", "SQL-v1", "SQL-v1", tasks)
    assert same["identical"] is True
    try:
        compare_versions("sql", "SQL-v0", "SQL-v1", tasks)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown versions must be rejected")


def test_reconciliation_marks_estimates():
    audit = [
        {
            "task_id": "t1",
            "kind": "model",
            "estimated": 0.01,
            "actual": 0.012,
            "usage_known": True,
            "billable": True,
        },
        {
            "task_id": "t2",
            "kind": "model",
            "estimated": 0.01,
            "actual": 1.0,
            "usage_known": False,
            "billable": True,
        },
    ]
    rep = reconcile_audit(audit, "v-test")
    assert rep["total_actual"] == 1.012
    assert len(rep["estimated_only"]) == 1  # unknown usage labeled, never hidden

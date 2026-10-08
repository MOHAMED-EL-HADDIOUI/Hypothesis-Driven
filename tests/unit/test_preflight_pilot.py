"""Tests for preflight, prompt registry, pilot selection."""

import pytest

from agentmarket.experiments.modes import LiveNotReadyError
from agentmarket.experiments.pilot import pilot_manifest, select_pilot_tasks
from agentmarket.experiments.preflight import preflight
from agentmarket.oracle.prompts import PROMPT_VERSIONS, get_version, render


def test_preflight_denied_today_and_format():
    rep = preflight({"mode": "live"}, {"status": "PENDING"})
    assert rep["result"] == "LIVE EXECUTION DENIED"
    assert "LIVE PREFLIGHT" in rep["human"]
    for row in (
        "Protocol:",
        "Provider:",
        "Budget:",
        "Benchmark:",
        "Pricing:",
        "Judge:",
        "Credentials:",
        "Confirmation:",
    ):
        assert row in rep["human"]
    assert "BLOCKED" in rep["human"]
    with pytest.raises(LiveNotReadyError):
        preflight({"mode": "live"}, {"status": "PENDING"}, strict=True)


def test_prompt_registry_versions_and_render():
    assert set(PROMPT_VERSIONS) >= {"sql", "extraction", "summarization", "code", "judge"}
    assert get_version("sql").startswith("SQL-v")
    text = render("sql", {"question": "Q?", "table": "t"})
    assert "Q?" in text and "SQL-v1" in text
    with pytest.raises(KeyError):
        render("nosuchskill", {})


def test_pilot_selection_deterministic_and_frozen(tmp_path):
    a = select_pilot_tasks("original-v1", n=10, seed=3)
    b = select_pilot_tasks("original-v1", n=10, seed=3)
    assert [t["id"] for t in a] == [t["id"] for t in b]
    skills = sorted(t["skill"] for t in a)
    assert skills.count("sql") >= 2 and skills.count("code") >= 2
    assert len({t["difficulty"] for t in a}) >= 2
    mp = pilot_manifest("original-v1", outdir=str(tmp_path))
    assert mp["frozen"] is True and len(mp["task_ids"]) == 10

"""Tests for Tier-2/3 judge, audits, spend caps, kill switch."""

import pytest

from agentmarket.agents.caps import KillSwitchError, SpendLedger
from agentmarket.oracle.audit import audit_sample, flag_disagreement
from agentmarket.oracle.judge import LLMJudgeStub, RubricJudge, calibration_kappa


def test_rubric_judge_uses_rubric_version():
    j = RubricJudge(rubric_version="v3", scores={"t1": 0.8})
    assert j.score("t1", result={"text": "x"}) == 0.8
    assert j.rubric_version == "v3"


def test_kappa_perfect_agreement_is_one():
    assert calibration_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0


def test_audit_samples_ten_percent():
    ids = [f"t{i}" for i in range(100)]
    assert len(audit_sample(ids, seed=1)) == 10


def test_disagreement_flag_threshold():
    assert flag_disagreement(0.9, 0.5) is True
    assert flag_disagreement(0.9, 0.85) is False


def test_spend_cap_and_kill_switch():
    ledger = SpendLedger(max_usd_per_task=0.50, max_usd_per_run=1.00, kill_switch=True)
    ledger.charge("run1", "t1", 0.50)
    with pytest.raises(KillSwitchError):
        ledger.charge("run1", "t2", 0.60)
    assert LLMJudgeStub is not None

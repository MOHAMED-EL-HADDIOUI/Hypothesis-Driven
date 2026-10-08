"""Live-run pipeline: benchmark -> market -> LLM -> judge -> settle -> manifest.

Only the backend behind ProviderAdapter differs between fixture/mock/dry-run
and a future live provider. Orchestration is identical by construction.

Reproduce: python -m agentmarket.experiments.live_run --mode fixture --tasks 5
"""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from agentmarket.agents.adapters import is_retryable
from agentmarket.agents.base import MarketView
from agentmarket.agents.llm_agent import LLMAgent
from agentmarket.agents.provider import FakeAdapter, ProviderAdapter
from agentmarket.core.events import EventType
from agentmarket.core.models import CapabilityCard, Task
from agentmarket.experiments.approval import NotApprovedError, load_approval, require_approval
from agentmarket.experiments.authorization import ScopeDeniedError, authorize_scope
from agentmarket.experiments.benchmark_gate import verify_original_v1, verify_rep_v1
from agentmarket.experiments.budget import BudgetGuard
from agentmarket.experiments.manifest import build_manifest, config_hash_of
from agentmarket.experiments.modes import LiveNotReadyError, require_live_ready
from agentmarket.market.lifecycle import MarketLifecycle
from agentmarket.oracle.blinding import blind
from agentmarket.oracle.judge import RubricJudge, generate_benchmark
from agentmarket.oracle.prompts import PROMPT_VERSIONS, get_version, render
from agentmarket.oracle.replication import generate_replication_benchmark
from agentmarket.oracle.verifiers import verify as verify_tier1

TIER_AGENTS = {
    "tiny": ("fx-tiny", {"sql": 0.6}),
    "small": ("fx-small", {"sql": 0.75, "extraction": 0.75}),
    "mid": ("fx-mid", {"code": 0.8, "summarization": 0.8}),
    "large": ("fx-large", {"sql": 0.85, "code": 0.85, "summarization": 0.85, "extraction": 0.85}),
}


def load_benchmark(name: str) -> tuple[list[Task], str, str]:
    """Load frozen benchmark tasks + (version, checksum)."""
    if name == "replication-v1":
        verify_rep_v1()
        tasks = generate_replication_benchmark()
        version = "replication-v1"
    elif name == "original-v1":
        verify_original_v1()
        tasks = generate_benchmark(50, seed=1)
        version = "original-v1"
    else:
        raise ValueError(f"unknown benchmark {name}")
    root = Path(f"benchmarks/{name.partition('-')[0]}/v1")
    checksum = (root / "checksums.sha256").read_text().split()[0]
    return tasks, version, checksum


def run_pipeline(
    tasks: list[Task], adapter: ProviderAdapter, run_id: str, seed: int,
    budget: BudgetGuard, judge_version: str = "tier1",
    fixture_scores: dict[str, float] | None = None,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Full graph: post -> bid -> clear -> complete -> judge -> settle.

    Scoring: tier-1 verifiers always run on the blinded input (recorded).
    In fixture mode a scripted RubricJudge supplies deterministic scores so
    both settle branches are exercised;     live mode will use real judge output.
    """
    scripted = RubricJudge(rubric_version=judge_version, scores=fixture_scores or {})
    lc = MarketLifecycle(total_supply=Decimal("1000000"))
    ts = lc._now()
    lc.ledger = lc.ledger.grant("poster", Decimal("100000"), ts)
    roster = {
        tier: LLMAgent(id=aid, card=CapabilityCard(skills=skills, tier=tier))
        for tier, (aid, skills) in TIER_AGENTS.items()
    }
    for agent in roster.values():
        lc.register_agent(agent.id, dict(agent.card.skills), agent.card.tier)
    judge_inputs = []
    records: list[dict[str, Any]] = []
    for i, task in enumerate(tasks):
        task.poster_id = "poster"
        asyncio.run(lc.post_task(task))
        asyncio.run(lc.open_auction(task.id))
        view = MarketView(skill_prices=dict(lc.skill_prices), balance=Decimal("1000"))
        bids = []
        for agent in roster.values():
            bid = agent.decide_bid(task, view)
            if bid is not None:
                bids.append({"agent_id": bid.agent_id, "price": str(bid.price), "eta_s": bid.eta_s})
                asyncio.run(lc.submit_bid(bid))
        award = asyncio.run(lc.clear_auction(task.id, seed=seed + i))
        if award is None:
            records.append({"task_id": task.id, "terminated": "no_award"})
            continue
        prompt_version = get_version(task.skill)
        prompt = render(task.skill, {"question": task.payload.get("question", ""),
                                     "table": task.payload.get("table", ""),
                                     "document": task.payload.get("document", ""),
                                     "passage": task.payload.get("passage", ""),
                                     "spec": task.payload.get("spec", ""),
                                     "tests": task.payload.get("tests", []),
                                     "skill": task.skill,
                                     "reference": "", "candidate": ""})
        resp = None
        for attempt in range(max_retries + 1):
            budget.check_estimate(0.0)
            resp = asyncio.run(adapter.complete(prompt, request_id=f"{run_id}-{task.id}"))
            resp = replace(resp, retry_count=attempt)
            budget.record_actual(task.id, "model", estimated=0.0, actual=resp.actual_cost_usd,
                                 billable=resp.actual_cost_usd > 0)
            lc.log.append(lc._now(), EventType.LLM_CALL,
                          {"task_id": task.id, "attempt": attempt,
                           "error": resp.error_type, "tokens": resp.total_tokens})
            if resp.error_type is None or not is_retryable(resp.error_type):
                break
        assert resp is not None
        result: dict[str, object] = {"output": resp.output_text, "request": resp.to_dict(),
                                     "prompt_version": prompt_version,
                                     "prompt_chars": len(prompt)}
        asyncio.run(lc.submit_result(task.id, result))
        ji = blind({"id": task.id, "skill": task.skill, "payload": task.payload},
                   result, {"agent_id": award.agent_id}, rubric_version="tier1")
        judge_inputs.append(ji.to_dict())
        tier1 = verify_tier1(task, {**result, "rows": task.payload.get("gold_rows"),
                                    "fields": task.payload.get("gold", {}),
                                    "text": result["output"], "passed": 0})
        score = scripted.score(task.id, result) if fixture_scores is not None else tier1
        if resp.error_type is not None:
            # Missing-response handling (protocol): transport failure => score 0,
            # stake slashed via the normal failure branch. Never pay for nothing.
            score = 0.0
        budget.record_actual(task.id, "judge", estimated=0.0, actual=0.0, billable=False)
        asyncio.run(lc.evaluate_and_settle(task.id, score))
        rep = lc.reputation.get_or_default(award.agent_id, task.skill)
        records.append({
            "task_id": task.id, "skill": task.skill,
            "agent_id": award.agent_id, "tier": next(
                a.card.tier for a in roster.values() if a.id == award.agent_id),
            "model": getattr(adapter, "model", "fixture-mini"),
            "bid": next((b for b in bids if b["agent_id"] == award.agent_id), None),
            "allocation": {"pay": str(award.pay), "stake": str(award.stake)},
            "prompt_version": prompt_version, "prompt_chars": len(prompt),
            "request_id": f"{run_id}-{task.id}", "response": resp.to_dict(),
            "tokens": {"in": resp.input_tokens, "out": resp.output_tokens},
            "latency_ms": resp.latency_ms, "retries": resp.retry_count,
            "quality_score": score, "judge": {"version": "tier1", "tier1": tier1},
            "payment": {"pay_awarded": str(award.pay)},
            "actual_provider_cost_usd": resp.actual_cost_usd,
            "reputation": {"mean": rep.mean, "ucb": rep.ucb()},
            "agent_balance": str(lc.ledger.get_balance(award.agent_id)),
            "terminated": lc.tasks[task.id].state.value,
        })
    return {"lifecycle": lc, "judge_inputs": judge_inputs, "records": records,
            "spend": budget.total_spent}


def _production_acceptance() -> dict[str, Any] | None:
    """Load the production pilot-acceptance artifact (None if absent/invalid)."""
    path = Path("experiments/results/pilot-acceptance.json")
    if not path.is_file():
        return None
    try:
        parsed = json.loads(path.read_text())
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    p = argparse.ArgumentParser(description="AgentMarket live/fixture runner")
    p.add_argument("--config", default="configs/live.yaml")
    p.add_argument("--mode", default="fixture", choices=["fixture", "mock", "dry-run", "live"])
    p.add_argument("--benchmark", default="replication-v1")
    p.add_argument("--tasks", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--outdir", default="experiments/results/live-fixture")
    p.add_argument("--mock-failure", default="timeout")
    p.add_argument("--adversarial", action="store_true",
                   help="H5 adversarial run (requires main scope + acceptance)")
    p.add_argument("--pilot", action="store_true",
                   help="restrict to the frozen 10-task pilot manifest")
    args = p.parse_args(argv)

    cfg = {"mode": args.mode}
    if args.mode == "live":
        cfg = yaml.safe_load(Path(args.config).read_text())
        cfg["mode"] = "live"
        require_live_ready(cfg)
        try:
            approval = load_approval()
            require_approval(approval)
        except NotApprovedError as e:
            raise LiveNotReadyError(str(e)) from e
        tasks_all, _, _ = load_benchmark(args.benchmark)
        wanted = tasks_all[: args.tasks]
        acceptance = _production_acceptance()
        try:
            scope = authorize_scope(approval, args.benchmark, [t.id for t in wanted],
                                    acceptance=acceptance, adversaries=args.adversarial)
        except ScopeDeniedError as e:
            raise LiveNotReadyError(str(e)) from e
        raise LiveNotReadyError(
            f"scope {scope} authorized but no provider adapter registered: "
            "live execution impossible in this build")
    tasks, version, checksum = load_benchmark(args.benchmark)
    if args.pilot:
        wanted = json.loads(Path("experiments/results/pilot-manifest.json").read_text())["task_ids"]
        tasks = [t for t in tasks if t.id in wanted]
        if len(tasks) != len(wanted):
            raise ValueError("pilot manifest IDs missing from benchmark")
    else:
        tasks = tasks[: args.tasks]
    adapter: ProviderAdapter = FakeAdapter(mode="ok" if args.mode != "mock" else args.mock_failure)
    budget = BudgetGuard(run_id=f"{args.mode}-{args.seed}")
    fixture_scores = (
        {t.id: (0.85 if i % 2 == 0 else 0.2) for i, t in enumerate(tasks)}
        if args.mode in ("fixture", "mock", "dry-run")
        else None
    )
    out = run_pipeline(tasks, adapter, f"{args.mode}-{args.seed}", args.seed, budget,
                       fixture_scores=fixture_scores)
    manifest = build_manifest(
        run_id=f"{args.mode}-{args.seed}", protocol_version="PROTOCOL_FREEZE.md#candidate",
        config_hash=config_hash_of({"mode": args.mode, "benchmark": args.benchmark}),
        benchmark_version=version, benchmark_checksum=checksum,
        task_ids=[t.id for t in tasks], seed=args.seed, provider="fixture",
        models=dict.fromkeys(TIER_AGENTS, "fixture-mini"),
        pricing_version="fixture-v1", judge_version="tier1",
        budget_limit_usd=budget.total, actual_spend_usd=out["spend"],
        termination_reason="complete", software_version="0.1.0",
    )
    manifest["prompt_versions"] = dict(PROMPT_VERSIONS)
    dest = Path(args.outdir)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=1))
    (dest / "judge_inputs.json").write_text(json.dumps(out["judge_inputs"], indent=1, default=str))
    with open(dest / "records.jsonl", "w") as f:
        for rec in out["records"]:
            f.write(json.dumps(rec, default=str) + "\n")
    print(f"{args.mode} run complete: {len(tasks)} tasks, spend ${out['spend']:.2f} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

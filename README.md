<div align="center">

<img src="docs/logo.svg" alt="Hypothesis-Driven logo" width="128" />

# Hypothesis-Driven

**Prices as control.** A hypothesis-driven research project into multi-agent
systems where heterogeneous AI agents are coordinated by an internal market —
budgets, auctions, prices, reputation — instead of a central manager.
Its reference implementation is the **AgentMarket** engine.

[![CI](https://github.com/MOHAMED-EL-HADDIOUI/Hypothesis-Driven/actions/workflows/ci.yml/badge.svg)](https://github.com/MOHAMED-EL-HADDIOUI/Hypothesis-Driven/actions)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/)
[![mypy strict](https://img.shields.io/badge/mypy-strict-green.svg)](https://mypy.readthedocs.io/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

*Research by [Mohamed El Haddioui](https://mohamedelhaddioui.netlify.app/) ·
[GitHub](https://github.com/MOHAMED-EL-HADDIOUI) ·
[LinkedIn](https://www.linkedin.com/in/mohamed-el-haddioui/) ·
[m.elhaddioui.ai.consultant@gmail.com](mailto:m.elhaddioui.ai.consultant@gmail.com)*

</div>

---

> **Research question** — can price signals coordinate heterogeneous AI agents
> better than a central router, on quality, cost, latency and robustness?

## Results at a glance

| Hypothesis | Simulation status | Evidence |
| ---------- | ----------------- | -------- |
| H1 · market beats best central router | ✅ Supported | +35.1% welfare, 95% CI excludes 0, replicated |
| H2 · prices adapt to demand shocks | ✅ Supported | settles same epoch, tail CV 0.000 |
| H3 · boundary on homogeneous work | ✅ Bounded | holds at `q_min=0.5`, fails ≥ 0.6 — boundary mapped |
| H4 · second-score cuts bid shading | ✅ Supported | truthful within 0.08% of optimal |
| H5 · reputation + stake ⇒ robustness | 🟡 Partial | sim decay verified; live adversaries pending |

Full reports: [`experiments/results/HYPOTHESES.md`](experiments/results/HYPOTHESES.md) ·
[`experiments/results/sweep-v3/SWEEP.md`](experiments/results/sweep-v3/SWEEP.md) ·
[`experiments/results/replication-v1/REPLICATION.md`](experiments/results/replication-v1/REPLICATION.md)

> **Status:** `TECHNICAL_READY = true` · approvals granted 2026-10-07 ·
> `PILOT_ALLOWED = true` · `MAIN_EXPERIMENT_ALLOWED = false` (needs a passing
> real pilot). Simulation ≠ empirical proof — see
> [`experiments/PHASE2_GO_NO_GO.md`](experiments/PHASE2_GO_NO_GO.md).

## Quick start

```bash
pip install -e ".[dev]"

pytest tests/unit -o addopts=""        # 178 green
ruff check src tests                   # clean
mypy src                               # strict, clean

agentmarket sim                        # S1–S3 × baselines → experiments/results/
agentmarket evaluate                   # H1–H5 verdicts from latest parquet
agentmarket serve --port 8000          # FastAPI + MCP + WS event tape

# Phase-2 gates (all offline, $0)
python -m agentmarket.experiments.phase2_check
python -m agentmarket.experiments.budget_estimate --matrix B
python -m agentmarket.experiments.live_run --mode fixture --tasks 10
```

## How it works

```
┌──────────┐  task + budget   ┌─────────────────────────────────┐
│ Posters  │ ───────────────► │          MARKET CORE            │
│ (users / │                  │ Task Registry · Auctioneer      │
│ orchestr)│ ◄── result ───── │ Escrow · Pricing Controller     │
└──────────┘                  └───────┬─────────────────┬───────┘
                          bids/awards │                 │ settle
                ┌─────────────────┐   │          ┌──────▼───────┐
                │  AGENT RUNTIME  │◄──┘          │    LEDGER    │
                │ LLM workers,    │              │ double-entry │
                │ tools via MCP   │              └──────▲───────┘
                └────────┬────────┘                     │
                         │ result           ┌───────────┴──────────┐
                         ▼                  │  REPUTATION STORE    │
                ┌─────────────────┐ score ─►│ Beta per (agent,     │
                │  ORACLE / JUDGE │         │ skill) + decay       │
                │ verifiers + LLM │         └──────────────────────┘
                │ + audits        │
                └─────────────────┘
```

Each agent bids locally from a **price signal** — no manager needs to know
every agent's skill, load, or cost. Second-score auctions make truthful
bidding near-optimal; stakes + Beta reputation punish over-claiming; shadow
prices rebalance load after demand shocks.

## Hypotheses

| ID | Claim | Decision rule |
|----|-------|---------------|
| H1 | Market beats best central router | Welfare ≥ +5% vs B2/B2b, 95% bootstrap CI > 0 |
| H2 | Prices adapt to demand shocks | Rise + settle ≤ 10 epochs, tail CV < 0.5 |
| H3 | Boundary on homogeneous work | Reported either way; holds at `q_min=0.5` |
| H4 | Second-score reduces bid shading | Truthful within 1% (near-optimal bar) |
| H5 | Reputation + stake ⇒ robustness | Over-claimer < 5% awards; churn completion ≥ 95% |

## Repository map

| Path | What lives there |
|------|------------------|
| `src/agentmarket/market/` | Auction, pricing, lifecycle (fast-path, re-auction, epoch policy) |
| `src/agentmarket/sim/` | Engine, synthetic agents, S1–S5, baselines, ablations |
| `src/agentmarket/oracle/` | Tier-1 verifiers, benchmarks, rubric judge, blinded inputs |
| `src/agentmarket/agents/` | LLM + provider adapters, strategies, routers, adversaries, spend caps |
| `src/agentmarket/experiments/` | Live runner, budget guard, manifests, gates, sweep + replication analysis |
| `src/agentmarket/api/` | FastAPI + MCP + WS tape, wired to the lifecycle |
| `benchmarks/` | Frozen original-v1 + replication-v1 (checksummed) |
| `configs/` | Frozen defaults + sweep-selected candidate (`q_min=0.5`) |
| `experiments/` | Protocol freeze, sign-off package, H1–H5 + sweep + replication reports |

Key protocol docs: [`experiments/PROTOCOL_FREEZE.md`](experiments/PROTOCOL_FREEZE.md) ·
[`experiments/PHASE2_SIGNOFF.md`](experiments/PHASE2_SIGNOFF.md) ·
[`experiments/FIRST_LIVE_RUN_RUNBOOK.md`](experiments/FIRST_LIVE_RUN_RUNBOOK.md)

## Development

```bash
make lint && make format        # ruff
make typecheck                  # mypy --strict
pytest tests/property -v        # Hypothesis property tests
pytest tests/unit/test_auction.py -v
```

## Author & contact

**Mohamed El Haddioui** — AI consultant & researcher

- 🌐 Portfolio: [mohamedelhaddioui.netlify.app](https://mohamedelhaddioui.netlify.app/)
- 💻 GitHub: [@MOHAMED-EL-HADDIOUI](https://github.com/MOHAMED-EL-HADDIOUI)
- 💼 LinkedIn: [mohamed-el-haddioui](https://www.linkedin.com/in/mohamed-el-haddioui/)
- ✉️ Email: [m.elhaddioui.ai.consultant@gmail.com](mailto:m.elhaddioui.ai.consultant@gmail.com)

## License

Apache-2.0 for code — see [LICENSE](LICENSE). Benchmark and evaluation data
are licensed separately (private until pilot acceptance).

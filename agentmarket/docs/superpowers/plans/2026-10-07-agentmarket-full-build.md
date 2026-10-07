# AgentMarket Full Build Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete AgentMarket per build-spec v0.1 so H1-H5 are evaluable from seeded simulation to API.

**Architecture:** Async lifecycle state machine wired to existing pure Ledger/Auction/Pricing/Reputation + EventLog; synthetic sim first, then tier-1 oracle, LLM adapter, risk, FastAPI+MCP, analysis. One core shared by sim/live via Clock/Agent adapters.

**Tech Stack:** Python 3.12 + asyncio, Pydantic v2, FastAPI, NumPy/Polars/DuckDB, pytest/Hypothesis, ruff/mypy-strict.

**Spec:** `C:\Users\asus\OneDrive\Desktop\hypothesis-driven\agentmarket-build-spec.md` (§2 lifecycle, §3 mechanism, §6 data model, §7 API, §10 experiments, §15 build order steps 7-12)

## Global Constraints

- Money is `Decimal` everywhere, never float — spec §15 Rules.
- No I/O in mechanism code (`auction`, `pricing`, `reputation`) — pure functions, no global state.
- Every random draw uses injected `SeededRNG`; every time read uses injected `Clock`.
- Every state change emits an event to `EventLog`; state rebuildable from log.
- Never call a live LLM in unit tests — use recorded fixtures.
- Coverage ≥90% on `market/`, `ledger/`, `reputation/`.
- Ledger: `serializable` intent, `idem_key` on every transfer, conservation Σ balances = M.

## Review Focus

- Poster refund goes to poster, not treasury, on partial payment — expect `escrow == pay + refund` and poster balance +refund.
- Auction with single feasible bid still charges ≥ ask via reserve — expect `ask <= pay <= budget`.
- Re-auction after failure reuses locked escrow without double-charging poster — expect poster charged once across 2 retries.
- Cold-start agent with inflated card loses award share within 50 tasks — expect UCB optimism then evidence override.
- Demand shock 3x causes price rise then CV<0.5, no sustained oscillation — expect `PricingController` eta-halving triggers.

---

### Task 1: Market lifecycle + escrow refund fix

**Files:**
- Modify: `src/agentmarket/ledger/ledger.py:191-224` (`release_escrow` refund dst)
- Create: `src/agentmarket/market/lifecycle.py`
- Test: `tests/unit/test_lifecycle.py`

**Interfaces:**
- Consumes: `Ledger.create_escrow/release_escrow/stake/slash_stake/return_stake`, `TransferService.calculate_stake/calculate_payment_factor/settle_success/settle_failure`, `clear_second_score(task,bids,q_hat,weights,seed)`, `EventLog.append`, `Clock.now`, `TaskState`
- Produces: `class MarketLifecycle(cfg)`, `async def post_task(task: Task, poster_id: str) -> Task`, `async def open_auction(task_id: str) -> None`, `async def submit_bid(bid: Bid) -> None`, `async def clear_auction(task_id: str, seed: int) -> Award | None`, `async def submit_result(task_id: str, result: dict) -> None`, `async def evaluate_and_settle(task_id: str, score: float) -> None`

- [ ] **Step 1: Write the failing test**

```python
def test_release_refunds_poster_not_treasury():
    assert ledger.get_balance("poster1") == Decimal("420")  # 500-100+20 refund
def test_full_lifecycle_settles():
    assert task.state == TaskState.SETTLED
    assert escrow_balance == Decimal("0")
def test_failure_reauction_keeps_escrow():
    assert task.state == TaskState.FAILED
    assert escrow_balance == Decimal("100")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_lifecycle.py -v`
Expected: FAIL with "No module named agentmarket.market.lifecycle" / refund mismatch

- [ ] **Step 3: Implement `release_escrow(task_id, agent_id, poster_id, pay_amount, refund_amount, ts)` fix + `MarketLifecycle` in `src/agentmarket/market/lifecycle.py`**

Fix `ledger.py:210-222` to accept `poster_id: str` and transfer refund to poster. Lifecycle holds `ledger: Ledger`, `reputation: ReputationStore`, `prices: dict`, `log: EventLog`, `clock: Clock`. State transitions emit `TASK_POSTED/AUCTION_OPENED/BID_SUBMITTED/AUCTION_CLEARED/TASK_AWARDED/RESULT_SUBMITTED/EVALUATION_DONE/PAYMENT_SETTLED/STAKE_SLASHED`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_lifecycle.py tests/unit/test_ledger.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/market/lifecycle.py src/agentmarket/ledger/ledger.py tests/unit/test_lifecycle.py
git commit -m "feat: add market lifecycle with poster refund fix"
```

### Task 2: Simulator (engine, synthetic agents, baselines, scenarios S1-S3, metrics)

**Files:**
- Create: `src/agentmarket/sim/engine.py`, `src/agentmarket/sim/synthetic.py`, `src/agentmarket/sim/baselines.py`, `src/agentmarket/sim/scenarios.py`, `src/agentmarket/sim/metrics.py`
- Test: `tests/unit/test_sim.py`

**Interfaces:**
- Consumes: `MarketLifecycle`, `SeededRNG.spawn`, `SimulationClock.advance`, `ScoreWeights`, `ReputationStore.get_quality(use_ucb=True)`
- Produces: `def run_simulation(cfg: dict, seed: int) -> dict` (returns `{"welfare": float, "events": list, "prices": dict}`), `class SyntheticAgent(id, theta: dict[str,float], cost_base: float, strategy: str)`, `def baseline_assign(method: str, task: Task, agents: list) -> str`, `WELFARE(task, score, cost) = task.value*score - cost`

- [ ] **Step 1: Write the failing test**

```python
def test_sim_runs_s1_stable():
    out = run_simulation({"scenario": "S1", "methods": ["B1", "M"], "tasks": 20}, seed=1)
    assert "welfare" in out and out["events"]
def test_welfare_formula():
    assert welfare(task_v1, 0.8, 10.0) == pytest.approx(0.8 - 10.0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_sim.py -v`
Expected: FAIL with "No module named agentmarket.sim"

- [ ] **Step 3: Implement `run_simulation`, `SyntheticAgent.decide_bid/execute`, baselines B0/B1/B2b/B3, S1-S3 generators, `metrics.compute` in `src/agentmarket/sim/*.py`**

Synthetic `est_cost` via EMA per (skill,difficulty); truthful `price=est_cost*(1+m)`; B2b = central bandit on same reputation; B3 = oracle-greedy on true theta. Emit manifest dict with git SHA/config hash/seeds.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_sim.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/sim tests/unit/test_sim.py
git commit -m "feat: add simulator with baselines and S1-S3"
```

### Task 3: Oracle tier-1 + benchmark generators (gold by construction)

**Files:**
- Create: `src/agentmarket/oracle/verifiers.py`, `src/agentmarket/oracle/judge.py`, `benchmarks/generators.py`
- Test: `tests/unit/test_oracle.py`

**Interfaces:**
- Consumes: `Task.payload: dict`, `Task.skill: str`
- Produces: `def verify(task: Task, result: dict) -> float` (score in [0,1]), `def generate_benchmark(n_per_skill: int, seed: int) -> list[Task]`, `class LLMJudgeStub` (records fixture, no network in unit tests)

- [ ] **Step 1: Write the failing test**

```python
def test_sql_verifier_exact():
    assert verify(sql_task, {"rows": gold_rows}) == 1.0
def test_generator_counts():
    tasks = generate_benchmark(50, seed=1)
    assert len(tasks) == 200
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_oracle.py -v`
Expected: FAIL with "No module named agentmarket.oracle"

- [ ] **Step 3: Implement `verify` (unit-test harness, JSON-schema, exact/regex, SQL equality) + `generate_benchmark` (4 skills×n, 40/40/20 difficulty, 20% hidden flag) in `src/agentmarket/oracle/*.py`**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_oracle.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/oracle benchmarks tests/unit/test_oracle.py
git commit -m "feat: add tier1 oracle and benchmark generators"
```

### Task 4: LLM adapter + LLM agents + B2 router (recorded fixtures)

**Files:**
- Create: `src/agentmarket/agents/base.py`, `src/agentmarket/agents/llm_agent.py`, `src/agentmarket/agents/strategies.py`, `src/agentmarket/agents/router.py`
- Test: `tests/unit/test_llm_agent.py`

**Interfaces:**
- Consumes: `CapabilityCard`, `MarketView(skill_prices, resource_prices, balance, reputation, queue_len)`, `verify`
- Produces: `class LLMClient(Protocol): async def complete(prompt: str) -> str`, `class LLMAgent.decide_bid(task, view) -> Bid | None`, `async def execute(task, tools) -> dict`, `def central_router_pick(task, agents, cards) -> str` (B2)

- [ ] **Step 1: Write the failing test**

```python
def test_llm_agent_bids_with_fixture():
    assert bid.price >= Decimal("0") and bid.price <= task.budget
def test_b2_picks_registered_agent():
    assert pick in agent_ids
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_llm_agent.py -v`
Expected: FAIL with "No module named agentmarket.agents"

- [ ] **Step 3: Implement `LLMClient` (tiers from `configs/default.yaml`, caching, spend caps `max_usd_per_task/run`), `decide_bid` (`est_cost=(tok_in*p_in+tok_out*p_out)*λ*credits_per_usd+tool_cost`), strategies truthful/adaptive, B2 router in `src/agentmarket/agents/*.py`**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_llm_agent.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/agents tests/unit/test_llm_agent.py
git commit -m "feat: add LLM adapter, strategies, B2 router"
```

### Task 5: Risk monitor + adversaries + S4-S5

**Files:**
- Create: `src/agentmarket/risk/collusion.py`, `src/agentmarket/risk/anomaly.py`, `src/agentmarket/agents/adversarial.py`
- Test: `tests/unit/test_risk.py`

**Interfaces:**
- Consumes: `EventLog.get_events`, `Bid`, `Award`
- Produces: `def detect_bid_correlation(bids: list[Bid]) -> float`, `def detect_win_rotation(awards: list[Award]) -> float`, `def flag_or_freeze(agent_id: str) -> str`, `class OverClaimer/Colluder/JudgeGamer`

- [ ] **Step 1: Write the failing test**

```python
def test_colluders_flagged():
    assert detect_win_rotation(colluder_awards) > 0.8
def test_overclaimer_share_drops():
    assert award_share < 0.05
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_risk.py -v`
Expected: FAIL with "No module named agentmarket.risk"

- [ ] **Step 3: Implement read-only detectors + `RISK_FLAG_RAISED/AGENT_FROZEN` events, adversaries A7-A9, churn S4 in `src/agentmarket/risk/*.py`**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_risk.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/risk src/agentmarket/agents/adversarial.py tests/unit/test_risk.py
git commit -m "feat: add risk monitor and adversarial agents"
```

### Task 6: API + MCP + WS stream

**Files:**
- Create: `src/agentmarket/api/routes.py`, `src/agentmarket/api/mcp_server.py`, `src/agentmarket/api/ws.py`
- Test: `tests/unit/test_api.py`

**Interfaces:**
- Consumes: `MarketLifecycle`, `ReputationStore`, `Ledger`
- Produces: `POST /v1/agents|/v1/tasks|/v1/tasks/{id}/bids|/v1/tasks/{id}/result`, `GET /v1/tasks|/v1/tasks/{id}|/v1/market/prices|/v1/agents/{id}`, `WS /v1/stream`, MCP `list_open_tasks/submit_bid/submit_result/get_prices/get_my_stats`

- [ ] **Step 1: Write the failing test**

```python
def test_post_and_bid_flow():
    assert client.post("/v1/tasks", json=...).status_code == 200
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_api.py -v`
Expected: FAIL with "No module named agentmarket.api"

- [ ] **Step 3: Implement FastAPI routes (Pydantic v2 schemas), MCP tools, WS tape from `EventLog.subscribe` in `src/agentmarket/api/*.py`**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_api.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/api tests/unit/test_api.py
git commit -m "feat: add API, MCP, WS stream"
```

### Task 7: Analysis + experiment runner (CIs, ablations)

**Files:**
- Create: `src/agentmarket/analysis/metrics.py`, `src/agentmarket/analysis/stats.py`, `src/agentmarket/sim/run.py`
- Test: `tests/unit/test_analysis.py`

**Interfaces:**
- Consumes: `EventLog.to_parquet`, experiment Parquet
- Produces: `def bootstrap_ci(xs: list[float], n: int, seed: int) -> tuple`, `def compare_paired(a: list, b: list) -> float`, `def run_experiments(config: str) -> str` (writes `experiments/results/*.parquet` + manifest)

- [ ] **Step 1: Write the failing test**

```python
def test_bootstrap_ci_covers():
    lo, hi = bootstrap_ci([1.0]*20, 1000, seed=1)
    assert lo <= 1.0 <= hi
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_analysis.py -v`
Expected: FAIL with "No module named agentmarket.analysis"

- [ ] **Step 3: Implement welfare/success/cost-per-success/latency/Gini/regret/price-CV + bootstrap/Wilcoxon + ablations (no-rep/no-stake/first-price/fixed-price/no-reserve) in `src/agentmarket/analysis/*.py`**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_analysis.py tests/unit -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/agentmarket/analysis src/agentmarket/sim/run.py tests/unit/test_analysis.py
git commit -m "feat: add analysis and experiment runner"
```

### Task 8: Dashboard stub (Market Observatory, deferred full Next.js)

**Files:**
- Create: `dashboard/README.md`, `dashboard/package.json`
- Test: manual `npm run build` passes

**Interfaces:**
- Consumes: `GET /v1/market/prices`, `WS /v1/stream`, Parquet in `experiments/results/`
- Produces: pages Overview/Markets/Auction Inspector/Agents/Ledger/Experiments/Risk per spec §12 tokens

- [ ] **Step 1: Write the failing check**

```bash
test -f dashboard/package.json || exit 1
```

- [ ] **Step 2: Run check to verify it fails**

Run: `test -f dashboard/package.json`
Expected: FAIL (no such file)

- [ ] **Step 3: Scaffold Next.js + Tailwind + ECharts with `PriceSparkline,AuctionTimeline,AgentCard,LedgerTable,EventTape,ExperimentCompare,KpiTile` stubs in `dashboard/`**

- [ ] **Step 4: Run check to verify it passes**

Run: `test -f dashboard/package.json && echo OK`
Expected: OK

- [ ] **Step 5: Commit**

```bash
git add dashboard/README.md dashboard/package.json
git commit -m "feat: scaffold dashboard observatory"
```

# AgentMarket — "Prices as Control"
**Build Spec v0.1** · working name · simulation-first · hypothesis-driven

---

## 0. TL;DR

Build a multi-agent system where **coordination is done by an internal market** (budgets, auctions, prices, reputation) instead of a central manager.

> Research question: can price signals coordinate heterogeneous AI agents better than a central router, on quality, cost, latency and robustness?

Strategy:
1. Simulate the economy with synthetic agents (cheap, thousands of runs).
2. Plug in real LLM agents on a verifiable benchmark.
3. Attack it with adversarial agents.
4. Decide go / no-go from pre-registered hypotheses (kill criteria in §13).

---

## 1. Thesis, model, hypotheses

### 1.1 Idea
In a market nobody holds all the information, yet prices summarize scarcity, capability and demand. In multi-agent systems the manager is the bottleneck: it must know every agent's skill, load and cost. Replace it with a mechanism where each agent decides locally from a **price signal**.

### 1.2 Formal model (why "prices = control")
```
Tasks j:   skill s_j, value v_j, min quality q_j, deadline d_j, resource need r_j
Agents i:  true quality θ_i,s, cost c_ij, capacity R_i
x_ij ∈ {0,1}   (task j assigned to agent i)

Planner:  max  Σ_ij x_ij · ( v_j · Q_ij − C_ij )
          s.t. Σ_i x_ij ≤ 1              (each task assigned once)
               Σ_j x_ij · r_j ≤ R_i      (capacity of each agent)

Relax the capacity constraints with multipliers λ_i ≥ 0.
Each agent then solves a small local problem given λ.
Dual ascent (tâtonnement):  λ_i ← max(0, λ_i + η · (Demand_i − R_i))
```
λ_i is the **shadow price** of capacity. The price is the control input; agents are decentralized controllers. Tasks are discrete, so convergence is only approximate: measure it, don't assume it (H2).

### 1.3 Non-goals
- No real money, no blockchain, no token speculation. Credits are coordination signals, not value.
- Not a replacement for simple fixed pipelines (the market must earn its overhead, see H3).
- Real objective is **welfare** W = Σ (value × quality − real cost), never credits earned.

### 1.4 Pre-registered hypotheses

| ID | Claim | Metric / threshold | Falsified if |
|---|---|---|---|
| H1 | Market beats the best central router when agents and tasks are heterogeneous | Welfare W in S2: ≥ +5% vs best of B2/B2b, 95% bootstrap CI > 0 | CI includes 0 on two independent task sets |
| H2 | Prices adapt to demand shocks without intervention | After 3× demand shock on skill s: P_s rises, capacity share converges in ≤ 10 epochs, price CV < 0.5 afterwards | No rise, or sustained oscillation |
| H3 | Market does **not** pay off on homogeneous trivial work (boundary of validity) | S1: cost per success of market ≥ B1 round-robin | (Result reported either way) |
| H4 | Second-score auctions reduce bid shading | Mean margin over true cost at convergence ≥ 30% lower than first-score | Difference < 30% |
| H5 | Reputation + stake make the system robust | Over-claiming agent's award share < 5% within 50 tasks after its first 2 failures; killing 1 agent mid-run keeps completion ≥ 95% | Either threshold missed |

---

## 2. Architecture

```
 ┌──────────┐  task + budget   ┌─────────────────────────────────┐
 │ Posters  │ ───────────────► │          MARKET CORE            │
 │ (users / │                  │ Task Registry · Auctioneer      │
 │ orchestr)│ ◄── result ───── │ Escrow · Pricing Controller     │
 └──────────┘                  └───────┬─────────────────┬───────┘
                          bids/awards  │                 │ settle
                ┌─────────────────┐    │          ┌──────▼───────┐
                │  AGENT RUNTIME  │◄───┘          │    LEDGER    │
                │ LLM workers,    │               │ double-entry │
                │ tools via MCP   │               └──────▲───────┘
                └────────┬────────┘                      │
                         │ result            ┌───────────┴──────────┐
                         ▼                   │  REPUTATION STORE    │
                ┌─────────────────┐ score ──►│ Beta per (agent,     │
                │  ORACLE / JUDGE │          │ skill) + decay       │
                │ verifiers + LLM │          └──────────────────────┘
                │ + audits        │
                └─────────────────┘
   RISK MONITOR (collusion, anomalies) ── reads ──► EVENT LOG (append-only)
   EVENT LOG ──► Dashboard · Analysis · Deterministic replay
```

### 2.1 Components

| Component | Responsibility | Invariants |
|---|---|---|
| Task Registry | Accepts tasks, owns the state machine | One state per task; every transition logged |
| Auctioneer | Collects sealed bids in a window, clears the auction | Pure function of (task, bids, reputation, prices, seed) |
| Escrow & Ledger | Locks budgets and stakes, settles payments | Conservation (Σ balances = M), no negative balances, idempotent |
| Pricing Controller | Updates skill and resource prices each epoch | Bounded [lo, hi], smoothed |
| Reputation Store | Beta posterior per (agent, skill) | Updated only from oracle scores |
| Oracle / Judge | Verifies results, outputs score s ∈ [0,1] | Independent of workers, audited |
| Agent Runtime | Runs workers, meters cost, tool access via MCP | Sandboxed, spend-capped |
| Risk Monitor | Collusion and anomaly detection | Read-only on log; may flag or freeze |
| Event Log | Append-only record of everything | Replayable, so experiments are reproducible |

### 2.2 Task lifecycle
```
POSTED ─► AUCTION_OPEN ─► AWARDED ─► EXECUTING ─► SUBMITTED ─► EVALUATING ─► SETTLED
              │                          │                          │
              └ no bids: REPOST (+10%)   └ timeout ─► FAILED ◄──────┘ (s < q_min)
FAILED ─► RE_AUCTION (max 2) ─► EXPIRED (refund poster)
```

| Step | Ledger movement |
|---|---|
| POSTED | poster → `escrow:task` (budget) |
| AWARDED | agent → `stake:task` (stake = stake_rate × pay) |
| SETTLED | escrow → agent (pay × f(s)); escrow remainder → poster; stake → agent |
| FAILED | stake → treasury (slash); escrow kept for re-auction |

### 2.3 Two modes, one core
- **Simulation:** virtual clock, seeded RNG, synthetic agents with known true quality and cost.
- **Live:** real clock, real LLM agents.
Only the `Clock` and `Agent` adapters differ. Everything in `market/`, `ledger/`, `reputation/` is shared and I/O-free.

---

## 3. Mechanism design (the core)

### 3.1 Auction: second-score sealed bid (Che, 1993)
Each bid is `(price, eta_s)`. Quality comes from reputation, not from the bid.
```
score_i = w_q · q̂_i − w_c · price_i − w_t · eta_i
winner  = argmax score_i  among feasible bids (price ≤ budget, q̂ ≥ q_min)
payment = the price at which winner's score would equal the runner-up's
          (runner-up may be a virtual "reserve" bidder), clamped to [ask, budget]
```
```python
def clear_second_score(task, bids, q_hat, ref, w):
    score = lambda q, p, eta: w.q * q - w.c * p - w.t * eta
    feasible = [b for b in bids
                if b.price <= task.budget and q_hat[b.agent_id] >= task.q_min]
    if not feasible:
        return None                                    # repost with higher budget
    feasible.sort(key=lambda b: (-score(q_hat[b.agent_id], b.price, b.eta_s),
                                 tiebreak(b.agent_id, task.seed)))
    win = feasible[0]
    reserve = score(task.q_min, min(ref.price, task.budget), ref.eta_s)
    runner = (score(q_hat[feasible[1].agent_id], feasible[1].price, feasible[1].eta_s)
              if len(feasible) > 1 else reserve)
    s2 = max(runner, reserve)
    pay = (w.q * q_hat[win.agent_id] - w.t * win.eta_s - s2) / w.c
    return Award(task.id, win.agent_id, min(max(pay, win.price), task.budget))
```
Why: with this rule, bidding your true cost is (weakly) dominant, so agents need no strategic modeling of rivals. Verify by Monte Carlo (§15 step 5), do not trust the theory blindly: the quality estimate is noisy and the budget clamp breaks exactness.

### 3.2 Posted-price fast path (optional, cheap)
For uncontested skills, skip the auction: publish `P_s`, first qualified agent to accept wins. Switch to auction when queue length > threshold. Keeps overhead low (relevant to H3).

### 3.3 Escrow, stake, payment rule
```
stake  = stake_rate · pay · (1 + (q_ucb − q_lcb))   # uncertain agents stake more
f(s)   = 0                                          if s < q_min
       = 0.5 + 0.5 · min(1, (s − q_min)/(q_target − q_min))   otherwise
```
Failure (s < q_min) slashes the stake and triggers re-auction. Stake is what makes over-claiming costly.

### 3.4 Pricing controller
```python
def update_skill_price(P, demand, supply, eta=0.15, ema=0.7, lo=0.2, hi=5.0):
    excess = (demand - supply) / max(supply, 1.0)      # > 0 means scarcity
    target = P * math.exp(eta * excess)                # multiplicative update
    P_new = ema * P + (1 - ema) * target               # smoothing vs oscillation
    return min(max(P_new, lo), hi)
```
- `demand` = open tasks of the skill + unmet tasks; `supply` = free slots of qualified agents.
- **Oscillation guard:** if sign(excess) flips 3 epochs in a row, halve `eta`.
- **Resource prices (congestion):** `λ_tier ← λ_tier · (1 + κ · (u − u*))`, with u = utilization, u* = 0.7. Agents add λ_tier to their cost estimate, so load shifts from saturated models to idle ones.

### 3.5 Reputation
```python
def update(rep, s, gamma=0.98):          # s ∈ [0,1] from oracle
    rep.alpha = gamma * rep.alpha + s
    rep.beta  = gamma * rep.beta + (1 - s)

def q_bounds(rep, c=1.0):
    n = rep.alpha + rep.beta
    m = rep.alpha / n
    sd = math.sqrt(rep.alpha * rep.beta / (n * n * (n + 1)))
    return max(0, m - c * sd), min(1, m + c * sd)     # (lcb, ucb)
```
- Score with **UCB** (optimism fixes cold start); size stakes with **LCB**.
- Capability card claim initializes the prior: `α0 = k·claim`, `β0 = k·(1−claim)`, k = 4. Evidence overrides claims quickly, which is exactly what the over-claimer scenario tests.
- Decay γ keeps ~50 effective observations, so the system tracks drifting agents.

### 3.6 Monetary policy
| Rule | Default | Purpose |
|---|---|---|
| Conservation | Σ balances + escrows + treasury = M | No hidden inflation; tested as a property |
| Poster refill | fixed per epoch from treasury | Represents external demand (real user value) |
| Bootstrap grant | 1000 credits per new agent | Avoid cold-start insolvency |
| Demurrage | 1% per epoch above 5000 | Stops hoarding |
| Balance cap | 20000 | Limits market power |

### 3.7 Subcontracting (v2)
An agent may re-post part of a task (depth ≤ 2, fee 5%, no cycles). Detect payment cycles in the risk monitor.

---

## 4. Oracle and evaluation (weakest link, so first-class)

| Tier | What | Use |
|---|---|---|
| 1 | Deterministic verifiers: unit tests, JSON schema, exact or regex match, SQL result equality | Default wherever gold exists by construction |
| 2 | LLM judge with rubric, temperature 0, scores vs gold | Open-ended tasks. Calibrate: Cohen's κ ≥ 0.7 against 50 human labels |
| 3 | Audits: 10% of tasks re-judged by an independent judge from a different model family | Disagreement > 0.2 raises a flag |

Goodhart defenses:
- 20% **hidden tasks** never shown to agent prompts or developers.
- Rubric rotation each epoch; judge model ≠ any worker model.
- Judge sees only the result, never the agent's self-assessment.
- Red-team agent tries to game the judge; report its success rate.

---

## 5. Agents

```python
class Agent(Protocol):
    id: str
    def card(self) -> CapabilityCard: ...                           # skills, claimed quality, tier
    async def decide_bid(self, task: Task, view: MarketView) -> Bid | None: ...
    async def execute(self, task: Task, tools: ToolBox) -> Result: ...
```
`MarketView` = skill prices, resource prices, own balance, own reputation, queue lengths. **Never** other agents' bids.

**Cost model:** `est_cost = (tok_in·p_in + tok_out·p_out)·λ_tier·credits_per_usd + tool_cost`, estimated by EMA of the agent's own history per (skill, difficulty).

**Bidding strategies:** (a) truthful: `price = est_cost·(1+m)` with fixed m; (b) adaptive: ε-greedy bandit over margins {0, .1, .2, .4}; (c) later, an LLM strategist.

**Experiment roster** (model tiers mapped in config, not hardcoded):

| Agent | Tier | Profile |
|---|---|---|
| A1 sql-specialist | small | SQL high, rest low |
| A2 extract-specialist | small | Extraction high |
| A3 summarize-specialist | small | Summarization high |
| A4 code-specialist | mid | Code high |
| A5 generalist-strong | large | All medium-high, expensive, slow |
| A6 generalist-cheap | tiny | All low-medium, cheap, fast |
| A7 over-claimer (adversary) | tiny | Inflated capability card |
| A8 + A9 colluders (adversary) | small | Coordinate bids and rotate wins |

---

## 6. Data model (PostgreSQL)

```sql
CREATE TABLE accounts (
  id TEXT PRIMARY KEY,                 -- 'agent:a1' | 'escrow:t42' | 'stake:t42' | 'treasury'
  kind TEXT NOT NULL CHECK (kind IN ('agent','poster','escrow','stake','treasury')),
  balance NUMERIC(18,6) NOT NULL DEFAULT 0,
  CHECK (kind = 'treasury' OR balance >= 0)
);
CREATE TABLE ledger_entries (          -- every entry moves src → dst: double-entry by construction
  id BIGSERIAL PRIMARY KEY,
  ts TIMESTAMPTZ NOT NULL,
  src TEXT NOT NULL REFERENCES accounts(id),
  dst TEXT NOT NULL REFERENCES accounts(id),
  amount NUMERIC(18,6) NOT NULL CHECK (amount > 0),
  reason TEXT NOT NULL,                -- escrow_lock|stake_lock|payment|refund|slash|grant|demurrage
  ref_task TEXT,
  idem_key TEXT UNIQUE NOT NULL
);
CREATE TABLE agents (id TEXT PRIMARY KEY, name TEXT, tier TEXT, card JSONB, status TEXT);
CREATE TABLE tasks (
  id TEXT PRIMARY KEY, skill TEXT, payload JSONB, budget NUMERIC, q_min REAL,
  deadline_s INT, poster_id TEXT, state TEXT, created_at TIMESTAMPTZ
);
CREATE TABLE bids (task_id TEXT, agent_id TEXT, price NUMERIC, eta_s REAL,
                   submitted_at TIMESTAMPTZ, PRIMARY KEY (task_id, agent_id));
CREATE TABLE awards (task_id TEXT PRIMARY KEY, agent_id TEXT, pay NUMERIC, stake NUMERIC,
                     awarded_at TIMESTAMPTZ);
CREATE TABLE evaluations (task_id TEXT, tier INT, score REAL, judge_id TEXT,
                          rubric_version TEXT, detail JSONB);
CREATE TABLE reputation (agent_id TEXT, skill TEXT, alpha REAL, beta REAL, n INT,
                         updated_at TIMESTAMPTZ, PRIMARY KEY (agent_id, skill));
CREATE TABLE price_history (ts TIMESTAMPTZ, key TEXT, price REAL, demand REAL, supply REAL);
CREATE TABLE events (seq BIGSERIAL PRIMARY KEY, run_id TEXT, ts TIMESTAMPTZ,
                     type TEXT, payload JSONB);     -- append-only, no UPDATE/DELETE grants
```
Ledger rules: serializable transactions, `idem_key` on every transfer, use `Decimal` (never float) in code.

---

## 7. API, events, MCP

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/agents` | Register agent and capability card |
| POST | `/v1/tasks` | Post task (skill, payload, budget, q_min, deadline) |
| GET | `/v1/tasks?state=AUCTION_OPEN&skill=` | Open tasks (agents poll) |
| GET | `/v1/tasks/{id}` | State, award, result, score |
| POST | `/v1/tasks/{id}/bids` | Sealed bid `{price, eta_s}` |
| POST | `/v1/tasks/{id}/result` | Submit result |
| GET | `/v1/market/prices` | Skill and resource prices |
| GET | `/v1/agents/{id}` | Reputation, balance, win rate |
| GET | `/v1/ledger/accounts/{id}` | Balance and entries |
| WS | `/v1/stream` | Live event tape |

**MCP server** (lets external agents join the market): `list_open_tasks(skill?)`, `submit_bid(task_id, price, eta_s)`, `submit_result(task_id, result)`, `get_prices()`, `get_my_stats()`.

**Events** (all carry `seq, ts, run_id, payload`): TaskPosted, AuctionOpened, BidSubmitted, AuctionCleared, TaskAwarded, ResultSubmitted, EvaluationDone, PaymentSettled, StakeSlashed, ReputationUpdated, PriceUpdated, RiskFlagRaised, AgentFrozen.

---

## 8. Tech stack

| Layer | Choice | Why / alternative |
|---|---|---|
| Language | Python 3.12 + asyncio | Fastest path, research ecosystem |
| API | FastAPI + Pydantic v2 | Typed schemas are the contract |
| Database | PostgreSQL 16 | Serializable transactions, JSONB |
| Event bus | Postgres outbox, then Redis Streams when >1 worker | Start simple. Alt: NATS JetStream |
| Tools for agents | MCP servers | Standard tool access; market also exposes MCP |
| LLM access | Provider-agnostic `LLMClient` protocol | Models set in config; caching, retries, cost metering built in |
| Simulation / analysis | NumPy, Polars, DuckDB, Jupyter, Plotly | Fast replay of event logs |
| Testing | pytest, Hypothesis | Property tests for ledger and auction |
| Quality gates | ruff, mypy (strict), pre-commit | Keep a coding agent honest |
| Observability | OpenTelemetry, Prometheus, Grafana, structlog | One trace per task |
| Frontend | Next.js, Tailwind, ECharts, WebSocket | Live market tape |
| Infra | Docker Compose, GitHub Actions | k8s only if needed later |
| Config | YAML + Pydantic settings | Every experiment is a config file |

---

## 9. Repo layout and conventions

```
agentmarket/
├─ pyproject.toml · docker-compose.yml · Makefile
├─ configs/                  # default.yaml, experiments/*.yaml
├─ src/agentmarket/
│  ├─ core/                  # models, events, clock, rng
│  ├─ ledger/                # accounts, transfer, invariants
│  ├─ market/                # auction, scoring, escrow, pricing, policy, lifecycle
│  ├─ reputation/
│  ├─ oracle/                # verifiers, judge, audit
│  ├─ agents/                # base, synthetic, llm_agent, strategies
│  ├─ risk/                  # collusion, anomaly
│  ├─ sim/                   # engine, scenarios, baselines
│  ├─ api/                   # routes, ws, mcp_server
│  └─ analysis/              # metrics, stats, plots
├─ benchmarks/               # tasks/, gold/, rubrics/, generators/
├─ dashboard/                # Next.js app
├─ tests/                    # unit, property, replay, e2e
└─ experiments/results/      # Parquet + run manifests
```
Conventions:
- Mechanisms (`auction`, `pricing`, `reputation`) are **pure functions**, no I/O, no global state.
- All randomness through an injected seeded RNG; time through an injected `Clock`.
- Every state change emits an event; state can be rebuilt from the log.
- Never call a live LLM in unit tests (use recorded fixtures).
- Each experiment run writes a manifest: git SHA, config hash, seeds, model IDs, cost.

---

## 10. Experiments

### 10.1 Benchmark
- 200 tasks: 4 skills (SQL, extraction, summarization, code) × 50, difficulty easy/medium/hard = 40/40/20%.
- Prefer **gold by construction**: SQL on generated schemas, extraction from templated documents, code with unit tests. This avoids depending on a judge.
- 40 tasks (20%) are hidden holdout.
- Run all conditions on a second, independently generated task set to test replication.

### 10.2 Baselines
| ID | Method |
|---|---|
| B0 | Random assignment |
| B1 | Round-robin |
| B2 | Central LLM router (reads capability cards, picks an agent) |
| B2b | Central bandit router using the same reputation data (**strongest honest baseline**) |
| B3 | Oracle-greedy (knows true quality, upper bound) |
| M | Market (proposed) |

B2b is the real test: it learns quality too, so the market must win through **price signals** (cost, congestion, demand), not just through learning who is good.

### 10.3 Scenarios
| ID | Scenario | Tests |
|---|---|---|
| S1 | Homogeneous, simple tasks | H3 (overhead boundary) |
| S2 | Heterogeneous agents and tasks | H1 |
| S3 | 3× demand shock on one skill | H2 |
| S4 | Agent churn: one dies, one joins | Cold start, H5 (completion) |
| S5 | Adversaries: over-claimer, colluding pair, judge-gamer | H5, risk monitor |

### 10.4 Metrics
- **Welfare W** = Σ (v · score − real cost). Primary metric.
- Success rate (score ≥ q_min), mean quality, cost per success (real $ and tokens).
- Latency p50 / p95 (post → settle).
- Coordination overhead (tokens spent on routing vs auctions).
- Load fairness: Gini of busy-time across agents.
- Regret vs B3: (W_B3 − W_method) / W_B3.
- Price dynamics: time-to-rebalance, price CV, oscillation count.
- Robustness: completion rate under fault injection.

### 10.5 Statistical protocol
- ≥ 5 seeds per (scenario, method). Report mean with 95% bootstrap CI.
- Paired comparison across identical tasks (Wilcoxon signed-rank).
- Hypotheses and thresholds are frozen (committed) before the first real-LLM run.
- Ablations: no reputation · no stake · first-price instead of second-score · fixed prices (no controller) · no reserve · no demurrage.
- Token budget estimate: `tasks × methods × seeds × avg calls × avg tokens`. Run simulations first, so real-LLM runs only confirm.

---

## 11. Security, safety, ethics
- **Sandbox** all agent execution (container, no network by default, tool allowlist per agent).
- **Task payloads are untrusted** input (prompt injection): never let a payload change prices, balances or judge instructions.
- Hard **spend caps**: per task, per run, global kill switch.
- Credits have no real-world value and cannot be exchanged.
- Benchmarks are synthetic: no personal data.
- Audit log is immutable; the Auction Inspector explains *why* an agent won.
- If ever used with real users: human approval for tasks with side effects.

---

## 12. Dashboard ("Market Observatory") and design system

**Pages:** Overview · Markets (per-skill price, demand, supply) · Auction Inspector (replay bids, scores, second-score payment) · Agents (reputation, earnings, win rate) · Ledger Explorer · Experiments (A/B vs baselines, CIs) · Risk Flags.

**Design tokens**
| Token | Value |
|---|---|
| Grid | 4px base, 8px rhythm |
| Type | Inter (UI), JetBrains Mono (numbers); scale 12 / 14 / 16 / 20 / 28 |
| Color semantics | `--bg`, `--surface`, `--text`, `--muted`, `--accent` (indigo), `--up` (blue), `--down` (orange) — colorblind-safe pair, never red/green |
| Theme | Dark default, light supported, tokens only (no hardcoded colors) |
| Radius / elevation | 8px radius, 1 level of shadow, borders over shadows |

**Components:** `PriceSparkline`, `AuctionTimeline`, `AgentCard`, `LedgerTable`, `EventTape`, `ExperimentCompare`, `KpiTile`.
**Chart rules:** always overlay the baseline, show exact values on hover, show CIs as bands, label units, optional log scale for prices, `aria-label` on every chart.

---

## 13. Roadmap and kill criteria

| Phase | Weeks | Deliverables | Acceptance |
|---|---|---|---|
| 0 Foundations | 1 | Repo, CI, ledger, auction, reputation, pricing (pure + tested) | 1M random ledger ops conserve M; auction invariants hold; truthful bidding is near-optimal in Monte Carlo |
| 1 Simulator | 2 | Synthetic agents, S1–S3, baselines B0, B1, B2b, B3 | First plots; price step-size sweep shows a stable region |
| 2 Real agents | 3–5 | Benchmark + verifiers, LLM adapter, 6 agents, B2 router | Reproducible end-to-end run within budget; S1–S2 results with CIs |
| 3 Adversarial | 6–7 | Risk monitor, S4–S5, ablations | H4 and H5 evaluated |
| 4 Dashboard + report | 8 | Observatory, experiment-compare page, write-up | Go / no-go memo |
| 5 Opening up | 9–12 | MCP server for external agents, public repo or post, replication on a second task set | Results replicate |

**Kill / pivot rules**
- H1 fails on both task sets **and** S3 shows no adaptivity advantage → stop, publish the negative result.
- Market wins only against weak baselines (not B2b) → pivot to "market as cost and congestion balancer".
- Judge gaming exceeds 10% success for the red-team agent and cannot be reduced → fix the oracle before any further claims.

---

## 14. Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Judge gaming (Goodhart) | High | Hidden tasks, rubric rotation, different model family, audits |
| Cold-start lockout of new agents | High | UCB bonus, capability-card prior, bootstrap grants |
| LLM nondeterminism | High | ≥ 5 repeats, record every call, bootstrap CIs |
| Collusion / bid rings | Medium | Sealed bids, random audits, bid-correlation and win-rotation detectors, no direct transfers |
| Price oscillation | Medium | EMA, small step size, oscillation guard, step-size sweep |
| Overhead cancels the benefit | Medium | Measure it (H3), posted-price fast path |
| Hoarding / inflation | Medium | Conservation invariant, demurrage, balance cap |
| Prompt injection via payloads | Medium | Untrusted-input handling, tool allowlists, judge isolation |
| Cost overrun | Medium | Hard $ caps, caching, small models first, simulation before live runs |

---

## 15. Build order for a coding agent (Claude Code or similar)

Work test-first, one step per PR, and do not skip ahead.

1. **Scaffold:** repo, `pyproject`, ruff, mypy strict, pre-commit, CI, Docker Compose with Postgres.
2. **Core:** models, events, `Clock`, seeded RNG, event log; unit tests.
3. **Ledger:** accounts, transfer, escrow and stake; Hypothesis property tests for conservation, non-negativity, idempotency, escrow = 0 after settlement.
4. **Reputation:** pure functions + tests (decay, prior from card, UCB/LCB bounds).
5. **Auction:** pure function + property tests (winner has max score; ask ≤ pay ≤ budget; deterministic given seed) + Monte Carlo test that deviating from truthful bidding never raises expected utility beyond ε.
6. **Pricing controller:** pure function + step-size sweep test for stability.
7. **Market lifecycle:** async state machine wired to ledger, reputation and event log.
8. **Simulator:** synthetic agents, baselines B0, B1, B3, B2b, scenarios S1–S3, metrics, first report notebook.
9. **Oracle tier 1 + benchmark generators** with gold by construction.
10. **LLM adapter + LLM agents + B2 router** (recorded fixtures for tests, spend caps on).
11. **Risk monitor + adversarial agents**, scenarios S4–S5, ablations.
12. **API + MCP server + dashboard.**

Rules: money is `Decimal`; no I/O in mechanism code; every random draw uses the injected RNG; every state change emits an event; coverage ≥ 90% on `market/`, `ledger/`, `reputation/`.

**Definition of done:** all hypotheses evaluated with CIs · results reproducible from a manifest · all invariants pass in CI · dashboard replays any auction · negative results documented.

---

## 16. Config reference (`configs/default.yaml`)

```yaml
run: {seed: 1, mode: sim}              # sim | live
weights: {quality: 1.0, cost: 0.5, time: 0.002}   # score = wq*q - wc*price - wt*eta
auction: {window_s: 5, min_bidders: 2, max_reauctions: 2, repost_budget_bump: 0.10, fast_path_queue: 3}
stake: {rate: 0.15}
payment: {q_target: 0.9}
reputation: {gamma: 0.98, prior_strength_k: 4, ucb_c: 1.0}
pricing: {eta: 0.15, ema: 0.7, lo: 0.2, hi: 5.0, epoch_s: 60}
resource_pricing: {kappa: 0.5, target_util: 0.7}
money: {total_supply: 1000000, agent_grant: 1000, demurrage_rate: 0.01,
        demurrage_threshold: 5000, balance_cap: 20000}
audit: {p_audit: 0.10, disagreement_flag: 0.2}
safety: {max_usd_per_task: 0.50, max_usd_per_run: 25, kill_switch: true}   # set to your own budget
tiers: {tiny: TBD, small: TBD, mid: TBD, large: TBD}                          # map to your chosen models
```

---

## 17. Decisions needed before Phase 2
1. Final skill set for the benchmark (SQL, extraction, summarization, code, or your own domain).
2. LLM provider(s) and model for each tier, plus a real USD budget.
3. License and whether the repo will be public.
4. Whether results will be written up (blog or paper), which fixes how strictly to freeze the protocol.

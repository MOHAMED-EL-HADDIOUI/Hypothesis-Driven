# AgentMarket

A multi-agent system where **coordination is done by an internal market** (budgets, auctions, prices, reputation) instead of a central manager.

## Research Question

Can price signals coordinate heterogeneous AI agents better than a central router, on quality, cost, latency and robustness?

## Quick Start

```bash
# Install dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run with Docker Compose (API + observatory dashboard + Postgres/Redis)
docker-compose up -d

# Run simulation
python -m agentmarket.sim.run --config configs/default.yaml

# Or use the CLI (sim / serve / evaluate / seed)
agentmarket sim
agentmarket serve --port 8000
agentmarket evaluate
agentmarket seed
```

## Architecture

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
```

## Key Components

- **Core**: Models, events, clock, RNG
- **Ledger**: Double-entry accounting with conservation invariants
- **Reputation**: Beta distribution posteriors with UCB/LCB
- **Market**: Second-score auction, pricing controller, lifecycle (fast-path, re-auction, epoch policy)
- **Simulator**: Synthetic agents, scenarios S1–S5, baselines B0/B1/B2/B2b/B3, ablations
- **Oracle**: Tier-1 verifiers, benchmark generators, rubric judge, audits
- **Agents**: LLM adapter, strategies, B2 routers, adversaries, spend caps
- **Risk**: Collusion/anomaly detectors
- **API**: FastAPI + MCP + WS event tape (wired to the lifecycle)
- **Analysis**: Bootstrap CIs, H1–H5 evaluation

## Hypotheses (simulation round 1)

See `experiments/results/HYPOTHESES.md` — H1/H2/H4/H5 pass on synthetic sim,
H3 reported with a weight-tuning flag (`w_c=0.5` dominates quality on S1).
Live-LLM confirmation still required before any go/no-go claim.

## Hypotheses

| ID | Claim | Threshold |
|---|---|---|
| H1 | Market beats best central router | Welfare ≥ +5% vs B2b, 95% CI > 0 |
| H2 | Prices adapt to demand shocks | Converges ≤ 10 epochs, CV < 0.5 |
| H3 | No payoff on homogeneous work | Cost per success ≥ round-robin |
| H4 | Second-score reduces bid shading | Margin ≥ 30% lower than first-price |
| H5 | Reputation + stake = robust | Over-claimer < 5% awards; completion ≥ 95% |

## Development

```bash
# Run linting
make lint
make format

# Run type checking
make typecheck

# Run property tests
pytest tests/property -v

# Run specific test
pytest tests/unit/test_auction.py -v
```

## License

MIT

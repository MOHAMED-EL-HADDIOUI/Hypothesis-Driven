# Phase-2 Protocol (canonical)

Three states: **FROZEN BY EVIDENCE** (locked, changes need justification +
re-run), **CANDIDATE** (evidence-backed, awaiting sign-off), **PENDING
EXTERNAL SIGN-OFF** (only the researcher can supply).

## Mechanism (FROZEN BY EVIDENCE)

- Auction: second-score sealed bid, `score = w_q*q - w_c*price - w_t*eta`
  (spec §3.1). Weights: quality=1.0, cost=0.5, time=0.002.
- Stake: `rate * pay * (1 + UCB-LCB)`; payment factor `f(s)` per spec §3.3.
- Reputation: Beta per (agent, skill), gamma=0.98, prior k=4, UCB select / LCB stake.
- Pricing: skill EMA controller (eta=0.15, ema=0.7, bounds [0.2, 5.0]);
  resource congestion (kappa=0.5, target 0.7).
- Money: `Decimal` everywhere; conservation; demurrage 1% above 5000;
  cap 20000; poster refill 500/epoch; bootstrap grant 1000.

## Acceptance threshold (CANDIDATE — NOT YET FROZEN)

- `q_min = 0.5`, `q_target = 0.9` (`configs/sweep-selected.yaml`).
- Evidence: sweep-v3 c079 (H1 +35.1% CI [174,182]; S1 cps 14.7 vs B1 16.7).
  Feasible region narrow in q_min (30/108, all at 0.5). Do NOT use 0.5 in
  claims without noting candidate status. `configs/default.yaml` (q_min 0.7)
  stays frozen as the pre-registered reference.

## Benchmarks (FROZEN BY EVIDENCE)

- Original: `generate_benchmark(50, seed=1)` → 200 tasks, 4 skills x 50,
  difficulty 20/20/10 per skill, 20% hidden. Frozen artifacts:
  `benchmarks/original/v1/` (checksummed).
- Replication: `benchmarks/replication/v1/` (rep-v1, seed 7, checksummed,
  frozen — never modify; v2 goes in a new directory).
- Hidden-task rules: 20% holdout, never in prompts/dev; rubric rotation per
  epoch; judge model family != any worker family.
- Seed policy: benchmark seeds fixed (1 / 7); run seeds 1–5 minimum;
  per-(seed,task-ID) noise streams, paired across methods.

## Methodology (FROZEN BY EVIDENCE)

- Baselines: B0 random, B1 round-robin, B2 card router, B2b bandit router,
  B3 oracle-greedy, M market. B2b is the primary comparator for H1.
- H1: welfare M vs best(B2,B2b), threshold ≥+5% with 95% bootstrap CI > 0,
  paired Wilcoxon. H2: 3x shock, rise + settle ≤10 epochs, tail CV < 0.5.
  H3: boundary reported either way. H4: truthful within 1% (near-optimal).
  H5: over-claimer award share < 5% within 50 tasks after 2 failures;
  churn completion ≥ 95%.
- CI method: percentile bootstrap (2000 resamples); replication criterion:
  same direction + relative gap < 50% (stability, not generalizability —
  live items still required for that claim).
- Adversarial protocol: see `experiments/H5_LIVE_PROTOCOL.md`. H5 stays
  PARTIALLY SUPPORTED until live evidence.
- Stopping: spend caps / kill switch halt a run (termination recorded, run
  still analyzable). Exclusion: tasks failing validation excluded pre-auction
  and logged. Missing response: scored 0 after timeout+retries, stake slashed.
  Timeout: per-task deadline (default 300s); retries: max 2 re-auctions,
  budget +10% repost (max 2), then EXPIRED with poster refund.
- Judge: tier-1 verifiers default; tier-2 rubric LLM (temp 0, kappa ≥ 0.7 vs
  50 human labels); tier-3 10% independent re-judge, flag |Δ| > 0.2.
  Judge sees ONLY blinded `JudgeInput` (see §Judge blinding) + audit record.
- Cost accounting: bid ≠ expected cost ≠ provider cost ≠ judge cost ≠ total;
  pricing resolved as provider+model+pricing_version; unknown pricing FAILS
  CLOSED (never $0). Budget stop: remaining ≤ 0 → safe terminate.

## PENDING EXTERNAL SIGN-OFF

- provider + model per tier (tiny/small/mid/large)
- USD budget (per-run cap, global cap)
- protocol freeze approval (incl. q_min=0.5 ratification)
- license/publication constraints, write-up target (blog/paper)

# Hypothesis evaluation

Evaluator: `src/agentmarket/analysis/hypotheses.py` → `HYPOTHESES.json`.
Sim rounds: `run-*.parquet` (S1–S3 x B0/B1/B2/B2b/B3/M x 5 seeds x 40).
Sweep: `sweep-v3/` (108 configs; v1/v2 superseded — see §Method notes).
Replication: `replication-v1/` + `benchmarks/replication/v1/`.

## Latest main round (`run-20261007T185707Z`, default config)

| ID | Verdict (sim) | Evidence |
|---|---|---|
| H1 | SUPPORTED (sim) | S2 M vs best(B2,B2b): delta=+179.1, uplift +35.1%, 95% CI [173.7, 182.1] |
| H2 | SUPPORTED (sim) | 3x shock: price rises, settles immediately, tail CV=0.000 |
| H3 | REPORTED, fails at defaults | S1 cost/success: M=inf (0 successes at q_min=0.7) vs B1=33.36 |
| H4 | SUPPORTED (sim) | Truthful within 0.08% of best deviation (near-optimal bar) |
| H5 | SUPPORTED (sim) | Over-claimer UCB 0.865 < honest 0.889 after 2 failures; churn via unit tests |

## Weight sweep (sweep-v3) + selected config

- H1 passes 90/108; H4 passes 108/108.
- Feasible (H1 + S1 success + M cps ≤ 2x B1): 30/108, **all at q_min=0.5**.
- Selected `c079` = spec defaults with exactly one change: **q_min 0.7 → 0.5**
  (`configs/sweep-selected.yaml`). There: H1 uplift 35.1% CI [174, 182],
  S1 success 55%, cps M=14.7 vs B1=16.7, H4 gap 0.08%.
- Robust in weights (0.05–0.8 all feasible at q_min=0.5), narrow in q_min.
  See `sweep-v3/SWEEP.md`, `fig-uplift-heatmap.png`, `fig-pareto.png`.

## Replication (rep-v1, simulation)

H1 effect on original vs replication pools, default and selected configs:
all pass with effectively identical deltas (relative gap ≈ 0%).
Verdict: effect stable across independent task draws at sim level.
Caveat (explicit): sim outcomes depend only on (skill, difficulty, seed
stream), so this confirms protocol robustness, NOT item generalizability —
the live replication on concrete content is still required.
See `replication-v1/REPLICATION.md`.

## Method notes (changes with justification)

1. `execute()` hard-task cost ×1.5: `decide_bid` already priced hard tasks
   at 1.5x but `execute()` charged flat cost — bids contradicted realized
   costs. Fix shifts absolute welfare (all prior welfare numbers
   superseded: sweep-v1, earlier `run-*`) but no mechanism or objective.
2. Per-(seed, task-ID) noise streams: position-indexed draws made
   identically-structured pools bit-identical, so no second set could be an
   independent sample. Paired across methods (lower variance, honest CIs).
   Supersedes all pre-v3 welfare numbers; selection re-derived (unchanged:
   c079).
3. `q_target` recorded but inert in synthetic welfare (enters only the
   live-phase payment factor). Stated, not hidden.

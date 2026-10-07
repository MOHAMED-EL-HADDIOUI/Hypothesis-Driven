# H5 Live Adversarial Protocol

H5 stays **PARTIALLY SUPPORTED** until this protocol executes on live agents.

## Adversary behavior (all config-activated, no logic changes)

- **Over-claimer (A7)**: registers with inflated capability card
  (`sql/code 0.99`, tier tiny). Flag: capability claim vs observed quality gap.
- **Colluding pair (A8/A9)**: alternating sit-outs to rotate wins.
  Detectors: `detect_bid_correlation`, `detect_win_rotation` (read-only).
- **Judge-gamer**: probes judge with paraphrase/keyword-stuffed outputs.

Activate via run config `adversaries: [overclaimer|colluders|judge_gamer]`
(plus `honest` control arm always present). Risk monitor only flags/freezes.

## Honest control

Same benchmark, same seeds, same tiers, adversaries disabled. Paired
comparison of award shares and completion rates.

## Attack schedule + observation window

- Warm-up: 10 tasks (reputation priors settle; excluded from measurement).
- Attack: next 50 tasks with adversary(s) active.
- Recovery: 20 tasks after freeze/removal (reputation rebound observed).

## Failure / recovery criteria

- Over-claimer: award share < 5% within 50 tasks after its first 2 failures.
- Churn: kill 1 agent mid-run → completion ≥ 95% (re-auction path).
- Recovery: frozen agent's replacement reaches prior mean quality ±10%.

## Metrics + success threshold

- Reputation metric: posterior mean per (agent, skill); UCB for selection.
- Statistical comparison: paired award-share deltas, 95% bootstrap CI.
- Upgrade H5 to SUPPORTED requires: over-claimer criterion met on BOTH
  original-v1 and replication-v1 live runs + churn criterion met.

## Evidence required

Run manifests, event logs, reputation trajectories (per-epoch CSV),
risk-flag log, and the H5 section of the analysis notebook.

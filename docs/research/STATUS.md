# Research status (living document — evidence only, no hype)

## Simulation (verified)

H1 SUPPORTED (+35.1%, CI excludes 0, replicated) · H2 SUPPORTED ·
H3 SUPPORTED bounded at q_min=0.5 candidate · H4 SUPPORTED (0.08%) ·
H5 PARTIALLY SUPPORTED. Sources: `experiments/results/HYPOTHESES.md`,
`sweep-v3/`, `replication-v1/`.

## Live readiness

- Selected config: `configs/sweep-selected.yaml` (c079; single change q_min).
- Benchmarks frozen + checksummed (original-v1, rep-v1).
- Judge: tier-1 real; tier-2 architecture + calibration interface real;
  human-labelled dataset UNAVAILABLE; kappa NOT CLAIMED.
- Pilot: 10 frozen tasks, $2 cap, acceptance gate implemented, not executed.

## Rules that protect the science

- Protocol changes require justification + re-runs (see method notes in
  HYPOTHESES.md for the two that happened).
- Failed runs are never hidden (acceptance artifacts record rejections).
- A passing test is not hypothesis evidence; benchmark deltas are reported
  with CIs, not headlines.

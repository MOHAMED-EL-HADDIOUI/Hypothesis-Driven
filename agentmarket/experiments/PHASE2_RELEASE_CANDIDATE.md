# Phase-2 release candidate

## Scientifically frozen

Mechanism (auction/stake/payment/reputation/pricing/money), benchmarks
(original-v1 + rep-v1 checksummed), seeds + paired noise, baselines B0–B3,
H1–H5 definitions + thresholds, judge tiers, H3 boundary arms, H5 matrix.

## Technically ready

Provider adapters, normalized responses, mode gate, budget guard + kill
switch, fixture pipeline = live orchestration (proven $0), blinded judge +
audit records, deterministic pricing, auto manifests, checksum gates,
pilot selection/manifest/acceptance, rehearsal path, 3-state readiness gate.

## Approved

Nothing. `phase2_approval.yaml` is PENDING on all six fields.

## Still blocked

Provider, models, tier mapping, budget, protocol/q_min=0.5, publication/license.

## Immediately after sign-off

`phase2_check --scenario approved-shadow` logic becomes production reality:
`PILOT_ALLOWED=true`, pilot runs under the $2 cap, acceptance decides.

## First paid action

The 10-task pilot (est. $0.22, worst $0.93, cap $2) — never the 200-task
benchmark, which additionally requires a passing `pilot-acceptance.json`.

## Overspend prevention

Estimate-before-call, per-request/run/global caps, unknown-price refusal,
unknown-usage charged at cap, audit trail, kill switch, no implicit fallbacks.

## Protocol-drift prevention

Frozen docs + checksums verified at startup; candidate values flow only
through the approval manifest; any mismatch BLOCKS the run.

## Conclusion

The repository is **READY FOR HUMAN SIGN-OFF** — not ready for live execution.

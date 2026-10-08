# Judge

## What is real

- **Tier 1** (`oracle/verifiers.py`): deterministic structural checks
  (SQL equality, JSON schema, regex, unit-test harness). Default scorer.
- **Blinding** (`oracle/blinding.py`): 6 forbidden fields stripped + identifier
  value scan; tainted inputs fail closed. Audit record per judgment.
- **Calibration math** (`oracle/judge.calibration_kappa`,
  `oracle/calibration.py`): Cohen's kappa + CI-ready report objects.

## What is explicitly NOT complete

- **No human-labelled dataset exists.** `calibration.status()` reports
  `kappa: NOT CLAIMED, calibrated: false`.
- **Tier-2 LLM judge** (`RubricJudge`) serves fixture scores in
  fixture/mock/dry-run modes only. Wiring a real judge model requires the
  approved provider/matrix plus a collected 50-label calibration set, then
  `calibrate()` must report κ ≥ 0.7 before any claim.
- **Tier-3 audit** sampling + disagreement flags exist; independent-judge
  wiring is future work.

## Prompt registry

`oracle/prompts.py`: frozen v1 templates with hash/purpose/schemas/owner/
changelog. `agentmarket eval prompts` runs structural regression on the frozen
benchmark. Template text is byte-frozen (verified by test); new versions go
through history + re-freeze, never silent edits.

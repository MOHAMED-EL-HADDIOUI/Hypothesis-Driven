# Experiment protocol (simulation stage)

## Reproduce everything

```bash
# main round (defaults): S1-S3 x B0/B1/B2/B2b/B3/M x 5 seeds x 40 tasks
python -m agentmarket.sim.run --outdir experiments/results

# H1-H5 evaluation of latest run
python -c "import glob,json; from agentmarket.analysis.hypotheses import evaluate;
p=sorted(glob.glob('experiments/results/run-*.parquet'))[-1]; print(json.dumps(evaluate(p),indent=1))"

# weight sweep (108 configs) + analysis + figures
python -m agentmarket.analysis.sweep --outdir experiments/results/sweep-vN
python -m agentmarket.analysis.sweep_analyze experiments/results/sweep-vN

# replication benchmark + comparison
python -c "from agentmarket.oracle.replication import write_v1; write_v1()"
python -m agentmarket.analysis.replicate

# full test suite
python -m pytest tests/unit -o addopts=""
```

## Frozen vs candidate configuration

- `configs/default.yaml` — pre-registered defaults. FROZEN (do not edit silently).
- `configs/sweep-selected.yaml` — sweep candidate (q_min 0.7 → 0.5 only).
  NOT frozen; protocol freeze is a §17 decision still pending.

## Versioned artifacts

- `results/run-*` — main rounds (superseded rounds kept, latest authoritative).
- `results/sweep-v1` — SUPERSEDED (pre cost-model fix). Kept raw.
- `results/sweep-v2` — SUPERSEDED (pre independent-noise fix). Kept raw.
- `results/sweep-v3` — authoritative sweep.
- `results/replication-v1/` + `benchmarks/replication/v1/` (frozen, checksummed).

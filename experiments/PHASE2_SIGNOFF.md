# Phase-2 Sign-off Package (single source of truth for the 6 decisions)

Status: **PENDING** — recommendations only; nothing here authorizes spending.

## A. Scientific evidence established

H1 SUPPORTED (+35.1%, CI excludes 0, replicated) · H2 SUPPORTED ·
H3 SUPPORTED bounded (q_min=0.5 only) · H4 SUPPORTED (0.08%) ·
H5 PARTIALLY SUPPORTED. Sources: `results/HYPOTHESES.{md,json}`,
`results/sweep-v3/`, `results/replication-v1/`. Simulation ≠ empirical proof.

## B. Protocol candidate

`weights {1.0, 0.5, 0.002}`, `q_min=0.5` (CANDIDATE), `q_target=0.9`.
Full freeze table: `experiments/PROTOCOL_FREEZE.md`. Machine-readable:
`experiments/protocol_candidate.yaml` (`status: PENDING_APPROVAL`).

## C. Provider candidates (retrieved 2026-10-07, official pricing pages)

| Provider | Notes |
|---|---|
| OpenAI | Structured outputs + usage reporting documented; batch API 50% off available |
| Anthropic | Per-MTok list prices + rate card PDFs; batch 50% off; retired models excluded |
| Google | 3.8 Flash introductory price expires 2026-12-31 (then 2x); thinking tokens billed as output; previews excluded |

Full per-model table (prices, context UNKNOWN unless documented, limitations):
`src/agentmarket/experiments/catalog.py` (`MODELS`, with `source`+`retrieved`).

## D/E. Tier matrices (judge from a different family than large worker)

| | tiny | small | mid | large | judge |
|---|---|---|---|---|---|
| **A Cost-Conservative** | 4o-mini | 4o-mini | Haiku 4.5 | Sonnet 5 | 3.8 Flash |
| **B Balanced (RECOMMENDED)** | 4o-mini | Haiku 4.5 | Sonnet 5 | gpt-4o | Sonnet 4.5 |
| **C Quality-First** | Haiku 4.5 | Sonnet 5 | Sonnet 4.5 | Opus 4.5 | gpt-4o |

B rationale: three-provider spread (no single-vendor artefact), each step buys
documented capability, judge independent of the large worker, mid-campaign cost.

## F. Cost model

Per-call pricing resolved as provider+model+pricing_version; unknown ⇒ BLOCKED
(never $0). Five cost classes tracked separately: bid, worker, judge, retry,
failure-partial. See `pricing.py`, `budget.py`.

## G. Proposed experimental budget (estimator: `budget_estimate`, offline)

| Scope | Expected | Worst-case |
|---|---|---|
| Pilot (10 tasks, B) | $0.22 | $0.93 |
| Original-v1 (200) | $4.37 | $18.54 |
| Replication-v1 (200) | $4.37 | $18.54 |
| H5 adversarial (80) | $1.75 | $7.42 |
| **Campaign (490)** | **$10.73** | **$45.42** |

Matrix A campaign: $4.64 / $31.37. Matrix C: $12.70 / $53.33.
Proposed approval: per-run cap $25 (existing default), global total **$70**
(1.5× recommended-matrix worst case). Utilization at expected: 15%.

## H. First-run sequence (staged; each stage gates the next)

- **Stage 0** fixture/dry-run: $0, validates orchestration/manifest/guards. DONE (artifacts in `results/live-{fixture,dryrun,mock}`).
- **Stage 1** pilot: 10 tasks, matrix B, cap $2. Go: connectivity + accounting match within 5%, manifest valid. Fail: any guard trip → halt, diagnose.
- **Stage 2** original-v1 (200) + **Stage 3** replication-v1 (200): same protocol/judge/pricing/policy. Go: pilot green + spend within 2× estimate.
- **Stage 4** H5 (80): exact matrix in `H5_LIVE_PROTOCOL.md`.

## I. Protocol freeze decision

Diff defaults → candidate: exactly one value, `q_min: 0.7 → 0.5`
(`protocol_candidate.yaml`, `status: PENDING_APPROVAL` → `FROZEN` only on
explicit sign-off recorded in `phase2_approval.yaml`).

## J. Publication/license decision (choices + consequences)

- Public repo + public benchmark: maximum reproducibility credit; requires
  benchmark/task/prompt licensing (recommend CC-BY-4.0 for tasks, MIT for
  code), model attribution, and a secrets audit (no keys/outputs with PII —
  synthetic data has none). Freeze before release: task licenses, log schema,
  raw-output retention policy, redistribution rights.
- Private benchmark: keeps items hidden for follow-ups but weakens
  reproducibility claims; still publish code + manifests.
- Blog/technical report: fast, no peer review; sufficient for a methods
  demonstration. Academic paper: needs the live replication + H5 evidence and
  a frozen protocol with dates — current artifacts support this path.

## K. Final GO/NO-GO checklist

See `experiments/PHASE2_GO_NO_GO.md`. First live run allowed ONLY when every
criterion is satisfied AND `phase2_approval.yaml` is fully approved AND
`phase2_check` reports `live_execution_allowed: true`.

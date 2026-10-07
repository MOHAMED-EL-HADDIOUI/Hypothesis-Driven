# Weight sweep (simulation-only)

Configs: 108 (6 costs x 3 qualities x 3 q_min x 2 q_target), S1+S2 x 5 seeds x 40 tasks. w_t fixed at 0.002 (eta identical across agents, so it cannot affect allocation). q_target inert in synthetic welfare (live-phase payments only).

H1 pass: 90/108; H4 pass: 108/108.
Feasible (H1 + S1 success + cps<=2xB1): 30/108.

## Selected default for live phase

weights: quality=1.0, cost=0.5, time=0.002; q_min=0.5, q_target=0.9
H1 uplift 35.1% CI [173, 182]; S1 success M=45%, cps M=17.8 vs B1=18.2; H4 gap 0.08%.

## Robustness

Feasible region: 30/108, ALL at q_min=0.5 (0 at 0.6/0.7) — narrow in the acceptance threshold. Within q_min=0.5 it spans every tested cost weight (0.05–0.8) and quality weight (0.5–2.0): robust in weights, knife-edge in q_min. H1 alone passes 90/108 across all q_min levels; the binding constraint is S1 success/cost (market picks mid-quality agents on homogeneous work). The selected config changes exactly one protocol value (q_min 0.7 -> 0.5).

## Figures

- fig-uplift-heatmap.png
- fig-pareto.png

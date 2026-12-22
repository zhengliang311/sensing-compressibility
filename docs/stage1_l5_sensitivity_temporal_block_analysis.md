# Stage 1 L5 sensitivity and temporal-block analysis

Date: 2026-06-08, Asia/Shanghai

This note records the completed L5 follow-up experiments after the frozen
nine-scale Stage 1 baseline. It should be used when updating the main text,
Supplementary Methods, figure captions, and response-to-reviewer logic.

## Files

Collapsed L5 ablations:

- `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv` (`stable`, primary)
- `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_mean_best_summary.csv`
- `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_persistence_best_summary.csv`

Full temporal-block extension:

- `figures/revision/stage1_l5_temporal_block/stage1_l5_temporal_blocks_9scales_best_summary.csv`

Combined comparison table:

- `figures/revision/stage1_l5_ablation/stage1_l5_sensitivity_temporal_block_comparison.csv`

## Main result at epsilon = 0.05

| Scale | N | Frozen L1-L4 rho | Stable delta | Mean delta | Persistence delta | Temporal-block delta | Stable best subset | Temporal blocks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TAMU load N1125 | 1125 | 0.856 | 0.030 | 0.030 | 0.030 | 0.112 | L1+L2+L3+L4+L5 | 16 |
| TAMU voltage V2k | 2000 | 0.955 | 0.010 | 0.009 | 0.008 | 0.043 | L1+L2+L3+L4+L5 | 16 |
| TAMU voltage V10k | 10000 | 0.988 | 0.003 | 0.003 | 0.003 | 0.012 | L1+L2+L3+L4+L5 | 16 |
| PeMS L0 D4 US-101 | 673 | 0.936 | 0.014 | 0.015 | 0.016 | 0.018 | L1+L2+L3+L4+L5 | 8 |
| PeMS L1 D4 mainline | 2291 | 0.978 | 0.000 | 0.000 | 0.000 | 0.001 | L4 | 8 |
| PeMS L2 D4-D7 mainline | 5295 | 0.993 | 0.000 | 0.000 | 0.000 | 0.004 | L4 | 8 |
| EPA CA 2024 | 103 | 0.794 | 0.047 | 0.041 | 0.041 | 0.054 | L1+L2+L3+L4+L5 | 16 |
| EPA US 2024 | 807 | 0.813 | 0.036 | 0.036 | 0.040 | 0.132 | L1+L2+L3+L4+L5 | 16 |
| EPA US 2018-2024 | 689 | 0.817 | 0.040 | 0.039 | 0.038 | 0.173 | L1+L2+L3+L4+L5 | 88 |

## Aggregate behavior

| epsilon | Stable mean delta | Mean-collapse mean delta | Persistence mean delta | Temporal-block mean delta | Stable positive scales | Stable best contains L5 | Temporal best contains L5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.05 | 0.0200 | 0.0192 | 0.0196 | 0.0611 | 7/9 | 7/9 | 9/9 |
| 0.10 | 0.0148 | 0.0139 | 0.0141 | 0.0400 | 7/9 | 7/9 | 8/9 |
| 0.20 | 0.0083 | 0.0076 | 0.0076 | 0.0183 | 8/9 | 8/9 | 9/9 |
| 0.50 | 0.0009 | 0.0007 | 0.0009 | 0.0015 | 9/9 | 9/9 | 9/9 |

## Interpretation

1. The primary collapsed L5 result is robust. The `stable`, `mean`, and
   `persistence` variants produce nearly identical conclusions. Across all
   scales and tolerances, the maximum absolute rho difference is 0.0060
   between `stable` and `mean`, and 0.0062 between
   `stable` and `persistence`.
2. Stable collapsed L5 gives a positive increment over frozen L1-L4 in seven of
   nine scales at epsilon 0.05. The strongest collapsed gains occur in air
   systems and TAMU load; PeMS L1/L2 are already dominated by L4 in the frozen
   static baseline, and TAMU V10k gains are small.
3. The temporal-block extension gives larger increments, especially in EPA US
   2024, EPA US multiyear, and TAMU load. This is scientifically useful because
   it shows that keeping temporal slices separate retains more structure than a
   single collapsed layer.
4. Temporal-block should remain an extended validation rather than the main
   headline result. Its block count differs by system, e.g. 8 blocks for PeMS,
   16 for monthly TAMU/EPA 2024, and 88 for EPA multiyear. Therefore rho and
   k_star must be interpreted with explicit normalization by block count.
5. The manuscript should claim that L5 strengthens the evidence for temporally
   stable compressible structure, not that L5 solves the Stage 2 reconstruction
   gap. In particular, TAMU V10k remains a key example where spectral
   compressibility and deployable temporal-holdout reconstruction separate.

## Recommended manuscript use

- Main text: keep the static L1-L4 nine-scale result as the primary Stage 1
  baseline, then add a concise L5 paragraph showing that temporal stability
  gives positive but heterogeneous increments.
- Figure/Extended Data: show `stable` collapsed L5 as the primary L5 bar or
  slope plot, with `mean` and `persistence` as sensitivity markers.
- Supplementary Methods: describe the three collapsed definitions and the
  temporal-block extension. Explicitly state why `stable = mean * persistence`
  is the primary choice.
- Supplementary Results: report temporal-block as an upper-information
  extension, emphasizing block-count-normalized k_star.
- Next Stage 2 work: test whether Stage1-guided selection and graph-regularized
  reconstruction can convert spectral compressibility into temporal-holdout
  reconstruction, starting with TAMU load, TAMU V10k, PeMS L1, PeMS L2, and EPA
  US 2024.

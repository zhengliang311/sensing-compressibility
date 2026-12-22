# Stage 2 masked spatio-temporal transformer refresh, 2026-06-15

## Provenance

Remote run:

- Host path: `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007`
- Slurm job: `18514`
- Finished: `2026-06-15 05:03:35 CST`
- Seeds: `0, 1, 2`
- Sensor fraction: `k/N ~= 0.20`
- Selection: `stage1_guided_gsp_qr`
- Pulled local path: `figures/revision/stage2_masked_st_transformer/`

Pulled files:

- `stage2_masked_st_transformer_current5_true_none.csv`
- `stage2_masked_st_transformer_pems_l5_decoder_ablation.csv`
- `stage2_masked_st_transformer_remaining4_unified.csv`
- all shard CSVs
- Slurm and unified launcher logs under `logs/hpc_stage2_masked_st_transformer/`

Model checkpoints were left on the HPC node for now. The remote has 103 `.pt` checkpoints, about 37 MB total. CSV metrics are sufficient for the current analysis.

## Generated local analysis tables

- `stage2_masked_st_transformer_9scale_unified_long.csv`
- `stage2_masked_st_transformer_9scale_unified_summary.csv`
- `stage2_masked_st_transformer_9scale_r2_deltas.csv`
- `stage2_masked_st_transformer_pems_l5_ablation_summary.csv`

## Main 9-scale R2 summary

| scale | Linear/BLUE | true-none | spectral-only | Stage1 graph |
|---|---:|---:|---:|---:|
| epa_ca_2024_N103 | 0.026 | -0.276 | -0.215 | -0.112 |
| epa_us_2024_N807 | -14.008 | -0.005 | -0.021 | 0.537 |
| epa_us_multiyear_N689 | 0.431 | 0.024 | 0.026 | 0.607 |
| pems_d4_all_mainline_L1 | 0.477 | 0.744 | 0.765 | 0.862 |
| pems_d4_us101_L0 | 0.836 | 0.740 | 0.769 | 0.891 |
| pems_d4d7_mainline_L2 | 0.581 | 0.831 | 0.845 | 0.893 |
| tamu_load_N1125 | 0.998 | -0.030 | -0.072 | 0.885 |
| tamu_voltage_N10000 | -0.225 | 0.099 | 0.093 | 0.230 |
| tamu_voltage_N2000 | 0.509 | -0.045 | 0.071 | 0.518 |

## Key conclusions

Stage1 graph improves the masked transformer in all nine scales relative to true-none and spectral-only. This supports the central Stage1-to-Stage2 story: the compressible multilayer graph is not only a spectral diagnostic, but also a useful inductive bias for nonlinear reconstruction.

The improvement is broad but not absolute relative to BLUE. Stage1 graph beats BLUE in seven of nine scales. It does not beat BLUE in TAMU load, where BLUE is nearly exact, and in EPA CA, where all nonlinear variants remain unstable because the dataset is small and season-holdout is severe.

For PeMS, Stage1 graph is strong and consistent across spatial scales: L0, L1, and L2 all improve over true-none and spectral-only. This is a clean positive result for the paper because it shows the advantage survives spatial enlargement.

For EPA, the nonlinear model is not reliable on EPA CA, but it becomes compelling at national scale and multiyear scale. This suggests the limitation is not the air-quality domain itself, but the amount/diversity of temporal data and spatial coverage.

For TAMU, the result separates two regimes. Voltage reconstruction benefits from Stage1 graph, especially at V2k. Load reconstruction is already almost solved by linear covariance/BLUE, so the transformer is not the right headline there; it is better treated as a control case showing that simple linear structure can be sufficient in some systems.

## PeMS L5 decoder ablation

| scale | L4 | L4+L5 | L1+L2+L3+L4+L5 |
|---|---:|---:|---:|
| pems_d4_all_mainline_L1 | 0.862 | 0.900 | 0.887 |
| pems_d4d7_mainline_L2 | 0.888 | 0.931 | 0.921 |

For PeMS, adding L5 to the Stage1 graph prior improves the decoder over L4 alone. The full five-layer graph is also strong, but L4+L5 is best in this run. This supports the refined interpretation that the temporal layer is useful as a decoder prior, while it does not need to dominate the Stage1 headline.

## Manuscript implication

The strongest story is:

1. Stage 1 establishes cross-system multilayer compressibility.
2. Stage1-guided GSP-QR uses that structure to select sensors.
3. Masked ST transformer with Stage1 graph prior turns the same structure into a reconstruction bias.
4. The benefit is consistent against neural controls, while classical BLUE remains a meaningful boundary case in very linear systems.

The paper should not claim the nonlinear Stage1 graph method dominates every baseline everywhere. The sharper and safer claim is that Stage1 structure consistently improves the nonlinear decoder, and often converts weak nonlinear reconstruction into competitive or superior reconstruction across scales.

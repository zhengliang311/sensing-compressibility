# EPA hourly PM2.5 three-scale analysis

## Status

This directory summarises the EPA hourly outputs. The transformer checkpoints store the exact training-time spectral node embeddings and Stage1 graph supports, and an independent metric evaluation recomputes held-out station errors from the saved predictions.

## Metric definitions

- `mean per-node R2`: arithmetic mean over reconstructed stations; sensitive to hard low-variance tails.
- `median node R2`: typical reconstructed station performance.
- `pooled R2`: system-level energy-weighted reconstruction quality.
- `frac R2<0`: fraction of reconstructed stations worse than the train-mean baseline.
- Signal-space and original-space metrics are identical for EPA because the raw PM2.5 concentration field is restored after train-only standardization.
- MAE and RMSE are reported in the EPA PM2.5 concentration units used by the raw station records.
- MAPE is stored for completeness but should not be a headline air-quality metric because near-zero concentrations create unstable denominators.

## Key result

`Transformer + Stage1 graph` is the strongest overall method across all three EPA hourly PM2.5 scales. The gains are moderate rather than saturated, but they are consistent across state, regional and national spatial extents and are largest at the national scale.

| scale_label | scope | N | Original pooled R2 | Original median node R2 | Original frac R2<0 | MAE PM2.5 units | RMSE PM2.5 units |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | California | 67 | 0.402 | 0.393 | 0.019 | 3.640 | 6.125 |
| L1 | Western US | 152 | 0.386 | 0.447 | 0.014 | 3.459 | 7.482 |
| L2 | United States | 460 | 0.492 | 0.514 | 0.010 | 3.026 | 6.206 |

## Interpretation

The Stage1 graph prior becomes most valuable as the air-quality system expands from California and the western United States to national coverage. The United States L2 result is the cleanest headline for the US air branch: Stage1-guided reconstruction improves original pooled R2 relative to Linear/BLUE and sharply reduces the negative-R2 station fraction relative to the non-graph transformer variants.

At L0 and L1, Linear/BLUE remains a competitive baseline even though it is no longer best, indicating that short-range PM2.5 co-movement within California and the western United States contains a strong linear component after station filtering and interpolation. This distinction helps separate systems where graph priors mostly regularize a nonlinear model from systems where a classical linear estimator is already near the effective ceiling.

The branch is therefore best positioned as a US air-quality comparison: the same two-stage analysis is applied end-to-end, Stage1 graph priors are compared against transformer baselines, and the national scale tests whether graph-guided gains persist under broad spatial heterogeneity.

## Paper-ready outputs

- `epa_hourly_pm25_3scale_dim8_seed_level_metrics.csv`
- `epa_hourly_pm25_3scale_dim8_method_summary.csv`
- `epa_hourly_pm25_3scale_dim8_compact_table.csv`
- `epa_hourly_pm25_3scale_dim8_compact_table.md`
- `epa_hourly_pm25_3scale_dim8_main_table.csv`
- `epa_hourly_pm25_3scale_dim8_main_table.md`
- `epa_hourly_pm25_3scale_dim8_r2_profile_full.csv`
- `epa_hourly_pm25_3scale_dim8_r2_profile_compact.csv`
- `epa_hourly_pm25_3scale_dim8_r2_profile_compact.md`
- `epa_hourly_pm25_3scale_dim8_r2_tail_profile.csv`
- `epa_hourly_pm25_3scale_dim8_r2_tail_profile.md`
- `epa_hourly_pm25_3scale_dim8_stage1_graph_gains.csv`
- `epa_hourly_pm25_3scale_dim8_stage1_graph_gains.md`
- `epa_hourly_pm25_3scale_dim8_stage1_prior_summary.csv`
- `epa_hourly_pm25_3scale_dim8_stage1_prior_summary.md`
- `epa_hourly_pm25_3scale_dim8_full_seed_audit.csv`
- `epa_hourly_pm25_3scale_dim8_plot_manifest.csv`

## Figures

- `figures/epa_hourly_pm25_original_pooled_r2.png`
- `figures/epa_hourly_pm25_original_mae.png`
- `figures/epa_hourly_pm25_original_negative_fraction.png`
- `figures/epa_hourly_pm25_stage1_graph_r2_profile.png`
- `figures/epa_hourly_pm25_original_r2_cdf_panel.png`
- `audit_plots/*.png` contains the full signal/original histogram and CDF plots for each method and scale.

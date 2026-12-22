# EEA hourly PM2.5 three-scale analysis

## Status

This directory is rebuilt from the checkpoint-contract EEA hourly outputs. The transformer checkpoints store the exact training-time spectral node embeddings and Stage1 graph supports, and the independent metric audit matches the raw Stage 2 CSV rows to floating-point precision.

## Metric definitions

- `mean per-node R2`: arithmetic mean over reconstructed stations; sensitive to hard low-variance tails.
- `median node R2`: typical reconstructed station performance.
- `pooled R2`: system-level energy-weighted reconstruction quality.
- `frac R2<0`: fraction of reconstructed stations worse than the train-mean baseline.
- Signal-space and original-space metrics are identical for EEA because the audit uses `identity_signal` after undoing train-only standardization.
- MAE and RMSE are reported in the EEA PM2.5 concentration units used by the raw station records.
- MAPE is stored for completeness but should not be a headline air-quality metric because near-zero concentrations create unstable denominators.

## Key result

`Transformer + Stage1 graph` is the strongest nonlinear method across all three EEA hourly PM2.5 scales. It is also the strongest overall method at Europe-wide L2; Linear/BLUE remains a strong baseline at the smaller German and west-central scales, which should be discussed as a scale-dependent linear-correlation regime rather than a failure of the Stage1 prior.

| scale_label | scope | N | Original pooled R2 | Original median node R2 | Original frac R2<0 | MAE PM2.5 units | RMSE PM2.5 units |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | Germany | 167 | 0.730 | 0.766 | 0.000 | 2.126 | 3.750 |
| L1 | Germany+France+Benelux | 359 | 0.694 | 0.726 | 0.000 | 2.338 | 3.998 |
| L2 | Europe-wide | 669 | 0.300 | 0.662 | 0.016 | 3.273 | 10.519 |

## Interpretation

The Stage1 graph prior becomes most valuable as the air-quality system expands from national to Europe-wide coverage. The Europe-wide L2 result is the cleanest headline for the European air branch: Stage1-guided reconstruction improves the original pooled R2 and reduces the negative-R2 station fraction relative to the non-graph transformer variants.

At L0 and L1, the linear/BLUE baseline is competitive or stronger in pooled R2, indicating that short-range PM2.5 co-movement within Germany and west-central Europe is highly linear after the station filtering and interpolation pipeline. This is scientifically useful: it separates systems where graph priors mostly regularize a nonlinear model from systems where a classical linear estimator is already near the effective ceiling.

The branch is therefore best positioned as a European air-quality validation and boundary case: the same unified pipeline runs end-to-end, Stage1 graph priors help the masked transformer substantially against transformer baselines, and Europe-wide scale shows the clearest graph-guided gain.

## Paper-ready outputs

- `eea_hourly_pm25_3scale_dim8_seed_level_metrics.csv`
- `eea_hourly_pm25_3scale_dim8_method_summary.csv`
- `eea_hourly_pm25_3scale_dim8_compact_table.csv`
- `eea_hourly_pm25_3scale_dim8_compact_table.md`
- `eea_hourly_pm25_3scale_dim8_main_table.csv`
- `eea_hourly_pm25_3scale_dim8_main_table.md`
- `eea_hourly_pm25_3scale_dim8_r2_profile_full.csv`
- `eea_hourly_pm25_3scale_dim8_r2_profile_compact.csv`
- `eea_hourly_pm25_3scale_dim8_r2_profile_compact.md`
- `eea_hourly_pm25_3scale_dim8_r2_tail_profile.csv`
- `eea_hourly_pm25_3scale_dim8_r2_tail_profile.md`
- `eea_hourly_pm25_3scale_dim8_stage1_graph_gains.csv`
- `eea_hourly_pm25_3scale_dim8_stage1_graph_gains.md`
- `eea_hourly_pm25_3scale_dim8_stage1_prior_summary.csv`
- `eea_hourly_pm25_3scale_dim8_stage1_prior_summary.md`
- `eea_hourly_pm25_3scale_dim8_full_seed_audit.csv`
- `eea_hourly_pm25_3scale_dim8_plot_manifest.csv`

## Figures

- `figures/eea_hourly_pm25_original_pooled_r2.png`
- `figures/eea_hourly_pm25_original_mae.png`
- `figures/eea_hourly_pm25_original_negative_fraction.png`
- `figures/eea_hourly_pm25_stage1_graph_r2_profile.png`
- `figures/eea_hourly_pm25_original_r2_cdf_panel.png`
- `audit_plots/*.png` contains the full signal/original histogram and CDF audit plots.

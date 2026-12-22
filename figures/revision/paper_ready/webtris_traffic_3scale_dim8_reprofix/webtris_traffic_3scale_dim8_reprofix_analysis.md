# WebTRIS 12-week traffic three-scale reprofix analysis

## Status

This directory is rebuilt from the checkpoint-contract refresh outputs.  The
transformer checkpoints store the exact training-time spectral node embeddings
and Stage1 graph supports, and the independent metric audit matches the raw
Stage 2 CSV rows to floating-point precision.

## Metric definitions

- `mean per-node R2`: arithmetic mean over reconstructed detectors; sensitive to hard low-variance tails.
- `median node R2`: typical reconstructed detector performance.
- `pooled R2`: system-level energy-weighted reconstruction quality.
- `frac R2<0`: fraction of reconstructed detectors worse than the train-mean baseline.
- Signal-space metrics are computed in `log1p(total_volume)`.
- Original-space metrics are computed after inverse transform to vehicles per 15-minute bin.
- MAPE is stored for completeness but should not be a headline WebTRIS metric because near-zero volumes create unstable denominators.

## Key result

`Transformer + Stage1 graph` is the strongest method across all three WebTRIS scales by original pooled R2 and original-unit MAE/RMSE.

| scale_label | scope | N | Original pooled R2 | Original median node R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | M25 | 735 | 0.939 | 0.979 | 0.023 | 47.211 | 102.165 |
| L1 | M25+M1+M6+M4+M62 | 3229 | 0.918 | 0.981 | 0.026 | 42.115 | 99.016 |
| L2 | All active WebTRIS sites | 6521 | 0.918 | 0.975 | 0.020 | 35.176 | 84.712 |

## Interpretation

The Stage1 graph prior remains useful as spatial scope expands from M25 to major motorways and then to all active WebTRIS sites.  The original-space pooled R2 stays near 0.92 or above, while the negative-R2 detector fraction remains around two to three percent.

The signal-space mean per-node R2 is much lower, and in some cases negative, because a small hard tail of low-energy or low-variance detectors has tiny baseline variance.  This is why the paper should report the full R2 profile: mean per-node, median node, pooled R2, and the negative-tail fraction.

The refresh preserves the previous WebTRIS conclusion but upgrades the evidence chain: the result is now audit-reproducible from saved checkpoints and can serve as the final European traffic candidate branch.

## Paper-ready outputs

- `webtris_traffic_3scale_dim8_reprofix_seed_level_metrics.csv`
- `webtris_traffic_3scale_dim8_reprofix_method_summary.csv`
- `webtris_traffic_3scale_dim8_reprofix_compact_table.csv`
- `webtris_traffic_3scale_dim8_reprofix_compact_table.md`
- `webtris_traffic_3scale_dim8_reprofix_r2_profile_full.csv`
- `webtris_traffic_3scale_dim8_reprofix_r2_profile_compact.csv`
- `webtris_traffic_3scale_dim8_reprofix_r2_profile_compact.md`
- `webtris_traffic_3scale_dim8_reprofix_r2_tail_profile.csv`
- `webtris_traffic_3scale_dim8_reprofix_r2_tail_profile.md`
- `webtris_traffic_3scale_dim8_reprofix_stage1_graph_gains.csv`
- `webtris_traffic_3scale_dim8_reprofix_stage1_graph_gains.md`
- `webtris_traffic_3scale_dim8_reprofix_stage1_prior_summary.csv`
- `webtris_traffic_3scale_dim8_reprofix_stage1_prior_summary.md`
- `webtris_traffic_3scale_dim8_reprofix_full_seed_audit.csv`
- `webtris_traffic_3scale_dim8_reprofix_plot_manifest.csv`

## Figures

- `figures/webtris_reprofix_original_pooled_r2.png`
- `figures/webtris_reprofix_original_mae.png`
- `figures/webtris_reprofix_original_negative_fraction.png`
- `figures/webtris_reprofix_stage1_graph_r2_profile.png`
- `figures/webtris_reprofix_original_r2_cdf_panel.png`
- `audit_plots/*.png` contains the full signal/original histogram and CDF audit plots.

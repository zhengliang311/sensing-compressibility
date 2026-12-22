# SimBench German power three-scale analysis

## Status

This directory is rebuilt from the full-year 15-min SimBench voltage caches and the checkpoint-contract Stage 2 metric audits for L0/L1/L2. SimBench is a Germany-based benchmark power-grid branch with simulated AC power-flow voltage magnitudes, not a real measured sensor network.

## Metric definitions

- `mean per-node R2`: arithmetic mean over reconstructed buses; sensitive to low-variance bus tails.
- `median node R2`: typical reconstructed bus performance.
- `pooled R2`: system-level energy-weighted reconstruction quality.
- `frac R2<0`: fraction of reconstructed buses worse than the train-mean baseline.
- SimBench uses `identity_signal`, so signal-space and original-space metrics are identical after undoing train-only standardization.
- MAE/RMSE are reported in per-unit voltage magnitude p.u.

## Stage 1 prior at epsilon=0.05

| scale_label | scope | best_stable_l5_subset | best_stable_l5_rho | best_stable_l5_k_star | delta_rho_vs_l1_l4 |
| --- | --- | --- | --- | --- | --- |
| L0 | HVMV mixed all | L1+L2+L3+L4+L5 | 0.997 | 5.200 | 0.001 |
| L1 | MVLV rural all | L1+L2+L3+L4+L5 | 0.999 | 4.000 | 1.83e-04 |
| L2 | MVLV urban all | L1+L2+L3+L4+L5 | 1.000 | 4.600 | 1.34e-04 |

## Stage 2 graph-guided result

| scale_label | scope | N | Original pooled R2 | Original median node R2 | Original mean node R2 | Original frac R2<0 | MAE p.u. | RMSE p.u. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | HVMV mixed all | 1942 | 0.999 | 0.999 | 0.980 | 0.004 | 1.80e-04 | 2.75e-04 |
| L1 | MVLV rural all | 5479 | 0.961 | 0.968 | -2.013 | 4.56e-04 | 6.19e-04 | 8.96e-04 |
| L2 | MVLV urban all | 10458 | 1.000 | 1.000 | 1.000 | 0.000 | 2.90e-05 | 4.60e-05 |

## Interpretation

The three SimBench scales form a strong physical-structure positive control. Stage 1 finds highly compressible voltage fields across all scales, with stable-L5 generally preserving or improving the L1-L4 spectral prior and becoming the Stage 2 graph prior.

Linear/BLUE is nearly saturated at all scales, which is expected for smooth voltage fields governed by network physics and covariance structure. The Stage1 graph transformer is the only neural variant that approaches or exceeds this ceiling: it is far stronger than true-none and spectral-only controls at L0/L1 and becomes the strongest method at L2 by pooled R2 and p.u. error.

The branch should be written as a non-US/German power benchmark and boundary case. It does not prove that nonlinear decoding is always needed; instead, it shows that the same Stage1-to-Stage2 graph contract identifies when a classical linear decoder is near-optimal and when the Stage1 graph prior is essential for a neural masked decoder.

## Paper-ready outputs

- `simbench_power_3scale_dim8_seed_level_metrics.csv`
- `simbench_power_3scale_dim8_method_summary.csv`
- `simbench_power_3scale_dim8_compact_table.csv`
- `simbench_power_3scale_dim8_compact_table.md`
- `simbench_power_3scale_dim8_main_table.csv`
- `simbench_power_3scale_dim8_main_table.md`
- `simbench_power_3scale_dim8_r2_profile_full.csv`
- `simbench_power_3scale_dim8_r2_profile_compact.csv`
- `simbench_power_3scale_dim8_r2_profile_compact.md`
- `simbench_power_3scale_dim8_r2_tail_profile.csv`
- `simbench_power_3scale_dim8_r2_tail_profile.md`
- `simbench_power_3scale_dim8_stage1_graph_gains.csv`
- `simbench_power_3scale_dim8_stage1_graph_gains.md`
- `simbench_power_3scale_dim8_stage1_prior_summary.csv`
- `simbench_power_3scale_dim8_stage1_prior_summary.md`
- `simbench_power_3scale_dim8_stage1_prior_all_eps.csv`
- `simbench_power_3scale_dim8_full_seed_audit.csv`
- `simbench_power_3scale_dim8_plot_manifest.csv`

## Figures

- `figures/simbench_power_original_pooled_r2.png`
- `figures/simbench_power_original_rmse.png`
- `figures/simbench_power_original_negative_fraction.png`
- `figures/simbench_power_stage1_graph_r2_profile.png`
- `figures/simbench_power_original_r2_cdf_panel.png`
- `audit_plots/*.png` contains the full signal/original histogram and CDF audit plots.

# WebTRIS 12-week traffic three-scale Stage 2 analysis

## Metric definitions

- `mean per-node R2`: arithmetic mean over reconstructed detectors; sensitive to low-variance hard-tail nodes.
- `median node R2`: typical reconstructed detector performance.
- `pooled R2`: system-level energy-weighted reconstruction quality, computed by pooling residual and baseline sums of squares across reconstructed detectors.
- `frac R2<0`: fraction of reconstructed detectors worse than the train-mean baseline.
- Signal-space metrics are computed in the modeling signal space, `log1p(total_volume)`. Original-space MAE/RMSE and R2 are computed after inverse transform to vehicles per 15-minute bin.
- MAPE is retained in CSV outputs but should not be a headline metric because near-zero traffic volumes produce unstable percentage denominators.

## Key result

Across all three WebTRIS scales, `Transformer + Stage1 graph` is the strongest neural reconstruction method by original pooled R2 and original-unit MAE/RMSE.

| Scale | N | Original pooled R2 | Original median R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| L0 M25 | 735 | 0.936 | 0.976 | 0.023 | 49.31 | 104.09 |
| L1 M25+M1+M6+M4+M62 | 3229 | 0.918 | 0.981 | 0.026 | 42.57 | 99.48 |
| L2 All active WebTRIS sites | 6521 | 0.918 | 0.974 | 0.020 | 35.24 | 84.71 |

## Interpretation

The Stage1 graph prior remains useful as spatial scope expands from the M25 (`N=735`) to major motorways (`N=3229`) and all active UK WebTRIS sites (`N=6521`). This supports the actionability claim: the same multigraph compressibility structure identified in Stage 1 can guide sensor placement and nonlinear spatio-temporal reconstruction at much larger traffic scales.

The negative mean per-node R2 values in signal space do not contradict the high median and pooled R2 values. They indicate a small hard tail of low-energy or low-variance detectors whose individual baseline denominator is tiny; these nodes can dominate an unweighted arithmetic mean. Therefore, the paper should report the full R2 profile, not a single R2 number.

The negative-tail fraction is small for the Stage1 graph transformer in original space: about 2.3% at L0, 2.6% at L1, and 2.0% at L2. This is a useful robustness statement because it quantifies how much of the reconstructed detector set remains worse than baseline.

Linear/BLUE can have high median R2 but poor pooled/original performance at L0 and L2, showing that a small number of large errors can dominate physical-unit reconstruction. This helps motivate nonlinear masked ST reconstruction rather than relying only on linear covariance reconstruction.

## Output files

- `webtris_traffic_3scale_dim8_full_seed_audit.csv`
- `webtris_traffic_3scale_dim8_r2_profile_full.csv`
- `webtris_traffic_3scale_dim8_r2_profile_compact.csv`
- `webtris_traffic_3scale_dim8_r2_tail_profile.csv`
- `webtris_traffic_3scale_dim8_stage1_graph_gains.csv`
- `webtris_traffic_3scale_dim8_compact_table.csv`

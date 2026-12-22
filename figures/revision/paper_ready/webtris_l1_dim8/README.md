# WebTRIS L1 Dim-8 Matched Stage 2 Archive

Date archived: 2026-06-20

Purpose: paper-ready archive for the WebTRIS L1 matched masked-ST-transformer
run. This run uses `node_embedding_dim=8`, matching the American nine-scale
Stage 2 setting.

## System

- Scale id: `webtris_major_motorways_L1`
- Source: UK National Highways WebTRIS
- Scope: M25 + M1 + M6 + M4 + M62 active sites
- Signal: `log1p(total_volume)`
- Original unit: vehicles per 15-minute bin
- Shape: `T=8064`, `N=3229`
- Selected sensors: `k=646`, approximately 20%
- Stage 1 prior: `L1+L2+L3+L4+L5`, stable L5, `omega=1`

## Main Files

- `stage2_masked_st_transformer_webtris_l1_dim8.csv`:
  raw Stage 2 rows, three methods by three seeds.
- `stage2_masked_st_transformer_webtris_l1_dim8_summary.csv`:
  grouped dim-8 summary.
- `stage2_masked_st_transformer_webtris_l1_dim8_vs_dim16.csv`:
  sensitivity comparison against the earlier dim-16 screening run.
- `stage2_metric_distribution_summary.csv`:
  unified metric audit including signal/original R2 profiles and original-unit
  MAE/RMSE.
- `stage2_metric_distribution_nodes.csv`:
  node-level R2 and error table for reconstructed detectors.
- `plots/`:
  signal-space and original-space R2 histogram/CDF plots.
- `logs/`:
  Slurm and variant training logs.
- `model_checkpoints_manifest.csv`:
  manifest of pulled model checkpoints kept in the main checkpoint directory.
- `archive_manifest.csv`:
  file manifest for this archive.

## Three-Seed Mean Results

| Method | Signal mean R2 | Signal median R2 | Signal pooled R2 | Signal frac R2<0 | Original mean R2 | Original median R2 | Original pooled R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | -3.614 | 0.968 | 0.712 | 0.0499 | -0.275 | 0.961 | 0.621 | 0.0883 | 69.85 | 213.44 |
| Transformer true-none | -7.406 | 0.834 | 0.629 | 0.0262 | 0.384 | 0.791 | 0.744 | 0.0310 | 110.39 | 175.00 |
| Transformer spectral-only dim=8 | -8.677 | 0.869 | 0.658 | 0.0289 | 0.367 | 0.837 | 0.783 | 0.0319 | 98.62 | 161.59 |
| Transformer + Stage1 graph dim=8 | -2.746 | 0.982 | 0.870 | 0.0253 | 0.860 | 0.981 | 0.918 | 0.0261 | 42.57 | 99.48 |

## Interpretation

The dim-8 matched run confirms that the Stage1 graph prior, rather than a
larger node embedding, drives the reconstruction gain. The Stage1 graph
transformer has much higher pooled R2 and much lower original-unit MAE/RMSE than
both true-none and spectral-only variants.

The signal-space mean per-node R2 is still negative because a small fraction of
low-energy or distribution-shifted detectors has very poor per-node R2. This is
why the paper should report the full R2 profile: mean per-node, median node,
pooled R2 and fraction R2<0, in both signal and original spaces.

Dim-16 is slightly better than dim-8 for the Stage1 graph variant, but the
difference is small: pooled R2 is effectively unchanged, while MAE/RMSE improve
by only a few vehicles per 15-minute bin. Use dim-8 as the matched headline
result and dim-16 as an embedding-dimension sensitivity.

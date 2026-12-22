# WebTRIS L0 Dim-8 Matched Stage 2 Archive

Date archived: 2026-06-20

Purpose: paper-ready archive for the WebTRIS L0 matched masked-ST-transformer
run. This run uses `node_embedding_dim=8`, matching the American nine-scale
Stage 2 setting and the WebTRIS L1 matched run.

## System

- Scale id: `webtris_m25_L0`
- Source: UK National Highways WebTRIS
- Scope: M25 active sites
- Signal: `log1p(total_volume)`
- Original unit: vehicles per 15-minute bin
- Shape: `T=8064`, `N=735`
- Selected sensors: `k=147`, approximately 20%
- Reconstructed sensors: `N-k=588`
- Stage 1 prior: `L1+L2+L3+L4+L5`, stable L5, `omega=10`

## Main Files

- `stage2_masked_st_transformer_webtris_l0_dim8.csv`:
  raw Stage 2 rows, three transformer variants by three seeds, with repeated
  linear/BLUE reference rows.
- `stage2_masked_st_transformer_webtris_l0_dim8_summary.csv`:
  grouped dim-8 summary from the unified metric audit.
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
| Linear/BLUE | -17.403 | 0.971 | 0.858 | 4.3% | -101.748 | 0.979 | -32.948 | 7.3% | 61.37 | 2401.83 |
| Transformer true-none | -45.098 | 0.810 | 0.632 | 2.8% | 0.768 | 0.853 | 0.813 | 2.8% | 103.69 | 178.11 |
| Transformer spectral-only dim=8 | -43.096 | 0.798 | 0.618 | 2.6% | 0.757 | 0.840 | 0.801 | 2.6% | 108.45 | 183.92 |
| Transformer + Stage1 graph dim=8 | -23.121 | 0.972 | 0.906 | 2.7% | 0.895 | 0.976 | 0.936 | 2.3% | 49.31 | 104.09 |

## Interpretation

The M25 L0 result is a strong positive case for the Stage1-guided graph prior
under the matched dim-8 protocol. The Stage1 graph transformer gives the best
pooled R2 in both signal and original spaces and the lowest original-unit
MAE/RMSE among the neural variants. It also fixes the extreme original-space
failure of linear/BLUE, whose pooled original R2 is dominated by a small number
of very large-volume errors.

Mean per-node R2 remains negative in signal space because a small fraction of
low-energy or shifted detectors has very poor single-node R2. This reinforces
the unified reporting rule: report mean per-node, median node, pooled R2 and
fraction R2<0 together, plus original-unit MAE/RMSE. The median and pooled
metrics show that most reconstructed detectors are accurate, while the tail
metrics expose the hard detector subset that should be discussed separately.

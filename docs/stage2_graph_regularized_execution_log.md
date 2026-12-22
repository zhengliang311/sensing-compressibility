# Stage2 graph-regularized reconstruction execution log

Date: 2026-06-09, Asia/Shanghai

Purpose: test whether the Stage 1 graph operator can improve reconstruction
itself, after Stage1-guided selection showed that selection alone helps PeMS
but does not close the TAMU V10k and EPA US 2024 gaps.

## Script

- `scripts/revision/stage2_graph_regularized_reconstruction.py`

The script evaluates the same selected sensor set with two reconstruction
backends:

1. BLUE / covariance-based linear-MMSE reconstruction, the frozen Stage 2
   baseline backend.
2. Graph-Tikhonov reconstruction:
   `min_x ||P_S x - y_S||^2 + lambda x^T L_stage1 x`.

`lambda` is selected only on a validation block and evaluated once on the held-
out test block.

## Validation/test protocol

- TAMU: chronological 60% train, 10% validation, 30% test.
- PeMS: weeks 1-2 train, week 3 validation, week 4 test.
- EPA US 2024: winter/spring train, fall validation, summer test.

All centering and covariance fitting use the train block only.

## Current diagnostic run

Server:

- GPU2: `ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn`
- Remote project: `/home/erzhu419/sensing-compressibility-v10k`

Started:

- `2026-06-09 10:30 CST`
- Wrapper PID: `3197494`
- Log: `logs/stage2_graph_regularized_5diagnostics_20260609_103001.log`

Command:

```bash
taskset -c 0-15 /home/erzhu419/miniconda3/envs/csbapr/bin/python \
  scripts/revision/stage2_graph_regularized_reconstruction.py \
  --scale-id tamu_load_N1125 \
  --scale-id tamu_voltage_N10000 \
  --scale-id pems_d4_all_mainline_L1 \
  --scale-id pems_d4d7_mainline_L2 \
  --scale-id epa_us_2024_N807 \
  --selection-methods stage1_guided_gsp_qr gsp_qr mi_greedy \
  --k-frac 0.05 0.10 0.20 \
  --lambda-grid 1e-4 1e-3 1e-2 1e-1 1 10 100 1000 \
  --stage1-epsilon 0.05 \
  --stage1-k-factor 1 \
  --out-dir figures/revision/stage2_graph_regularized \
  --out stage2_graph_regularized_5diagnostics.csv \
  --val-out stage2_graph_regularized_5diagnostics_lambda_validation.csv \
  --solve-chunk-size 192
```

Diagnostic systems:

1. TAMU load N1125: positive control.
2. TAMU voltage V10k: Stage 1 strong but linear Stage 2 weak gap case.
3. PeMS L1: Stage1-guided selection improved strongly.
4. PeMS L2: large traffic positive case.
5. EPA US 2024: seasonal distribution-shift case.

Initial check:

- Remote compile and dry-run passed.
- Previous Stage1-guided selection checkpoints are available on GPU2 and are
  reused for `stage1_guided_gsp_qr`, avoiding repeated V10k eigensolves.
- The formal run started on TAMU load and immediately reused the previous
  Stage1-guided checkpoint.

Expected outputs:

- `figures/revision/stage2_graph_regularized/stage2_graph_regularized_5diagnostics.csv`
- `figures/revision/stage2_graph_regularized/stage2_graph_regularized_5diagnostics_lambda_validation.csv`
- Selection checkpoints under
  `figures/revision/stage2_graph_regularized/selection_checkpoints/`

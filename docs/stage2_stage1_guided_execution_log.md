# Stage1-guided Stage 2 execution log

Date: 2026-06-08, Asia/Shanghai

Purpose: test whether Stage 1 compressible graph structure can guide Stage 2
sensor selection under the frozen temporal-holdout reconstruction protocol.

## Script

- `scripts/revision/stage2_stage1_guided.py`

The script adds `stage1_guided_gsp_qr`, keeps the frozen Stage 2 splits and
BLUE reconstruction metric, and writes results to a new directory:

- `figures/revision/stage2_stage1_guided/`

It records Stage 1 source, epsilon, K factor, best subset, omega, rho, k_star,
raw bandwidth, used bandwidth, and selected-sensor checkpoint path.

## Current diagnostic run

Server:

- GPU2: `ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn`
- Remote project: `/home/erzhu419/sensing-compressibility-v10k`

Started:

- `2026-06-08 16:12 CST`
- Wrapper PID: `2631692`
- Python PID at first check: `2631703`
- Log: `logs/stage2_stage1_guided_5diagnostics_stable_l5_20260608_161205.log`

Command:

```bash
taskset -c 0-15 /home/erzhu419/miniconda3/envs/csbapr/bin/python \
  scripts/revision/stage2_stage1_guided.py \
  --scale-id tamu_load_N1125 \
  --scale-id tamu_voltage_N10000 \
  --scale-id pems_d4_all_mainline_L1 \
  --scale-id pems_d4d7_mainline_L2 \
  --scale-id epa_us_2024_N807 \
  --stage1-source stable_l5 \
  --stage1-epsilon 0.05 0.10 0.20 \
  --stage1-k-factor 0.5 1 2 4 \
  --k-frac 0.05 0.10 0.20 \
  --out-dir figures/revision/stage2_stage1_guided \
  --out stage2_stage1_guided_5diagnostics_stable_l5.csv
```

Diagnostic systems:

1. TAMU load N1125: positive control.
2. TAMU voltage V10k: Stage 1 strong but Stage 2 weak gap case.
3. PeMS L1: MI generalization-gap case.
4. PeMS L2: large traffic positive case.
5. EPA US 2024: seasonal distribution-shift case.

Design:

- Stage 1 source: stable collapsed L5.
- Epsilon grid: `0.05, 0.10, 0.20`.
- Bandwidth factors: `0.5, 1, 2, 4`.
- Sensor fractions: `0.05, 0.10, 0.20`.
- Splits follow the frozen Stage 2 baseline:
  - TAMU: chronological 70/30.
  - PeMS: weeks 1-3 train, week 4 test.
  - EPA US 2024: winter/spring/fall train, summer test.

Checkpoint decision:

- Selection checkpoints are keyed by the actual computational graph and
  `K_used`, not by the interpretive epsilon/factor label. This avoids repeated
  eigensolves when several Stage 1 labels collapse to the same graph bandwidth,
  especially for TAMU V10k.

First progress check:

- TAMU load completed all 12 Stage1-label configurations and wrote 36 result
  rows.
- The run then entered TAMU voltage V10k with `k_grid=[500, 1000, 2000]` and
  `K_used=2000` for the first Stage1-guided configuration.

## Completion status

Status checked on 2026-06-09:

- Remote run completed with `status=0` on 2026-06-08 18:13 CST.
- Result file pulled locally:
  `figures/revision/stage2_stage1_guided/stage2_stage1_guided_5diagnostics_stable_l5.csv`.
- Remote log pulled locally:
  `logs/stage2_stage1_guided_5diagnostics_stable_l5_20260608_161205.log`.
- Selection checkpoints pulled locally under
  `figures/revision/stage2_stage1_guided/selection_checkpoints/`.
- Rows: 180 data rows, 36 per diagnostic scale.
- Selection checkpoints: 15 unique graph/bandwidth checkpoints. The low number
  confirms checkpoint reuse across repeated epsilon/factor labels that share the
  same actual graph and `K_used`.

Baseline-comparison summary:

- `figures/revision/stage2_stage1_guided/stage2_stage1_guided_5diagnostics_stable_l5_vs_baseline_summary.csv`

Best Stage1-guided result versus frozen Stage 2 baseline at the largest tested
sensor fraction, k/N approximately 0.20:

| Scale | Stage1-guided R2_unsel | Best frozen baseline | Difference | Interpretation |
|---|---:|---:|---:|---|
| TAMU load N1125 | 0.9983 | 0.9996 | -0.0013 | essentially tied with the positive-control MI baseline |
| TAMU voltage V10k | -0.0609 | -0.0329 | -0.0280 | Stage1-guided selection does not close the V10k reconstruction gap |
| PeMS L1 | 0.8795 | 0.7886 | +0.0909 | clear improvement over Pearson-GSP and far above MI-greedy |
| PeMS L2 | 0.9168 | 0.8926 | +0.0242 | moderate improvement over the best frozen baseline |
| EPA US 2024 | -0.6279 | -0.2351 | -0.3927 | seasonal holdout remains difficult; selection alone is not enough |

Scientific interpretation:

- Stage1-guided selection is useful where the Stage 1 graph captures stable
  spatial/topological structure that generalizes across the temporal holdout,
  especially PeMS L1 and PeMS L2.
- Selection alone is not sufficient for the hard distribution-shift cases:
  TAMU V10k and EPA US 2024 still need reconstruction-level changes.
- The next experiment should therefore implement graph-regularized
  reconstruction using the Stage 1 operator, with lambda selected only on a
  validation block.

# Baseline freeze: fullscale static Stage 1 and temporal-holdout Stage 2

Freeze date: 2026-06-06, Asia/Shanghai

Purpose: lock the current scientific baseline before adding the L5 temporal
ablation, Stage1-guided Stage2 selection, and graph-regularized reconstruction.
All later experiments should be compared against this baseline, not mixed into
it.

## Frozen manifest

File manifest:

- `docs/baseline_freeze_manifest_20260606.csv`

The manifest records sizes, modification times, and SHA256 hashes for the main
scripts, result CSVs, manuscript files, and audit documents. Large cache files
are frozen by size and modification time only to avoid expensive whole-cache
hashing.

Git note: the working tree was already dirty at freeze time and contained many
pre-existing manuscript, figure, template, and result-file changes. Therefore
this freeze is a scientific/file-manifest freeze, not a clean git tag.

## Frozen data scope

The baseline uses the current nine fullscale caches:

| Class | Scale | Cache | N | T |
|---|---|---|---:|---:|
| Power | TAMU load | `tamu_full2016_N1125.pkl` | 1125 | 8784 |
| Power | TAMU voltage V2k | `tamu_voltage_full2016_N2000.pkl` | 2000 | 8784 |
| Power | TAMU voltage V10k | `tamu_voltage_full2016_N10000.pkl` | 10000 | 8784 |
| Traffic | PeMS L0 | `pems_d4_fwy101_L0_20260413_20260510_N673.pkl` | 673 | 8064 |
| Traffic | PeMS L1 | `pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl` | 2291 | 8064 |
| Traffic | PeMS L2 | `pems_04050607_mainline_20260413_20260510_N5295.pkl` | 5295 | 8064 |
| Air | EPA CA 2024 | `epa_ca_2024_N103.pkl` | 103 | 366 |
| Air | EPA US 2024 | `epa_us_2024_N807.pkl` | 807 | 366 |
| Air | EPA US multiyear | `epa_us_multiyear_N689.pkl` | 689 | 2557 |

## Frozen Stage 1 baseline

Result files:

- `figures/revision/stage1_fullscale/stage1_fullscale_9scales_all_configs.csv`
- `figures/revision/stage1_fullscale/stage1_fullscale_9scales_best_summary.csv`

Protocol:

- Static multilayer spectral-compressibility sweep only.
- Layers used in the main sweep: L1 physical/topological, L2 Pearson, L3 mutual
  information, L4 Granger.
- L5 temporal-slice graphs exist in the caches but are not part of this frozen
  Stage 1 main sweep.
- Configuration count: 37 per scale, consisting of four single layers and
  eleven multilayer subsets with omega in `{1, 5, 10}`.
- Epsilon values: `{0.05, 0.10, 0.20, 0.50}`.

Strict-tolerance summary at epsilon = 0.05:

| Scale | Best subset | rho | k_star | Best single rho | Delta rho |
|---|---|---:|---:|---:|---:|
| TAMU load N1125 | L1+L2+L3+L4 | 0.8558 | 162.25 | 0.4222 | 0.4336 |
| TAMU voltage V2k | L1+L2+L3+L4 | 0.9546 | 90.75 | 0.8365 | 0.1181 |
| TAMU voltage V10k | L1+L2+L3+L4 | 0.9876 | 124.00 | 0.9484 | 0.0392 |
| PeMS L0 D4 US-101 | L1+L2+L3+L4 | 0.9357 | 43.25 | 0.6508 | 0.2849 |
| PeMS L1 D4 mainline | L4 | 0.9782 | 50.00 | 0.9782 | 0.0000 |
| PeMS L2 D4-D7 mainline | L4 | 0.9928 | 38.00 | 0.9928 | 0.0000 |
| EPA CA 2024 | L1+L2+L3+L4 | 0.7937 | 21.25 | 0.2136 | 0.5801 |
| EPA US 2024 | L1+L2+L3+L4 | 0.8126 | 151.25 | 0.1970 | 0.6156 |
| EPA US 2018-2024 | L1+L2+L3+L4 | 0.8175 | 125.75 | 0.2105 | 0.6070 |

Interpretation frozen for baseline:

- Stage 1 demonstrates cross-system spectral compressibility, but not uniformly
  saturated compressibility.
- Strict tolerance is strongest for PeMS and TAMU voltage, and more moderate for
  air-quality systems and TAMU load.
- Stage 1 does not by itself prove temporal-holdout reconstruction.

## Frozen Stage 2 baseline

Result files:

- `figures/revision/stage2_fullscale_split/stage2_fullscale_split_9scale_primary_all_rows.csv`
- `figures/revision/stage2_fullscale_split/stage2_fullscale_split_9scale_primary_summary.csv`
- Per-scale CSVs under `figures/revision/stage2_fullscale_split/`.

Protocol:

- Train-only centering, covariance fitting, and sensor selection.
- Held-out temporal evaluation.
- Methods: `mi_greedy`, `gsp_qr`, and 10 random seeds.
- Reconstruction: covariance BLUE/kriging using the training covariance.
- Main metric: `R2_unsel_test`; `R2_all_test` is secondary because selected
  sensors are observed exactly.
- Full k grid `{0.05, 0.10, 0.20, 0.30, 0.50, 0.70}` for the smaller and medium
  scales.
- Primary low grid `{0.05, 0.10, 0.20}` for PeMS L2 and TAMU V10k.

Per-scale row counts:

| File | Rows | Note |
|---|---:|---|
| `pems_l0_week_holdout.csv` | 72 | full grid |
| `pems_l1_week_holdout.csv` | 72 | full grid |
| `pems_l2_week_holdout.csv` | 36 | primary low grid |
| `tamu_load_full2016_chronological.csv` | 72 | full grid |
| `tamu_v2k_full2016_chronological.csv` | 72 | full grid |
| `tamu_v10k_full2016_chronological.csv` | 36 | primary low grid |
| `epa_ca_2024_summer_holdout.csv` | 72 | full grid |
| `epa_us_2024_summer_holdout.csv` | 72 | full grid |
| `epa_us_multiyear_year_holdout.csv` | 72 | full grid |

Key k/N approximately 0.20 baseline results:

| Scale | MI R2_unsel | GSP R2_unsel | Random mean R2_unsel |
|---|---:|---:|---:|
| PeMS L0 | 0.9225 | 0.8993 | 0.9082 |
| PeMS L1 | 0.1453 | 0.7886 | 0.7214 |
| PeMS L2 | 0.8926 | 0.8008 | 0.7596 |
| TAMU load | 0.9996 | 0.9779 | 0.9877 |
| TAMU voltage V2k | 0.4654 | 0.4577 | 0.5163 |
| TAMU voltage V10k | -0.0954 | -0.0329 | -0.0658 |
| EPA CA 2024 | 0.4608 | 0.3215 | 0.2850 |
| EPA US 2024 | -0.2351 | -0.6481 | -0.9301 |
| EPA US multiyear | 0.4338 | 0.3156 | 0.1918 |

Interpretation frozen for baseline:

- Stage 2 is a stricter deployable reconstruction test, not another definition
  of compressibility.
- TAMU load, PeMS L0, and PeMS L2 show strong held-out reconstruction.
- TAMU voltage, especially V10k, shows a large gap between spectral
  compressibility and covariance-BLUE reconstruction.
- PeMS L1 shows that MI-greedy can overfit the training covariance while GSP and
  random generalize better.
- EPA US 2024 shows strong seasonal distribution shift under summer holdout.

## Known baseline limitations

1. L5 temporal-slice graphs are cached but not used in the frozen Stage 1 main
   sweep.
2. Stage 2 GSP uses a Pearson graph and is not yet guided by the Stage 1 best
   multilayer operator.
3. Stage 2 reconstruction uses covariance BLUE only; it does not yet include a
   Stage1 graph prior or graph-Tikhonov reconstruction.
4. PeMS L2 and TAMU V10k only have the primary low k grid in the frozen Stage 2
   baseline.
5. The working tree was not clean enough for a meaningful all-files baseline
   commit without risking unrelated changes.

## Post-freeze additions

The L5 execution manual and targeted ablation script are post-freeze planning
and implementation artifacts. They must be interpreted as new experiments, not
as part of the frozen baseline evidence:

- `docs/l5_stage1_guided_stage2_execution_manual.md`
- `scripts/revision/stage1_l5_ablation.py`

All L5 outputs should go under:

- `figures/revision/stage1_l5_ablation/`

All Stage1-guided Stage2 outputs should use a new directory, not overwrite the
frozen Stage 2 baseline:

- `figures/revision/stage2_stage1_guided/`


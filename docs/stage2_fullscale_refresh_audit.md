# Stage 2 fullscale refresh audit and runbook

Date: 2026-06-05

This note records the current status after the full-data Stage 1 revision. Its purpose is to keep the manuscript, supplementary results and server runs aligned.

## Main finding

The fullscale Stage 1 analysis is now based on complete available windows for the nine main scales:

- TAMU load / V2k / V10k: full 2016 leap-year hourly window, `T=8784`.
- PeMS L0 / L1 / L2: four-week 5-min window, `T=8064`.
- EPA CA 2024 / EPA US 2024 / EPA US multiyear: full daily windows, `T=366` or `T=2557`.

The current Stage 2 reconstruction and robustness result files are not yet fully refreshed to this fullscale design. Several existing Stage 2 summaries still use legacy `T=2016` caches. They are useful as development history but should not be presented as final full-data Stage 2 evidence.

## Evidence from current result files

Current legacy Stage 2 summaries:

| Result file | Status |
|---|---|
| `figures/stage2/stage2_summary.csv` | Mixed legacy summary; PeMS and TAMU rows include `T=2016`; EPA rows are full daily windows. |
| `figures/stage2_pems_l1/stage2/stage2_summary.csv` | PeMS L1, `N=2291`, `T=2016`; legacy one-week window. |
| `figures/stage2_pems_l2/stage2_summary.csv` | PeMS L2, `N=5295`, `T=2016`; legacy one-week window. |
| `figures/stage2_tamu_N10000/stage2/stage2_summary.csv` | TAMU V10k, `N=10000`, `T=2016`; legacy one-window voltage. |

Current authoritative fullscale caches:

| Scale | Cache | N | T | Stage 2 status |
|---|---|---:|---:|---|
| TAMU load | `data/path_b_cache_fullscale/tamu_full2016_N1125.pkl` | 1125 | 8784 | Needs fullscale Stage 2 refresh |
| TAMU V2k | `data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl` | 2000 | 8784 | Needs fullscale Stage 2 refresh |
| TAMU V10k | `data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl` | 10000 | 8784 | Needs fullscale Stage 2 refresh |
| PeMS L0 | `data/path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl` | 673 | 8064 | Needs fullscale Stage 2 refresh |
| PeMS L1 | `data/path_b_cache_fullscale/pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl` | 2291 | 8064 | Needs fullscale Stage 2 refresh |
| PeMS L2 | `data/path_b_cache_fullscale/pems_04050607_mainline_20260413_20260510_N5295.pkl` | 5295 | 8064 | Needs fullscale Stage 2 refresh |
| EPA CA 2024 | `data/path_b_cache/epa_ca_2024_N103.pkl` | 103 | 366 | Existing Stage 2 already uses full daily window; rerun only for protocol consistency |
| EPA US 2024 | `data/path_b_cache/epa_us_2024_N807.pkl` | 807 | 366 | Existing Stage 2 already uses full daily window; rerun only for protocol consistency |
| EPA US multiyear | `data/path_b_cache/epa_us_multiyear_N689.pkl` | 689 | 2557 | Existing Stage 2 already uses full daily window; rerun only for protocol consistency |

## Recommended Stage 2 refresh design

Use `scripts/revision/stage2_temporal_split.py` for reviewer-grade validation. This avoids using the same samples for covariance fitting, sensor selection and reconstruction evaluation.

Primary refresh:

- PeMS L0/L1/L2: week holdout. Train on weeks 1--3, test on week 4.
- TAMU load/V2k/V10k: chronological split as the main validation (`train_frac=0.70`), plus load-quantile stress as a secondary diagnostic if compute allows.
- EPA CA/US 2024: seasonal holdout. Train on winter/spring/fall, test on summer.
- EPA multiyear: year holdout. Train on 2018--2022, test on 2023--2024.

Algorithms:

- `mi_greedy`
- `gsp_qr`
- `random`

Retention grid:

- `k/N = 0.05, 0.10, 0.20, 0.30, 0.50, 0.70`

Outputs should go under:

- `figures/revision/stage2_fullscale_split/`

The final manuscript should use the fullscale Stage 2 refresh, not the legacy `figures/stage2*` summaries, unless the old results are explicitly labelled as pilot/legacy.

## Suggested run order

1. PeMS L0 and EPA CA: small smoke tests that exercise traffic and air split logic.
2. TAMU load and EPA US 2024: medium-cost fullscale refresh.
3. PeMS L1 and TAMU V2k: larger but still tractable.
4. PeMS L2 and TAMU V10k: largest runs; deploy to server with checkpointed logs.
5. EPA multiyear: moderate N but longer T; run once split logic is verified.

## Example commands

PeMS week holdout:

```bash
python scripts/revision/stage2_temporal_split.py \
  --cache data/path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl \
  --split-mode week --train-weeks 1,2,3 --test-weeks 4 \
  --methods mi_greedy gsp_qr random \
  --out pems_l0_week_holdout.csv
```

TAMU chronological holdout:

```bash
python scripts/revision/stage2_temporal_split.py \
  --cache data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl \
  --train-frac 0.70 \
  --methods mi_greedy gsp_qr random \
  --out tamu_v2k_chronological.csv
```

TAMU load-stress holdout:

```bash
python scripts/revision/stage2_temporal_split.py \
  --cache data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl \
  --train-load-quantile 0.00:0.70 --test-load-quantile 0.70:1.00 \
  --methods mi_greedy gsp_qr random \
  --out tamu_v2k_high_load_holdout.csv
```

EPA seasonal holdout:

```bash
python scripts/revision/stage2_temporal_split.py \
  --cache data/path_b_cache/epa_us_2024_N807.pkl \
  --split-mode season --train-seasons winter,spring,fall --test-seasons summer \
  --methods mi_greedy gsp_qr random \
  --out epa_us_2024_summer_holdout.csv
```

EPA multiyear holdout:

```bash
python scripts/revision/stage2_temporal_split.py \
  --cache data/path_b_cache/epa_us_multiyear_N689.pkl \
  --split-mode year --train-years 2018-2022 --test-years 2023-2024 \
  --methods mi_greedy gsp_qr random \
  --out epa_us_multiyear_year_holdout.csv
```

## Manuscript consequence

Until these runs are complete, Stage 1 fullscale is the primary evidence chain. Stage 2, robustness and transfer figures should be treated as legacy deployment diagnostics or explicitly marked as pending fullscale refresh. The next manuscript update should either:

1. replace Table S3 / ED reconstruction figures with refreshed fullscale split results; or
2. temporarily move old Stage 2 claims out of the main evidence chain and label them as pilot deployment diagnostics.

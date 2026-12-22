# P0 Revision Runbook

This runbook is the execution order for the revised analysis. It is intentionally written as a command plan. Do not run heavy commands during manuscript-editing sessions unless explicitly scheduled.

## 0. Preconditions

Required raw data now available:

- PeMS D4-D7 daily files for 2026-04-13 through 2026-05-10.
- TAMU ACTIVSg2000 load full-year 2016, T=8784.
- TAMU V2k voltage full-year 2016, T=8784.
- TAMU V10k voltage full-year 2016 recovered from `server3112080`, verified as `(8784, 10000)`, `float64`.
- EPA caches/raw inputs already available for current manuscript systems.

## 1. Build Full-Coverage Caches

Run first because all downstream analyses depend on these cache names.

```powershell
.\.venv\Scripts\python.exe scripts\revision\pems_d4d7_multweek_cache.py --start 2026-04-13 --end 2026-05-10 --strict-files
.\.venv\Scripts\python.exe scripts\path_b_tamu_cache.py
.\.venv\Scripts\python.exe scripts\path_b_tamu_voltage_cache.py
.\.venv\Scripts\python.exe scripts\path_b_tamu_voltage_cache_10k.py
```

Expected new cache patterns:

- `data/path_b_cache/pems_d04+d05+d06+d07_mainline_20260413_20260510_N*.pkl`
- `data/path_b_cache/tamu_full2016_N1125.pkl`
- `data/path_b_cache/tamu_voltage_full2016_N2000.pkl`
- `data/path_b_cache/tamu_voltage_full2016_N10000.pkl`

Each new cache should contain both `X` and `X_raw`.

## 2. Stage 1 Full-Coverage Spectral Sweep

Purpose: regenerate `rho`, `k*`, best layer subset and best omega under the full-coverage protocol.

Revision entry point:

```powershell
.\.venv\Scripts\python.exe scripts\path_b_layer_subset.py --cache <cache.pkl> --out-dir figures\revision\stage1_full --out-prefix stage1_full
```

The revised script accepts a cache path, cache file name, or glob pattern, and writes three CSV artifacts:

- `figures/revision/stage1_full/stage1_full_all_configs.csv`
- `figures/revision/stage1_full/stage1_full_best_summary.csv`
- `figures/revision/stage1_full/stage1_full_omega_stability.csv`

Required checks after running:

- Use `rho@eps`, `k_star@eps`, `best_single_subset@eps`, and `delta_rho@eps` from the revision CSVs, not the legacy `figures/path_b_layer_subset/` outputs.
- Treat Stage 1 as a structural spectral diagnostic only; Stage 2 remains the train/test deployment evaluation.
- If any selected `r_super@eps` equals `n_modes_max`, rerun that cache with a larger `--n-modes-max` before using the result in the manuscript.

## 3. Stage 2 Temporal Split

Purpose: main reconstruction table/curves with no temporal leakage.

Primary script:

```powershell
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <cache.pkl> --train-frac 0.6
```

PeMS week and peak/off-peak stress examples:

```powershell
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <pems_multweek_cache.pkl> --split-mode week --train-weeks 1,2 --test-weeks 3,4
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <pems_multweek_cache.pkl> --split-mode peak --train-hours 0-5,10-15,20-23 --test-hours 6-9,16-19
```

EPA season/year stress examples:

```powershell
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <epa_2024_cache.pkl> --split-mode season --train-seasons winter,spring,fall --test-seasons summer
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <epa_multiyear_cache.pkl> --split-mode year --train-years 2018-2022 --test-years 2023-2024
```

TAMU load-regime stress examples:

```powershell
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache tamu_full2016_N1125.pkl --train-load-quantile 0.25:0.75 --test-load-quantile 0.75:1.0
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache tamu_voltage_full2016_N2000.pkl --train-load-quantile 0.25:0.75 --test-load-quantile 0.75:1.0
.\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache tamu_voltage_full2016_N10000.pkl --train-load-quantile 0.25:0.75 --test-load-quantile 0.75:1.0
```

Note: revised TAMU caches now store `total_load_mw`, so load-quantile stress for load and voltage caches uses total system load rather than a voltage-sum proxy.

## 4. Stress Tests

Common stress tests:

- random sensor failure
- spatial/network-cluster outage
- temporal shift

Existing script to revise before final use:

```powershell
.\.venv\Scripts\python.exe scripts\stage2_robustness_evaluate.py --cache <cache.pkl>
```

Required revision before use as main evidence:

- Use `X_raw` and train-only centering.
- Load or compute train-only selections.
- Use train-only covariance for BLUE.
- Evaluate only on test.
- Rebuild GSP Pearson graph from train only if GSP selections are used.

Domain-specific stress scripts still needed or to be adapted:

- PeMS week/peak split: extend `stage2_temporal_split.py` with week and time-of-day masks.
- EPA season/year split: extend `stage2_temporal_split.py` with season/year masks.
- TAMU load-regime split: add total-load index support for voltage caches if not already stored.

## 5. Transfer Analyses

PeMS cross-district transfer remains valuable, but outputs should be treated as a transfer stress test, not as the core reconstruction protocol.

Existing scripts:

```powershell
.\.venv\Scripts\python.exe scripts\cross_city_transfer.py
.\.venv\Scripts\python.exe scripts\cross_city_transfer_coldstart.py
.\.venv\Scripts\python.exe scripts\cross_city_jaccard_audit.py
```

Required check before final use:

- Native labels/selections should come from train-only revised Stage 2, or be labelled as legacy.
- Evaluation should use held-out district data without fitting feature scalers on held-out district.

TAMU V2k -> V10k transfer:

```powershell
.\.venv\Scripts\python.exe scripts\tamu_cross_grid_transfer.py
```

Use only as related-synthetic transfer unless real independent grid data are added.

## 6. Figure Rebuild

Only after revised CSV/PKL outputs exist:

```powershell
.\.venv\Scripts\python.exe scripts\figure_main_1.py
.\.venv\Scripts\python.exe scripts\figure_main_2_geographic_v2.py
.\.venv\Scripts\python.exe scripts\figure_main_3.py
.\.venv\Scripts\python.exe scripts\figure_main_4.py
.\.venv\Scripts\python.exe scripts\figure_main_5.py
.\.venv\Scripts\python.exe scripts\figure_main_6.py
```

Before final submission, update figure scripts to read revised `figures/revision/...` outputs rather than legacy CSVs.

## 7. Manuscript Update Gate

Only update exact numbers in `manuscript/main.md` and `manuscript/supplementary.md` after the revised outputs exist and pass consistency checks.

Final checks:

- Every main-text numeric claim maps to a row in revised CSV/PKL outputs.
- Every reconstruction claim reports a held-out test metric.
- TAMU data are described as synthetic grid data, not real operational PMU data.
- Cost/CO2 remains scenario analysis.
- Optional European/non-US data are framed as future external validation unless added and rerun.

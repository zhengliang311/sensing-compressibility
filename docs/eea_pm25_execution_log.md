# EEA Hourly PM2.5 Execution Log

Date: 2026-06-25

Purpose: record the European air-quality branch under the unified Stage 1 to
Stage 2 pipeline.  EEA hourly PM2.5 is the air component of the European
candidate nine-scale set; EEA daily PM2.5 is retained as an EPA-aligned
companion branch and is not counted in the nine-scale total.

## Frozen Scale Design

| Scale | Scale id | Spatial scope | Target T | Status |
|---|---|---|---:|---|
| L0 | `eea_hourly_pm25_germany_L0` | Germany high-completeness hourly PM2.5 stations | 61368 | cache, Stage 1 and stable-L5 complete |
| L1 | `eea_hourly_pm25_west_central_europe_L1` | Germany + France + Benelux high-completeness hourly PM2.5 stations | 61368 | cache, Stage 1 and stable-L5 complete |
| L2 | `eea_hourly_pm25_europe_L2` | Europe-wide high-completeness hourly PM2.5 stations | 61368 | cache, Stage 1 and stable-L5 complete |

The analysis window is 2018-01-01 00:00 to 2024-12-31 23:00.  Stage 2 uses
2018-2022 for training, 2023 for validation, and 2024 for final testing.

## Data Source

Primary source: EEA DISCODATA SQL endpoint
`https://discodata.eea.europa.eu/sql`, table
`[AirQualityDataFlows].[latest].[Measurements]`.  The script uses
`AssessmentMethodId` as the sampling point and maps it to the official EEA E1a
RawData parquet URL:
`https://eeadmz1batchservice02.blob.core.windows.net/airquality-p-e1a/{CountryCode}/{AssessmentMethodId}.parquet`.

Filtering contract:

- PM2.5 pollutant code `6001`;
- active measurement metadata from DISCODATA `Measurements`;
- hourly RawData parquet files parsed on the complete 2018-2024 hourly grid;
- multiple PM2.5 `SamplingPoint`/`dataGroup` streams at the same physical
  station are merged by `AirQualityStationEoICode` using an hourly mean;
- the main profile uses `min_completeness=0.50` and
  `max_gap_hours=720` (30 days).  Remaining short gaps are linearly
  interpolated only after station selection;
- completeness sensitivity is reported for 0.70, 0.50 and 0.20 thresholds,
  each with and without the 720-hour maximum-gap constraint.

The cache builder stores:

- RawData-link metadata CSV;
- parquet download manifest with cached/downloaded/failed status.  RawData
  parquet files are stored in a shared `all_scales/2018_2024` directory so
  overlapping stations are not downloaded repeatedly across L0/L1/L2;
- per-sampling-point hourly `.npz` series checkpoints;
- final pickle cache with `X_raw`, `X`, `dates`, `coords`, `meta`, `W_dist`,
  `W_corr`, `W_mi`, `W_gran`, and `W_layer5`.

## Scripts

- Cache: `scripts/revision/eea_pm25_hourly_cache.py`
- Pipeline wrapper: `scripts/revision/run_eea_hourly_pipeline.py`
- Stage 1 static sweep: existing `scripts/revision/stage1_fullscale_sweep.py`
- Stable-L5 ablation: existing `scripts/revision/stage1_l5_ablation.py`
- Stage 2 masked ST Transformer: existing
  `scripts/revision/stage2_masked_st_transformer.py`

## Intended Run Order

```text
python scripts/revision/run_eea_hourly_pipeline.py --phase cache --dependence-max-rows 20000
python scripts/revision/run_eea_hourly_pipeline.py --phase stage1 --solver eigsh-sm
python scripts/revision/run_eea_hourly_pipeline.py --phase l5 --solver eigsh-sm
python scripts/revision/run_eea_hourly_pipeline.py --phase stage2 --device cuda
```

`--dependence-max-rows` caps only MI/Granger graph-estimation rows.  It does not
truncate the full signal matrix used in Stage 1 spectral analysis or Stage 2
reconstruction.  The cap must be reported if used in final manuscript claims.

## Current Status

2026-06-25:

- Added planned registry rows for the three EEA hourly scales.
- Added the EEA hourly cache builder with DISCODATA metadata query, parquet
  download, per-station series checkpoints, five graph-layer construction and
  optional registry update.
- Added the EEA hourly pipeline wrapper to keep Stage 1, L5 and Stage 2 output
  paths aligned.
- Updated Stage 2 splitting logic to use 2018-2022 train, 2023 validation and
  2024 test for both `eea_hourly_pm25_*` and future `eea_daily_pm25_*` scales.
- Smoke-tested the L0 Germany metadata path:
  `eea_hourly_pm25_germany_L0_2018_2024_rawdata_links.csv` contains 680 unique
  EEA RawData parquet URLs.
- Smoke-tested one RawData parquet download through the cache script; the
  constructed EEA E1a blob URL downloaded successfully.  Full cache construction
  still requires a parquet engine (`pyarrow` or `fastparquet`) in the execution
  environment.
- On the HPC network, HTTPS requests may be SSL-intercepted with a self-signed
  certificate.  The cache script therefore exposes `--insecure-ssl`, matching
  the existing WebTRIS download pattern; this affects transport verification
  only and does not change query filters, downloaded files or graph algorithms.
- HPC compute environment was sufficient for previous WebTRIS Stage 1/Stage 2
  runs, but EEA adds a new I/O requirement because official RawData files are
  parquet.  `pyarrow` was added for parquet reading.  The HPC login node is not
  suitable for EEA data acquisition because external HTTPS requests are routed
  to an authentication page; GPU2 can access EEA DISCODATA directly.
- GPU2 environment `/home/erzhu419/resac_envs/resac-jax-535-py310-final/bin/python`
  now has `pyarrow 24.0.0` with `numpy 2.1.3`, and a one-file EEA parquet
  read smoke test passed.
- Started EEA hourly L0 cache construction on GPU2:
  PID `2445503`, log
  `logs/eea_hourly_pm25_l0_cache_gpu2_20260625_151011.log`.

2026-06-27:

- Rechecked EEA hourly L0/L1/L2 after the interrupted first L2 download run.
  No EEA cache/profile process remained active.  The interrupted L2 log stopped
  during download, but the restarted lightweight profile-only run completed and
  wrote `done` to
  `logs/eea_hourly_pm25_l2_cache_gpu2_20260626_152606.log`.
- Independently recomputed station merging and filtering from the saved `.npz`
  hourly series, rather than trusting the sensitivity CSV alone.  All `.npz`
  series had the expected length `T=61368`, and recomputed station counts
  exactly matched the saved sensitivity files.

| Scale | RawData links | Available hourly series | Physical stations after merge | Main selected N (`0.50`, `720h`) | Notes |
|---|---:|---:|---:|---:|---|
| L0 Germany | 680 | 476 | 375 | 167 | all selected stations in DE |
| L1 Germany+France+Benelux | 1437 | 989 | 860 | 359 | selected stations: DE 167, FR 95, BE 50, NL 43, LU 4 |
| L2 Europe-wide | 5291 | 3009 | 2695 | 669 | selected top countries: DE 167, FR 95, ES 89, BE 50, CZ 44, NL 43, PL 36, AT 33 |

Sensitivity checks:

| Scale | `0.70+720h` | `0.70 unlimited` | `0.50+720h` | `0.50 unlimited` | `0.20+720h` | `0.20 unlimited` |
|---|---:|---:|---:|---:|---:|---:|
| L0 | 140 | 177 | 167 | 255 | 171 | 310 |
| L1 | 332 | 435 | 359 | 564 | 363 | 712 |
| L2 | 639 | 987 | 669 | 1286 | 682 | 1745 |

Interpretation: the maximum-gap constraint, not the nominal completeness
threshold alone, determines the high-quality network size.  With the 720-hour
gap limit, L2 is stable across thresholds (`639-682` stations); without the
gap limit, many stations with long outages enter the network and should be
reported only as sensitivity, not as the main analysis set.

2026-06-27 cache completion:

- Final EEA hourly cache construction was centralized on HPC `node007`; GPU2
  was used only as the EEA download host and SSH jump host.
- HPC environment for cache construction was aligned with the WebTRIS cache
  environment by installing `scikit-learn 1.7.2` into
  `/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310`.  The graph
  algorithms were not changed: Layer 1 uses Haversine `BallTree`, and Layer 3
  uses the same screened KSG MI function as WebTRIS.
- Final cache files:

| Scale | T | N | Cache file | Size |
|---|---:|---:|---|---:|
| L0 Germany | 61368 | 167 | `data/path_b_cache_external/eea_hourly_pm25_germany_L0_station_mean_c050_gap720_20180101_20241231.pkl` | 160 MB |
| L1 Germany+France+Benelux | 61368 | 359 | `data/path_b_cache_external/eea_hourly_pm25_west_central_europe_L1_station_mean_c050_gap720_20180101_20241231.pkl` | 342 MB |
| L2 Europe-wide | 61368 | 669 | `data/path_b_cache_external/eea_hourly_pm25_europe_L2_station_mean_c050_gap720_20180101_20241231.pkl` | 637 MB |

All three caches contain finite `X_raw` matrices and record
`preprocessing_tag=station_mean_c050_gap720`.

2026-06-27 Stage 1 and stable-L5 completion:

- Run location: HPC `node007`.
- Slurm job: `18631`.
- Log pulled locally to:
  `logs/eea_hourly/eea_hourly_stage1_l5_srun_20260627_225802.log`.
- Stage 1 output files:
  `figures/revision/stage1_fullscale/stage1_eea_hourly_all_configs.csv` and
  `figures/revision/stage1_fullscale/stage1_eea_hourly_best_summary.csv`.
- Stable-L5 output files:
  `figures/revision/stage1_l5_ablation/stage1_l5_eea_hourly_all_configs.csv`
  and
  `figures/revision/stage1_l5_ablation/stage1_l5_eea_hourly_best_summary.csv`.

Stage 1 L1-L4 best rows at `epsilon=0.05`:

| Scale | N | Best L1-L4 subset | omega | rho | k* | Best singleton | Singleton rho | Delta rho |
|---|---:|---|---:|---:|---:|---|---:|---:|
| L0 Germany | 167 | `L1+L2+L3+L4` | 10 | 0.818862 | 30.25 | `L1` | 0.239521 | 0.579341 |
| L1 Germany+France+Benelux | 359 | `L1+L2+L3+L4` | 10 | 0.817549 | 65.50 | `L1` | 0.236769 | 0.580780 |
| L2 Europe-wide | 669 | `L1+L2+L3+L4` | 5 | 0.752990 | 165.25 | `L2` | 0.056801 | 0.696188 |

Stable-L5 best rows at `epsilon=0.05`:

| Scale | N | Best subset | omega | rho | k* | L1-L4 baseline rho | Delta rho vs L1-L4 | Adjacent-slice Jaccard | Mean edge persistence |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| L0 Germany | 167 | `L1+L2+L3+L4+L5` | 5 | 0.858683 | 23.6 | 0.818862 | 0.039820 | 0.422335 | 0.151291 |
| L1 Germany+France+Benelux | 359 | `L1+L2+L3+L4+L5` | 10 | 0.856267 | 51.6 | 0.817549 | 0.038719 | 0.379876 | 0.115621 |
| L2 Europe-wide | 669 | `L1+L2+L3+L4+L5` | 5 | 0.802392 | 132.2 | 0.752990 | 0.049402 | 0.329715 | 0.077566 |

Interpretation for manuscript drafting:

- The static multilayer result is consistent across all three European air
  scales: no single graph layer is sufficient, while the full L1-L4 combination
  gives a large rho gain over the best singleton layer.
- The stable temporal layer adds a reproducible but moderate gain at every
  scale.  At `epsilon=0.05`, L5 increases rho by approximately `0.039-0.049`
  and lowers the effective bandwidth k* relative to the L1-L4 baseline.
- The temporal-layer persistence decreases as the spatial scope grows
  (`0.151 -> 0.116 -> 0.078`), consistent with Europe-wide PM2.5 dynamics
  becoming more heterogeneous across countries and climates.
- No `n_modes_max=800` cap was hit in the stable-L5 summary, so the reported
  k* values are not truncated by the spectral mode cap.

2026-06-27 Stage 2 launch:

- Run location: HPC `node007`.
- Slurm job: `18634`.
- Log on HPC:
  `logs/eea_hourly_stage2_srun_20260627_232539.log`.
- Output file:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_eea_hourly_dim8.csv`.
- Unified comparison set:
  `Transformer true-none` (`graph_mode=none`, `node_embedding_dim=0`),
  `Transformer spectral-only` (`graph_mode=none`, `node_embedding_dim=8`),
  and `Transformer + Stage1 graph` (`graph_mode=stage1`,
  `node_embedding_dim=8`).
- Common settings:
  `k_frac=0.20`, seeds `0,1,2`, `window=48`, `train_stride=24`,
  `eval_stride=48`, `batch_size=2`, `epochs=30`, `patience=10`, `d_model=64`,
  `n_layers=2`, `n_heads=4`, device `cuda`.
- Stage1-guided sensor selection is already using the stable-L5 prior at
  `epsilon=0.05`; for L0 Germany, the first run selected `K=33` sensors from
  the `L1+L2+L3+L4+L5` prior.

2026-06-28 Stage 2 completion and metric audit:

- The first EEA Stage 2 run completed, but the checkpoint contract was then
  upgraded before final reporting.  The previous transformer checkpoints stored
  only `model_state`, `best_epoch` and `best_val_r2_unsel`; this was sufficient
  for the immediate test-row CSV, but not for audit-grade reproduction of
  spectral node embeddings or Stage1 graph support.
- Patched `scripts/revision/stage2_masked_st_transformer.py` to store the exact
  training-time `node_feat_np` and `graph_support_csr` inside every checkpoint,
  and patched `scripts/revision/stage2_metric_distribution_audit.py` to reuse
  those saved objects during audit instead of recomputing them.
- Re-ran EEA hourly Stage 2 on HPC `node007`:
  Slurm job `18636`, log
  `logs/eea_hourly_stage2_reprofix_srun_20260628_091031.log`.
- Output file pulled locally:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_eea_hourly_dim8.csv`.
  It contains the expected 27 rows: 3 scales x 3 methods x 3 seeds.
- Ran the full R2-profile and node-level metric audit:
  Slurm job `18637`, log
  `logs/eea_hourly_metric_audit_reprofix_srun_20260628_215038.log`.
- Audit outputs pulled locally:
  `figures/revision/stage2_metric_diagnostics_eea_hourly_dim8/stage2_metric_distribution_summary.csv`
  with 36 rows, `stage2_metric_distribution_nodes.csv` with 11472 node rows,
  and histogram/CDF plots in
  `figures/revision/stage2_metric_diagnostics_eea_hourly_dim8/plots/`.

Reproducibility check:

- Raw Stage 2 CSV vs audit recomputation matched to floating-point precision.
- Maximum absolute deltas for nonlinear mean/median/pooled R2 were
  `9.7e-17`, `1.9e-16` and `1.0e-16`, respectively.
- Nonlinear MAE/RMSE deltas were exactly zero, and all Linear/BLUE R2/MAE/RMSE
  deltas were exactly zero.

Stage 2 metric summary, averaged over seeds 0/1/2:

| Scale | Method | Mean node R2 | Median node R2 | Pooled R2 | Frac. R2<0 | MAE original | RMSE original |
|---|---|---:|---:|---:|---:|---:|---:|
| L0 Germany | Transformer true-none | 0.071732 | 0.075664 | 0.069042 | 0.089552 | 4.807324 | 6.966745 |
| L0 Germany | Transformer spectral-only | 0.069572 | 0.072986 | 0.066602 | 0.144279 | 4.801999 | 6.975692 |
| L0 Germany | Transformer + Stage1 graph | 0.737043 | 0.765814 | 0.730210 | 0.000000 | 2.126389 | 3.750348 |
| L0 Germany | Linear/BLUE | 0.724992 | 0.751839 | 0.722173 | 0.000000 | 2.204737 | 3.805863 |
| L1 Germany+France+Benelux | Transformer true-none | 0.073450 | 0.077762 | 0.071743 | 0.121951 | 4.924935 | 6.968525 |
| L1 Germany+France+Benelux | Transformer spectral-only | 0.071499 | 0.076203 | 0.070993 | 0.132404 | 4.922076 | 6.971392 |
| L1 Germany+France+Benelux | Transformer + Stage1 graph | 0.704180 | 0.725795 | 0.694465 | 0.000000 | 2.337804 | 3.998063 |
| L1 Germany+France+Benelux | Linear/BLUE | 0.698402 | 0.714821 | 0.691335 | 0.000000 | 2.373961 | 4.018512 |
| L2 Europe-wide | Transformer true-none | 0.069376 | 0.083513 | 0.027429 | 0.129595 | 5.830266 | 12.400134 |
| L2 Europe-wide | Transformer spectral-only | 0.069632 | 0.084376 | 0.022198 | 0.157632 | 5.764607 | 12.433282 |
| L2 Europe-wide | Transformer + Stage1 graph | 0.616279 | 0.661546 | 0.300163 | 0.016199 | 3.273434 | 10.518627 |
| L2 Europe-wide | Linear/BLUE | 0.511263 | 0.616726 | 0.201736 | 0.048598 | 3.589919 | 11.234120 |

Interpretation for manuscript drafting:

- EEA hourly is a positive European air-quality validation of the unified
  Stage1-to-Stage2 pipeline.  True-none and spectral-only transformers remain
  near `0.07` mean node R2, whereas the Stage1 graph prior lifts reconstruction
  to `0.737`, `0.704` and `0.616` across L0/L1/L2.
- The gain over Linear/BLUE is modest at L0 and L1 but clear and practically
  important at Europe-wide L2: mean node R2 improves from `0.511` to `0.616`,
  negative-R2 node fraction falls from `0.0486` to `0.0162`, and RMSE decreases
  from `11.23` to `10.52` in the reported PM2.5 concentration units.
- The result supports the paper's main mechanism: transformer capacity alone
  does not solve sparse sensing, but the Stage 1 multilayer graph prior supplies
  the spatial-temporal structure needed for reconstruction.


2026-06-29 Paper-ready three-scale package:

- Added `scripts/revision/build_eea_hourly_paper_ready.py` to rebuild the EEA hourly PM2.5 paper-ready result package from the checkpoint-contract metric audit.
- Output directory:
  `figures/revision/paper_ready/eea_hourly_pm25_3scale_dim8/`.
- Generated 17 table/record files, 5 summary figures, 48 audit plots, an analysis note, and paper-ready notes.
- Main table:
  `eea_hourly_pm25_3scale_dim8_main_table.csv/.md`.
- Full audit and profile tables:
  `eea_hourly_pm25_3scale_dim8_full_seed_audit.csv`,
  `eea_hourly_pm25_3scale_dim8_r2_profile_full.csv`, and
  `eea_hourly_pm25_3scale_dim8_r2_tail_profile.csv`.
- Summary figures:
  `figures/eea_hourly_pm25_original_pooled_r2.png`,
  `figures/eea_hourly_pm25_original_mae.png`,
  `figures/eea_hourly_pm25_original_negative_fraction.png`,
  `figures/eea_hourly_pm25_stage1_graph_r2_profile.png`, and
  `figures/eea_hourly_pm25_original_r2_cdf_panel.png`.

Paper-ready interpretation:

- `Transformer + Stage1 graph` is the strongest nonlinear decoder at all three EEA hourly scales.
- At L0 Germany and L1 Germany+France+Benelux, Linear/BLUE remains very competitive because regional PM2.5 co-movement is strongly linear after the station-completeness and interpolation pipeline.
- At L2 Europe-wide, Stage1 graph is the strongest overall method: pooled R2 improves from `0.201736` for Linear/BLUE to `0.300163`, mean node R2 improves from `0.511263` to `0.616279`, the negative-R2 station fraction falls from `0.048598` to `0.016199`, MAE decreases from `3.589919` to `3.273434`, and RMSE decreases from `11.234120` to `10.518627` in reported PM2.5 concentration units.
- This makes EEA hourly a useful European air-quality validation and boundary case rather than a simple repetition of the WebTRIS traffic story.

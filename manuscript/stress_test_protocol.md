# Stress-Test Protocol for P0 Revision

This protocol fixes the experimental matrix before rerunning numbers. The goal is to make the revised paper defensible under reviewer scrutiny: all reconstruction claims must be based on train-only model construction and test-only evaluation, while the stress axis is allowed to vary by infrastructure class.

## Core Rule Shared by All Systems

For every Stage 2 or stress-test result:

- Use the maximum downloaded/available time coverage for the system unless a smoke-test run is explicitly labelled.
- Use `X_raw` when present; fit centering/scaling on train only.
- Fit covariance on train only.
- Build any data-derived graph used for selection, including Pearson graphs for GSP-QR, on train only.
- Select sensors on train only.
- Evaluate reconstruction only on test.
- Report `R2_unsel_test`, `R2_all_test`, `k`, `k/N`, `T_train`, `T_test`, split definition, method and cache name.

Legacy scripts that use full-window `X`, full-window `Sigma`, or full-window `W_corr` can be used for historical comparison only. They should not generate revised main-text reconstruction claims.

## Systems and Required Splits

| Class | Systems | Primary split | Domain-specific stress | Main purpose |
|---|---|---|---|---|
| PeMS traffic | D4-D7 four-week mainline cache; legacy per-district caches where needed | Blocked time split, preferably first 60% train / remaining 40% test, plus week-to-week split when cache has 4 weeks | Peak/off-peak and leave-one-district transfer | Show traffic compressibility survives temporal variation and cross-district transfer |
| TAMU grid load | ACTIVSg2000 load buses, full 2016, T=8784 | Chronological split plus load-quantile split | Train normal load (25-75%) -> test high load (75-100%) | Test whether load-sensor selection survives operating-regime shift |
| TAMU grid voltage | ACTIVSg2000 V2k and ACTIVSg10k V10k, full 2016, T=8784 | Chronological split plus load-quantile split | Train normal load -> test high load; random PMU failure; related synthetic-grid V2k -> V10k transfer as optional | Separate spectral compressibility from linear-MMSE recoverability under power-flow regimes |
| EPA air quality | CA 2024, US 2024, US 2018-2024 | Year/block split where possible, otherwise chronological split | Season split; multi-year train -> future-year test; geographic region/block holdout as optional | Test robustness to seasonal and spatial pollution regimes |

## Stage 1 Protocol

Stage 1 estimates spectral compressibility (`k*`, `rho`, best layer subset and best omega). It should be rerun on revised full-coverage caches for all nine systems so that the main text can state a single coherent protocol.

Required outputs:

- Per-system Stage 1 summary CSV with `system`, `scope`, `cache`, `N`, `T`, `epsilon`, `best_layers`, `omega`, `k_star`, `rho`, `best_single_layer`, `delta_rho`.
- Finite-omega diagnostic for top candidates: whether cumulative-projector curves are stable across the selected high-omega configurations.

Important interpretation rule: best-of-45 Stage 1 is an exploratory structural diagnostic. Do not describe it as a deployment-optimized result unless a train/validation selection discipline is added later.

## Stage 2 Protocol

Stage 2 evaluates sensor selection and reconstruction.

Main methods:

- `mi_greedy`
- `gsp_qr`
- `random`

Primary revised script:

- `scripts/revision/stage2_temporal_split.py`

Required outputs:

- `figures/revision/stage2_split/stage2_temporal_split_summary.csv`
- Rows for every system/cache, method and `k/N` grid.
- Explicit `signal_key`, preferably `X_raw`.

## Common Stress Tests

These are shared when the system has the required metadata:

1. Random sensor failure after selection.
2. Spatial or network-cluster outage after selection.
3. Temporal block shift from train to test.

The common stress tests should use selections learned under the Stage 2 train-only protocol. If a failure/outage script reuses full-window covariance or full-window selections, it must be revised before its results enter the manuscript.

## Domain-Specific Stress Tests

### PeMS

- Week-to-week transfer: train on weeks 1-2, test on weeks 3-4 when available.
- Peak/off-peak: train on ordinary/off-peak blocks, test on peak blocks.
- District transfer: train rule on three districts and evaluate on held-out district; static-feature cold-start variant remains useful.

### TAMU

- Load-regime shift: train on total-load quantiles 25-75%, test on 75-100%.
- Low-to-high stress: optional stricter train 0-50%, test 90-100% for sensitivity only.
- V2k -> V10k transfer may remain, but must be described as transfer between related synthetic grids sharing a construction pipeline.

### EPA

- Seasonal split: train on non-summer seasons, test summer ozone/PM season when applicable.
- Future-year split for multiyear US cache: train early years, test latest year(s).
- Geographic block holdout optional if monitor density supports it.

## What Can Enter the Main Text

A result can enter the revised main text only if:

- It is generated from revised full-coverage caches or explicitly labelled as legacy/diagnostic.
- Selection/covariance/data-derived graph construction uses train only.
- Test metrics are computed on held-out time, operating regime, district, season or year.
- The cache name and split definition are recoverable from the output CSV.

## What Stays in Supplementary or Methods

- Legacy one-window results.
- Best-of-45 exploratory scans without held-out configuration selection.
- Stress cases that are informative but not available for all infrastructure classes.
- V2k -> V10k synthetic transfer, unless described carefully as related-synthetic transfer.
# Nature Communications P0 Revision Control Plan

Current branch: `revision-ncomms-p0`

This document controls the high-risk revision pass. Do not update final manuscript
numbers until the corresponding result artifacts listed here exist.

## P0 Objectives

1. Remove temporal leakage from reconstruction claims.
2. Use all downloaded time coverage where available.
3. Reframe multilayer claims around effective bandwidth (`k*`) rather than only `rho`.
4. Rewrite Supplementary Note 1 into a conservative strong-coupling correspondence result.
5. Rebuild figures after full-data and split-result tables exist.
6. Keep cost and CO2 estimates as scenario analysis, not policy-grade forecasts.

## Data Status

| System | Current raw data | Enough for P0? | Required action |
|---|---:|---|---|
| PeMS D4-D7 | 2026-04-13..2026-05-10, 28 days, 5-min files | Yes | Build multweek cache; run week/block split |
| EPA CA 2024 | daily 2024 | Yes | Use current caches; add blocked/year split where applicable |
| EPA US 2024 | daily 2024 | Yes | Use current caches; add blocked/year split |
| EPA US 2018-2024 | daily multiyear | Yes | Prefer year/block split |
| TAMU load 1125 | full 2016 hourly load, T=8784 | Yes | Build `tamu_full2016_N1125.pkl` |
| TAMU V 2k | full 2016 hourly voltage matrix, T=8784 | Yes | Build `tamu_voltage_full2016_N2000.pkl` |
| TAMU V 10k | full 2016 hourly voltage matrix recovered locally, T=8784, N=10000 | Yes | Build `tamu_voltage_full2016_N10000.pkl` when compute window is available |

Note: 2016 is a leap year, so full-year hourly TAMU data has T=8784, not 8760.

## Run Order When Compute Window Is Available

1. Build PeMS multweek cache:
   `python scripts/revision/pems_d4d7_multweek_cache.py --start 2026-04-13 --end 2026-05-10 --strict-files`
2. Build TAMU load full-year cache:
   `python scripts/path_b_tamu_cache.py`
3. Build TAMU V 2k full-year cache:
   `python scripts/path_b_tamu_voltage_cache.py`
4. Build TAMU V 10k full-year voltage cache from the recovered local matrix:
   `python scripts/path_b_tamu_voltage_cache_10k.py`
5. Run Stage 1 spectral analysis on new caches.
6. Run true temporal split Stage 2 via `scripts/revision/stage2_temporal_split.py` (uses `X_raw` when present; train-only mean, covariance, Pearson graph and selector).
7. Rebuild robustness and transfer analyses using train/test discipline.
8. Regenerate all main and Extended Data figures.
9. Only then update final numerical claims in `manuscript/main.md` and `supplementary.md`.

## Claims That Must Not Be Finalized Before Rerun

- Any exact `rho`, `Delta rho`, `k*`, slope, or bootstrap CI involving TAMU full-year caches.
- Any exact PeMS D4-D7 result if it should represent four weeks rather than one week.
- Any `held-out` reconstruction language.
- Any figure caption claiming `R^2 >= ...` after selection unless generated from true split tables.
- Any TAMU V 10k full-year result claim until the recovered `voltage_2016_N10000.npy` is converted into a revised full-year cache and rerun.

## Data Still Needed From User

Required:
- None at this stage for TAMU/PeMS/EPA raw data. Compute reruns remain pending.

Optional:
- European or non-US infrastructure data. Useful for international generality, but not required for P0.
- Real PMU/operational grid data. Very valuable if accessible, but not necessary for the current synthetic-grid framing.
## Protocol Documents

- manuscript/stress_test_protocol.md: fixed Stage 1/Stage 2/stress-test rules.
- manuscript/revision_runbook.md: command-order runbook for the compute window.


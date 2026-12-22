# Phase 2A Forensic Finding — `pems_d4_L1_cutoff_obs100` Sparse-Support Scale & Trace Hijack (Fix Cycle 1)

## Observed Anomaly in Initial Remote Phase 2A Run (`commit 43b877ce`, `t47165`/`t47166`/`t47167`)
While `webtris_m25_L0_cutoff_w6` (`N=743`, 100% training-supported) and `pems_d4_L1_cutoff_aspub` (`N=2,291`, 100% training-supported) passed all placement, Q3 decision-risk, and cold-restart checks cleanly, the strict `pct_observed==100` L1 cohort `pems_d4_L1_cutoff_obs100` (`N=2,291`, only `1,107` / 48.3% training-supported) exposed two real-world sparse-telemetry failure modes invisible in synthetic tests:

1. **Carry-Forward Variance Deflation + Ultra-Sparse Support (`min_obs=2`)**:
   - Remote read-only forensic probe `t47168` (`node005`) on `pems_d4_L1_cutoff_obs100` calibration Origin 2 (`fit_end=2021`, `hold_end=3526`) revealed 4 stations (`401083`, `400870`, `401561`, `401539`) with only `cnt=5` (`cov=0.0025`, 25 minutes out of 7 days!) passing `min_obs=2`.
   - Because `fit_window()` computed `sd = filled.std(axis=0)` over the carry-forward-filled matrix (99.75% constant mean), their scale collapsed by ~20x (`filled_sd=0.2408` vs `obs_sd=4.8415`), inflating holdout standardized scores to **`max_z_filled = 1,584.63`** (vs `3.00–3.57` for stations with `cov >= 14%`).
   - This blew up Origin 2 RMSE from `17.79` -> `215.48` at `b=981` (and `MI=282.8` at `b=115`), inflating Q3 `kappa` to `7.78` and forcing over-conservative `0/12` feasible calls (`9` missed feasible calls).
2. **Unsupported-Station Holdout Energy Hijack in `choose_weights()`**:
   - In `t47168`, probing a representative training holdout slice `[1007:1344]` revealed `Z_hold.T @ Z_hold` trace = **`70,425,190.65`**, of which **`70,042,143.00` (99.46%)** came from 40 unsupported stations (`sd=1.0`, `max_z=784.0`) that woke up during holdout, vs only `383,047.65` (0.54%) from training-supported stations. (Note: `obs100`'s exact sealed `choose_weights` holdout window was `[758:1010]` from `selection_stops=[758, 1010, 1263, 1516]`; the `[1007:1344]` diagnostic illustrates the exact unmasked-trace mechanism, and masking `choose_weights()` to training-supported sites empirically collapsed `K_optw` from `2,042/2,291` [89.1%] down to `158/2,291` [6.9%] on the sealed `[758:1010]` window!)

## Principled Train-Only Resolution (Phase 2A Fix Cycle 1)
1. Added `observed_scale=True` to `fit_window()` (computing per-site observed-cell mean and population std strictly from observed training cells `mask & isfinite(Y)`, identical to `filled.std()` at 100% coverage and avoiding carry-forward variance deflation under sparse missingness) and passed `mu, sd` cleanly into `fit_representation()`.
2. Added `min_coverage=0.05` (`MIN_SUPPORT_COVERAGE = 0.05`, strictly train-prefix-derived) to `supported_inputs()` in Phase 2A so sensors reporting for <5% of a fit window cannot serve as calibrated retained inputs.
3. Added `supported_mask` masking to `choose_weights()` so inner-holdout layer-weight selection evaluates strictly on training-supported sites.
4. Preserved 100% backward compatibility (default `observed_scale=False`, `min_coverage=0.0`, `supported_mask=None`) for all 83 Round 1 + Round 2 tests, and added 2 targeted synthetic unit tests in `tests/test_v2_phase2a_canaries.py`.

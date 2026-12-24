# Tier-L Pre-Execution Read-Only Code Audit — Round 7 (R6.1 Hardening + Stage 3A Materializers)

You are performing a **strict read-only pre-execution audit** of the merged Round 7 build on `main` in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` BEFORE any remote `scheduleurm` Stage 3A materialization, hydrology acquisition, L1 full-horizon rehearsal, or grouped 7-variant CUDA `D4` canary is executed.

**Strict Rules:**
- **Read-only audit ONLY**: do NOT modify any repository files. You may run read-only inspection commands and pure offline synthetic Python/pytest verification checks (`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`) with NO network calls, NO SSH, NO `scheduleurm` jobs, and NO access to any real sealed data.
- Reply **strictly in English**.
- Report every verified defect using explicit severity tags (`P0`, `P1`, `P2`) with exact file paths, line numbers, root cause, reproduction evidence, and concrete minimal fix.
- Conclude with exact structured verdict lines:
  - `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FAIL_BLOCKER`
  - `OPEN_P0_COUNT: <int>`
  - `OPEN_P1_COUNT: <int>`

## Scope of Audit (Inspect ALL Modified & New Round 7 Files)

Inspect git diff since `3d81b42c` (the closed Round 6 commit) covering:
1. **R6.1-P1-01 (`sensingcompress/v2/scaling_protocol.py`, `tests/test_v2_phase2c_scaling_and_exposure.py`)**:
   - Verify count-/interval-width-aware regularized `DiscreteFirstHitHazardModel`: does it faithfully recover constant-count (`b=20`), constant-fraction (20%, 25%, 70%), and sublinear laws across heterogeneous training grids (`C=60..786 -> 9,000`), avoid unsupported zero step intercepts, and export per-step at-risk counts? Check for numerical edge cases (e.g., all right-censored, single-step grid, zero-variance features, `l2_reg` invariance, `predict_interval_probs` normalization).
   - Verify global budget grid (`[0, 1, 2, 5, 10, 20, 40]` + fractional grids) enforces `<= floor(0.70 * C)` across ALL positive anchors (including `C=50 -> max <= 35`).
   - Verify `floor_hit = (positive_hit_index == 0)` even when zero anchor is present (`hit_index == 1`).
   - Verify `null_size_only_hazard` and all null comparators.
   - Verify two-entry-point `export_frozen_predictions` and `score_frozen_predictions`: does `export_frozen_predictions` completely exclude target response labels, produce byte-identical frozen payload + SHA-256 regardless of perturbed/hidden target outcomes, detect payload tampering, and score strictly without refitting?

2. **R6.1-P1-02 (`sensingcompress/v2/exposure_ledger.py`, `scripts/v2/audit_hpc_aliases_and_exposure.py`)**:
   - Verify strict separation of `within_parent_extrapolation` vs `independent_transfer`; verify `lopo`, `loprovider`, `lodomain` reject `within_parent_extrapolation` / nested overlap; verify nested within-parent mode still rejects overlapping evaluation windows/labels on shared physical gauges.
   - Verify positive `strict_confirmation` eligibility whitelist rejects `UNREGISTERED`, `DEV_ONLY`, `DEV_EXPOSED`, and unapproved `CONDITIONAL_SEALED` windows.
   - Verify TAMU `MW` vs `pu` requires distinct `ladder_id` and cannot be bypassed via `harmonized_quantity_split=True`. Verify `audit_hpc_aliases_and_exposure.py` aligns cleanly with the hardened guard.
   - Verify `AliasCrosswalk` cleanly separates canonical physical identity (`physical_components` / `components`) from geographic proximity (`spatial_block_components`), with no silent cross-wiring.

3. **R6.1-P1-03/04/05 (`sensingcompress/v2/representation.py`, `placement.py`, `phase2a.py`, `phase2c_controls.py`, `transformer_d4.py`, `scripts/v2/run_phase2c_l0_controls.py`, `scripts/v2/run_phase2c_prescale_diagnostics.py`, `tests/test_v2_phase2c_prescale_mechanisms.py`, `tests/test_v2_phase2c_sparse_production.py`)**:
   - Verify spectral `K95` tied-eigenspace closure in BOTH dense `eigh` AND partial `eigsh` (including degenerate eigenvalues at the `K95` boundary, tie expansion beyond initial `k_requested`, arbitrary orthogonal rotations within tied eigenspaces, and boundary gap/multiplicity diagnostics).
   - Verify dual physical + equal-site standardized canonical RMSE curves and frozen training baselines (including `b=0` climatology, using training-supported sentinel cells cleanly with no leakage).
   - Verify `sparse_graph_layers` end-to-end propagation through `phase2a.py`, `placement.py`, `phase2c_controls.py`, and `run_phase2c_l0_controls.py`: check carefully for ANY hidden `.toarray()` / `np.asarray(graph)` / dense `N x N` allocation that could blow up RAM at `N=5,479` (SimBench L1) or `N=10,458` (SimBench L2)! Also check parity between dense and CSR modes across CV, placement, service curves, and Q3.
   - Verify `D4_OPTION_A_7_NAMES` explicit 7-variant manifest (`D4_matched_random_mask` separate), constrained-only vs fallback-only RMSE decomposition, negative mass and row-sum diagnostics, and `grouped-d4-canary` CLI & CUDA/CPU parity hook.

4. **Stage 3A Remote Materializers & Acquirers (`scripts/v2/materialize_stage3a_hpc.py`, `scripts/v2/acquire_stage3a_hydrology.py`, `tests/test_v2_stage3a_materializers.py`) — HIGHEST-STAKES SEALED-WINDOW & REAL-WORLD COMPATIBILITY AUDIT**:
   - **Zero sealed-window leakage / touch**:
     - PeMS: strictly `[2026-04-13, 2026-05-04)`, NEVER opens files from `>= 2026-05-04`. Also verify `pems()` behavior when `pandas3_python` is passed or omitted (notice `_pems_district` calls `_external_axes(meta, pandas3_python)` on a `.txt` TSV — check if that has any bug or unnecessary failure mode!).
     - WebTRIS: strictly `[2024-01-01, 2024-03-04)`, `_prefix()` NEVER reads post-cutoff bytes, `restore_volume` (`log1p -> expm1`) is safe, interpolated caches rebuild strictly from date-gated raw CSVs. Check `_webtris_window` behavior on real HPC files!
     - EPA: strictly `2018..2022`, NEVER opens `2023`/`2024` zips; check date/time parsing, duplicate aggregation, `Parameter Code` dtype (int vs str in `pd.read_csv`!).
     - EEA: strictly `2018..2022`, NEVER opens `2023`/`2024` standalone files, `_eea_prefix` never inflates past `2022-12-31 23:00` (`stream.MIN_READ_SIZE = 1`). Check path resolution (`root.parents[1] / path`), `AirPollutantCode` dtype/values, `UnitOfAirpollutionLevel` check, and multi-sampling-point station averaging!
     - TAMU & SimBench: strictly `[2016-01-01, 2016-10-01)` (Q1–Q3), `_prefix()` never reads Q4 bytes; `_external_axes` with pandas-3.0.2 ONLY exports static `coords` and `dates` without touching `X`/`X_raw`; check TAMU `meta.get("signal")` / `meta.get("unit")` matching against real HPC cache contracts (`scripts/revision/export_tamu_neutral_cache_20261028_r1.py` shows `tamu_full2016_N1125.pkl` has `meta = {N, T, signal='load_mw', system, time_window, year}` — verify whether `tamu_voltage_full2016_N10000.pkl` and `simbench_power_L*.pkl` match `power()`'s exact checks!).
     - Full-pipeline `verify_panel_builder_invariance`: verify whether mutating post-cutoff rows truly proves invariance of eligibility, masks, `Y_train`, `mu`, `sd`, `W_phys`, `W_phys_directed`.
   - **Keyless Hydrology Acquirer (`acquire_stage3a_hydrology.py`)**:
     - Verify strict cutoff enforcement (`US <= 2022-12-31`, `EU <= 2015-12-31`) in BOTH API request params, pagination link validation, AND row parser `_day()`.
     - **CRITICAL**: Check whether any live provider API endpoint (`NWIS /site/`, `NWIS /dv/`, `NLDI /navigation/DM/nwissite`, `Hub'Eau /referentiel/stations`, `Hub'Eau /obs_elab`, `UK EA /id/measures`, `UK EA /id/measures/<id>/readings`, `Zenodo /api/records/15756335`) will reject invalid/unsupported query parameters (e.g., passing `date_debut_obs_elab`/`date_fin_obs_elab` to Hub'Eau `/referentiel/stations`, `mineq-date`/`maxeq-date` to UK EA `/id/measures`, `startDT`/`endDT` to NLDI, or `allow_redirects=False` when Zenodo file content links return HTTP 302 redirects to object storage)!
     - Verify Hub'Eau `L/s -> m³/s` (`* 0.001`), USGS `ft³/s -> m³/s` (`* 0.028316846592`), UK EA `m³/s` (`* 1.0`), EStreams Zenodo selective range reading & deduplication against LamaH-CE and prior providers.

5. **Verification Commands**:
   - Confirm full offline v2 test suite (`tests/test_v2_*.py -k "not real"`) passes 100% with 0 failures and confirm `Round6_PathA_Probes.py` shows every Round 6 counterexample resolved.

Be adversarial and thorough: catch real bugs NOW before we burn remote cluster time or hit runtime failures on HPC / live hydrology APIs!

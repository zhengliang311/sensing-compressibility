# Neon Surgical Harness Prompt — Phase 3 Australia GHCNh Stage-3A NPZ Export

## Objective
Create a strictly additive utility script `scripts/v2/export_phase3_australia_splits.py` and its unit test suite `tests/test_phase3_australia_export.py` that converts the already-unsealed Australian NOAA GHCNh v1.1.0 `2018–2021` (train) and `2022–2024` (eval/val) station-year Parquet directories into standard Stage 3A `.npz` panel folders (`train.npz`, `val.npz`, `meta.npz`) for all three meteorological fields:
- `australia_ghcnh_slp` (`sea_level_pressure`, unit `hPa`, `nonnegative=True`)
- `australia_ghcnh_temp` (`air_temperature`, unit `degC`, `nonnegative=False`)
- `australia_ghcnh_wind` (`sustained_wind_speed`, unit `m/s`, `nonnegative=True`)

These exported `.npz` folders MUST plug directly into `scripts/v2/run_phase3_fault_robustness.py` AND `scripts/v2/run_phase3_decoders_d4.py` with zero edits to any existing repository file.

## Strict File Whitelist (ZERO Edits Outside These Two New Files!)
- CREATE ONLY:
  1. `scripts/v2/export_phase3_australia_splits.py`
  2. `tests/test_phase3_australia_export.py`
- FORBIDDEN: Do NOT modify ANY existing file in `sensingcompress/`, `scripts/`, `configs/`, `tests/`, `docs/`, or `workflow/`.

## Technical Specification
1. **Exact Frozen Parity (Zero Re-Implementation Drift)**:
   - Reuse the frozen functions from `sensingcompress.v2.phase2d_runner` (`_extract`, `_cube`, `_read_json`, `_STATION_YEAR`) and `sensingcompress.v2.phase2d_e1_harness` (`SPEC`, `VARIABLES`, `TRAIN_START`, `TRAIN_TICKS`, `EVAL_START`, `EVAL_TICKS`, `training_design`, `build_8nn_geodesic_graph`, `verify_graph_numerical_support`) and `scripts.v2.materialize_dev_splits` (`write_meta`).
   - Do NOT invent new station filtering, timestamp parsing, QC rules, or graph weights.
   - Read `--train-dir`, `--train-manifest` (JSON with `catalog` and `files` exactly as produced in Tier 1A), `--eval-dir`, `--eval-manifest` (JSON with `files` exactly as produced in Tier 1C; note some eval station-year files may be absent if upstream 404 occurred — handle missing eval station-years cleanly exactly as `phase2d_runner._extract` / `_cube` does, filling missing ticks with `np.nan`!).
   - Important: verify that `_extract` only requires the files listed in the manifest; if `--train-dir` is a raw staging copy containing extra files not in `train_manifest["files"]`, allow `--allow-extra-files` (default `True` for raw archive directories like `raw_2018_2021`, where `train_manifest["files"]` lists the 2,911 mainland+Tasmania station-year objects while `raw_2018_2021` may hold all 3,094 downloaded files) by indexing strictly the manifest-listed files and checking each file's `source_sha256` before reading!
   - Optional `--expected-freeze-diagnostics-json` or `--expected-sites-json`: if provided, assert exact ordered equality of `design["physical_sites"]` (the 348 eligible Australian physical sites) before writing outputs.
2. **NPZ Schema Compatibility**:
   - Inspect how `scripts/v2/run_phase3_fault_robustness.py` (`_training`, `val.npz`) and `scripts/v2/run_phase3_decoders_d4.py` (`_training`, `_validation`, `meta.npz`) load splits (`scripts/v2/benchmark_phase2c_d4_and_l2.py` and `scripts/v2/run_phase2c_prescale_diagnostics.py`).
   - Ensure `meta.npz` contains everything expected by both runners: `W_phys` (exact 8-NN geodesic graph from `build_8nn_geodesic_graph`), `site_ids` (`design["physical_sites"]`), `coords` (`[[lat, lon], ...]` in degrees matching `design["coordinates"]` — check the exact `(lat, lon)` vs `(lon, lat)` order expected by `phase3_fault_robustness.py` geographic block outages!!), `domain="meteorology"`, `unit`, `nonnegative`, `n_test_locked=0`, and `metadata` JSON with `panel_id`, `dataset="australia_ghcnh"`, `variable`, `ladder_id`, `parent_group="noaa"`, `unit`, `n_sites`, `train_date_range=["2018-01-01","2021-12-31"]`, `val_date_range=["2022-01-01","2024-12-31"]`, `sampling="3h"`, `exposure_status="UNSEALED_POST_TIER1C"`.
   - Ensure `train.npz` has `Y_train_raw`, `mask_train`, `dates_train_ns` (`int64` nanoseconds, 3-hourly from `TRAIN_START`, length `TRAIN_TICKS`) and `val.npz` has `Y_val_raw`, `mask_val`, `dates_val_ns` (`int64` nanoseconds, 3-hourly from `EVAL_START`, length `EVAL_TICKS`).
   - Also write `manifest.json` + `.sha256` receipt in `--out-root` with per-file SHA-256 digests and summary metadata (`n_sites`, `train_ticks`, `eval_ticks`, `graph_support_ok`, per-field valid fractions).
3. **Coordinate Order Check**:
   - Explicitly inspect `sensingcompress/v2/phase3_fault_robustness.py` to confirm whether `meta.npz["coords"]` is `(lat, lon)` (like `materialize_stage3a_hpc.py` `sites[["Latitude", "Longitude"]]`) whereas `phase2d_e1_harness` may store `(lon, lat)`! Convert carefully and assert `lat in [-45, -10]` and `lon in [110, 156]` for Australia!
4. **Tests (`tests/test_phase3_australia_export.py`)**:
   - Build a small synthetic GHCNh v1.1.0 Parquet (or JSONL/Parquet) dataset covering `2018–2021` train and `2022–2024` eval (including negative degC temperature values, blank `Report_Type` with `Source_Code == "401"`, an extra unlisted file in `raw_2018_2021`, and a missing eval station-year file).
   - Run `export_phase3_australia_splits.py` end-to-end.
   - Verify SHA-256 validation failure if a source file is tampered.
   - Verify coordinate `(lat, lon)` ordering and exact `W_phys` parity with `build_8nn_geodesic_graph`.
   - Verify downstream compatibility by running BOTH `scripts/v2/run_phase3_fault_robustness.py` (with tiny outage seeds) AND `scripts/v2/run_phase3_decoders_d4.py` (`--epochs 1 --seeds 1 --device cpu --variants D4_full`) directly on an exported `australia_ghcnh_temp` (`nonnegative=False`) split and an exported `australia_ghcnh_slp` (`nonnegative=True`) split!

## Verification Commands
Run and verify ALL pass before finishing:
1. `pytest -q tests/test_phase3_australia_export.py`
2. `git status --short` (confirm ONLY the 2 whitelisted new files exist, ZERO edits to existing files!)

Reply in concise English summarizing created files, exact coordinate/schema verification, and pytest results.

# Neon Surgical Harness Prompt — Phase 3 `robustness_only` Out-of-Window Materializer

## Objective
Create a strictly additive script `scripts/v2/materialize_phase3_robustness_windows.py` and its unit test suite `tests/test_phase3_robustness_windows.py` that extracts ONLY the registry-authorized `V2_SEALED_WITH_LEGACY_V1_OVERLAP` (`approved_purpose == "robustness_only"`) later-window evaluation matrices (`eval_<panel>_<registry_entry_id>.npz` + `.sha256`) for ALL 18 original US + EU Stage 3A cells, validated directly by `scripts/v2/run_phase3_robustness_temporal.py._read_eval` and ready to pass straight into `scripts/v2/run_phase3_robustness_temporal.py`.

## Strict File Whitelist (ZERO Edits Outside These Two New Files!)
- CREATE ONLY:
  1. `scripts/v2/materialize_phase3_robustness_windows.py`
  2. `tests/test_phase3_robustness_windows.py`
- FORBIDDEN: Do NOT modify ANY existing file in `sensingcompress/`, `scripts/`, `configs/`, `tests/`, `docs/`, or `workflow/`.

## Technical Specification
1. **Hard Governance & Calendar Single Source of Truth**:
   - Import `robustness_entry`, `_calendar`, `_read_eval`, `PANELS`, `PEMS_L2` directly from `scripts.v2.run_phase3_robustness_temporal` and `load_train` / `CADENCE_MINUTES` from `sensingcompress.v2.phase3_tier3_webtris_custody`.
   - Every invocation MUST call `robustness_entry(registry_entry_id)` BEFORE opening any source data file (fail-closed on any `STRICT_BLIND_SEALED`, `SEALED_ELIGIBLE`, `SEALED_AFTER_OVERLAP_AUDIT`, or `DEV_ONLY` entry — e.g. NEVER allow `webtris_uk_2024_04_01_to_2024_06_30` or `pems_d4_2026_05_11_to_2026_05_31`!).
   - Use `_calendar(entry, family)` to obtain the exact authorized `dates_eval_ns` vector (for example, PeMS `2026-05-04..2026-05-10` ends at `2026-05-10T15:55` PST because later timestamps cross May 11 UTC). Never read or emit any timestamp outside `dates_eval_ns`.
2. **Exact Frozen Roster Alignment**:
   - Read the panel's frozen Stage 3A `meta.npz` (`site_ids`, `unit`, `metadata`) under `--dev-root / <panel> / meta.npz`.
   - Align source columns to the **exact ordered `site_ids`** in `meta.npz`, failing closed (`ValueError`) if ANY frozen site ID is missing from the source (allow `--allow-missing-sites` ONLY? NO — fail closed by default; for EEA series manifests where a station may have zero readings in 2023–2024, that station is still present on the grid with `NaN` values, which is distinct from an unknown station ID format mismatch).
   - Understand the exact `site_id` normalization in `scripts/v2/materialize_stage3a_hpc.py._station_id`:
     - `epa`: `epa::SS-CCC-NNNN` (check how legacy EPA `.pkl` `coords` stores station IDs — e.g. `site_id` / `station_id` / `state_code`+`county_code`+`site_num` / DataFrame index)
     - `eea`: `eea::<station_code>` (from `AirQualityStationEoICode` / `AirQualityStation` / `SamplingPoint` in EEA `series_manifest.csv`!)
     - `pems`: `pems::<int_id>`
     - `webtris`: `webtris::<site_id>`
     - `tamu_*`: `<panel_id>::bus_<bus_id>`
     - `simbench_*`: `<panel_id>::bus_<bus_id>`
3. **Supported Raw / Legacy Cache Readers (Read-Only, Strictly `X_raw` / Raw Source — NEVER Filled `X`!)**:
   - Reuse `_StaticCache`, `_external_axes`, `restore_volume`, `_pems_inventory`, `_add_hourly`, `_norm_col`, `_epa_chunks` from `scripts.v2.materialize_stage3a_hpc` (read-only imports).
   - Implement a slice reader `_slice_raw(reader, signal, shape, start_row, stop_row)` (analogous to `_prefix` in `materialize_stage3a_hpc.py`, reading ONLY `[start_row:stop_row]` of `X_raw` from C- or F-order NumPy buffer without loading the entire multi-GB pickle into memory — critical for 5.6 GB `simbench_power_L2` and 2.1 GB `tamu_voltage_N10000`!).
   - Support all 5 robustness providers cleanly:
     a. **`epa` (`epa_us_2023_2024`)**:
        - Mode 1 (`--source-pkl`): Reads `X_raw` slice `[start:stop]` + static `coords`/`dates` (via `_StaticCache` + optional `--pandas3-python`) from `epa_hourly_pm25_*_20180101_20241231.pkl`.
        - Mode 2 (`--source-dir`): Reads raw `hourly_88101_2023.zip`/`.csv` and `hourly_88101_2024.zip`/`.csv` directly (exact same site-mean aggregation as `materialize_stage3a_hpc._epa` for parameter `88101`).
     b. **`eea` (`eea_europe_2023_2024`)**:
        - Mode 1 (`--source-dir` pointing to `data/eea`): Reads `metadata/eea_hourly_pm25_europe_L2_2018_2024_series_manifest.csv` (or panel-specific manifest) and extracts ONLY the 2023–2024 slice from each station's `values.npy` (`shape == (61368,)` 2018-origin UTC grid) for `AirPollutantCode == "6001"` and `UnitOfAirpollutionLevel` in `ug/m3`, averaging co-located sampling points per `key` identically to `materialize_stage3a_hpc._eea`. Verify `--source-dir` supports relative `series_path` resolved against `source_dir.parents[1]` (just like `materialize_stage3a_hpc._eea`).
        - Mode 2 (`--source-pkl`): Also support `eea_hourly_pm25_*_20180101_20241231.pkl` (`X_raw` slice) if supplied.
     c. **`tamu_and_simbench` (`tamu_and_simbench_q4_2016`)**:
        - Reads `X_raw` slice for Q4 2016 (`2016-10-01`..`2016-12-31`) from the panel's `.pkl` (or SimBench `*_powerflow_X.npy` checkpoint via `_powerflow_checkpoint` when present) using `_StaticCache` + optional `--pandas3-python`.
        - Matches `bus_ids` / `coords.bus_id` / `coords.index` to `<panel>::bus_<id>`.
     d. **`pems` (`pems_d4_2026_05_04_to_2026_05_10`)**:
        - Mode 1 (`--source-dir` of raw PeMS `d0{4,5,6,7}_text_station_5min_2026_05_{04..10}.txt[.gz]`): Reads ONLY the 7 days `2026-05-04..2026-05-10`, truncates strictly to `dates_eval_ns` (ending `2026-05-10 15:55` PST!), matches station IDs directly to `meta.npz` `site_ids` (`pems::<id>`), and checks `>= 0` vehicle flows.
        - Mode 2 (`--source-pkl`): Reads `X_raw` slice for `dates_eval_ns` from `pems_*_20260413_20260510_*.pkl` using `_StaticCache` + optional `--pandas3-python`.
     e. **`webtris` (`webtris_uk_2024_03_04_to_2024_03_24`)**:
        - Reads `X_raw` slice for `2024-03-04..2024-03-24` from `webtris_all_active_L2_20240101_20240324.pkl` using `_StaticCache` + optional `--pandas3-python`, applies `restore_volume` (restoring unlogged raw counts if `log1p`-stored, ensuring nonnegative finite/NaN counts), and aligns columns to `meta.npz` `site_ids` (`webtris::<id>`) for `webtris_m25_L0`, `webtris_major_motorways_L1`, or `webtris_all_active_L2`!
4. **Output Contract & Immediate Self-Validation**:
   - Write `out_dir / f"eval_{panel}_{registry_entry_id}.npz"` containing `site_ids`, `dates_eval_ns`, `Y_eval_raw` (float64), `mask_eval` (`np.isfinite(Y_eval_raw)`, bool), `panel_id`, `registry_entry_id`, `quantity`, `unit`.
   - Immediately validate the written `.npz` by calling `run_phase3_robustness_temporal._read_eval(...)` before writing the `.sha256` receipt and printing a compact JSON summary (`panel`, `registry_entry_id`, `n_slots`, `n_sites`, `observed_fraction`, `eval_npz_sha256`).
   - Also check `np.isinf(Y_eval_raw)` -> error; negative counts for traffic (`vehicle_count`, `total_flow`) -> error.
5. **Comprehensive Offline Tests (`tests/test_phase3_robustness_windows.py`)**:
   - Test fail-closed rejection of `webtris_uk_2024_04_01_to_2024_06_30` and `pems_d4_2026_05_11_to_2026_05_31` (strict confirmation windows MUST raise `ValueError`).
   - Test synthetic slice extraction (both C-order and F-order pickle buffers!) for EPA `.pkl`, EEA `series_manifest.csv` + `values.npy` zips, TAMU/SimBench `.pkl` Q4 2016, PeMS raw `.txt.gz` AND `.pkl` (verifying exact May 10 `15:55` PST truncation!), and WebTRIS `.pkl` (both raw and `log1p` restored).
   - Test end-to-end handoff: materialize a synthetic `eval_*.npz` and run `scripts/v2/run_phase3_robustness_temporal.run(...)` on it, asserting `strict_confirmation_eligible == False`, `evidence_tier == "robustness_only_legacy_v1_overlap"`, and valid finite RMSE outputs!

## Verification Commands
Run and verify ALL pass before finishing:
1. `pytest -q tests/test_phase3_robustness_windows.py`
2. `git status --short` (confirm ONLY the 2 whitelisted new files exist, ZERO edits to existing files!)

Reply in concise English summarizing created files, exact governance checks, and pytest results.

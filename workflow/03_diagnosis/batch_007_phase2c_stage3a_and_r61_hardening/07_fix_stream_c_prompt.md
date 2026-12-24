# Round 7 Fix Stream C — Stage 3A Zero-Touch Blockers (P0-01/02/03), Hydrology Hardening & Live API Compatibility

You are working in an isolated git worktree (`d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\wt_r7_fix_c`, branch `r7-fix-c`) to resolve ALL THREE Tier-L execution blockers (**P0-01, P0-02, P0-03**), **P1-06 (materializer/hydrology ID side), P1-12, P1-13, P1-14 (hydrology side), P1-15 (hydrology side), P2-01**, AND the **live hydrology API query-parameter compatibility risks** cleanly and completely.

**STRICT RULES:**
- Reply **strictly in English**.
- **STRICT FILE WHITELIST (modify ONLY these 3 files — ZERO other files may be touched!):**
  1. `scripts/v2/materialize_stage3a_hpc.py`
  2. `scripts/v2/acquire_stage3a_hydrology.py`
  3. `tests/test_v2_stage3a_materializers.py`
- Pure offline synthetic verification ONLY (`PYTHONDONTWRITEBYTECODE=1`, `pytest -p no:cacheprovider`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Read `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/04_codex_pre_exec_audit_report.md` first for exact reproduction details of every defect below.

## Required Fixes

### A. Close ALL 3 P0 Sealed-Window Blockers (`materialize_stage3a_hpc.py` & `acquire_stage3a_hydrology.py`)

1. **P0-01 — WebTRIS zero-touch sealed-window enforcement (`materialize_stage3a_hpc.py`)**:
   - NEVER open or read mixed 12-week `site_*_20240101_20240324.csv.gz` files!
   - When `min_completeness` is in WebTRIS cache `meta` (indicating bidirectional interpolation in the legacy `.pkl`):
     - Require strictly development-only raw reports under `folder / "raw" / scope / "20240101_20240303"` matching `site_*_20240101_20240303.csv.gz` (validating that every date encountered is in `[2024-01-01, 2024-03-03]` and raising `ValueError` immediately if any post-cutoff date `>= 2024-03-04` appears before reading its observation value!).
     - If `20240101_20240303` does NOT exist (even if `20240101_20240324` exists!), REFUSE to read `20240101_20240324` — raise a clear `ValueError` explaining that mixed 12-week gzip reports are prohibited under zero-touch sealed-window policy and require development-only `20240101_20240303` reports (or opt-in `--fetch-webtris-dev` on a remote host with network)!
     - Also provide an opt-in `--fetch-webtris-dev` CLI flag (default `False`, ZERO network calls unless explicitly passed!) that fetches strictly `start_date=01012024&end_date=03032024` from the public keyless WebTRIS API (`https://webtris.nationalhighways.co.uk/api/v1.0/reports/daily`, `allow_redirects=False`, verifying pagination/dates `<= 2024-03-03` before writing `site_<id>_20240101_20240303.csv.gz`!).
   - When `"min_completeness"` is NOT in WebTRIS cache `meta` (i.e. raw uninterpolated cache), `_prefix()` already reads strictly the first `6048` rows (`[2024-01-01, 2024-03-04)`) without reading post-cutoff bytes.
   - Add an instrumented byte-trace test proving ZERO post-cutoff WebTRIS observation bytes are ever consumed and mixed `20240101_20240324` files are rejected!

2. **P0-02 — SimBench zero Q4 interpolation/selection proof & true end-to-end `verify_panel_builder_invariance` (`materialize_stage3a_hpc.py`)**:
   - In `power()` for SimBench:
     - First check if an unfilled raw power-flow checkpoint `*_powerflow_X.npy` (from `simbench_power_cache.py`) exists alongside the cache; if present, support reading strictly the Q1–Q3 prefix (`rows 0..26304`) via seek/prefix read without touching Q4 bytes, with Q1–Q2 training-only eligibility!
     - When reading `X_raw` from a SimBench `.pkl` cache, REQUIRE explicit proof that upstream `finite_filter` performed ZERO interpolation and ZERO future-dependent selection:
       1. `meta.get("failed_powerflows") == 0` (must be explicitly present and integer `0`!),
       2. If `coords` has `"in_service"`, every retained bus has `in_service == True`,
       3. Every value in the Q1–Q3 prefix `y` is finite (and record `upstream_zero_interpolation_proof={"failed_powerflows": 0, "all_retained_in_service": ..., "q1_q3_all_finite": True}` in metadata!).
       - If `failed_powerflows` is missing or `> 0`, **RAISE `ValueError`** refusing potentially Q4-interpolated `X_raw`!
   - Fix `verify_panel_builder_invariance`:
     - Align its training preprocessing 100% with `sensingcompress.v2.phase2a._prefix` / `fit_window` (verify on Tier-L's `[2, 3, NaN, 5, 6, 7]` column that mean = `4.600000` and SD = `1.854724`, matching `phase2a.py` identically!).
     - Require perturbing raw inputs BEFORE extraction, cohort selection, and graph construction (pass the raw DataFrame into `graph_builder(raw_train, idx)` or rebuild the graph strictly from the training slice so a graph callback that captures pre-perturbation future values is caught and rejected!).
   - Add regression tests for: (a) SimBench `failed_powerflows > 0` or missing rejected; (b) SimBench `failed_powerflows == 0` accepted with proof; (c) unfilled `_powerflow_X.npy` prefix read without touching Q4 bytes; (d) `[2, 3, NaN, 5, 6, 7]` exact match with `phase2a` mean/SD; (e) future-dependent graph callback caught by invariance check!

3. **P0-03 — EStreams long-format zero-touch sealed-window enforcement (`acquire_stage3a_hydrology.py`)**:
   - In `_estreams_rows`:
     - For **wide-format chronological CSVs** (`date,basin1,...`), keep reading strictly up to the first separator (`prefix = base._through(stream, sep.encode())`), and when `day > EU[2]`, **STOP IMMEDIATELY (`break`)** WITHOUT reading the rest of the line!
     - For **long-format CSVs** (`date,basin_id,discharge`): when encountering `day > EU[2]` on the first field `prefix`, **NEVER call `stream.readline()` to consume post-2015 observation values!** Immediately `raise ValueError("Refusing mixed-year long-format EStreams file containing post-2015 observations")`! (Pre-2012 historical rows `day < EU[0]` may still be skipped since they are before the development window, NOT in the locked 2016–2017 future window.)
   - Add an instrumented stream read-trace test proving ZERO post-2015 payload bytes (e.g., `A,invalid,invalid`) are ever consumed in either wide or long format!

### B. Resolve P1-06 (IDs), P1-12, P1-13, P1-14, P1-15, P2-01 & Live API Endpoint Compatibility

4. **P1-06 (IDs in `materialize_stage3a_hpc.py` & `acquire_stage3a_hydrology.py`)**:
   - Ensure every emitted `station_id` uses uniform canonical `provider::id` format (`pems::...`, `webtris::...`, `epa::...`, `eea::...`, `usgs::...`, `hubeau::...`, `ukea::...`, `estreams::...`, `simbench_L0::bus_...`, `tamu_load_N1125::bus_...`) and NEVER double-prefixes (`usgs-l1:usgs::001`).

5. **P1-12 — Confirmed alias deduplication vs proximity candidates (`acquire_stage3a_hydrology.py`)**:
   - In `_deduplicate`:
     - Use `AliasCrosswalk(all_rows).physical_components` (confirmed canonical physical / provider / reach aliases ONLY — NEVER `spatial_block_components`!) to remove duplicate gauges into `aliases`!
     - Separately compute `spatial_block_components` (e.g. `max_km=1.0, max_area_rel_diff=0.05`) ONLY to flag `lamah_overlap_ids` and `proximity_candidates` WITHOUT silently deleting distinct nearby gauges with different reach IDs!
     - Update `tests/test_v2_stage3a_materializers.py` accordingly so two gauges with different reach IDs at `lat=51` vs `51.0001` are BOTH retained (with a proximity candidate flag), while gauges sharing an explicit `reach_id` or provider alias (`hubeau::Q123`) ARE deduplicated!

6. **P1-13 — Preserve relative archive member paths in Zenodo staging (`acquire_stage3a_hydrology.py`)**:
   - In `_stage_zenodo`: preserve sanitized relative paths (rejecting absolute paths and `..` traversal!) instead of collapsing to `Path(name).name`, so `2012/discharge.csv`..`2015/discharge.csv` do NOT overwrite each other in staging or `zenodo_members.json`!
   - Add Tier-L's exact regression test with `2012/discharge.csv`..`2015/discharge.csv` in a single ZIP!

7. **P1-14 & P1-15 — Honest metadata when European routing or drainage area is absent (`acquire_stage3a_hydrology.py`)**:
   - When `source in ("hubeau", "ukea")` (or whenever `edges` is empty and `routing == "absent"`): set `has_routing=False`, `is_dag=None` (NOT `True`!), and `directed_controls_eligible=False`!
   - When all `drainage_area_km2` values are `None` (e.g. Hub'Eau, UK EA): set `has_drainage_area=False` and do NOT emit an all-`None` `drainage_area_km2` list (omit the key or keep it absent from metadata when unavailable) so downstream placement controls never construct an ID-ordered `top_area` comparator!

8. **P2-01 — Validate EEA `UnitOfAirpollutionLevel` before aggregation (`materialize_stage3a_hpc.py`)**:
   - Include `"UnitOfAirpollutionLevel"` in `_eea` `fields`, validate every included row declares a `ug/m3` equivalent (`ug/m3`, `µg/m3`, `ug.m-3`, case-insensitive stripped), and raise `ValueError` on incompatible units such as `mg/m3`! Add regression test!

9. **Live Hydrology Endpoint Query-Parameter & Redirect Compatibility (`acquire_stage3a_hydrology.py`)**:
   - Use endpoint-specific query parameters so live servers do not return HTTP 400 on unknown observation date filters on static catalogue endpoints:
     - **NWIS `/site/`**: keep `US_DATES` (`startDT`, `endDT`) + `format="rdb"`, `huc`, `siteType="ST"`, `siteOutput="expanded"`, `hasDataTypeCd="dv"`, `agencyCd="USGS"`, `parameterCd="00060"` (NWIS `/site/` supports `startDT`/`endDT` natively).
     - **NWIS `/dv/`**: keep `US_DATES` (`startDT`, `endDT`) strictly!
     - **NLDI `/navigation/DM/nwissite`**: static routing graph — send ONLY `f="json"`, `distance=1000` (remove `US_DATES`!).
     - **Hub'Eau `/referentiel/stations`**: static station inventory — send ONLY `size=2000` (remove `FR_DATES`!), while keeping `FR_DATES` (`date_debut_obs_elab`, `date_fin_obs_elab`) strictly on `/obs_elab`!
     - **UK EA `/id/measures`**: measure inventory — send ONLY `parameter="flow"`, `period=86400`, `valueType="mean"`, `_limit=1000` (remove `UK_DATES`!), while keeping `UK_DATES` (`mineq-date`, `maxeq-date`) strictly on `/id/measures/<id>/readings`!
     - **Zenodo API & content**: allow safe HTTPS redirects for Zenodo static archive metadata/content downloads (`zenodo.org` / object storage) while keeping `allow_redirects=False` on time-series observation APIs (NWIS `/dv/`, Hub'Eau `/obs_elab`, UK EA `/readings`) so no redirect can silently drop date ceilings!
   - Update unit tests in `tests/test_v2_stage3a_materializers.py` to match these exact endpoint-specific parameters!

## Verification

Run:
1. `pytest -p no:cacheprovider -q tests/test_v2_stage3a_materializers.py`
2. Full offline v2 suite (`tests/test_v2_*.py -k "not real"`, verifying zero new failures) and check `git status --short` shows ONLY the 3 whitelisted files!
3. Report concise verification summary covering all 3 P0s, all assigned P1s/P2s, and live endpoint parameter cleanup.

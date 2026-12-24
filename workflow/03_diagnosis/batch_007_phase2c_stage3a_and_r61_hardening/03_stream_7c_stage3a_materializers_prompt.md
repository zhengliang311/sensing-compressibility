# Round 7 Stream 7C — Stage 3A Cutoff-Only HPC Materializers & Keyless Hydrology Acquirers

Please implement the bounded **Stage 3A** remote materialization and keyless hydrology acquisition scripts authorized by Round 6 Tier-W (`workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Review.md`, Stage 3A = GO).

**Language & Strict File Whitelist Rules**:
- Respond strictly in **English**.
- You may ONLY create these 3 NEW files (zero edits to any existing files!):
  1. `scripts/v2/materialize_stage3a_hpc.py`
  2. `scripts/v2/acquire_stage3a_hydrology.py`
  3. `tests/test_v2_stage3a_materializers.py`
- Do NOT touch any locked confirmation windows, `batch_001`..`batch_006` artifacts, or run any live network calls / remote SSH / Scheduleurm jobs during local coding & testing. All tests in `tests/test_v2_stage3a_materializers.py` MUST be 100% offline deterministic synthetic/mocked tests!

---

## Context to Inspect First (Read-Only)
Inspect existing materializers & cache contracts in the repository so your Stage 3A scripts follow the exact `v2` split format (`meta.npz`, `train.npz`, `val.npz`, `manifest.json`) and HPC paths:
- `scripts/v2/materialize_dev_splits.py`
- `scripts/v2/materialize_phase2a_canaries.py`
- `scripts/v2/materialize_phase2b_canaries.py`
- `scripts/v2/audit_hpc_aliases_and_exposure.py`
- `scripts/revision/inspect_tamu_native_cache_contract_20261028_r1.py`
- `scripts/revision/epa_pm25_hourly_cache.py`, `eea_pm25_hourly_cache.py`, `webtris_12week_cache.py`, `pems_d4d7_multweek_cache.py`
- `sensingcompress/v2/data_loading.py` & `sensingcompress/v2/exposure_ledger.py`

---

## Exact Deliverables

### 1. `scripts/v2/materialize_stage3a_hpc.py`
A clean, Linux-portable CLI for running on HPC (`node001`–`node006`) via `scheduleurm`:
- CLI: `--family {pems,webtris,epa,eea,tamu,simbench,all}`, `--work-root /home/zhengliang01/scheduleurm_work`, `--out-root <dir>`, `--pandas3-python <optional path for TAMU/PeMS pandas-3.0.2 static export>`, `--verify-invariance` (default `True`).
- **Strict Cutoff & Sealed-Window Enforcement (NEVER touch sealed payloads!)**:
  - **F1 PeMS**: Read ONLY raw developmental 5-min files `[2026-04-13, 2026-05-04)` (`train: [2026-04-13, 2026-04-27)`, `val: [2026-04-27, 2026-05-04)` — strictly filter filenames BEFORE opening so `>= 2026-05-04` is NEVER opened!). Build cutoff-only `pems_d4_fwy101_L0` and `pems_d4_all_mainline_L1` (`>= 90%` training coverage + positive training variance + `W_phys`). Check whether raw D5/D6/D7 files exist for L2; if only D4 exists on disk, emit an explicit status `"missing_raw_districts_d5_d6_d7"` instead of opening any unverified mixed-window pickle!
  - **F2 WebTRIS**: Inspect `webtris_{m25_L0,major_motorways_L1,all_active_L2}_20240101_20240324.pkl` with strict date slice `train: [2024-01-01, 2024-02-12)`, `val: [2024-02-12, 2024-03-04)` (NEVER loading/scoring `[2024-03-04, 2024-03-24]`!). **Explicitly detect `log1p(total_volume)` vs physical volume**: check metadata/range and restore physical `np.expm1(X)` when stored in `log1p` (asserting nonnegativity, recording `restored_from_log1p: bool`, `unit: "veh/15min"`!), recompute training-only station eligibility (`>= 90%` coverage & positive std on `train` ONLY), and build cutoff-only `W_phys` + canonical source-qualified IDs (`webtris::<site_id>`).
  - **F3 EPA**: Build cutoff-only `epa_ca_L0`, `epa_west_us_L1`, `epa_us_L2` strictly from raw `data/epa/hourly_pm25_2018_2024` files for **years `2018, 2019, 2020, 2021` (train) and `2022` (val, explicitly tagged `exposure_status: "DEV_EXPOSED"`)** — strictly filter filenames/years BEFORE opening so **`2023` and `2024` raw files are NEVER opened**! Enforce frozen `88101` / site-mean / `>= 50%` training coverage / max gap `<= 720h` on **training (`<= 2021`) ONLY**!
  - **F4 EEA**: Build cutoff-only `eea_germany_L0`, `eea_west_central_eu_L1`, `eea_europe_L2` strictly from raw `data/eea/{metadata,series}` for **years `2018..2021` (train) and `2022` (dev val)** — strictly filtering out `2023–2024` BEFORE reading/aggregating so `2023–2024` stays `SEALED_ELIGIBLE`!
  - **F5 TAMU**: Inspect `tamu_full2016_N1125.pkl`, `tamu_voltage_full2016_N2000.pkl`, `tamu_voltage_full2016_N10000.pkl` (supporting optional subprocess handoff to `--pandas3-python` if pandas 2.2.3 raises `StringDtype.__init__()`!). Strictly enforce **separate `ladder_id`s**: `F5_tamu_load_MW` (`unit="MW"`, `N=1,125`) vs `F5_tamu_voltage_pu` (`unit="pu"`, `L1=2,000`, `L2=10,000`), slicing strictly `train: [2016-01-01, 2016-07-01)`, `val: [2016-07-01, 2016-10-01)` (leaving Q4 `[2016-10-01, 2017-01-01)` untouched!).
  - **F6 SimBench**: Build `simbench_L0` (`N=1,942`), `simbench_L1` (`N=5,479`), `simbench_L2` (`N=10,458`), all `unit="pu"`, `ladder_id="F6_simbench_voltage_pu"`, `parent_group="simbench_synthetic_eu"` (strictly separate from `feederbw`!), source-qualified canonical IDs (`simbench_L{0,1,2}::bus_{id}`), slicing strictly `train: [2016-01-01, 2016-07-01)`, `val: [2016-07-01, 2016-10-01)` (Q4 untouched!).
- **Full-Pipeline Future-Row Invariance Verification**:
  - Implement `verify_panel_builder_invariance(...)` using `exposure_ledger.verify_future_row_invariance` checking NOT ONLY eligible stations and means, but ALSO **training mask, training timestamps, standardized training matrix `Y_train`, scalers (`mu`, `sd`), and training-derived `W_phys` graph**!
- Emit a compact manifest JSON (`stage3a_hpc_manifest.json`) + SHA-256 receipt listing every materialized panel, exact `exposure_status`, `ladder_id`, `unit`, `n_sites`, `train_date_range`, `val_date_range`, `sealed_windows_untouched=True`, and `future_row_invariance` digest!

### 2. `scripts/v2/acquire_stage3a_hydrology.py`
A clean, Linux-portable, **keyless public-API** remote acquirer with strict cutoff date ceilings preserved across ALL paginated requests:
- CLI: `--source {usgs-l1,usgs-l2,hubeau,ukea,estreams}`, `--data-root <dir>`, `--splits-root <dir>`, `--max-sites <optional int for bounded canary>`, `--resume` (checkpointing per-batch raw downloads cleanly!).
- **F7 US Hydrology (`usgs-l1` Mississippi–Missouri–Ohio HUC2 `05,06,07,08,10,11`; `usgs-l2` CONUS HUC2 `01..18`)**:
  - Public USGS NWIS Daily Values API (`https://waterservices.usgs.gov/nwis/dv/` and/or `api.waterdata.usgs.gov`), `parameterCd=00060` (daily mean discharge), **`startDT=2018-01-01&endDT=2022-12-31`** hard-enforced on EVERY request!
  - Hard assertion `max(returned_timestamp) <= 2022-12-31` (raises immediately if any `2023+` record appears — NEVER writes `2023–2024` to disk!).
  - Explicit unit conversion `cfs -> m^3/s` (`* 0.028316846592`), deterministic duplicate resolver (matching `materialize_phase2c_controls.py`), quality-flag retention (`A`/`P`), canonical IDs (`usgs::<site_no>`), directed topology builder (`W_phys_directed` + `W_phys_sym`), chronological split `train: 2018-01-01..2021-12-31`, `val: 2022-01-01..2022-12-31`.
- **F8 EU Hydrology (`hubeau`, `ukea`, `estreams`)**:
  - **Hard cutoff ceiling `<= 2015-12-31`** across EVERY paginated API call (`train: 2012-01-01..2014-12-31`, `val: 2015-01-01..2015-12-31`; ZERO `2016–2017` records ever fetched or saved!).
  - **Hub'Eau Hydrométrie** (`https://hubeau.eaufrance.fr/api/v2/hydrometrie/obs_elab`, `grandeur_hydro_elab=QmnJ`, `date_debut_obs_elab=2012-01-01`, `date_fin_obs_elab=2015-12-31`): preserve `date_fin_obs_elab=2015-12-31` across pagination cursors; **EXPLICITLY convert `L/s -> m^3/s` (`value / 1000.0`)** with metadata field `source_unit="L/s"`, `converted_unit="m^3/s"`, `conversion_factor=0.001`!
  - **UK Environment Agency Hydrology** (`https://environment.data.gov.uk/hydrology/` daily mean flow `m^3/s`, `mineq-date=2012-01-01`, `maxeq-date=2015-12-31`): verify unit `m^3/s`, preserve date ceiling across pagination!
  - **EStreams** (*Sci. Data* 2024, Zenodo `15756335` catchment hierarchy & discharge archive): stream/filter strictly `<= 2015-12-31` during extraction so `2016+` payload is never retained in materialized splits, construct directed routed gauge graph (`W_phys_directed`, verifying `is_dag=True` or documenting cycles), and deduplicate gauges using source-qualified canonical IDs + reach/coordinate/area crosswalk (separately flagging any overlap with `lamah_ce_L0_q`!).
- Emit compact JSON manifest + SHA-256 receipt with exact date ceilings, unit conversions, pagination audit, and `sealed_payload_untouched=True`.

### 3. `tests/test_v2_stage3a_materializers.py`
Comprehensive **100% offline deterministic** test suite covering:
1. PeMS strict `[2026-04-13, 2026-05-04)` filename guard (proving `2026-05-04` is NEVER opened) + full-pipeline `verify_panel_builder_invariance` (masks, times, `Y_train`, scalers, `W_phys`).
2. WebTRIS `log1p -> expm1` physical volume restoration + cutoff `[2024-01-01, 2024-03-04)` guard (proving `2024-03-04+` never enters `train`/`val`).
3. EPA & EEA strict `<= 2022` filter (proving `2023`/`2024` raw files are NEVER opened) + EPA `DEV_EXPOSED` tagging.
4. TAMU strict `MW` vs `pu` separate `ladder_id` enforcement + SimBench Q4 lock & source-qualified canonical IDs.
5. USGS `endDT=2022-12-31` pagination guard + `cfs -> m^3/s` conversion + rejection of any simulated `2023-01-01` leaked row.
6. Hub'Eau `L/s -> m^3/s` (`/ 1000.0`) unit conversion + `date_fin_obs_elab=2015-12-31` pagination guard + UK EA `m^3/s` + EStreams `<= 2015` cutoff filter & directed graph construction!

---

## Mandatory Verification Before Finishing
1. Run `pytest -p no:cacheprovider -q tests/test_v2_stage3a_materializers.py` -> **0 failures, 0 skips**.
2. Run the full offline v2 suite (`tests/test_v2_*.py -k "not real"`, `-p no:cacheprovider`) -> **0 failures, 0 skips**.
3. Provide a concise English completion summary listing all 3 created files, CLI flags, and verified test counts.

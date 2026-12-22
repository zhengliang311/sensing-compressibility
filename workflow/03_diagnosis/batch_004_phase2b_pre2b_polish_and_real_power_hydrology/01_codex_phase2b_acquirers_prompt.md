# Surgical Harness Prompt — Phase 2B Resumable Remote Acquirers & Raw Provenance Auditors

Reply strictly in **English**.

## Objective
Create three clean, standalone, production-grade **remote acquisition & raw-provenance audit scripts** for Phase 2B real operational power distribution (`FeederBW`, German DSO Netze BW, *Nature Scientific Data* 2026, Zenodo `17831177`) and real directed hydrological river networks (US `USGS NWIS + NHDPlusV2 NLDI` HUC-2 `05` Ohio Basin L0, and EU `LamaH-CE` Zenodo `5153305` L0), plus purely offline mocked synthetic unit tests.

**Hard Operational & Scientific Rules (DO NOT VIOLATE):**
- **NEVER run real network downloads or real-data processing locally during this task.** Only run fast offline mocked synthetic `pytest` locally.
- Every script must work cleanly on Linux Python `3.10.14` (`numpy`, `scipy`, `pandas`, `pyarrow`, stdlib) and respect `SSL_CERT_FILE` / system CA bundles (`/etc/ssl/certs/ca-certificates.crt` fallback if `SSL_CERT_FILE` is unset and `/etc/ssl/certs/ca-certificates.crt` exists).
- **Anti-leakage & sealed-test hygiene**:
  - For USGS HUC-2 `05` L0: cutoff-only candidate discovery uses ONLY `begin <= train_end` (`2021-12-31`) and `end >= train_start` (`2018-01-01`) from `time-series-metadata` intersected with Stream (`site_type_code=ST`) `monitoring-locations`. ZERO conditioning on `2022+` existence.
  - Hard-enforce `val_end <= "2022-12-31"` (refuse any `--end-date > "2022-12-31"` unless `--allow-unseal-locked` is explicitly passed) so the `2023–2024` locked test window is physically never downloaded during Phase 2B development.
  - For LamaH-CE audit: inspect ONLY metadata, topology (`nextdown_id` / routing table), date headers, and training/development calendar rows (never summarize or tune on locked-test tail rows beyond a specified `--dev-cutoff-date`, default `2015-12-31`, while recording only the raw date span `[min_date, max_date]` from header/tail timestamps).

## Whitelist of Files to Create / Edit
Create ONLY these four new files (DO NOT modify any existing `sensingcompress/v2/*` or `scripts/v2/*phase2a*` or `workflow/*` files):
1. `scripts/v2/acquire_phase2b_usgs_l0.py`
2. `scripts/v2/acquire_phase2b_feederbw.py`
3. `scripts/v2/audit_phase2b_lamah_ce.py`
4. `tests/test_v2_phase2b_acquirers.py`

## Detailed Specifications

### 1. `scripts/v2/acquire_phase2b_usgs_l0.py`
- **CLI**:
  - `--out-dir PATH` (required)
  - `--huc2 STR` (default `"05"` — Ohio River Basin)
  - `--train-start DATE` (default `"2018-01-01"`)
  - `--train-end DATE` (default `"2021-12-31"`)
  - `--val-end DATE` (default `"2022-12-31"`)
  - `--allow-unseal-locked` (bool flag, default `False`; if `val_end > "2022-12-31"` and flag is `False`, raise `ValueError`)
  - `--workers INT` (default `4`)
  - `--nldi-distance-km INT` (default `1000`)
  - `--skip-daily` / `--skip-nldi` / `--audit-only` (optional convenience flags)
- **Step A — Paginated OGC Metadata (`api.waterdata.usgs.gov/ogcapi/v0`)**:
  - Paginate `collections/monitoring-locations/items?f=json&limit=1000&hydrologic_unit_code={huc2}&site_type_code=ST` following `links` with `rel == "next"` (cached atomically to `monitoring_locations.json.gz`). Extract `id`, `monitoring_location_number`, `monitoring_location_name`, `hydrologic_unit_code`, `drainage_area`, `contributing_drainage_area`, `state_name`, `time_zone_abbreviation`, `lon`, `lat`.
  - Paginate `collections/time-series-metadata/items?f=json&limit=1000&parameter_code=00060&statistic_id=00003&hydrologic_unit_code={huc2}` following `rel == "next"` (cached atomically to `time_series_metadata.json.gz`).
  - Cutoff-only eligibility function `select_cutoff_cohort(locations, ts_meta, train_start, train_end)`: keep Stream (`ST`) locations with at least one `00060/00003` time series whose `[begin, end]` overlaps `[train_start, train_end]` (`begin[:10] <= train_end` and `end[:10] >= train_start`). Save sorted cohort list to `cutoff_cohort.json`.
- **Step B — Resumable Per-Site Daily Discharge Download (`daily/items`)**:
  - For each `site_id` in `cutoff_cohort`, cache compact JSON lines / dict to `daily_by_site/{site_id}.json.gz` (atomic `.part` -> final rename; skip if already exists and valid JSON).
  - Query `collections/daily/items?f=json&limit=2500&monitoring_location_id={site_id}&parameter_code=00060&statistic_id=00003&time={train_start}/{val_end}` (follow `next` link if >2500 features).
  - Store compact records: `[date_str, value_str_or_null, unit_of_measure, approval_status, qualifiers_list]`.
  - Use polite `ThreadPoolExecutor(max_workers=workers)` with exponential backoff retries on 429/5xx/timeouts and periodic progress prints (`flush=True`).
- **Step C — Resumable Per-Site USGS NLDI Directed River Topology**:
  - Cache per-site results in `nldi_by_site/{site_id}.json.gz` (atomic `.part` rename).
  - Fetch `https://api.waterdata.usgs.gov/nldi/linked-data/nwissite/{site_id}?f=json` (extract `comid`, `reachcode`, `measure`, `mainstem`) AND `https://api.waterdata.usgs.gov/nldi/linked-data/nwissite/{site_id}/navigation/DM/nwissite?f=json&distance={nldi_distance_km}` (fallback to `distance=500` on HTTP 400/500; gracefully record `status="not_found"` on HTTP 404 without crashing).
  - Pure helper `extract_immediate_downstream_edges(cohort_ids, nldi_records)`:
    - For each `u` in `cohort_ids` whose NLDI `DM` navigation returned an ordered list of downstream `nwissite` identifiers `[v1, v2, ...]`, filter to cohort members (`v != u` and `v in cohort_set`).
    - Wait: NLDI `DM` returns features along the downstream mainstem. Because NLDI does not always guarantee strict downstream distance order in JSON feature order, prefer selecting the immediate downstream cohort gauge using transitive reduction on the reachability graph (`u -> w` is retained iff there is no intermediate cohort gauge `v` such that `u` reaches `v` and `v` reaches `w`, breaking any rare mutual-reachability / co-located gauge ties deterministically by `drainage_area` ascending then `site_id` ascending!).
    - Verify acyclicity (DAG check via Kahn's algorithm) and report exact `n_edges`, `n_nldi_indexed`, `n_components`, `is_dag`, `n_cycles_broken`.
  - Write consolidated `nldi_topology.json`.
- **Step D — Raw Provenance Audit (`raw_provenance_audit.json`)**:
  - Summarize train-window (`train_start..train_end`) and dev-val-window (`train_end+1..val_end`) counts SEPARATELY (keeping cutoff eligibility strictly computed from `train_start..train_end` only!):
    - `n_st_locations`, `n_cutoff_cohort`, `n_daily_downloaded`, `n_daily_failed`
    - Distribution of training-window coverage (`>=0.95`, `>=0.80`, `>=0.70`, `>=0.50`, `<0.05`)
    - Unit verification (`ft^3/s` fraction, conversion factor `0.028316846592` to `m^3/s`)
    - Counts/fractions of `Approved` vs `Provisional`, `ICE`, `ESTIMATED`, negative values, exact zero values, missing values
    - `drainage_area` availability fraction & quantiles (for specific discharge `mm/day` normalization)
    - NLDI topology metrics (`n_nldi_indexed`, `n_immediate_edges`, `is_dag`, `n_weak_components`, `largest_weak_component`)
    - SHA-256 digests of `cutoff_cohort.json` and `nldi_topology.json`.

### 2. `scripts/v2/acquire_phase2b_feederbw.py`
- **Target**: Zenodo record `17831177` (*FeederBW*, Netze BW Germany, DOI `10.1038/s41597-026-08152-9`, CC BY 4.0).
- **CLI**:
  - `--out-dir PATH` (required)
  - `--record-id INT` (default `17831177`)
  - `--files STR` (default `"all"`: `"metadata"` = `feeder_metadata.csv` + `weather_data.parquet`, `"all"` = all files in record, or comma-separated exact filenames)
  - `--workers INT` (default `3` concurrent `curl` downloads)
  - `--audit-only` (bool flag: skip download, run streaming raw provenance audit on files currently present in `--out-dir`)
- **Resumable Download + Exact MD5 Verification**:
  - Fetch `https://zenodo.org/api/records/{record_id}` with `timeout=60` and retries, cache to `zenodo_record.json`.
  - Extract each file's `key`, `size`, `checksum` (`md5:...`), and `links["self"]`.
  - Pure helper `verify_file_md5(path, expected_md5)` streaming in 4 MiB chunks.
  - If final file exists with exact size & MD5 -> skip!
  - Otherwise download into `{filename}.part` via `curl -C - -L --fail --retry 8 --retry-delay 5 --retry-all-errors --connect-timeout 30 -A "sensing-compressibility/2.0" -o <part> <url>`, verify size & MD5, then atomically rename `.part -> <filename>`.
- **Streaming Memory-Bounded Raw Provenance Audit (`raw_provenance_audit.json`)**:
  - Parse `feeder_metadata.csv` if present: record row count, column names, non-null rates, candidate grouping/location/substation/region columns (check for any shared substation/transformer/grid/weather-grid IDs!), PV/HP/EV/battery summary statistics.
  - For each downloaded `feeder_measurement_data_*.zip` present in `--out-dir`:
    - Inspect zip member list (`.parquet` / `.csv` files, count of feeders per shard).
    - Stream-inspect a bounded sample (first 3 parquet members per shard, read directly from `zipfile.ZipFile` via `io.BytesIO` / `pyarrow.parquet.ParquetFile` — NEVER extracting gigabytes to disk!) to report: exact schema/columns, row count, `min_timestamp`, `max_timestamp`, timezone/UTC/DST offset checks, inferred step interval, exact signed active-power (`P`) negative-fraction (PV reverse power flow!), zero-fraction, NaN-fraction, and reactive/apparent/voltage column availability.
  - Write compact `raw_provenance_audit.json` (plus SHA-256 of `feeder_metadata.csv` and MD5 verification ledger of all files).

### 3. `scripts/v2/audit_phase2b_lamah_ce.py`
- **Target**: `2_LamaH-CE_daily.tar.gz` (Zenodo `5153305`, EU Hydrology L0, 859 directed Alpine/Central-European basins).
- **CLI**:
  - `--archive PATH` (path to `2_LamaH-CE_daily.tar.gz`)
  - `--out-json PATH` (default `<archive.parent>/raw_provenance_audit.json`)
  - `--dev-cutoff-date DATE` (default `"2015-12-31"` — strictly do NOT compute value distributions past this date so locked tail remains uninspected except raw header/date-range discovery!)
- **Streaming Audit (without blindly blowing up RAM)**:
  - Open `tarfile.open(archive, "r:gz")` (or inspect extracted directory if `--archive` is a directory), inventory top-level structure, find gauge attributes (`Gauge_attributes.csv` / `Catchment_attributes.csv`), river routing/topology (`Stream_dist.csv` / `nextdown_id` column in attributes), and daily runoff files (`D_gauges/2_timeseries/daily/ID_*.csv`).
  - Parse gauge attributes & directed routing (`ID -> nextdown_id` / `Stream_dist.csv`): report `n_gauges`, `n_directed_edges`, `is_dag`, `n_components`, catchment area distribution (`area_calc`), human-impact/regulation flags (`degimpact` / `typimpact` if present!), and coordinates (`lon`/`lat` or CRS).
  - Scan daily gauge files to report: exact column schema (`YYYY,MM,DD,qobs,qc_flag` or actual delimiter `;`!), global date span `[min_date, max_date]`, missing code `-999` count/fraction (CRITICAL: detect `-999` or negative sentinel codes BEFORE any numerical stats!), quality/interpolation flag distribution (`qobs` gap-fill flags if present), and per-gauge valid coverage across candidate development windows (strictly `<= dev_cutoff_date`).
  - Write compact `raw_provenance_audit.json`.

### 4. `tests/test_v2_phase2b_acquirers.py`
- Purely offline synthetic unit tests (`pytest`) with zero network calls:
  1. USGS `select_cutoff_cohort`: verifies future-only gauges (`begin > train_end`) are excluded, `train_end` overlapping gauges are included, non-`ST` sites are excluded, and `val_end > "2022-12-31"` raises `ValueError` unless `--allow-unseal-locked`.
  2. USGS `extract_immediate_downstream_edges`: tests a 6-node dendritic tree with transitive reachability (`A->B->D`, `C->B->D`, `D->E`, isolated `F`), verifying exact transitive reduction keeps ONLY immediate downstream edges `{(A,B), (C,B), (B,D), (D,E)}` (`is_dag=True`, 4 edges) AND handles a synthetic 2-node tie/cycle deterministically without crashing.
  3. FeederBW: tests `verify_file_md5`, resumable skip-if-verified, and streaming `audit_feederbw_dir` on a tiny synthetic `feeder_metadata.csv` + in-memory synthetic `.zip` containing a tiny Parquet table with signed active power (`+` import / `-` PV export), `NaN` gaps, and UTC timestamps.
  4. LamaH-CE: tests `audit_lamah_ce` on a tiny synthetic `.tar.gz` mimicking LamaH-CE semicolon-delimited `Gauge_attributes.csv` (`ID;nextdown_id;area_calc;degimpact`) + `D_gauges/2_timeseries/daily/ID_*.csv` containing `-999` sentinel codes and rows beyond `dev_cutoff_date`, asserting `-999` is counted as missing (not negative flow!) and rows after `dev_cutoff_date` are excluded from value statistics.

## Verification Requirements
1. Run `pytest -q tests/test_v2_phase2b_acquirers.py tests/test_v2_phase2b_polish.py` locally and ensure 100% pass.
2. Run `python -m py_compile` on all 4 new files and verify Python 3.10 syntax compatibility (`ast.parse(..., feature_version=(3, 10))`).
3. Keep `git status` strictly limited to the 4 new files above (no edits to existing files, no stray temp files).

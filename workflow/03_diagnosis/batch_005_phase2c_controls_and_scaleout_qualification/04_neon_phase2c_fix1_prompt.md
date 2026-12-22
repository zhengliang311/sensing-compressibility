# Neon Surgical Harness Prompt — Phase 2C Pre-Pilot Fix Cycle 1 (Close P0-01..P0-04, P1-01..P1-03, P2-01..P2-03)

You are executing Fix Cycle 1 on Phase 2C code (`98fa4953`) under Neon's contract (`gpt-6.3-astra @ ultra`, `sandbox: workspace-write`). Reply strictly in **English**.

## Root Cause Summary (From Pre-Pilot Tier-L Audit `03_codex_prepilot_audit.md`)
All 148 synthetic tests passed and all core mathematical designs (`R_alpha`, 1-layer physical rewiring, 4 directed operators, Option A/B Q3 calibration, `D4_topology_constrained`, legacy D4 bit-identity) passed audit, **BUT** 4 blocking P0 defects + 3 P1 + 3 P2 issues were uncovered before remote pilot launch. Fix EVERY ONE cleanly within the 7-file Phase 2C whitelist.

---

## Strict File Whitelist (EDIT ONLY THESE 7 FILES)
1. `sensingcompress/v2/phase2c_controls.py`
2. `sensingcompress/v2/transformer_d4.py`
3. `scripts/v2/run_phase2c_l0_controls.py`
4. `scripts/v2/materialize_phase2c_controls.py`
5. `scripts/v2/benchmark_phase2c_d4_and_l2.py`
6. `tests/test_v2_phase2c_controls.py`
7. `tests/test_v2_phase2c_d4_and_materials.py`

**HARD ANTI-DRIFT BAN**:
- Do NOT edit ANY frozen Phase 1.5 / 2A / 2B files (`data_loading.py`, `phase2a.py`, `phase2b.py`, `placement.py`, `representation.py`, `prior_forecast.py`, `decoders.py`, `receipts.py`, `materialize_phase2b_canaries.py`, etc.) or ANY file in `workflow/`.
- Maintain 100% backward compatibility with all existing `tests/test_v2*.py` tests (including legacy D4 bit-identity).
- Do NOT access the network, SSH, SCP, or `scheduleurm`.
- Maintain strict Python 3.10+ compatibility (`ast.parse(..., feature_version=(3, 10))`).

---

## Exact Required Fixes

### 1. `P0-01` — Strictly Ex-Ante Calendar Stops in `_training_plan` (`sensingcompress/v2/phase2c_controls.py`)
- In `_training_plan(train, held, origin_weather_graphs)` and `_origin_stops(...)`:
  - **NEVER inspect `train.mask`** (future sentinel observation availability) to construct `cv_stops` or calibration `stops`!
  - Derive `cv_stops` and rolling calibration `stops` **purely from ex-ante calendar length `t = len(train.y)`** (or explicit `sorted(origin_weather_graphs)` keys when supplied, using deterministic integer offsets inside `[1, t]`), guaranteeing that mutating ANY future training observation OR future training missingness mask after origin `o` produces **bit-identical** model selection (`cv_stops`) and earlier Q3 forecasts at origin `o`!
  - Ensure every `start` in `stops` has `max(s for s in origin_weather_graphs if s <= start)` defined whenever `origin_weather_graphs` is supplied (align `cv_stops` strictly `<= min(weather_stops)` or `stops[0] >= min(weather_stops)` using pure calendar indices!).
  - Add an end-to-end `fit_panel` future-mask mutation regression test in `tests/test_v2_phase2c_controls.py` (reproducing the auditor's exact 120-row, 20-site test: restoring/mutating row 117 mask MUST leave `cv_stops`, `selection`, and all earlier Q3 forecasts bit-identical!).

### 2. `P0-02` — Causal FeederBW Voltage Grouping & Strict Origin-Weather Enforcement
- **`scripts/v2/materialize_phase2c_controls.py`**:
  - Compute `stops` (ex-ante calendar offsets from `t = len(train)`) FIRST!
  - Compute `voltage_groups(...)` STRICTLY using voltage samples from `train[:stops[0]]` (i.e. timestamps `< train[stops[0]]`, strictly before the very first selection/calibration origin!) so sentinel grouping NEVER depends on any post-origin voltage observation! Record `"voltage_grouping_cutoff_utc": train[stops[0]].isoformat()` in `meta.npz` metadata.
  - Also align the default `stops` in `materialize_phase2c_controls.py` with the exact ex-ante calendar rule used by `_training_plan` so `origin_weather_graphs.json` covers `cv_stops[-1]` and every rolling calibration origin!
  - Include `"origin_weather_graphs.json"` SHA-256 inside `manifest_phase2c_feederbw4ch.json["sha256"]` (`P1-01`!).
- **`scripts/v2/run_phase2c_l0_controls.py`** & **`sensingcompress/v2/phase2c_controls.py`**:
  - Auto-discover `origin_weather_graphs.json` from `splits_root` if present in the manifest and `--origin-weather-graphs` wasn't passed; verify its SHA-256 against the manifest.
  - Add `--allow-fixed-power-weather` flag (default `False` for `feederbw_4ch_*` panels where strict origin-specific replay is required; if a `feederbw_4ch_*` panel is run without `origin_weather_graphs.json` and without `--allow-fixed-power-weather`, raise a clear `ValueError`! Legacy `feederbw_L0_p/s` panels without origin weather files cleanly record `"replay_graph_mode": "fixed_training_graph_non_strict"` vs `"origin_specific_strict"` when origin graphs are provided).
  - Add a regression test in `tests/test_v2_phase2c_d4_and_materials.py` / `tests/test_v2_phase2c_controls.py` reproducing the auditor's exact 20-feeder, 300-hour probe: modifying voltage observations after hour `stops[0]` MUST NOT change `voltage_group_ids`, sentinel assignments, or any earlier Q3 forecast!

### 3. `P0-03` — Byte-Level Date-Prefix Isolation in LamaH `_gap_summary` (`scripts/v2/materialize_phase2c_controls.py`)
- Rewrite `_gap_summary(path, stream, start, boundary, end)` so it NEVER reads or decodes payload columns of any record dated `> end` (`2015-12-31`):
  - If the date column(s) appear at a prefix (`max_date_idx < len(keys) - 1`), read ONLY through the last date field delimiter using `base._through(stream, sep_bytes, date_fields)` (just like `_daily`), parse the date, and if `day > end`:
    - If the file is ordered or once a post-cutoff date is encountered, do NOT decode/parse the remaining payload bytes of that record (if sorted/monotonic dates, `break` immediately just like `_daily`! If checking unsorted rows, skip remaining bytes with `stream.readline()` raw bytes without UTF-8 decoding or `csv.reader` parsing of payload fields!). Actually, if dates are non-decreasing (standard chronological gap tables) OR even better: read ONLY the prefix bytes up to the date column(s), check `day > end`; if `day > end`, discard the rest of the line as raw bytes (`stream.readline()`, NEVER decoding or parsing duration/payload — and if `previous is not None and day >= previous`, check whether stopping immediately on `day > end` matches `_daily`!). Wait: what if a gap table has rows sorted by gauge ID rather than globally sorted by date? If we check ONLY the date prefix bytes, and when `day > end` we call `stream.readline()` without decoding or parsing ANY payload column (or `break` when all gauges are single-gauge chronological files), wait — the auditor specifically measured `consumed 65/65 bytes, including that record's duration field` on the 2016 row! So if `day > end` AND the file is chronological (no `id`/`gauge` column preceding it, or simply `break` on `day > end` when `ymd` / chronological, and when a multi-gauge table is sorted by `(gauge, date)` never decode payload after `day > end`):
    - Best clean design: if the header has ONLY date columns before payload (standard chronological table, no `id`/`gauge` column), `break` IMMEDIATELY upon reading `day > end` via `base._through(...)` so ZERO bytes of that record's remaining payload (duration etc.) are even read from `stream`! If a multi-gauge `id` column is present, read only through the date delimiter (`base._through`), and if `day > end`, skip raw line bytes without decoding/parsing payload (and record `"post_cutoff_payload_parsed": False`).
  - Add a strict byte-consumption regression test in `tests/test_v2_phase2c_d4_and_materials.py` proving that on a chronological gap file with a `2016-01-01` record after `2015-12-31`, `_gap_summary` stops at the `2016-01-01` date prefix and NEVER reads the `2016` duration field bytes!

### 4. `P0-04` — Graceful Handling of Zero-Variation / Unestimable Panels (`phase2c_controls.py`, `run_phase2c_l0_controls.py`, `benchmark_phase2c_d4_and_l2.py`)
- In `sensingcompress/v2/phase2c_controls.py`:
  - Check `supported_inputs(...)` BEFORE calling `select_models`, `fit_representation`, or `fit_covariance` (both at the full-training level AND inside any CV/calibration prefix!).
  - If `< 2` supported varying sites exist (e.g., constant-magnitude synthetic channel), do NOT crash with `LinAlgError` or zero-division in `representation.py`! Return a structured unestimable state/result (`status="unestimable_insufficient_supported_variation"`, `n_supported=<k>`, `reason=...`) that seals, scores, aggregates, and restarts cleanly with `0` changed fields while letting all other panels in the batch complete normally!
- In `scripts/v2/benchmark_phase2c_d4_and_l2.py`:
  - Check supported varying capacity (`int(support.sum()) >= 2` and `capacity >= 1`) before fitting covariance/D1/D3/D4; return structured `status="unestimable_insufficient_supported_variation"` instead of crashing with `LinAlgError`!
- In `tests/test_v2_phase2c_d4_and_materials.py`:
  - Make the main 4-channel synthetic fixture vary across time in ALL FOUR channels (`p_mean`, `abs_p_mean`, `mean_abs_p`, `s_mean`) so end-to-end integration tests exercise all 4 non-degenerate channels cleanly, AND add a dedicated degenerate constant-channel test proving BOTH `run_phase2c_l0_controls.py` and `benchmark_phase2c_d4_and_l2.py` report `unestimable_insufficient_supported_variation` cleanly with zero crash!

### 5. Close All 3 P1s + 3 P2s Cleanly
- **`P1-01` (Manifest Auto-Discovery)**:
  - In `scripts/v2/run_phase2c_l0_controls.py`: when `--manifest-path` is omitted, inspect `splits_root` for `manifest_phase2c_*.json` (if exactly one exists, use it; otherwise fall back to `manifest_phase2b.json` / `manifest_phase2a.json`, raising a clear error if ambiguous or missing). Ensure `materialize_phase2c_controls.py` records `origin_weather_graphs.json` in `manifest_phase2c_feederbw4ch.json["sha256"]`.
- **`P1-02` (Matched Common-Cell QC Scoring)**:
  - In `scripts/v2/run_phase2c_l0_controls.py` & `sensingcompress/v2/phase2c_controls.py`: verify and load `val_qc_mask.npz` (LamaH `qc_clean_mask`) and `val_flags.npz` (USGS `approved_clean_mask`) when present in the split manifest, and add a `matched_qc_clean_summary` section alongside native-mask metrics scoring every placement arm strictly on clean validation cells (`qc_clean_mask` / `approved_clean_mask`) so published vs QC-strict training comparisons share identical evaluation cells!
- **`P1-03` (Nested Linux Cgroup Effective RAM Limit)**:
  - In `scripts/v2/benchmark_phase2c_d4_and_l2.py`: parse `/proc/self/cgroup` to resolve the process's actual cgroup v2 path (checking `memory.max` along the path hierarchy up to `/sys/fs/cgroup/memory.max`) AND cgroup v1 `memory` path (`memory.limit_in_bytes`), taking the minimum finite limit alongside `MemAvailable`!
- **`P2-01`**: Use `pytest.approx(..., rel=1e-12)` in `tests/test_v2_phase2c_controls.py` for floating-point entropy/Gini scale-invariance assertions.
- **`P2-02`**: Preserve `target_aware_upper_bound: bool` on every entry in aggregated rotation summaries (`run_phase2c_l0_controls.py`).
- **`P2-03`**: Reject `epochs <= 0` or `batch_size <= 0` with `ValueError` in `sensingcompress/v2/transformer_d4.py` (`fit_d4`, `fit_d4_suite`) and `scripts/v2/benchmark_phase2c_d4_and_l2.py`.

---

## Mandatory Offline Verification Before Returning
1. `python -m py_compile` and Python 3.10 AST check on all 7 whitelisted files.
2. Run ALL synthetic v2 tests (`tests/test_v2*.py`, deselecting real-data tests) — verify `0` failures (with cached PyArrow wheel if available so ALL Parquet tests run too!).
3. Specifically verify:
   - End-to-end `fit_panel` future-mask mutation test (`P0-01`) passes,
   - End-to-end FeederBW future-voltage mutation test (`P0-02`) passes,
   - LamaH gap byte-consumption cutoff test (`P0-03`) passes,
   - Zero-variation constant-channel graceful handling test (`P0-04`) passes,
   - Manifest auto-discovery (`--splits-root` alone without `--manifest-path`, `P1-01`) works across all 3 Phase 2C task outputs,
   - Legacy D4 bit-identity preserved.
4. Confirm `git diff --name-only` touches ONLY the 7 whitelisted files.

Return a concise English implementation & verification report.

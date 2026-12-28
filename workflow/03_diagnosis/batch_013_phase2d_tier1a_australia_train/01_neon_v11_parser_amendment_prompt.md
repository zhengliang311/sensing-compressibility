# Neon Surgical Harness Prompt — Round 13 (`v1.1`) Pre-Freeze Upstream NOAA GHCNh v1.1.0 Format Amendment + `R13-P2-01` Closure

You are executing a narrow, strictly whitelisted pre-freeze parser amendment in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` driven EXCLUSIVELY by the authorized Tier 1A `2018–2021` Australian NOAA GHCNh v1.1.0 acquisition census (`workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/{tier1a_2018_2021_census_summary.json,tier1a_2018_2021_deep_compat_audit.json,tier1a_401_phase_unit_parity.json}`).

**Reply strictly in English.**

---

## Strict 7-File Whitelist & Hard Immutability Ban
You may edit **ONLY** these 7 files:
1. `configs/phase2d_e1_australia_spec.json`
2. `docs/phase2d_e1_australia_preregistration_v1.md`
3. `scripts/v2/verify_phase2d_preregistration.py`
4. `sensingcompress/v2/phase2d_e1_harness.py`
5. `sensingcompress/v2/phase2d_runner.py`
6. `tests/test_v2_phase2d_protocol.py`
7. `tests/test_v2_phase2d_runner_rehearsal.py`

**HARD IMMUTABILITY BAN (ZERO DIFF BYTES):**
- ZERO changes to any of the 16 frozen Stage 3B files (`745e96da`).
- ZERO changes to `sensingcompress/v2/phase2d_adapter.py` (`80c9343b`).
- ZERO changes to `configs/phase2d_exposure_registry.json` (`REGISTRY_SHA256 = cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977`) or `sensingcompress/v2/phase2d_registry.py` or `scripts/v2/run_phase2d_e1_runner.py`.
- ZERO changes to `workflow/03_diagnosis/batch_001`–`batch_012` (`9bae40ec`).
- ZERO changes to ANY scientific threshold, polygon (`mainland` / `tasmania`), eligibility cutoff (`0.8 / 0.7 / 300`), QC code list, calm-wind rule, prohibited substitutes, prohibited report types (`FM13/FM14/FM18/BOGUS`), 3-hourly UTC alignment (`<= 30 min`), `spatial_coherence_excess`, Level-1/Level-2, G1–G4, or bootstrap/spatial-deletion rules!
- Keep `configs/phase2d_e1_australia_spec.json["access"] == "sealed"` UNCHANGED!
- **Python 3.10+ compatibility mandatory** (`datetime.timezone.utc`, NO `datetime.UTC`).

---

## Exact 5 Surgical Changes Required

### Change 1 — NOAA GHCNh v1.1.0 Exact UTC `DATE` String Format (`YYYY-MM-DDTHH:MM:SS`)
- **Census Evidence**: `21,158,030 / 21,158,030` (100.000%) rows across all `3,094` official NOAA GHCNh v1.1.0 Australian `2018–2021` Parquet files store `DATE` as a UTF-8 `string` matching `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$` with NO trailing `"Z"` (per `ghcnh_DOCUMENTATION.pdf` Section III: UTC implied).
- **Exact Implementation**:
  - Keep `e1._utc(text)` strictly requiring explicit UTC offset (`Z` or `+00:00`) for all manifests, grants, journals, and general timestamps!
  - Add a dedicated parser helper `_parse_ghcnh_date(text)` used ONLY inside `normalize_ghcnh_v110_row` (and `_reports` timestamp check in `phase2d_runner.py`):
    - Accepts EITHER an explicit UTC ISO string (`Z` / `+00:00`, validated via `_utc`) OR an exact 19-character UTC GHCNh v1.1.0 string matching `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$` (interpreted as UTC via `datetime.fromisoformat(text).replace(tzinfo=timezone.utc)`, normalized to canonical explicit-UTC `utc_stamp.isoformat()` on `row["time"]` so downstream `align_reports` receives explicit UTC!).
    - **STILL REJECTS**: any non-UTC offset (`+10:00`, `-05:00`), any date-only or malformed string, AND any timezone-naive typed Arrow `datetime` object in Parquet (`phase2d_runner.py:_records` MUST keep naive `datetime` rejected — i.e., if `isinstance(row.get("DATE"), datetime)` and `row["DATE"].tzinfo is None`, raise `ValueError("Expected an explicit UTC report timestamp")` BEFORE `.isoformat()` so naive Arrow `timestamp[ns]` columns still fail closed while real NOAA GHCNh UTF-8 `string` `YYYY-MM-DDTHH:MM:SS` passes!).

### Change 2 — Official Australian `Source_Code = "401"` Blank-`Report_Type` Handling
- **Census Evidence**: Across all `21,158,030` rows in `2018–2021`, `100.000%` of non-null measurements with blank/null `Report_Type` come EXCLUSIVELY from `Source_Code = "401"` (`15.73M` pressure, `19.14M` temp, `18.86M` wind; `97.6%` of eligible Australian 3-hourly ticks; `354` eligible sites vs `8` without `401`). Verified on `46` overlapping 2018 stations against WMO/ICAO `220/223` to match in exact UTC diurnal phase (`04–06 UTC` peak, `19–21 UTC` trough) and physical units (`hPa`, `degC`, `m/s`), with `Quality_Code in {0, 1, 2, 4}` and zero prohibited platforms (`FM13/FM14/FM18/BOGUS`).
- **Exact Implementation**:
  - In `configs/phase2d_e1_australia_spec.json` (`raw_to_normalized`), add:
    `"blank_report_type_documented_land_source_codes": ["401"]`
    and add `"ghcnh-version-updates.pdf": "dbbc3475685764b0f42351cb1c853f823127a1191573a59c24f14c0493136532"` to `source.companion_documentation_sha256` (leaving all 4 existing NOAA doc hashes untouched!).
  - In `sensingcompress/v2/phase2d_e1_harness.py` (`normalize_ghcnh_v110_row`):
    - Keep the prohibited platform scan (`FM13/FM14/FM18/BOGUS`) FIRST across all `*_Report_Type` columns!
    - When processing each of the 3 required variables:
      - If `code` (`Report_Type`) is non-blank: keep exact existing validation (`code in GHCNH_REPORTS`, else `ValueError`).
      - If `code` is blank/null AND `value` is non-missing (`value is not None` and finite and `!= 99999`):
        - Check `source_code = "" if attrs["Source_Code"] is None else str(attrs["Source_Code"]).strip()`.
        - If `source_code in GHCNH.get("blank_report_type_documented_land_source_codes", ())`: add `"OTHER"` (`other_documented_land`, strictly subordinate to `SYNOP` > `METAR` > `SPECI` in priority!) to `reports`!
        - Otherwise (`source_code` NOT `"401"`, e.g. `"1"`, `"220"`, `"223"`, `""`, or unknown): **STILL raise `ValueError(f"Missing GHCNh report type for {column}")`**!
    - Keep ancillary-only skip exact: rows where all 3 values are missing and all 3 report types are blank remain `ancillary_only=True`!

### Change 3 — Hyphenated 11-Character FIPS `AS` Station Identifiers (`AS[A-Za-z0-9-]{9}`)
- **Census Evidence**: `76 / 798` official Australian GHCNh v1.1.0 stations (`56 / 354` eligible sites, e.g. `ASU094261-1`, `ASU88-00102`) contain a hyphen `-` inside their 11-character identifier.
- **Exact Implementation**:
  - In `sensingcompress/v2/phase2d_runner.py`, update `_STATION_YEAR` to:
    `_STATION_YEAR = re.compile(r"GHCNh_(AS[A-Za-z0-9-]{9})_([0-9]{4})\.(psv|parquet|jsonl)")`
  - Also in `sensingcompress/v2/phase2d_e1_harness.py` (`normalize_ghcnh_v110_row`), verify `ids[0]` matches `^AS[A-Za-z0-9-]{9}$` (still enforcing exact length 11 and FIPS `"AS"` prefix, rejecting spaces/slashes/malformed IDs).

### Change 4 — Close Round 12 Nonblocking `R13-P2-01` & File-Level Read-Only Strict POSIX Check (`sensingcompress/v2/phase2d_runner.py`)
1. **`R13-P2-01` (Arrow `binary_view` & `dictionary(..., binary)` rejection)**:
   - In `_records` (Parquet branch), add a small recursive helper `_is_disallowed_arrow_type(dtype)` checking:
     - `pa.types.is_nested(dtype)`
     - `pa.types.is_binary(dtype)` or `pa.types.is_large_binary(dtype)` or `pa.types.is_fixed_size_binary(dtype)`
     - `hasattr(pa.types, "is_binary_view") and pa.types.is_binary_view(dtype)`
     - `pa.types.is_dictionary(dtype) and _is_disallowed_arrow_type(dtype.value_type)`
   - Raise `ValueError(f"Nested or binary GHCNh Parquet column: {field.name}")` on any match!
2. **Per-File Non-Writable Check Under `require_strict_posix_isolation=True`**:
   - In `_verify_train_physical_isolation`, when `require_strict_posix_isolation=True`: in addition to checking `train_dir` itself is non-writable (`0o555`), check EVERY regular file `entry` inside `train_dir` has `(entry.stat().st_mode & 0o222) == 0 and not os.access(entry, os.W_OK)`! Raise `ValueError("Strict isolation requires non-writable training files")` if any file is writable (closing ChatGPT Web's `0o555` directory + `0o600` writable child caveat from `Round12_TierW_Probes.py`!).
   - Record `train_files_readonly_verified: bool` in the returned `physical_isolation` dict! (Ensure existing strict-POSIX rehearsal tests `chmod(0o444)` on files inside `train_dir` before setting `train_dir.chmod(0o555)` and restore `0o700`/`0o600` in `finally:` for cleanup!).

### Change 5 — Transparent Documentation & Re-Pinning (`docs/`, `configs/`, `verify_phase2d_preregistration.py`)
1. In `docs/phase2d_e1_australia_preregistration_v1.md`:
   - Add a concise, crystal-clear **"Pre-Freeze Upstream Format Amendment v1.1 (2018–2021 Census Only; 2022–2024 Sealed)"** note transparently documenting:
     - (a) 19-char UTC ISO `DATE` strings (`YYYY-MM-DDTHH:MM:SS`) observed across `21,158,030/21,158,030` rows (matching `ghcnh_DOCUMENTATION.pdf` Section III UTC definition), while non-UTC offsets and naive typed Parquet timestamps remain rejected;
     - (b) `Source_Code = "401"` blank-`Report_Type` Australian surface observations (`97.6%` of eligible 2018–2021 ticks; empirically verified on 46 overlapping stations against WMO/ICAO `220/223` to share exact UTC diurnal phase and physical units, mapped to `OTHER` / `other_documented_land` subordinate to `SYNOP > METAR > SPECI`, while non-`401` blank `Report_Type` remains rejected);
     - (c) hyphenated 11-char FIPS `AS` station IDs (`AS[A-Za-z0-9-]{9}`, e.g. `ASU094261-1`);
     - (d) Arrow `binary_view` / dictionary-binary rejection (`R13-P2-01`) and per-file non-writable strict POSIX verification;
     - (e) explicit confirmation that `2022–2024` remained strictly sealed and ZERO geography, eligibility, QC, Stage 3B, Level-1/Level-2, or G1–G4 scientific rules changed!
2. In `scripts/v2/verify_phase2d_preregistration.py`:
   - Re-pin ONLY `SPEC_SHA256` and `DOCUMENT_SHA256` to the new exact canonical/file SHA-256 digests of `configs/phase2d_e1_australia_spec.json` and `docs/phase2d_e1_australia_preregistration_v1.md` (keeping `REGISTRY_SHA256 = cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` 100% unchanged!).

---

## Mandatory Regression Tests & Local Verification
Add focused regression tests in `tests/test_v2_phase2d_protocol.py` and `tests/test_v2_phase2d_runner_rehearsal.py`:
1. Exact 19-char UTC string `"2018-01-03T01:00:00"` accepted by `normalize_ghcnh_v110_row` and `_reports`, normalized to explicit UTC; non-UTC offset `"+10:00"` and naive typed Parquet `timestamp[ns]` STILL rejected!
2. Blank/null `Report_Type` with `Source_Code == "401"` accepted as `OTHER` / `other_documented_land` (subordinate to `FM12`/`FM15`/`FM16`), while blank `Report_Type` with `Source_Code == "220"` or `"1"` or `""` STILL rejected, and prohibited `FM13`/`FM14`/`FM18`/`BOGUS` on a `401` row STILL rejected!
3. Hyphenated 11-char station ID `"ASU094261-1"` accepted in `_STATION_YEAR` and `normalize_ghcnh_v110_row`!
4. `R13-P2-01`: Parquet `dictionary(int32(), binary())` AND `binary_view()` (when available in PyArrow) now REJECTED with `ValueError("Nested or binary GHCNh Parquet column...")`!
5. Strict POSIX per-file read-only test: `0o555` directory with a `0o600` writable child file REJECTED under `require_strict_posix_isolation=True`, passing when child files are `0o444` (`train_files_readonly_verified is True`)!

Run ALL local verification before returning (`PYTHONDONTWRITEBYTECODE=1`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, PyArrow `PYTHONPATH`):
1. `git diff --name-only` — confirm ONLY the 7 whitelisted files changed; `0` diff bytes across Stage 3B (`745e96da`), adapter (`80c9343b`), registry (`cd94ff8c...`), `phase2d_registry.py`, `run_phase2d_e1_runner.py`, and `batch_001`–`batch_012` (`9bae40ec`).
2. `python -B scripts/v2/verify_phase2d_preregistration.py check-registry` and `check-e1-spec` — both exit `0`, `access == "sealed"`; report the exact new `SPEC_SHA256` and `DOCUMENT_SHA256`.
3. Fast local pytest: `python -B -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py tests/test_v2_phase2d_runner_rehearsal.py -k "not test_299_terminal_stop and not test_offline_single_shot_rehearsal"` — 100% PASS!
4. Verify Python 3.10 AST syntax across all edited Python files.

# Neon Surgical Harness Prompt — Close Round 7 Post-Execution Tier-L P0-01, P0-02 & OGC Accounting P2

You are executing a surgical, minimal, zero-drift bugfix on branch `main` in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` (starting from `HEAD 7bfbf634`) to close the **2 P0 reader-isolation defects** and **1 P2 accounting bug** identified in `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/12_codex_results_audit_report.md`.

**Strict File Whitelist (modify ONLY these files):**
1. `scripts/v2/materialize_stage3a_hpc.py`
2. `scripts/v2/acquire_phase2b_usgs_l0.py`
3. `scripts/v2/acquire_stage3a_hydrology.py`
4. `tests/test_v2_stage3a_materializers.py`
5. `tests/test_v2_phase2b_hydrology.py` (only if needed for OGC redirect regression)

**Strict Rules:**
- Do NOT touch any files outside the whitelist above (do NOT modify `workflow/03_diagnosis/*`, immutable `batch_001..batch_006`, or unrelated modules).
- Do NOT make any network, SSH, `scheduleurm`, or real sealed-data calls.
- Run ONLY offline synthetic verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`).
- Reply **strictly in English**.

---

## Exact Specifications to Implement & Verify

### Fix 1 — `P0-01`: EPA Zero-Touch GMT-Tail Isolation (`scripts/v2/materialize_stage3a_hpc.py`)
Problem identified in `12_codex_results_audit_report.md` §2 (`P0-01`):
- In `_epa(root)`, `pd.read_csv(raw_csv, usecols=lambda c: _norm_col(c) in want, ...)` includes `sample_measurement`, so pandas reads and delivers measurement strings of post-cutoff GMT rows (e.g., a `2023-01-01 00:00` GMT tail inside `hourly_88101_2022.zip`) BEFORE the GMT calendar gate runs.
- Required fix (consistent with WebTRIS `_webtris_window` and EStreams byte-boundary standards):
  1. **Compressed `.zip` inputs (`hourly_88101_{year}.zip`)**: Because deflate inflates blocks before row filtering, require a qualified development-only certification manifest (`epa_dev_manifest.json` in `root / "hourly_pm25_2018_2024" / "raw"`) for **compressed** EPA archives (mirroring `_webtris_window`'s `partition_manifest.json` pattern!). Each certified entry for `hourly_88101_{year}.zip` MUST verify:
     - `entry["date_gmt_start"] >= "2018-01-01"` and `entry["date_gmt_end"] <= "2022-12-31"`
     - `entry["sealed_windows_excluded"] is True`
     - `entry["sha256"]` matches the archive file digest via `receipts.verify(path, entry["sha256"])` BEFORE opening or decompressing the ZIP (`0` bytes decompressed on uncertified or tampered ZIPs!).
     - Even inside a certified archive, STILL validate every row's GMT date (`date_gmt <= "2022-12-31"` / `pos >= 0`) and **raise `ValueError`** if ANY post-cutoff GMT row (`> 2022-12-31`) is encountered (never silently drop a post-cutoff row from a certified archive!).
  2. **Uncompressed `.csv` inputs (`hourly_88101_{year}.csv`, accepted as an alternative qualified development-only input when no certified `.zip` is used)**:
     - Stream raw unbuffered bytes (`open(path, "rb", buffering=0)`) line-by-line, locating column indices from the normalized header, and parsing ONLY the `date_gmt` (and `time_gmt`) fields FIRST on every line; if ANY row has `date_gmt > "2022-12-31"` (or falls outside the 2018-01-01..2022-12-31 GMT calendar), **raise `ValueError` immediately BEFORE reading/slicing `sample_measurement` or advancing past the offending row**.
     - Make sure `date_gmt` check happens before `sample_measurement` is extracted or passed to `float()`/`pd.to_numeric()`.
  3. **Update existing EPA test & add instrumented adversarial regressions in `tests/test_v2_stage3a_materializers.py`**:
     - Update `test_epa_88101_site_mean_coverage_gap_and_exposure` so its clean synthetic `2018..2022` ZIPs include a valid `epa_dev_manifest.json` (preserving all existing nested-directory, snake_case, POC, 88502, 50%-coverage, and 720h-gap assertions).
     - Add an instrumented adversarial regression covering:
       - Uncertified `hourly_88101_2022.zip` containing a `2023-01-01 00:00` GMT tail -> rejected with **`0` ZIP bytes decompressed** (`zlib.decompressobj` / `ZipFile.open` never invoked).
       - Tampered `epa_dev_manifest.json` (wrong SHA-256 or missing `sealed_windows_excluded=True` or `date_gmt_end="2023-01-01"`) -> rejected with **`0` ZIP bytes decompressed**.
       - Mis-certified `hourly_88101_2022.zip` (valid SHA-256 in manifest, but contains a hidden `2023-01-01 00:00` GMT row) -> raises `ValueError` (never silently drops or materializes!).
       - Uncompressed `hourly_88101_2022.csv` with permitted rows followed by a `2023-01-01 00:00` GMT tail row -> raises `ValueError` at the GMT-tail row with raw unbuffered `FileIO` reading strictly `0` bytes beyond the offending row's date boundary (or zero excluded `sample_measurement` values delivered/parsed).

### Fix 2 — `P0-02`: USGS OGC Redirect Date-Ceiling Enforcement (`scripts/v2/acquire_phase2b_usgs_l0.py` & `scripts/v2/acquire_stage3a_hydrology.py`)
Problem identified in `12_codex_results_audit_report.md` §2 (`P0-02`):
- `acquire_phase2b_usgs_l0._get_bytes()` uses `urllib.request.urlopen()`, whose default redirect handler silently follows HTTP `301/302/303/307/308` redirects even when the `Location` drops or widens the `time=2018-01-01/2022-12-31` observation ceiling.
- Required fix:
  1. In `scripts/v2/acquire_phase2b_usgs_l0.py`, build an explicit `urllib.request.build_opener(urllib.request.HTTPSHandler(context=context), _GuardedRedirectHandler(...))` inside `_get_bytes()` (and apply it consistently to BOTH OGC JSON `_daily()` AND OGC CSV `_daily_batch_csv()`!).
  2. Specifically, on ANY redirect (`301/302/303/307/308`) for an observation request (any URL whose initial request carries a `time` query parameter or targets `/collections/daily/`):
     - **Reject any redirect** that changes scheme (`!= "https"`), changes host/netloc (unless identical host as initial request), drops the `time` query parameter, or changes `time` (or drops `parameter_code`, `statistic_id`, `monitoring_location_id` present in the original request) — raising `ValueError("Refusing OGC redirect that alters host or requested observation filters")` **BEFORE** issuing the redirected HTTP request!
     - Even cleaner and safer: reject ALL redirects on observation endpoints (matching `allow_redirects=False` in `_fetch_webtris_report` and Stage 3A `requests`), OR only permit same-scheme same-host redirects that preserve the exact `time` and series query parameters byte-for-byte. Rejecting all observation redirects unconditionally (or strictly enforcing exact same-host + exact `time` & filter preservation — choose whichever is cleanest and guarantees a redirect without `time` is NEVER followed, sending `0` second requests and receiving `0` redirected payload bytes!). Note: make sure our `_GuardedRedirectHandler` works properly even if tests monkeypatch `urlopen` or pass an `opener` / HTTP transport, AND ensure `_get_bytes` calls `opener.open(request, timeout=60)` cleanly (preserving existing monkeypatch compatibility in `tests/test_v2_phase2b_hydrology.py` if any test patches `urlopen` — check `tests/test_v2_phase2b_hydrology.py` first!).
  3. Add an instrumented in-memory redirect test in `tests/test_v2_stage3a_materializers.py` exercising the real Python `urllib` redirect handler against HTTP `302` responses (dropping `time` AND widening `time` to `2018-01-01/2023-12-31`) on **BOTH OGC JSON (`_daily`) AND OGC CSV (`_daily_batch_csv`)** paths, proving the second HTTP request is **NEVER sent** and **0 redirected bytes are received**.

### Fix 3 — `P2`: OGC Acquisition Accounting (`scripts/v2/acquire_stage3a_hydrology.py`)
Problem identified in `12_codex_results_audit_report.md` §2 (`P2`):
- In `_usgs_ogc_acquire` (`lines 677-715`), freshly prefetched CSV records are immediately reloaded by `fetch_site` and counted as `resumed_batches += 1`, and `downloads.audit["pages"]` is never incremented.
- Required fix:
  - Record which `ogc_id`s were freshly written during the current run's CSV prefetch (`freshly_prefetched = set()`), and ONLY increment `downloads.audit["resumed_batches"]` for sites that were already cached on disk BEFORE the current run.
  - Increment `downloads.audit["pages"]` for each OGC CSV batch fetched (and for each per-site OGC JSON fallback fetch, counting actual OGC pages retrieved).
  - Add a unit test asserting that a fresh synthetic one-site OGC CSV download with an initially empty cache reports `resumed_batches == 0` and `pages >= 1`, while a second `--resume` run reports `resumed_batches == 1`.

---

## Verification Checklist
Before finishing, run and report exact output for:
1. Targeted regressions in `tests/test_v2_stage3a_materializers.py` and `tests/test_v2_phase2b_hydrology.py`.
2. Full offline synthetic suite across all 12 `tests/test_v2_*.py` files:
   `$env:PYTHONDONTWRITEBYTECODE="1"; $files = Get-ChildItem tests/test_v2_*.py | ForEach-Object { $_.FullName }; python -B -m pytest -p no:cacheprovider -q -k "not real" $files`
   (use cached PyArrow if available in the environment and report exact passed/failed/skipped/deselected counts).
3. `git diff --stat` and `git diff --check` verifying ONLY whitelisted files were touched.

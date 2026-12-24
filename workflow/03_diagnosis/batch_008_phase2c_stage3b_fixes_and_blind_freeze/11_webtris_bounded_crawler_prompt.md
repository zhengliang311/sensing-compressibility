# Bounded Zero-Touch WebTRIS Development Crawler (`scripts/v2/acquire_stage3a_webtris_dev.py`)

You are implementing ONE standalone, zero-touch, resource-bounded F2 WebTRIS UK development-only crawler and materializer (`2024-01-01..2024-03-03`) per the frozen Round 7 Stage 3A Scope Amendment.

Reply strictly in **English**. Do NOT modify ANY core library file (`sensingcompress/*`) or any existing `scripts/v2/*.py` script — ONLY create `scripts/v2/acquire_stage3a_webtris_dev.py` and add unit tests to `tests/test_v2_stage3a_materializers.py`. Do NOT create a git commit. Do NOT make real network requests during tests.

---

## Authorized File Whitelist
- `scripts/v2/acquire_stage3a_webtris_dev.py` (NEW)
- `tests/test_v2_stage3a_materializers.py` (APPEND unit tests only)

---

## Exact Functional & Safety Requirements

1. **Zero-Touch Cutoff-Only Contract (NO mixed 12-week `.pkl` or `.csv.gz` ever touched)**:
   - Reads ONLY `--sites-csv` (e.g., `data/webtris/webtris_sites.csv`), selects sites via `scripts.revision.webtris_12week_cache.select_sites(inventory, level)` for requested `--levels` (comma-separated subset of `L0,L1,L2`, e.g., `L1,L2`, processed strictly in order).
   - Shared certified raw cache directory `--cache-dir` MUST end with `20240101_20240303` (or create `<cache-dir>/20240101_20240303`) so `materialize_stage3a_hpc._webtris_window()` validates it natively and `L1` sites fetched first are automatically reused for `L2` without duplicate API calls!
   - Fetches strictly `start_date="01012024"`, `end_date="03032024"` (`2024-01-01` through `2024-03-03`), `page_size=10000`, `allow_redirects=False`.
   - Rejects ALL HTTP redirects (`301/302/303/307/308` or `response.is_redirect`), ANY out-of-window date (`day not in WEBTRIS_DAYS`, including `2024-03-04`+), ANY mismatched `Site ID`, and ANY pagination link altering `sites`/`start_date`/`end_date`/`page`.
   - Handles HTTP `204 No Content` (or empty body / `Rows == []` on HTTP `200`) cleanly as an inactive site: writes an atomic, valid-header, 0-row `site_<site>_20240101_20240303.csv.gz` and certifies it in `partition_manifest.json` (`empty_site=True`) so `--resume` skips it cleanly and `_webtris_window()` treats it as all-NaN (automatically dropped by the training coverage filter).
   - Polite retry with exponential backoff on transient `429/500/502/503/504` and connection/timeout errors (max 4 retries per request), counting EVERY HTTP attempt in `requests_made` and checking BOTH `--max-requests` and `--max-wall-seconds` ceilings BEFORE every request!
   - Periodic atomic `partition_manifest.json` persistence (every 100 newly completed sites + `finally` block) under a thread lock so crashes or ceiling stops preserve all certified files.

2. **Clean Ceiling Enforcement & Level-by-Level Materialization**:
   - Processes `--levels` in order (e.g. `L1`, then `L2`).
   - Only materializes a level (`webtris_m25_L0`, `webtris_major_motorways_L1`, `webtris_all_active_L2`) if 100% of its selected sites are certified in `partition_manifest.json` (zero failed sites and ceiling not exceeded before level completion!). NEVER materializes a partial/incomplete level!
   - When a level completes, materializes directly via `materialize_stage3a_hpc._webtris_window()`, `_webtris_graph()`, and `_panel(..., domain="traffic", unit="veh/15min", ladder_id="F2_webtris_volume", parent_group="webtris", variable="vehicle_count", verify=args.verify_invariance, input_source="bounded development-only API crawl 2024-01-01..2024-03-03", restored_from_log1p=False)`!
   - Writes BOTH `<out-root>/<panel>/manifest.json` (with `sha256` for `meta.npz`, `train.npz`, `val.npz`, `level`, `is_l2_derived_thinning=False`, `crawl_audit`) AND `<out-root>/stage3a_hpc_manifest.json` (and `manifest.json`) matching the exact Stage 3A manifest schema consumed by `build_stage3b_roster_and_crosswalk.py` and `export_stage3b_descriptors.py`!
   - Also writes `<out-root>/webtris_crawl_receipt.json` recording predeclared limits (`max_wall_seconds`, `max_requests`, `workers`, `date_start`, `date_end`), elapsed wall seconds, `requests_made`, `certified_sites`, `empty_sites`, `failed_sites`, `completed_levels`, `deferred_levels`, and `ceiling_reached_reason` (`None` if all requested levels completed).
   - Exit code `0` if all requested levels completed OR stopped cleanly at predeclared ceiling after completing at least one requested level (or `--allow-ceiling-stop`); non-zero if a contract violation (redirect / out-of-window date / site mismatch) occurs!

3. **Unit Tests (`tests/test_v2_stage3a_materializers.py`)**:
   - Test valid multi-site L1->L2 crawl with shared certified cache (confirming L1 sites are NOT re-fetched during L2!), `204 No Content` empty site handling, atomic `partition_manifest.json` certification, and `--resume` zero-request replay!
   - Test fail-closed rejection on HTTP `302` redirect, out-of-window date `2024-03-04`, mismatched `Site ID`, and tampered pagination query!
   - Test predeclared `--max-requests` and `--max-wall-seconds` ceiling stopping cleanly after L1 without materializing partial L2, recording `completed_levels=["L1"]`, `deferred_levels=["L2"]`, and non-null `ceiling_reached_reason`!
   - Test materialized output loads cleanly via `build_stage3b_roster_and_crosswalk.load_manifests()` and `load_panel()`!

4. **Verification**:
   - Run `pytest` on `tests/test_v2_stage3a_materializers.py` and `tests/test_v2_stage3b_roster_and_freeze.py` (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs -k "not real"`, single-threaded BLAS) and verify `0 failed, 0 skipped` and `git diff --check` exit 0.

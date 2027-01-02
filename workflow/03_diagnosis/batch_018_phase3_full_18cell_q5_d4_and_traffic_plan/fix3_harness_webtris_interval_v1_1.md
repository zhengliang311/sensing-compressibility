# Neon Surgical Harness — Phase 3 Tier 3B Narrow Syntactic Upstream Format Amendment `v1.1` (`_interval` + Request Telemetry)

Implement a strictly syntactic upstream format amendment in `sensingcompress/v2/phase3_tier3_webtris_custody.py` driven by the 6,080-site (`36,268,608`-row) public DEV WebTRIS archive census (`2024-01-01..2024-03-03`) after `t51349` aborted on row 1 of site 1 with `ValueError: Off-grid Time Period Ending` (zero data rows written, zero volumes read, Tier 3A freeze 100% untouched). Reply strictly in **English**.

## File Whitelist (STRICT — ONLY THESE 2 FILES)
1. `sensingcompress/v2/phase3_tier3_webtris_custody.py`
2. `tests/test_phase3_tier3_webtris.py`

**HARD ANTI-DRIFT BAN**:
- ZERO bytes modified in `configs/phase3_tier3_webtris_spec.json` (`spec_sha256` must remain `027f3db5...`), `configs/phase2d_exposure_registry.json`, any frozen scientific module (`8852264c`), or any scientific rule (calendar `8,732` UTC slots, BST pre-parse discard, placements, decoders, or scoring).
- Do NOT touch any remote host or online WebTRIS endpoint.

## Empirical Public DEV Census Evidence (`6,080/6,080` Frozen Sites, `36,268,608` Rows, `2024-01-01..2024-03-03`)
- `Time Interval`: strictly in `0..95` across all `36,268,608` rows (`0` blanks).
- `Time Period Ending`: `0` blanks, `0` regex failures (`HH:MM:SS`), `second in {0, 59}` (`35,319,601` at `:00`, `949,007` at `:59`).
- `delta = end_sec - 900 * slot`: strictly inside **`[0, 899]`** across **ALL `36,268,608 / 36,268,608` rows (`outside_slot_bin_count == 0`)** — predominantly `840s` (`:14:00`, 35.16M rows), `899s` (`:14:59`, 949k rows), plus truncated partial-bin endings (`:13:00`, `:12:00`, ..., `:00:00`, e.g., `slot=3` with `00:58:00`, `slot=94` with `23:43:00`).

## Exact Required Edits

### 1. `_interval(row)` in `sensingcompress/v2/phase3_tier3_webtris_custody.py`
Replace the rigid `minute not in (0, 15, 30, 45)` assumption with exact bin-containment validation:
- Parse `slot = int(str(number))` when `Time Interval` is not in `("", None)`. Immediately reject `not 0 <= slot < 96` (`ValueError("Expected a 15-minute WebTRIS interval")`).
- When `Time Period Ending` is not in `("", None)`:
  - Match `re.fullmatch(r"(\d{1,2}):(\d\d)(?::(\d\d))?", str(ending).strip())` (raise `ValueError("Invalid Time Period Ending")` on mismatch).
  - Parse `hour, minute = int(match.group(1)), int(match.group(2))` and `second = int(match.group(3) or "0")`.
  - Validate `0 <= hour <= 24`, `0 <= minute < 60`, `0 <= second < 60`, and not `(hour == 24 and (minute or second))` (raise `ValueError("Off-grid Time Period Ending")`).
  - Compute `end_sec = hour * 3600 + minute * 60 + second`.
  - If `slot is not None`:
    - If `slot == 95 and end_sec == 0`: set `end_sec = 86400` (midnight right-endpoint convention).
    - Require **`0 <= end_sec - slot * 900 <= 900`**; otherwise raise `ValueError("Inconsistent WebTRIS interval and ending")`.
  - Else (`slot is None`, ending-only case):
    - If `minute in (0, 15, 30, 45) and second == 0`: `slot = (hour * 4 + minute // 15 - 1) % 96`.
    - Else if `0 <= end_sec < 86400 and (end_sec % 900) in (840, 899)`: `slot = end_sec // 900`.
    - Else raise `ValueError("Off-grid Time Period Ending")`.
- If `slot is None or not 0 <= slot < 96`: raise `ValueError("Expected a 15-minute WebTRIS interval")`.
- Return `slot`.

### 2. Compact Request-Metadata Telemetry in `_reports()` & `acquire()` (Tier-W Condition #3 — ZERO Response Bodies)
- Add an optional `telemetry=None` parameter to `_reports(site, telemetry=None)` and `_fetch_site(site, path, audit, telemetry=None)` (default `None` to keep 100% backward compatibility with any caller/monkeypatch!).
- When `telemetry` is provided (always created inside `acquire()`):
  - Record aggregate request counters ONLY (NEVER response bodies, NEVER excluded-row values):
    - `http_requests_total` (every `requests.get` call)
    - `http_retries_total` (every `attempt > 0` retry)
    - `http_status_counts` (dict mapping `str(status)` -> count, plus `"connection_or_timeout_error"` on caught network exceptions)
    - `pages_fetched_total` (every 200 payload page yielded)
    - `empty_204_sites` (every site returning 204 or empty 200 on page 1)
  - Record `acquire_started_at_utc` and `acquire_finished_at_utc` and persist `"http_telemetry": telemetry` inside `custody_audit.json`!
  - Note: in `acquire()`, verify `_fetch_site` still works if tests monkeypatch `_reports` with a 1-arg lambda `lambda site: ...`! Use a clean check or keep `_reports(site)` signature intact via a context/optional inspection so monkeypatched 1-arg `_reports(site)` in existing tests NEVER breaks with `TypeError`!

### 3. Unit Tests in `tests/test_phase3_tier3_webtris.py`
Add comprehensive tests verifying:
1. All real DEV-census WebTRIS formats (`00:14:59` slot 0, `00:14:00` slot 0, `00:58:00` slot 3, `23:43:00` slot 94, `23:59:59` slot 95, `23:59:00` slot 95, `00:00:00` slot 0), plus exact right-endpoint synthetic fixtures (`00:15:00` slot 0, `00:00:00` slot 95, `24:00:00` slot 95), plus ending-only inference (`00:14:59` -> 0, `00:15:00` -> 0, `23:59:00` -> 95).
2. Strict rejection of invalid/inconsistent pairs (`slot=0` + `00:30:00`, `slot=1` + `00:14:59`, `slot=96` + `23:59:59`, `slot=-1` + `00:00:00`, `00:60:00`, `25:00:00`, `24:01:00`, non-time strings, ending-only off-grid like `00:07:00`).
3. Full-calendar synthetic BST replay (`8,736` rows using REAL WebTRIS `:14:59` / `:14:00` endings!) still drops exact `4` pre-UTC BST rows before accessing `Total Volume` and archives exact `8,732` UTC rows (`2880 + 2880 + 2972`).
4. Request telemetry counters (`http_requests_total`, `http_retries_total`, `http_status_counts`, `pages_fetched_total`, `empty_204_sites`) persisted cleanly in `custody_audit.json` with zero response bodies.

## Required Verification
Run ALL Phase 3 tests:
`pytest -q tests/test_phase3_tier3_webtris.py tests/test_phase3_d4_scalable.py tests/test_phase3_robustness_windows.py tests/test_phase3_fault_robustness.py tests/test_phase3_australia_export.py`
Confirm 100% pass, 0 failed, 0 skipped, and 0 diff bytes outside the 2 whitelisted files!

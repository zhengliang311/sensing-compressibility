# Neon Surgical Harness Prompt — Fix Cycle 1 (Resolve Audit `P0-01`, `P1-01`, `P1-09`)

You are implementing a surgical fix under Neon's contract (`gpt-6.3-astra @ ultra`, `sandbox: workspace-write`). Reply strictly in **English**.

## Root Cause Context (From Tier-L Forensic Audit `02_codex_audit.md`)
The Tier-L read-only audit verified 100% of Phase 2B scientific results, receipts (`30/30` SHA-256), Stage C reconstruction (`27,514/27,514`), and all three Round 3 P1 closures, with **ZERO locked observations entering model fitting, placement, or validation scoring**. However, it raised one code/provenance blocker (`P0-01`) and two targeted engineering hardening items (`P1-01`, `P1-09`):
1. **`P0-01` (FeederBW acquisition auditor scanned locked observations & inaccurate `locked_length` wording)**:
   - `scripts/v2/acquire_phase2b_feederbw.py` (`_sample`, lines 194–255) computed `p_negative_fraction`, `p_zero_fraction`, `p_nan_fraction`, `min_timestamp`, `max_timestamp`, and `step_seconds` across ALL rows of sampled Parquets (including `>= 2024-11-01T00:00:00` UTC locked rows!).
   - `scripts/v2/materialize_phase2b_canaries.py` (line 590) wrote `"locked_length": "Unknown, no locked observations decoded"` even when `--allow-straddling-row-groups` streams single-row-group Arrow batches before discarding locked rows.
2. **`P1-01` (USGS duplicate site-day order-dependent resolution)**:
   - `scripts/v2/materialize_phase2b_canaries.py` (`_usgs_window`, lines 194–214) overwrote duplicate site-days in file order ("last valid record wins"). On real HUC-05, 3/716 gauges have dual sub-sensors with 34/1,182,489 (`0.0029%`) value-conflict days (typically one clean Approved record vs one `BACKWATER`/`ESTIMATED` record).
3. **`P1-09` (Straddling-row-group regression test didn't directly assert `_parquet_window` pre-aggregation bounds)**:
   - `tests/test_v2_phase2b_canaries.py` (lines 518–553) only checked final post-reindex output `< 100` rather than directly asserting `_parquet_window(..., allow_straddling=True)` strips all timestamps `>= locked` BEFORE aggregation.

---

## Strict File Whitelist (EDIT ONLY THESE 4 FILES)
1. `scripts/v2/acquire_phase2b_feederbw.py`
2. `scripts/v2/materialize_phase2b_canaries.py`
3. `tests/test_v2_phase2b_acquirers.py`
4. `tests/test_v2_phase2b_canaries.py`

**HARD ANTI-DRIFT BAN**:
- Do NOT edit ANY file outside this 4-file whitelist.
- Do NOT touch ANY files inside `workflow/` (especially NEVER modify or delete any pulled historical receipts under `workflow/03_diagnosis/batch_004.../results/`).
- Do NOT access the network, SSH, SCP, or `scheduleurm`.
- Maintain strict Python 3.10+ compatibility (no Python 3.11+ syntax).

---

## Exact Required Changes

### 1. `scripts/v2/acquire_phase2b_feederbw.py` (`P0-01`)
- Add a default constant `DEFAULT_DEV_CUTOFF_UTC = "2024-11-01T00:00:00"` (exclusive UTC cutoff: only timestamps strictly `< dev_cutoff_utc` may contribute to value/timestamp statistics).
- Add CLI flag `--dev-cutoff-utc` (default `DEFAULT_DEV_CUTOFF_UTC`, ISO-8601 UTC string; passing empty string or `"none"` is NOT needed — always enforce a cutoff timestamp!).
- Update `audit_feederbw_dir(out_dir, receipts=None, dev_cutoff_utc=DEFAULT_DEV_CUTOFF_UTC)`, `_shard(path, dev_cutoff_utc=...)`, and `_sample(member, stream, dev_cutoff_utc=...)`:
  - Parse `dev_cutoff_utc` to naive UTC `datetime` (matching normalized UTC instants).
  - Inside `_sample()`, BEFORE counting `negative`, `zero`, `missing`, `n_dev_rows`, `first`, `last`, or `steps`, filter EVERY row strictly to `instant < cutoff_dt`! Any row with `instant >= cutoff_dt` MUST be discarded immediately and MUST NOT contribute to `p_negative_fraction`, `p_zero_fraction`, `p_nan_fraction`, `min_timestamp`, `max_timestamp`, or `step_seconds`!
  - Record `"dev_cutoff_exclusive_utc": cutoff_iso`, `"n_rows_file_footer": parquet.metadata.num_rows` (footer metadata only), and `"n_rows": n_dev` (number of development rows `< cutoff_dt` used as denominator for `p_*_fraction`, updating `"p_fraction_denominator"` to `"development rows (< dev_cutoff_exclusive_utc) including missing P"`).
  - Also include `"dev_cutoff_exclusive_utc": cutoff_iso` at the top level of the audit report dict.
  - Keep `has_reactive_power`, `has_apparent_power`, `has_voltage` schema-only checks intact.
  - Ensure both string timestamps (like `"2023-04-01 00:00:00"`, `"2023-04-01T00:00:00"`) and Arrow timestamp types (tz-aware UTC or naive) normalize consistently to naive UTC before comparing against `cutoff_dt`!

### 2. `scripts/v2/materialize_phase2b_canaries.py` (`P0-01` metadata honesty + `P1-01` deterministic USGS duplicate resolution)
- **Line ~585–590 (`feederbw` metadata)**:
  - Set `"locked_length"` conditionally:
    - If `allow_straddling` is `True`: `"Unknown; single-row-group Parquet batches stream-filtered at < locked UTC prior to aggregation"`
    - If `allow_straddling` is `False`: `"Unknown, no locked observations decoded"`
- **`_usgs_window` (`P1-01` deterministic duplicate resolution)**:
  - Instead of last-record-wins overwrite, collect all valid records `(flow_m3s, is_approved_clean, is_approved, raw_flags)` per `(i, j)` cell (where `flow >= 0` and `unit == "ft^3/s"`).
  - If a cell has `1` valid record, assign it directly (fast path, identical behavior).
  - If a cell has `> 1` valid records, resolve **deterministically and order-independently**:
    1. Prefer the highest quality tier: tier `2` (`status == "Approved"` and no `{"ICE", "E", "ESTIMATED", "BACKWATER"}` flags) > tier `1` (`status == "Approved"`) > tier `0` (other).
    2. Within the winning tier, take the exact deterministic `float(np.median(tier_flows))` (and `clean[i, j]` is `True` iff the winning tier is tier `2` — i.e., `Approved` without `{"ICE", "E", "ESTIMATED"}` flags, wait: preserve exact existing `clean` definition `status == "Approved" and not ({"ICE", "E", "ESTIMATED"} & flags)` across the winning-tier records!).
    3. Track `counts["duplicate_site_days"]` and `counts["duplicate_value_conflicts"]` (days where valid duplicate flows differed by `> 1e-12`).
  - Keep non-negative / non-finite / unit checks strictly unchanged.

### 3. Unit Tests (`tests/test_v2_phase2b_acquirers.py` & `tests/test_v2_phase2b_canaries.py`)
- **`tests/test_v2_phase2b_acquirers.py`**:
  - Update / add test verifying `audit_feederbw_dir` (and `_sample`) strictly excludes rows `>= dev_cutoff_utc` (e.g., insert extreme negative locked rows after `2024-11-01T00:00:00` and verify `p_negative_fraction`, `p_zero_fraction`, `p_nan_fraction`, and `max_timestamp` are 100% invariant to locked-period mutations!).
  - Make sure tests that need `pyarrow` keep proper `pytest.importorskip("pyarrow")`, AND add a pure-Python unit test for any non-PyArrow helper logic if helpful so Windows without `pyarrow` still verifies core logic cleanly.
- **`tests/test_v2_phase2b_canaries.py`**:
  - Strengthen `P1-09`: directly test `_parquet_window(pf, dates, allow_straddling=True)` to assert `len(frame) > 0` and `frame.index.max() < locked` BEFORE aggregation, AND verify `meta.npz` metadata records `"stream-filtered at < locked UTC prior to aggregation"` when `allow_straddling=True` vs `"no locked observations decoded"` when `False`.
  - Add a non-PyArrow unit test for `P1-01` deterministic USGS duplicate site-day resolution: construct a synthetic gauge file with conflicting duplicate site-days (one clean `Approved` value vs one `BACKWATER`/`ESTIMATED` value, plus an equal-tier tie), run `_usgs_window` in both forward and reversed record order, and assert bit-for-bit identical discharge, `approved_clean_mask`, and `duplicate_site_days`/`duplicate_value_conflicts` counts!

---

## Mandatory Verification Before Returning
Run locally (offline only):
1. `python -m py_compile scripts/v2/acquire_phase2b_feederbw.py scripts/v2/materialize_phase2b_canaries.py tests/test_v2_phase2b_acquirers.py tests/test_v2_phase2b_canaries.py`
2. Python 3.10 AST check (`ast.parse(..., feature_version=(3, 10))`) on all 4 files.
3. Run offline synthetic pytest: `pytest tests/test_v2_phase2b_polish.py tests/test_v2_phase2b_acquirers.py tests/test_v2_phase2b_canaries.py tests/test_v2_phase2a_canaries.py -q` (and check full `tests/test_v2*.py -m "not real_data"` if markers exist, or exact file list excluding real-data tests).
4. Verify `git diff --stat` touches ONLY the 4 whitelisted files.

Return a concise English implementation & verification report.

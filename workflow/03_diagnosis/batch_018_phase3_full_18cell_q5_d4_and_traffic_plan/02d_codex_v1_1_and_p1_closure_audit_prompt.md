# Tier-L Forensic Read-Only Audit — Commit `2488d782` (`P1-01`, `P1-02`, `P2-01`, `P2-02`, and Tier 3B Narrow Syntactic Amendment `v1.1`)

You are performing a strict **read-only** forensic audit in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` at HEAD `2488d782ba51a87688de410568592d7155efa5b7`.
Do NOT modify any repository files, do NOT run remote SSH/HPC jobs, and do NOT contact any online WebTRIS endpoint. Reply strictly in **English**.

## Audit Scope (5 Concrete Verification Checks)

1. **Frozen Baseline & Spec Invariance**:
   - Verify `0` diff bytes vs `8852264c9fe79f85d1198ec9b815d0fb4f83aa1b` across all frozen scientific modules (`sensingcompress/v2/{representation,placement,decoders,prior_forecast,phase2a,phase2b,phase2c_controls,transformer_d4,scaling_protocol,exposure_ledger,phase2d_*}.py`), all Phase 2D specs (`configs/phase2d_*.json`), and all historical batches `workflow/03_diagnosis/batch_001..017/`.
   - Verify `0` diff bytes vs `0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b` on `configs/phase3_tier3_webtris_spec.json` (canonical `spec_sha256` remains `027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224`, `access == "sealed"`).
   - Verify only the exact 6 expected code/test files changed between `0b7b380e..2488d782`:
     `sensingcompress/v2/phase3_d4_scalable.py`, `tests/test_phase3_d4_scalable.py`, `scripts/v2/materialize_phase3_robustness_windows.py`, `tests/test_phase3_robustness_windows.py`, `sensingcompress/v2/phase3_tier3_webtris_custody.py`, `tests/test_phase3_tier3_webtris.py` (plus batch_018 documentation/ruling records).

2. **Closure of `P1-01` & `P2-02` (`sensingcompress/v2/phase3_d4_scalable.py`)**:
   - Independently execute both synthetic chains from `Round18_TierW_Checks.py` (`edges=[1e-10, 1e-12, 1.0]` and `[1.0, 1e-14, 1.0]`, `reg=0.01`, `later in (False, True)`) against the updated `_tikhonov()` and verify prefix change (`max_change`) is `0.0` (or `<= 1e-12`) with zero warnings/blow-ups.
   - Verify random multi-row mask prefix invariance, exact `<= 1e-12` parity against frozen `decoders.py::tikhonov` on well-conditioned connected and disconnected graphs, post-fallback validation, and that BOTH pruning and dense `lstsq` recovery branches are genuinely exercised in `tests/test_phase3_d4_scalable.py`.

3. **Closure of `P1-02` & `P2-01` (`scripts/v2/materialize_phase3_robustness_windows.py`)**:
   - Independently execute all three `Round18_TierW_Checks.py` WebTRIS raw-reader probes (`slot=96`, missing second site report, wrong-window `1999-12-31` file) and verify ALL THREE are now rejected (`ValueError`), while genuine blank `Total Volume` inside a valid in-window file IS accepted as `NaN`, ambiguous duplicate in-window files are rejected, and a dev-window + target-window pair deterministically selects the target-window file.
   - Verify `_epa()` validates annual archive existence, enforces complete-roster by default (`require_complete_roster=True`), and records exact `absent_sites` provenance when `--allow-inactive-epa-sites` / `require_complete_roster=False` is explicitly passed.

4. **Narrow Syntactic Upstream Format Amendment `v1.1` (`sensingcompress/v2/phase3_tier3_webtris_custody.py`)**:
   - Inspect the exact diff of `phase3_tier3_webtris_custody.py` (`0b7b380e..2488d782`) line by line:
     - Confirm `_interval(row)` strictly validates `0 <= slot < 96`, `0 <= hour <= 24`, `0 <= minute < 60`, `0 <= second < 60`, and exact bin containment `0 <= end_sec - 900 * slot <= 900` (accepting all real DEV-census endings `[0, 899]` such as `:14:59`, `:14:00`, `:58:00`, `:43:00` plus synthetic right-endpoints `900`, while strictly rejecting mismatched slot-vs-ending, slot `96`/`-1`, bad times, and off-grid ending-only timestamps).
     - Confirm ZERO changes to `london_to_utc`, BST pre-parse discard of the 4 pre-UTC rows (`2024-03-31T23:00..23:45Z`) before `Total Volume` lookup and CSV write, `8,732`-slot UTC calendar (`2880+2880+2972`), `_authorized()`, `_offline()`, POSIX `0o444`/`0o555` sealing, placements, decoders, or scoring logic.
     - Confirm request telemetry records ONLY aggregate counts (`http_requests_total`, `http_retries_total`, `http_status_counts`, `pages_fetched_total`, `empty_204_sites`, UTC start/finish) inside `custody_audit.json` with ZERO response bodies, ZERO excluded-row values, and full compatibility with 1-arg `_reports` mocks.
     - Compute the new LF-normalized SHA-256 of `sensingcompress/v2/phase3_tier3_webtris_custody.py` at `2488d782` for exact Tier-W pinning!

5. **Full Offline Phase 3 Test Execution**:
   - Run all 5 `tests/test_phase3_*.py` suites offline (`python -m pytest`) and report exact passed/failed/skipped counts and exit code.

## Required Structured Verdict Block
```text
FROZEN_BASELINE_DIFF_BYTES_VS_8852264C: <int>
SPEC_SHA256_UNCHANGED: <true|false>
CUSTODY_PY_LF_SHA256: <hex>
P1_01_CLOSED: <YES|NO>
P1_02_CLOSED: <YES|NO>
V1_1_SYNTACTIC_ONLY_VERIFIED: <YES|NO>
OFFLINE_TESTS_PASSED: <int>
OFFLINE_TESTS_FAILED: <int>
OFFLINE_TESTS_SKIPPED: <int>
P0_COUNT: <int>
P1_COUNT: <int>
P2_COUNT: <int>
TIER1_V1_1_VERDICT: <PASS_NO_P0|FAIL_P0_FOUND>
```

# Tier-L Read-Only Codex Re-Audit — Round 4 / Phase 2B Fix Cycle 1 (`62ba3eb8`)

You are an independent read-only forensic re-auditor (`gpt-6.3-astra @ ultra`, `sandbox: read-only`, fresh session). Reply strictly in **English**.

**Hard Operational Constraints**:
- **READ-ONLY ONLY**: Do NOT modify any files, do NOT access the internet/network, and do NOT invoke SSH, SCP, or `scheduleurm`.
- Inspect ONLY the Fix Cycle 1 delta (`git diff 2c2b5d51..62ba3eb8`), the prior audit report (`workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/02_codex_audit.md`), the updated summary (`workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/phase2b_summary.md`), and the pulled result JSONs under `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/`.

---

## Focused Verification Checklist

1. **Closure of `P0-01` (Code + Transparent Disclosure + Preserved Historical Receipts)**:
   - Verify `scripts/v2/acquire_phase2b_feederbw.py` (`git diff 2c2b5d51..62ba3eb8`) strictly filters `_sample()` statistics (`n_rows`, `p_negative_fraction`, `p_zero_fraction`, `p_nan_fraction`, `min_timestamp`, `max_timestamp`, `step_seconds`) to `instant < cutoff_dt` (`--dev-cutoff-utc`, default `"2024-11-01T00:00:00"`), distinguishes `n_rows` from `n_rows_file_footer`, and records `dev_cutoff_exclusive_utc`.
   - Verify `scripts/v2/materialize_phase2b_canaries.py` (`git diff 2c2b5d51..62ba3eb8`) writes honest `locked_length` wording for BOTH `allow_straddling=True` (`"stream-filtered at < locked UTC prior to aggregation"`) and `allow_straddling=False`.
   - Verify ALL 48 original pulled receipts under `results/` remain 100% preserved and unaltered (recompute all 30/30 SHA-256 digests against `sealed_forecast_receipt.json`, `stage_b_scores_receipt.json`, `stage_b_scores_receipt.sha256`, and `manifest_phase2b.json` — ZERO historical erasure!).
   - Verify `phase2b_summary.md` Section 0 candidly discloses the historical 15-file FeederBW provenance audit exposure, confirms zero model/fit/validation contamination, documents the `62ba3eb8` fix, and explicitly escalates FeederBW `2024-11..2025-03` blind-confirmation eligibility to Tier-W (`6.3 Astra Pro`).

2. **Closure of `P1-01`, `P1-07`, `P1-09` & Documentation Fixes (`P1-02..P1-08`, `P2-01..P2-03`)**:
   - Verify `P1-01` deterministic quality-tier + median duplicate USGS resolver in `scripts/v2/materialize_phase2b_canaries.py` and its order-invariance unit test in `tests/test_v2_phase2b_canaries.py`.
   - Verify `P1-09` direct `_parquet_window()` pre-aggregation timestamp bound assertion and locked-row audit invariance test in `tests/test_v2_phase2b_acquirers.py` & `tests/test_v2_phase2b_canaries.py`.
   - Verify the 3 new `meta_provenance_summary.json` files (`usgs_huc05_L0_q`, `lamah_ce_L0_q`, `feederbw_L0`) parse as clean UTF-8 JSON and their `meta_npz_sha256` values match `manifest_phase2b.json` for all 4 panels (`4/4` match), resolving `P1-07` for contracted edges (`609`, `827`), proxy `nnz` (`2,112`), `n_missing_distance = 0`, weather proxy description, and eligible cohort drainage area ranges.
   - Verify `phase2b_summary.md` accurately incorporates ALL prior `P1-02..P1-08` and `P2-01..P2-03` corrections with zero remaining numeric/rounding/attribution discrepancies!

3. **Offline Synthetic Pytest Verification**:
   - Run offline synthetic `pytest` on `tests/test_v2*.py` (deselecting the 17 real-data tests as before; note whether PyArrow wheel is available or skipped) and confirm `0` failures.

---

## Required Output Format
1. Itemized Closure Table (`P0-01`, `P1-01..P1-09`, `P2-01..P2-03`) with `CLOSED` / `DEFERRED_TO_TIER_W_OR_2C` / `OPEN` status and exact `file:line` citations.
2. Verification Counts (pytest, SHA-256 `30/30` + `4/4` `meta_provenance_summary.json` manifest matches, `phase2b_summary.md` reconciliation).
3. Final Verdict Line (exact string on its own line at the end):
   - `AUDIT_VERDICT: PASS_NO_P0` (if `P0 == 0`), OR
   - `AUDIT_VERDICT: FAIL_HAS_P0` (if `P0 > 0`).

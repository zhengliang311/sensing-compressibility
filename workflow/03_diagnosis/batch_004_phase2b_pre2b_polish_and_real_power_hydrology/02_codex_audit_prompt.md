# Tier-L Forensic Read-Only Audit — Round 4 / Phase 2B (`batch_004_phase2b_pre2b_polish_and_real_power_hydrology`)

You are an independent read-only forensic auditor (`gpt-6.3-astra @ ultra`, `sandbox: read-only`, fresh session). Reply strictly in **English**.

**Hard Operational Constraints**:
- **READ-ONLY ONLY**: Do NOT modify any files, do NOT access the internet/network, and do NOT invoke SSH, SCP, or `scheduleurm`.
- Run ONLY fast offline synthetic tests locally (`pytest` on synthetic `tests/test_v2*.py`) and read-only Python verification scripts over local repo files and the pulled JSON receipts under `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/`.

---

## Audit Scope (Commit `2c2b5d51` vs Round 3 Baseline `7f393d9c`)

Inspect the complete code diff since Round 3 (`git diff 7f393d9c..HEAD -- sensingcompress/ scripts/ tests/`) and all Phase 2B pulled artifacts under `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/`.

### Check 1 — Offline Synthetic Unit Test Suite
1. Run `pytest` on all `tests/test_v2*.py` synthetic tests (excluding any real-data tests if present, or verify which tests pass/skip in local Windows Python without `pyarrow`).
2. Confirm zero test failures and verify that `P1-01` (fold-support inner-CV alignment & common-target CV), `P1-02` (MW-vs-kW scale invariance), `P1-03` (`min_active_blocks=3` & `max_gap_steps=36` stale-spike cap), grouped transformer-bank sentinel rotations, directed routing, signed power (`nonnegative=False`), and cutoff isolation have real non-tautological assertions.

### Check 2 — Cryptographic SHA-256 Receipts, Stage C Reconstruction & Data Integrity
Across ALL THREE pulled Phase 2B result directories:
- `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/usgs_huc05_L0_q/`
- `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/lamah_ce_L0_q/`
- `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/feederbw_L0/`

Verify programmatically via Python:
1. Recompute SHA-256 of EVERY pulled JSON listed in `sealed_forecast_receipt.json` (`config_sha256` + `sha256`), `stage_b_scores_receipt.json` (`forecast_sha256` + `sha256`), and `stage_b_scores_receipt.sha256`. Report exact verified/mismatched digest counts.
2. Reconstruct `phase2b_results.json` from `stage_b_scores.json`, `chosen_parameters.json`, `representation_metrics.json`, and `sensingcompress.v2.phase2a.summarize_rotations()` and confirm 0 discrepancies across all 4 panels (`usgs_huc05_L0_q`, `lamah_ce_L0_q`, `feederbw_L0_p`, `feederbw_L0_s`).
3. Scan EVERY JSON scalar across all pulled result files for NaN / Inf (`0` allowed).
4. Verify `restart/restart_check.json` reports `changed_scientific_fields == 0` in all 3 directories.
5. Verify `placement_orders.json` across all 4 panels × 3 rotations: zero sentinel-train overlap, disjoint sentinels across rotations, strictly valid unique sensor indices within `[0, N)`, zero capacity-capped violations (`capacity_capped == False` where expected).

### Check 3 — 100% Numeric Reconciliation of `phase2b_summary.md`
Verify EVERY numeric cell and factual claim in `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/phase2b_summary.md` directly against the pulled JSONs (`phase2b_results.json`, `phase2b_resources.json`, `phase2b_materialization.json`, `raw_provenance_audit.json`, `phase2a_config.json`, `restart/restart_check.json`) and `astra_pre2b_polish_report.md`. Report the exact count of verified table cells and flag ANY mismatch (even small rounding or attribution errors).

### Check 4 — Line-by-Line Anti-Cheating, Leakage & Cutoff-Isolation Code Audit
Inspect the code diff `7f393d9c..HEAD` across:
- `sensingcompress/v2/{data_loading,placement,phase2a,phase2b,representation,prior_forecast,transformer_d4,receipts}.py`
- `scripts/v2/{acquire_phase2b_usgs_l0,acquire_phase2b_feederbw,audit_phase2b_lamah_ce,materialize_phase2b_canaries,run_phase2b_canaries}.py`

Specifically check for any P0 scientific-integrity defects:
1. **Locked-Window Leakage**: Does `usgs` strictly refuse/skip observations after `2022-12-31`? Does `lamah` stop reading strictly at `val_end` (`2015-12-31`)? Does `feederbw` strictly filter `feeder_metadata.csv` to `date <= train_end`, weather strictly to `< val_start`, and measurements strictly to `< locked` (`2024-11-01T00:00:00` UTC) BEFORE any hourly aggregation, cadence inference, or eligibility filtering?
2. **Train-vs-Validation Isolation**: Does `fit_panel` / `fit_domain_state` open ONLY training inputs? Does `score_panel` / `score_domain_diagnostics` use frozen training stats (`train_q10`, `train_q90`, `train_q95`, `log1p`/`asinh` params, `nonnegative` flag) without peeking at validation distributions?
3. **Topology & Coordinate Math**: Verify `contract_directed_graph` (DAG check + transitive reduction), `_epsg3035_to_wgs84` inverse LAEA math (check against a known European point like Vienna/Munich), `B_basins` `Gauge_hierarchy.csv` routing without overwriting `A_basins` `area_calc`, and `FeederBW` GDPR weather proxy construction.
4. **Signed Active Power (`feederbw_L0_p`) vs Rectified Apparent Power (`feederbw_L0_s`)**: Verify `nonnegative=False` on `feederbw_L0_p` does NOT clip negative predictions (`pred_min < 0`), `nonnegative=True` on `feederbw_L0_s` does, and `signed_flow_regimes` computes `reverse_export_lt_0` and `sign_match_accuracy` cleanly without bugs.
5. **Pre-2B Polish (`P1-01/02/03`)**: Confirm `P1-01`, `P1-02`, and `P1-03` are genuinely active in live Phase 2B execution paths (not dead code).

---

## Required Output Format
1. **Executive Summary & Verification Counts** (pytest counts, SHA-256 receipt counts, Stage C reconstructed fields, scalar finiteness counts, `phase2b_summary.md` reconciled cell counts).
2. **Detailed Findings**: Classify strictly into **P0 (Scientific Integrity / Leakage / Ledger / Code Blockers)**, **P1 (Moderate / Should Fix or Document)**, and **P2 (Minor / Polish)**. Provide exact `file:line` citations for every finding.
3. **Final Verdict Line** (exact string on its own line at the end):
   - `AUDIT_VERDICT: PASS_NO_P0` (if `P0 == 0`), OR
   - `AUDIT_VERDICT: FAIL_HAS_P0` (if `P0 > 0`).

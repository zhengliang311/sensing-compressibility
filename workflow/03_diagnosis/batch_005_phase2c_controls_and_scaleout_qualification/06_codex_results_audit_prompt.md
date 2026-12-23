# Tier-L Read-Only Forensic Audit — Phase 2C Real-Data Mechanistic Controls & Scale-Out Qualification (`batch_005`)

**Instructions**: You are running an independent **read-only** forensic ground-truth audit (reply strictly in **English**). Do NOT modify any files. Scope strictly to concrete code, receipt, SHA-256, leakage, anti-cheating, and numerical-ledger verification.

## Audit Scope
1. **Receipts & Integrity Across All 3 Real Phase 2C L0 Control Suites** under `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/results/`:
   - `usgs_det/` (`usgs_huc05_L0_q`)
   - `lamah_qc/` (`lamah_ce_L0_q_aspub`, `lamah_ce_L0_q_qc_strict`)
   - `feederbw_4ch/` (`feederbw_4ch_p_mean`, `feederbw_4ch_abs_p_mean`, `feederbw_4ch_mean_abs_p`, `feederbw_4ch_s_mean`)
   - Verify EVERY SHA-256 digest in `sealed_forecast_receipt.json` and `stage_b_scores_receipt.json` against the actual files on disk (note: remote `.pkl` state files are intentionally not downloaded per `scheduleurm.md` small-pull policy; verify all pulled JSONs and manifests), verify `restart/restart_check.json` (`changed_scientific_fields == 0`), verify zero NaN/Inf in scored metrics, verify `placement_orders.json` / `stage_b_scores.json` / `phase2c_results.json` consistency (no sentinel/retained overlap, no capacity violations, proper `target_aware_upper_bound` labeling, strict `replay_graph_mode == "origin_specific_strict"` on all 4 FeederBW channels, `post_cutoff_payload_parsed == False` across all 305 LamaH gap audit entries, causal pre-origin voltage grouping cutoff `< 2023-07-24T06:00:00` on FeederBW).
2. **Benchmark Receipts** under `results/benchmarks/`:
   - `l2_memory_benchmark.json` (`N=1000, 2000, 5000, 10000`)
   - `d4_canary_cpu_feederbw_p.json` and `d4_canary_cpu_lamah.json` (verify `projected_gpu_hours` is strictly `null` when `device == "cpu"`, verify all 6 variants × 3 seeds = 18 runs per panel, chronological early stopping, zero sentinel/retained leakage, `D4_topology_constrained` `constrained_target_fraction > 0` and `mean_allowed_fraction < 1`).
3. **Numerical Ledger Verification of `phase2c_l0_controls_summary.md`**:
   - Programmatically cross-check EVERY SINGLE table and prose numerical claim in `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/phase2c_l0_controls_summary.md` (Sections 1 through 8) directly against the underlying JSON files in `results/`. Flag ANY transcription, rounding, sign, percentage, or interpretation discrepancy!
4. **Offline Synthetic Test Suite & Repo Hygiene**:
   - Confirm whether `pytest` (offline synthetic tests, excluding real-data tests requiring HPC/gpu2 data dirs) passes cleanly and no large binary (`>= 10 MB`), secret, or locked-test-window leakage exists in the repository.

## Required Output Format
- Provide concrete Python verification counts (e.g., `X/X` SHA-256 digests verified, `Y/Y` summary cells checked, `Z` discrepancies).
- Classify findings strictly by severity (`P0`, `P1`, `P2`) with exact file paths, JSON keys, and line numbers.
- Conclude with an explicit final verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FAIL_P0_FOUND`.

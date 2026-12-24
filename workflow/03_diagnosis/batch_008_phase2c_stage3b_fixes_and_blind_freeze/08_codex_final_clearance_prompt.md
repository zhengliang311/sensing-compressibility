# Round 8 Tier-L Final Clearance Forensic Audit (Read-Only, Post-Cycle-2)

You are conducting the **independent, adversarial, read-only Tier-L final clearance audit** of `sensing-compressibility` on `main` (`git diff 9dd524a3..HEAD`, focusing on the Cycle 2 commit above `df019e0b` resolving the remaining 1 P0, 2 P1, and 1 P2 findings from `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/06_codex_reaudit_report.md`).

Reply strictly in **English**. Operate strictly `read-only` (ZERO repo edits, ZERO commits, ZERO network/SSH/scheduler/real sealed data access).

---

## Mandatory Verification Checklist

1. **Full Offline Suite & Tier-W Probes**:
   - Run the complete 13-module offline synthetic `pytest` suite with single-threaded BLAS and cached PyArrow `23.0.1` (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs --tb=short -k "not real"`). Verify `0 failed, 0 skipped`.
   - Run `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Probes.py` (`exit 0`).
2. **Adversarial Re-Test of All 4 Cycle 2 Closures**:
   - **`P0-01`**: Replace an authorized synthetic L2 panel's `val.npz` on disk (e.g., 7x scale / 2023 observations) under an unchanged freeze AND separately withdraw the panel from the active split manifest. Probe ALL FOUR prescale modes (`mechanistic`, `option-a-d4`, `grouped-d4-canary`, `d4-diagnostics`). Confirm `0` `_validation()` calls on every tampered/withdrawn case AND confirm legitimate authorized execution passes.
   - **`P1-01`**: Probe reprojecting BOTH a labelled `metric="physical"` single-service record AND an unlabelled physical-only record via `project_service_curve(..., "equal_site_standardized")`. Confirm both are rejected while all 15 unlabelled dual canonical curves still project cleanly to both `physical` and `equal_site_standardized`.
   - **`P1-02`**: Construct a 3-rotation synthetic panel where rotation 1 has `0` observed validation sentinel cells (`RMSE=None`). Run `mechanistic()` -> `build_outcome_records()` -> `score_frozen_predictions_suite(..., expected_freeze_sha256=...)`. Confirm NO `TypeError`, rotation 1 is classified explicitly as unestimable (NOT right-censored), exact denominators (`n_targets=3, n_unestimable=1, n_estimable=2`) are reported, and rotations 0 and 2 score cleanly. Also probe an all-unestimable slice (`n_estimable=0`) to confirm graceful non-crashing reporting.
   - **`P2-01`**: Construct a non-lexicographic TAMU-style ordinary descriptive panel (`bus_0, bus_10, bus_11...`) and verify authorized `option-a-d4` (all 3 rotations), `grouped-d4-canary`, and `d4-diagnostics` pass cleanly while any altered candidate set membership or altered installation order still fails closed with `0` validation opens.
3. **Regression Spot-Check**: Verify no regressions on Cycle 1 closures (`725`-site novel-sentinel end-to-end rehearsal, `c_sigma` variance concentration, `null_size_only_common_size_prior` 0.0 gap, Q3 disjoint reversal partition, USGS OGC/cache audit).

---

## Required Verdict Format
End with exact machine-readable lines:
```
AUDIT_VERDICT: PASS_NO_P0 | FAIL_BLOCKER
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
```
If `OPEN_P0_COUNT == 0` and `OPEN_P1_COUNT == 0`, state full Tier-L clearance status for Stage 3B roster lock, blind L2 descriptor export, real-cohort blinded rehearsal, and definitive L2 SHA-256 freeze (keeping Stage 3C L2 evaluation on HOLD pending committed external freeze & Tier-W delta verification, and Phase 2D strictly sealed).

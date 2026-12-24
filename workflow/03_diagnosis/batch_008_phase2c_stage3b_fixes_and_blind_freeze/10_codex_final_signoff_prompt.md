# Round 8 Tier-L Final Sign-Off Audit (Read-Only, Post-Cycle-3)

You are executing a focused, independent, `read-only` Tier-L sign-off verification of the Cycle 3 commit above `932003a9` on `sensing-compressibility` (`main`). Cycle 2 (`932003a9`) already closed all P0 blockers (`OPEN_P0_COUNT: 0`), `P2-01`, and all Cycle 1 regressions; this audit verifies the final **2 P1s (`P1-01`, `P1-02`)** from `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/08_codex_final_clearance_report.md` plus the empirical `DENSE_FALLBACK_MAX_N = 6144` refinement.

Reply strictly in **English**. Operate strictly `read-only` (ZERO repo writes, ZERO commits, ZERO network/SSH/scheduler/real sealed data access).

---

## Focused Verification Checklist

1. Inspect `git diff 932003a9..HEAD` and verify only the 5 whitelisted files changed cleanly (`git diff --check` exit 0).
2. Run the COMPLETE 13-module offline synthetic `pytest` suite (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs --tb=short -k "not real"`, single-threaded BLAS) and confirm `0 failed, 0 skipped`.
3. Run `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Probes.py` (`exit 0`).
4. Independently probe ALL 3 Cycle 3 closures:
   - **`P1-01`**: Construct the exact descriptor-joined unlabelled physical record carrying generic `errors` + `standardized_baseline_scale` (without `standardized_errors`), confirm `project_service_curve(..., "equal_site_standardized")` rejects it, while descriptor-only (`"errors"` absent), dual-curve (`"standardized_errors"` present), and labelled standardized records all pass.
   - **`P1-02`**: Construct nested synthetic EEA L0/L1/L2 panels with zero observed validation cells in L1 rotation 1 (`unestimable_service=True`), pass unmodified producer outputs through `export_frozen_predictions_suite()`, confirm `12/12` slices succeed with `train_total_count=6, train_unestimable_count=1, train_estimable_count=5`, `0` L2 validation opens, exposure/leakage checks still enforce all 6 training identities, AND an all-unestimable training slice raises `ValueError` cleanly.
   - **`R7-P1-05` (`DENSE_FALLBACK_MAX_N = 6144`)**: Verify `DENSE_FALLBACK_MAX_N == 6144`, simulated `evr` residual failure on a degenerate tree-like Laplacian recovers exact machine-precision eigenpairs via verified `driver="evd"`, and matrices above `DENSE_FALLBACK_MAX_N` still fail closed with `RuntimeError`.

---

## Required Verdict Format
End with exact machine-readable lines:
```
AUDIT_VERDICT: PASS_NO_P0 | FAIL_BLOCKER
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
```
If `OPEN_P0_COUNT == 0` and `OPEN_P1_COUNT == 0`, confirm full Tier-L sign-off for Stage 3B roster lock, blind L2 descriptor export, real-cohort blinded rehearsal, and definitive L2 SHA-256 freeze (keeping Stage 3C on HOLD pending committed external freeze & Tier-W delta verification, and Phase 2D strictly sealed).

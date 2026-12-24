# Round 8 Tier-L Pre-Execution Forensic Re-Audit (Read-Only, Post-Cycle-1)

You are conducting an **independent, adversarial, read-only Tier-L forensic re-audit** of `sensing-compressibility` on branch `main` (`git diff 9dd524a3..HEAD`, specifically inspecting the Cycle 1 remediation commit above `1b25843a` that resolves the 1 P0 and 5 P1 findings from `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/04_codex_pre_exec_audit_report.md`).

Reply strictly in **English**. Operate strictly `read-only` (ZERO repo writes, ZERO commits, ZERO network/SSH/scheduler/real sealed data access).

---

## Mandatory Re-Audit Checklist

1. **Verify Exact Clean Offline Suite & Tier-W Probes**:
   - Run the complete 13-module offline synthetic `pytest` suite with single-threaded BLAS and cached PyArrow `23.0.1` (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs --tb=short -k "not real"`, normal pytest invocation). Confirm `0 failed, 0 skipped`.
   - Run `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Probes.py` and confirm `exit 0`.
2. **Adversarial Verification of EVERY Cycle 1 Remediation**:
   - **`P0-01` (Fail-closed Stage 3C L2 access gate)**: Probe BOTH `run_phase2c_prescale_diagnostics.py` (`mechanistic` AND `option-a-d4` / `grouped-d4-canary`) AND `run_phase2c_l0_controls.py` (`--stage all`, `--stage fit`, `--stage score`) on synthetic L2 panels including `STRICT_BLIND_SEALED`, `SEALED_ELIGIBLE`, unregistered panels, missing allowlist/roster/freeze/digest, wrong `expected_freeze_sha256`, and tampered training design before `_validation()`. Verify ZERO validation opens on every unauthorized path, AND confirm authorized Stage 3C pass-through works cleanly.
   - **`P1-01` (Committed novel sentinel rotations in production evaluator)**: Run a 725-node synthetic nested L2 challenge (`368` L0/L1 -> `725` L2) through `build_stage3b_roster_and_crosswalk` -> `export_stage3b_descriptors` -> `run_phase2c_prescale_diagnostics.mechanistic()` (with committed roster) -> confirm `0/219` L0/L1 overlap on evaluated rotations, identical held/candidate/supported sets and installation orders across descriptor export, freeze, and evaluation, AND `MI` + `random` coverage across all 3 rotations.
   - **`P1-02` (Producer -> Roster -> Descriptor -> Freeze -> Scoring integration)**: Feed unmodified outputs of `build_stage3b_roster_and_crosswalk` and `export_stage3b_descriptors` directly into `expand_descriptor_targets()` -> `export_frozen_predictions_suite()` -> `score_frozen_predictions_suite(..., expected_freeze_sha256=...)` with real `mechanistic()` outcomes. Probe tampering with `role`, `candidate_site_ids`, `original_embargo_status`, `roster_sha256`, `is_l2_derived_thinning`, `held_site_ids`, `installation_order`, and `partition_commitment_sha256` under the original `expected_freeze_sha256`.
   - **`P1-03` (Dual-service splitting & strict service/slice alignment)**: Verify `11/11` (or full canonical curve count) project cleanly to BOTH `physical` and `equal_site_standardized`; verify labelled physical-as-standardized substitution STILL fails closed; verify `export_frozen_predictions()` rejects unlabelled-physical-train vs standardized-target AND explicit-physical-train vs standardized-target AND mismatched `eps_ratio` or `placement`.
   - **`P1-04` (`c_sigma` unification)**: Verify `export_stage3b_descriptors` `c_sigma` equals `phase2c_controls.variance_concentration(fit.sd[fit.support])` (`< 1e-12`, within `[0, 1]`) and `scale_cv` is separate.
   - **`P1-05` (`null_size_only_common_size_prior`)**: Run the 8-row all-right-censored `log_n`-only challenge and verify bit-identical `0.0` gap between `path_a_common_size_prior` and `null_size_only_common_size_prior`, with all 10 frozen models preserved.
   - **§4 & §5 Cleanups**: Verify Q3 nonmonotone reversal (`[0.30, 0.45]`, `[1, 3]`, `0.40`, declared `3`) reports `infeasible_errors=0, underbudget_errors=0, earlier_only_errors=1, false_feasible=1`; verify pre-issue season/horizon diagnostics in `shift_stratification` (strictly training-only); verify Phase 2B L0 cache audit rejects missing/wrong unit and out-of-window date; verify Stage 3A OGC receipt retains both `pages` and `attempts`.
3. **Hidden Bug Hunt**: Check for any newly introduced edge-case bugs, subtle bypasses, or regressions across `9dd524a3..HEAD`.

---

## Required Verdict Format
End your report with exact machine-readable lines:
```
AUDIT_VERDICT: PASS_NO_P0 | FAIL_BLOCKER
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
```
If `OPEN_P0_COUNT == 0` and `OPEN_P1_COUNT == 0`, explicitly state clearance status for:
- Patched F7 `usgs-l2` CONUS OGC & bounded F2 WebTRIS dev crawl
- Stage 3B lower-scale mechanistic extraction, roster/crosswalk lock, blind L2 descriptor export, real-cohort blinded rehearsal, and definitive L2 SHA-256 freeze (keeping Stage 3C L2 evaluation on HOLD until committed external freeze + Tier-W delta verification, and Phase 2D strictly sealed).

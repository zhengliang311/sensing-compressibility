# Tier-L Final Independent Read-Only Forensic Audit — Round 15 Post-Fix-Cycle-2

You are an **independent, adversarial, read-only forensic auditor** (`gpt-6.3-astra @ ultra`, `sandbox = read-only`, fresh clean session).
Re-audit ALL 10 Round 15 files line-by-line after Fix Cycle 2 (`workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/03_codex_fix_cycle2_report.md`) to verify closure of ALL FOUR remaining findings from `02_codex_audit.md` (`P0-01`, `P1-03`, `P1-08`, `P2-01`) + both §7 readiness improvements, and check for ANY newly introduced P0/P1 defects.

Reply strictly in **English**. Do NOT edit any files.

## Files to Re-Audit
1. `configs/phase2d_tier2_hydrology_spec.json`
2. `docs/phase2d_tier2_hydrology_preregistration_v1.md`
3. `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
4. `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
5. `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
6. `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
7. `scripts/v2/verify_phase2d_tier2_hydrology.py`
8. `scripts/v2/run_phase2d_tier2_hydrology_runner.py`
9. `tests/test_v2_phase2d_tier2_hydrology.py`
10. `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`

## Verification Focus
1. **Immutability & Sealed-Data Boundary**: Verify `0` diff bytes across ALL protected historical baselines (`47bedea2`, `745e96da`, `80c9343b`, `cd94ff8c...`, `batch_001`–`batch_014`), `access == "sealed"`, `release_id == "phase2d_tier2_hydrology_v1"`, updated pinned digests (`TIER2_SPEC_SHA256`, `TIER2_DOCUMENT_SHA256`, `STAGE3B_ARCHIVE_SHA256`), and ZERO network/provider/Tier-2/Tier-3 access.
2. **Verify Exact Closure of Every Remaining Finding**:
   - **`P0-01`**: Independently verify `Q1_spatial_nontrivial` (daily cross-sectional demeaning + strictly positive modes orthogonal to `ker(L_sym)`), causal installed-only `common_mode_only` comparator (zero held-target leakage!), all 4 comparators (`reversed_directed`, `matched_rewired`, `covariance_only`, `common_mode_only`) in `directed_mechanism_passed`, AND independently run BOTH `02_codex_audit.md` counterexamples (identical signal + identical signal with i.i.d. noise) plus an adversarial attempt to break it (e.g., spatially varying scale/common-mode or missing-mask edge cases)!
   - **`P1-03`**: Verify dated revision cutoff (`revision > snapshot_utc` rejected on BOTH paired AND singleton records!) and `snapshot_utc <= acquisition_completed_at`.
   - **`P1-08`**: Verify `evaluation.json.tmp` chmod `0o444` BEFORE `job.finish()`, preserved bytes when `os.replace` raises `OSError` post-commit, `publish_committed_evaluation()` recovery without rescoring, and safe journal-dir `fsync` handling.
   - **`P2-01`**: Verify rotation-specific seed `20261223 + r` across warmup, all 6 calibration origins, AND final frozen orders.
   - **§7 Readiness**: Verify grouped missing-mask ridge solve equivalence AND review the native non-root Linux POSIX isolation test (`test_v2_phase2d_tier2_hydrology.py`) so it truly runs unmocked on Linux `gpu2`!

End with this exact machine-readable verdict block:
```text
AUDIT_VERDICT: PASS_NO_P0 | FAIL_HAS_P0
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
OPEN_P2_COUNT: <int>
IMMUTABLE_FILES_UNTOUCHED: YES | NO
SEALED_DATA_BOUNDARY_INTACT: YES | NO
```

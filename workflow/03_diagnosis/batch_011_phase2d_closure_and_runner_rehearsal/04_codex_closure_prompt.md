# Round 11 Tier-L Read-Only Closure Audit (`02_codex_audit.md` -> Final Closure)

You are performing a focused, independent **READ-ONLY** Tier-L closure verification of commit `765c27cceb02ee813fa0f387e933b71a85b3748d` (+ newly committed `t49964` receipts) in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**Strict Rules**:
- Reply strictly in **English**.
- Strictly **READ-ONLY** — do NOT modify any repository files.
- Do NOT download external data or inspect real `val.npz` files.
- Verify closure of the **1 open P1** and **2 open P2s** from `workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/02_codex_audit.md`, plus immutability and sealed-gate integrity.
- End with explicit tokens: `AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND`, `OPEN_P0_COUNT: <int>`, `OPEN_P1_COUNT: <int>`, `OPEN_P2_COUNT: <int>`, `RUNNER_PHYSICAL_ISOLATION: CLOSED|OPEN`, `ANNUAL_TAIL_COORDINATE_CHECK: CLOSED|OPEN`, `SPATIAL_DELETION_REPORTING: CLOSED|OPEN`, `FULL_FIX_CYCLE_CLOSURE: YES|NO`, and `PHASE2D_DATA_ACCESS: SEALED`.

## Mandatory Checks
1. **Immutability & Digest Stability**:
   - Confirm `0` diff bytes across all 16 frozen Stage 3B files (`745e96da`), `phase2d_adapter.py` (`80c9343b`), all 497 tracked files in `batch_001`–`batch_010` (`54aef870`), AND `configs/phase2d_exposure_registry.json`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `scripts/v2/verify_phase2d_preregistration.py`.
   - Confirm `check-registry` (`cd94ff8c...`) and `check-e1-spec` (`7eb69863...`, `0c878b55...`, `access: "sealed"`) match the archived `gpu2` receipts byte-for-byte.
2. **Closure of `RUNNER_PHYSICAL_ISOLATION` (P1)**:
   - Audit `_verify_train_physical_isolation` in `sensingcompress/v2/phase2d_runner.py`, `--verify-inaccessible-path` in `scripts/v2/run_phase2d_e1_runner.py`, and `_check_history`/`_check_evaluation` in `sensingcompress/v2/phase2d_registry.py`.
   - Verify live Linux `gpu2` `t49964` receipts in `batch_011.../results/`:
     - `posix_physical_isolation_receipt.json` (`git_head == 765c27cc...`, `stage3b_freeze_sha256 == 80baa188...`, `negative_readable_eval_rejected: true`, `uid/euid/gid == 1000`, `mode_octal: "0o0"`, `errno: 13`, `status: "permission_denied"`, `os_permission_denied_verified: true`, `can_read_outcomes: false`),
     - `linux_py310_full_pytest_v3.txt` (`472 passed`),
     - `stage3b_primary_adapter_parity_receipt_r11_v3.json` (`max_abs_error: 0.0`, `is_production_primary_freeze: true`, `npz_files_opened: 0`),
     - `t49964_scheduleurm_summary.json` cross-checked against local scheduleurm metadata (`rc=0`, `peak_ram_mb=1573`, single-threaded BLAS).
   - Verify `first_outcome_access_at < score_start == scoring_started_at <= ended_at` and that `ready` / pre-scoring failed attempts omit premature `score_start`.
3. **Closure of `ANNUAL_TAIL_COORDINATE_CHECK` (P2)**:
   - Independently reproduce the exact `2021-12-31T22:00:00Z` (`train`) and `2024-12-31T22:00:00Z` (`eval`) PSV and Parquet annual-tail coordinate disagreement probes (`Longitude=145°` vs registered `132°`) and confirm ALL FOUR now raise `ValueError: Report coordinates disagree with registered physical epoch; relocation reconciliation required`.
4. **Closure of `SPATIAL_DELETION_REPORTING` (P2)**:
   - Verify `removed_held_targets_by_rotation`, `removed_unique_held_sites`, `effective_deletion`, `spatial_deletion_summary` (`15` cells: `13` effective + `2` unchanged on the 300-site geometry), AND verify `usable == False` pairs with `macro is None` even when `unique == 0`.
5. **Local Pytest & Sealed-Gate Check**:
   - Run local fast pytest (`tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py tests/test_v2_phase2d_runner_rehearsal.py -k "not test_299_terminal_stop and not test_offline_single_shot_rehearsal"`) and verify zero real E1 / Phase 2D outcome files exist anywhere.

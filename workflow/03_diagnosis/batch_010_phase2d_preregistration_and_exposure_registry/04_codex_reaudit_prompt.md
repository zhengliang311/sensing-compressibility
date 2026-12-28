# Round 10 Tier-L Post-Fix Forensic Re-Audit Prompt (`read-only`, Codex `gpt-6.3-astra @ ultra`)

You are performing an independent **READ-ONLY** Tier-L forensic re-audit of **Round 10 (`batch_010_phase2d_preregistration_and_exposure_registry`)** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` following Fix Cycle 1 (`03_codex_fix_report.md`, closing all findings from `02_codex_audit.md`).

**Strict Rules**:
- Reply strictly in **English**.
- Strictly **READ-ONLY** — do NOT modify any repository files.
- Do NOT download any external data or inspect any real `val.npz` files.
- Output a concise structured report with explicit `AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND`, `OPEN_P0_COUNT: <int>`, `OPEN_P1_COUNT: <int>`, per-finding closure verification (`P0-01`, `P1-01..P1-04`, `P2-01`, `P2-02`), and exact verification outputs.

---

## Mandatory Re-Audit Checks

1. **Frozen Scientific & Historical Immutability**:
   - Verify `git diff 745e96da..HEAD` is empty across ALL 16 real frozen Stage 3B files (`sensingcompress/v2/{data_loading,decoders,exposure_ledger,phase2a,phase2b,phase2c_controls,placement,prior_forecast,receipts,representation,scaling_protocol,transformer_d4}.py` and `scripts/v2/{run_stage3b_blind_freeze,run_phase2c_prescale_diagnostics,build_stage3b_roster_and_crosswalk,export_stage3b_descriptors}.py` — note corrected `phase2b.py`, closing `P2-02`).
   - Verify `git diff 283c62d4..HEAD` is empty across tracked `workflow/03_diagnosis/batch_001..009/` and `configs/phase2d_exposure_registry.json` is unchanged from `d5759e8a`.

2. **Closure of `P0-01` (Release-Namespace Lifecycle & Recovery Chronology)**:
   - Audit `validate_release_namespace` in `sensingcompress/v2/phase2d_registry.py` and verify by running direct probes + `pytest`:
     - Trailing archived `ready` attempt transitions cleanly in-place to `completed` OR `failed` (with nonempty `affected_outcomes` and `failure_reason`) while preserving byte-identical identity/custody/attestation fields.
     - Non-trailing `ready` attempts, mutations to immutable fields, mutations to prior terminal (`completed`/`failed`) attempts, adding failure details to non-failed attempts, and technical recoveries with `score_start <= predecessor.score_start` or `attested_at < predecessor.score_start` are ALL rejected with `ValueError`.

3. **Closure of `P1-01` (Default Unconditional Primary Freeze Binding + Clean `rc=0` `gpu2` Receipt)**:
   - Audit `verify_frozen_suite_parity` in `sensingcompress/v2/phase2d_adapter.py` and `verify-adapter` in `scripts/v2/verify_phase2d_preregistration.py`: default enforces `STAGE3B_FREEZE_SHA256 = 80baa188...`, rejects `None`/non-64-hex digests, and CLI rejects non-primary digests without explicit `--allow-synthetic-freeze`.
   - Verify `batch_010.../results/stage3b_primary_adapter_parity_receipt_v2.json` from clean `rc=0` `scheduleurm` task `t49808` on `gpu2` (`status == "passed"`, `freeze_sha256 == 80baa188...`, `is_production_primary_freeze == true`, `n_model_target_pairs == 1800`, `max_abs_error == 0.0` across all 5 fields, `npz_access == "blocked"`, `npz_files_opened == 0`), alongside the cross-host `gpu1` receipt (`1.776e-15`).

4. **Closure of `P1-02` (Numerically Stable Discrete Quantiles on Exact CDF Ties)**:
   - Independently verify `discrete_central_interval` on BOTH audited edge cases (`C=380, eps_ratio=0.25` Level-2 prior `F(10)=0.05 -> lower == 10`; masses `[0.25, 0.35, 0.35, 0.05]` on `[1, 2, 5]` `F(5)=0.95 -> upper == 5, open_tail == False`) plus non-tie open/closed cases.

5. **Closure of `P1-03` (Report-Level Coordinate Reconciliation)**:
   - Audit `align_reports` in `sensingcompress/v2/phase2d_e1_harness.py`, `coordinate_tolerance_deg = 0.001` in `configs/phase2d_e1_australia_spec.json`, and `docs/phase2d_e1_australia_preregistration_v1.md`: verify relocated reports (e.g., 13 deg or 0.01 deg offset on the same `Station_ID`) or partial/non-finite report coordinates raise `ValueError`, while coordinates within `0.001` deg pass.

6. **Closure of `P1-04` & `P2-01` (Preregistered G3 Canonical Capacity-Capped Budget Grid & Risk–Coverage Frontier)**:
   - Audit `configs/phase2d_e1_australia_spec.json` (`g3.budget_grid == "canonical_capacity_capped"`), `docs/phase2d_e1_australia_preregistration_v1.md`, `freeze_g3_policies`, and `evaluate_g3_decision_sufficiency`: verify arbitrary/legacy `N`-based grids are rejected, canonical capacity-capped grids (`<= floor(0.70 * C)`) pass, and both per-variable and top-level equal-field `risk_coverage_frontier` records are emitted for all 7 methods preserving `None` undefined rates.

7. **Digests, Live Verification & Sealed Gate**:
   - Run `check-registry`, `check-e1-spec` (verifying updated pins `SPEC_SHA256 = 767c5c33e8621fb1482f83b2d44898c522cc038070f14abac3ad873d76b395b4`, `DOCUMENT_SHA256 = 036ede2cd75a7f136972695f2cf46eccc54f7c88b0e1f69a89e8d588e184ba41`, `access == "sealed"`, all 4 NOAA GHCNh v1.1.0 pins intact), and `pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py` (with single-threaded BLAS + PyArrow PYTHONPATH), matching `batch_010.../results/{check_registry_receipt.json,check_e1_spec_receipt.json,linux_py310_pytest.txt}` (`319 passed` on `gpu2` `t49808`, `rc=0`).
   - Confirm ZERO E1 Australia or Phase 2D locked future window observational data accessed or downloaded.

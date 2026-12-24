# Tier-L Post-Execution Re-Audit — Round 7 (`batch_007_phase2c_stage3a_and_r61_hardening`)

You are performing an independent **read-only post-execution re-audit** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` on branch `main` (`HEAD 8a5620a6`) following the closure of every finding from `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/12_codex_results_audit_report.md`.

**Strict Rules:**
- **Read-only audit ONLY**: do NOT modify any repository files. Run only read-only inspections and pure offline Python/pytest verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B ...`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data access.
- Reply **strictly in English**.

## Mandatory Verification Scope

1. **Adversarial Verification of `P0-01`, `P0-02`, and `P2` on `HEAD 8a5620a6` (`git diff 7bfbf634..8a5620a6`)**:
   - Independently verify `P0-01` (EPA zero-touch GMT-tail isolation in `scripts/v2/materialize_stage3a_hpc.py`): confirm uncertified and tampered compressed EPA ZIPs fail with **0 bytes decompressed**, mis-certified ZIPs with a `2023-01-01 00:00` GMT row raise `ValueError`, and plain uncompressed CSVs stop at the exact excluded GMT date byte before reading `sample_measurement`.
   - Independently verify `P0-02` (USGS OGC redirect protection in `scripts/v2/acquire_phase2b_usgs_l0.py` and `scripts/v2/acquire_stage3a_hydrology.py`): exercise the genuine Python `urllib` redirect handler against HTTP `301/302/303/307/308` responses on **BOTH OGC JSON (`_daily`) AND OGC CSV (`_daily_batch_csv`)** paths, proving **0 redirected HTTP requests issued**, **0 redirected payload bytes received**, and **no silent CSV-to-JSON fallback** on redirect refusal.
   - Independently verify `P2` (OGC acquisition accounting): fresh one-site OGC CSV download reports `resumed_batches=0, pages=1`; resumed run reports `resumed_batches=1, pages=0`.
   - Run the complete offline synthetic suite across all 12 `tests/test_v2_*.py` modules (`python -B -m pytest -p no:cacheprovider -q -k "not real"`, using cached PyArrow if available) and report exact passed/failed/skipped/deselected counts.

2. **Forensic Integrity & Provenance Audit of All 37 Pulled Receipts + 2 Provenance Files (`results/`)**:
   - Independently enumerate all JSON files under `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/` (`37` scientific/manifest receipts + `2` provenance files = `39` JSON files total): verify exact byte count (`5,611,010` bytes for the 37 pulled receipts), finite numeric count (`160,904` excluding booleans), `0` NaN/Inf, `0` credentials across all batch files, and `0` modifications to immutable `batch_001..batch_006`.
   - Independently verify `results/provenance/remote_receipt_sha256.json` (`37/37` local SHA-256 digests match recorded remote digests, `0` mismatches) and `results/provenance/scheduleurm_tasks_r7.json` (`15` task records, zero L2 invocations or outputs under `results/rehearsals/output/`).
   - Verify the two newly added rehearsals (`rehearsal_simbench_L0` and `rehearsal_simbench_l1`) independently: `sparse_graph_layers=True`, `realized_backend="sparse_csr"`, `used_sparse=True` on both `K_std` and `K_optw`, `changed_scientific_fields=0`, and exact reconstructed RMSE/rewiring/Q3 values.

3. **Complete Numerical, Table & Claim Reconciliation (`00_round7_delta_summary.md` and `05_plan_fidelity_and_integrity_audit.md`)**:
   - Reconcile **every single table cell, unrounded percentage, SD effect size, scientific-notation RMSE, commit SHA, scope qualification, and P1-01..P1-06 remediation** across BOTH `00_round7_delta_summary.md` and `05_plan_fidelity_and_integrity_audit.md` against the 37 pulled receipts, 2 provenance files, and `git log`.
   - Confirm whether all previously open items (`P0-01`, `P0-02`, `P1-01..P1-06`, `T01..T04`, `N01..N07`, and §6.4 scope notes) are closed, and explicitly flag any remaining numerical discrepancy or blocker.

4. **Required Structured Verdict Footer** (exact keys on their own lines):
   - `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FAIL_BLOCKER`
   - `OPEN_P0_COUNT: <int>`
   - `OPEN_P1_COUNT: <int>`
   - `TABLE_DISCREPANCY_COUNT: <int>`

# Tier-L Post-Execution Forensic Results & Delta-Summary Audit — Round 7 (`batch_007_phase2c_stage3a_and_r61_hardening`)

You are performing an independent **read-only post-execution forensic audit** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` on branch `main` (HEAD `7bfbf634` + untracked `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/{00_round7_delta_summary.md,05_plan_fidelity_and_integrity_audit.md,results/}`).

**Strict Rules:**
- **Read-only audit ONLY**: do NOT modify any repository files. Run only read-only inspections and pure offline Python/pytest verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B ...`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data access.
- Reply **strictly in English**.

## Audit Scope (4 Mandatory Checks)

1. **Forensic Audit of the 3 Post-Clearance Commits (`git diff fc778cfd..7bfbf634`)**:
   - Inspect every changed line in `3b32b9a7`, `af567d46`, and `7bfbf634` (`scripts/v2/materialize_stage3a_hpc.py`, `scripts/v2/acquire_stage3a_hydrology.py`, `tests/test_v2_stage3a_materializers.py`).
   - Verify ZERO sealed-window leakage or post-cutoff value reads: specifically check (a) EPA ZIP unique CSV filtering, snake_case column normalization, and GMT date-boundary gate (`pos >= 0`) strictly BEFORE parsing `sample_measurement` (zero 2023 GMT tail reads); (b) Stage 3A USGS OGC API backend (`--usgs-backend ogc`) date ceiling `<= 2022-12-31`, pagination date preservation, `cfs -> m3/s` unit conversion, and HTTP `429/5xx` retry safety; (c) TAMU standalone `_StaticCache` pandas-3.0.2 exporter zero Q4 reads and strict `MW` vs `pu` `ladder_id` separation.
   - Verify offline synthetic test suite (`python -B -m pytest -p no:cacheprovider -q -k "not real"` over all 12 `tests/test_v2_*.py` files) passes with 0 failures (report exact passed/skipped/deselected counts and whether cached PyArrow was loaded).

2. **Forensic Integrity Audit of All 31 Pulled JSON Receipts (`workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/`)**:
   - Independently enumerate all JSON files under `results/`: verify exact file count (`31`), total byte size, finite numeric count (`118,576`), `0` NaN/Inf values, and SHA-256 integrity.
   - Verify `0` modifications to immutable `workflow/03_diagnosis/batch_001_*` through `batch_006_*`, and `0` plaintext credentials/API keys/tokens across all files in `batch_007_phase2c_stage3a_and_r61_hardening/`.
   - Verify `sealed_windows_untouched: true` and all `9/9` `future_row_invariance` hashes on all `14` materialized panels across the 5 manifests (`pems`, `epa`, `eea`, `tamu`, `simbench`), and confirm ZERO L2 panels exist anywhere under `results/rehearsals/output/`.
   - Verify `8/8` real L0/L1 rehearsals have `parameters.sparse_graph_layers == True`, `parameters.realized_backend == "sparse_csr"`, and `restart/restart_check.json` `changed_scientific_fields == 0`.
   - Verify `grouped_d4_canary_feederbw.json` and `grouped_d4_canary_lamah.json`: `252` total fits (`168 + 84`), `126/126` exact `stop_epoch` CUDA-vs-CPU matches, `0/252` `reached_epoch_cap`, exact peak PyTorch VRAM, exact `max_abs_row_sum_error`, exact `mean_negative_weight_mass` / `sentinel_negative_weight_mass_mean`, and exact `constrained_only_rmse` / `fallback_only_rmse`.

3. **Line-by-Line Numerical & Claim Reconciliation**:
   - Independently recompute and verify **EVERY SINGLE NUMBER, percentage, table cell, commit SHA, count, and claim** in BOTH:
     - `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/00_round7_delta_summary.md`
     - `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/05_plan_fidelity_and_integrity_audit.md`
   - Flag EVERY discrepancy (including rounding mismatches, sign errors, percentage arithmetic errors, overstated scope claims, or misstated status) in an itemized table.

4. **Required Structured Verdict Footer** (exact keys on their own lines):
   - `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FAIL_BLOCKER`
   - `OPEN_P0_COUNT: <int>`
   - `OPEN_P1_COUNT: <int>`
   - `TABLE_DISCREPANCY_COUNT: <int>`

# Tier-L Forensic Read-Only Audit — Phase 3 Delta (`11c772a7..HEAD`) & Tier 3A WebTRIS External Freeze Verification

You are performing a strict **read-only** forensic audit in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.
Do NOT modify any repository files, do NOT run any remote SSH/HPC jobs, and do NOT access any sealed/online WebTRIS endpoints. Reply strictly in **English**.

## Audit Scope (5 Concrete Fact Checks)

1. **Frozen Historical Baseline Non-Contamination (`5d82fe94de7c81acf116ad42f5f8cefedb46af5f`)**:
   - Verify `git diff 5d82fe94de7c81acf116ad42f5f8cefedb46af5f` has **0 diff bytes** across ALL frozen scientific modules (`sensingcompress/v2/{representation,placement,decoders,prior_forecast,phase2a,phase2b,phase2c_controls,transformer_d4,scaling_protocol,exposure_ledger,phase2d_runner,phase2d_custody,phase2d_registry,phase2d_adapter,phase2d_protocol,phase2d_tier2_hydrology,phase2d_tier2_runner}.py`, `configs/phase2d_*.json`, and `workflow/03_diagnosis/batch_001..017/`).

2. **Code Delta Since Round 18 Fix Cycle 1 (`11c772a7..HEAD`)**:
   - Inspect every code commit in `11c772a7..HEAD`:
     - `scripts/v2/export_phase3_australia_splits.py` & `scripts/v2/materialize_phase3_robustness_windows.py` (Australia NPZ export & 18-cell `robustness_only` window materializer — check leakage, time-window bounds, `strict_confirmation_eligible == false` enforcement, and `opt-in` EPA GMT tail handling).
     - `sensingcompress/v2/phase3_tier3_webtris_custody.py`:
       - `_warm_torch_serialization()`: verify it ONLY warms PyTorch/module imports BEFORE entering `_offline()` and does NOT relax socket blocking, filesystem read-only checks, or `eval_raw` denial inside `_offline("freeze")` or `_offline("score")`.
       - `_hazards(..., adaptive_radius=False)`: verify WebTRIS Tier 3A/3B (`panel in PANELS`) ALWAYS uses fixed `8 km` hazard disks (`adaptive_radius=False`), while `adaptive_hazards=(panel not in custody.PANELS)` applies ONLY to non-WebTRIS `robustness_only` panels (e.g. compact ~5 km SimBench urban LV grids).
     - `sensingcompress/v2/phase3_d4_scalable.py`:
       - `_tikhonov()`: verify the M-matrix nonnegativity/boundedness guard, normalized-Laplacian-preserving `< 1e-14 / reg` subnormal bridge pruning, and symmetric `lstsq` fallback leave well-conditioned graphs bit-exact vs frozen `decoders.py::tikhonov`, eliminate singular/near-singular blow-ups on subnormal k-NN edges, and do NOT touch frozen `decoders.py`.

3. **Offline Test Suite Execution**:
   - Run all `tests/test_phase3_*.py` tests offline and report exact passed/failed/skipped counts and exit code.

4. **Tier 3A DEV-ONLY WebTRIS External Freeze Cryptographic Verification**:
   - Inspect `configs/phase3_tier3_webtris_spec.json` and `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/results/phase3_tier3a_webtris_freeze_receipts.json`.
   - Independently compute the SHA-256 of `configs/phase3_tier3_webtris_spec.json` on disk and confirm exact match against `tier3a_freeze_receipt.spec_sha256`.
   - Verify: `access == "sealed"`, `protocol_id == "phase3_tier3_webtris_v1"`, `eval_authorized == false`, `forecasts_frozen == true`, `tier3b_eval_raw_exists == false`, `manifest_sha256_verified == true`, `all_21_decoders_sha_verified == true`, `overlap_audit.overlap_count == 0`, `release_journal` has 1 event (`tier3a_freeze_committed`) matching `freeze_receipt_sha256` and `journal_sha256`.
   - Confirm whether `P0-05` (previously identified in `02b_codex_tier1_reaudit.md` — UK local-date WebTRIS wire extent vs custodian-filtered 8,732-slot UTC archive, explicitly held for Tier-W protocol ruling before Tier 3B unsealing) remains the ONLY unresolved Tier 3B pre-unsealing protocol question, and state explicitly whether ANY NEW P0 was introduced in `11c772a7..HEAD`.

5. **Compact Scientific Results Integrity Check (`results/phase3_*_compact.json`)**:
   - Programmatically scan `phase3_pems_l2_mechanistic_compact.json`, `phase3_q5_portfolio_compact.json`, `phase3_d4_portfolio_compact.json`, and `phase3_robustness_18cell_compact.json`:
     - Verify `sha_ok == true` for every reported artifact, `0` NaN/Inf values across all numeric fields.
     - Verify `phase3_pems_l2_mechanistic_compact.json` has `alters_frozen_stage3b_5l2_score == false`, `n_supported == 5295`, 15 canonical curves, and finite `matched_rewiring` p-value.
     - Verify `phase3_d4_portfolio_compact.json` has monotonic finite D2 RMSEs on `webtris_major_motorways_L1` and `webtris_all_active_L2` (no `NaN` or `> 1e4` blow-up).
     - Verify EVERY panel in `phase3_robustness_18cell_compact.json` has `strict_confirmation_eligible == false` and `evidence_tier == "robustness_only_legacy_v1_overlap"`.

## Required Output Format
Conclude with a machine-readable structured verdict block:
```text
FROZEN_BASELINE_DIFF_BYTES: <int>
SPEC_SHA256_LOCAL_MATCH: <true|false>
TIER3A_RECEIPT_SHA256: <hex>
TIER3A_JOURNAL_SHA256: <hex>
OFFLINE_TESTS_PASSED: <int>
OFFLINE_TESTS_FAILED: <int>
OFFLINE_TESTS_SKIPPED: <int>
NEW_P0_COUNT_IN_DELTA: <int>
HELD_PROTOCOL_P0_COUNT: <int>   # P0-05 held for Tier-W ruling
P1_COUNT: <int>
P2_COUNT: <int>
TIER3A_FREEZE_VERIFIED: <YES|NO>
TIER1_DELTA_VERDICT: <PASS_NO_NEW_P0|FAIL_NEW_P0_FOUND>
```

# Independent Tier-L Forensic Audit — Round 3 / Phase 2A (`batch_003_phase2a_real_canaries_and_decoupled_cv`)

**Language Directive**: Write your entire audit report strictly in **English**.

**Execution Sandbox & User Compute Mandate**:
- You are running in **`read-only`** forensic audit mode. Do NOT modify any repository files.
- **CRITICAL USER MANDATE**: Do **NOT** run ANY real dataset materialization, model fitting, or real-data pytest locally on this Windows machine! All real-data Phase 2A executions ran on the remote Linux HPC cluster via `scheduleurm` (`t47164`, `t47169`, `t47170`, `t47171`) and only their small JSON/SHA-256 summaries & receipts (~1.45 MB across 41 files) were pulled into `workflow/03_diagnosis/batch_003_phase2a_real_canaries_and_decoupled_cv/results/`.
- You MAY run purely synthetic unit tests locally (e.g., `pytest tests/test_v2_phase2a_canaries.py -p no:cacheprovider` and synthetic tests in `tests/test_v2_vertical_pilot.py` / `tests/test_v2_round2_hardening.py` excluding real-data tests) and read-only Python verification scripts against `workflow/03_diagnosis/batch_003_phase2a_real_canaries_and_decoupled_cv/results/`.

## Scope of Forensic Audit
Independently audit `commit 0849d3c8` (and the pulled `results/` + `phase2a_summary.md` + `obs100_forensic_before_fix.md` in `workflow/03_diagnosis/batch_003_phase2a_real_canaries_and_decoupled_cv/`) across 5 concrete axes:

1. **Anti-Cheating & Zero Locked-Test Leakage Audit**:
   - Inspect `scripts/v2/materialize_phase2a_canaries.py`, `scripts/v2/run_phase2a_canaries.py`, `sensingcompress/v2/{data_loading,placement,prior_forecast,representation,transformer_d4,phase2a,receipts}.py`.
   - Verify:
     - `webtris_m25_L0_cutoff_w6` reads strictly Weeks 1–6 (`2024-01-01..2024-02-11`) for eligibility & training, Weeks 7–9 (`2024-02-12..2024-03-03`) for validation ONLY for frozen site IDs, and hard-rejects Weeks 10–12 (`>= 2024-03-04`) BEFORE parsing observation values.
     - `pems_d4_L1_cutoff_aspub` and `pems_d4_L1_cutoff_obs100` read strictly `2026-04-13..2026-04-26` (train) and `2026-04-27..2026-05-03` (val), never touching locked May 4–10 files, and construct directed physical graphs (`W_phys_directed`) cleanly.
     - Stage A (`fit`) never opens `val.npz`, Stage B (`score`) verifies `sealed_forecast_receipt.json` before opening `val.npz`, and Stage C (`aggregate`) verifies BOTH Stage A and Stage B receipts (`stage_b_scores_receipt.json` + `.sha256`) before exporting `phase2a_results.json`.
2. **Fix Cycle 1 Mathematical & Statistical Rigor Audit**:
   - Audit `fit_window(..., observed_scale=True)`, `supported_inputs(..., min_coverage=0.05)`, `choose_weights(..., supported_mask=...)`, and `fit_representation(..., mu=f.mu, sd=f.sd)`.
   - Verify 100% strict train-only computation (zero holdout/validation peeking in scale, support, or mask), exact numerical stability under `NaN`s, and 100% backward compatibility with Round 1 & Round 2 default calls.
3. **Round 2 P1 Closure Audit**:
   - Verify P1-1 rank-safe `_legacy_qr`, P1-2 extended receipt schema (`manifest_sha256`, `config_sha256`, `FIT_FILES`, `states_sha256`, `stage_b_scores_receipt.json` + `.sha256`), P1-3 supported-only representation energy (`*_supported_only`), P1-4 decoupled chronological placement/decoder inner CV (`Cov(0.50)` + `precision_raw` + `precision_corr` excluded as ablation), and Q3 5th causal `D4` variant (`D4_spatial_only_no_history` zero-history / zero-future / zero-target mutation invariance).
4. **Independent Artifact & Number Reconciliation**:
   - Independently recompute SHA-256 digests of every pulled JSON artifact under `results/` against `sealed_forecast_receipt.json`, `stage_b_scores_receipt.json`, and `stage_b_scores_receipt.sha256` (noting honestly that `.pkl` checkpoints and `.npz` splits remain on remote HPC per user rule).
   - Independently verify every table cell in `phase2a_summary.md` against `results/output/phase2a/*/phase2a_results.json`, `phase2a_resources.json`, and `restart/restart_check.json` (`changed_scientific_fields == 0` on all 3 panels).
   - Verify there are zero NaN/Inf values across all pulled JSON artifacts, and verify every deployed sensor in `placement_orders.json` is disjoint from held sentinels and satisfies capacity capping.
5. **Synthetic Unit Test Verification**:
   - Run `pytest tests/test_v2_phase2a_canaries.py -p no:cacheprovider -v` (and check backward compatibility on synthetic tests in `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py` while strictly deselecting all real-data tests!).

## Output Format
Produce a concise, forensic Markdown audit report with:
- Exact verification counts (tests passed, SHA-256 digests verified, JSON fields reconciled, placement orders checked, zero-NaN check).
- Explicit itemized P0 / P1 / P2 findings (with file:line evidence; keep strategy/roadmap scope choices out of P0 — flag ONLY concrete code bugs, data leakage, receipt gaps, or numerical discrepancies as P0).
- Final verdict line:
  `AUDIT_VERDICT: PASS_NO_P0` (or `AUDIT_VERDICT: FAIL_P0_FOUND`).

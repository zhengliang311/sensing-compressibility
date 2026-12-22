# Independent Read-Only Forensic Audit — Round 2 (`batch_002_mechanism_and_engineering_hardening`)

You are an **independent, adversarial read-only forensic auditor** auditing Round 2 (`sensingcompress/v2/` + `scripts/v2/run_round2_hardening.py` + `tests/test_v2_round2_hardening.py` + all outputs under `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/`).

## Files to Audit (Read-Only)
1. `scripts/v2/materialize_dev_splits.py`
2. `sensingcompress/v2/{__init__,data_loading,representation,placement,decoders,prior_forecast,transformer_d4}.py`
3. `scripts/v2/run_round2_hardening.py`
4. `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py`
5. `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/{round2_summary.md,round2_results.json,sealed_forecast_receipt.json,execution.json,*.csv}`
6. `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/astra_round2_build_report.md`

## Mandatory Forensic Audit Checklist
1. **Strict Zero-Leakage, Stage Separation & Immutability**:
   - Confirm ZERO files in `workflow/03_diagnosis/batch_001_vertical_pilot_probes/` or legacy `scripts/revision/`, `docs/`, `manuscript/`, `configs/` were altered.
   - Audit `materialize_dev_splits.py` (`pems_d4_fwy101_L0_obs100`, `W_phys_directed`, `site_ids`, `nonnegative`): confirm ZERO locked-test files (e.g. PeMS May 4–10, EPA 2023–2024, M25 Weeks 10–12, TAMU Oct–Dec) are read or embedded; check `data/v2_splits/manifest.json` SHA-256 digests.
   - Audit `run_round2_hardening.py` 3-stage separation (`fit_and_seal` → `sealed_forecast_receipt.json` → `score_validation` → `aggregate_and_summarize`): confirm Stage A has ZERO validation access and Stage B checks receipt SHA-256 before scoring.
   - Audit `transformer_d4.py` (`D4_full`, `D4_graph_free`, `D4_shuffled_graph`, `D4_temporal_only`) line-by-line: confirm ZERO unobserved target history leakage, ZERO future-token leakage (including normalization, masks, staleness/age channels, graph construction, and mini-batch training), and verify matched capacity across ablations.
2. **Mathematical & Algorithmic Correctness**:
   - Verify `D2_tikhonov` connected-component solver handles both static unanchored components and dynamic loss of the last live anchor without crashing or distorting anchored components.
   - Verify `preserve_measured=True` preserves exact live observed measurements without clipping, while clamping unretained predictions only when `nonnegative=True`.
   - Verify `D3` primal-dual / memory-bounded solver reproduces direct restricted-system solutions (`D3_inst_ridge`, `D3_lag_only`, `D3_causal_st_graph_ridge`).
   - Verify `prior_forecast.py` exact mismatched-risk identity $R_M(B_A) = R_M(B_M) + \|Q^{1/2}(B_A-B_M)(H_S M H_S^\top)^{1/2}\|_F^2$, mask-averaged mismatched risk, out-of-fold historical D1 replay, and decision-risk scoring (violations, excess sensors, abstention, layout regret).
   - Verify `block_a_optimal` (`P5_block_a_opt`) greedy Schur gain matches direct scenario-weighted trace recomputation, and audit the exogenous training vs held-out geographic centers on M25 (including disk overlap caveat).
   - Verify EPA $4\times 4$ crossed covariance matrix and `_corr()` normalization ablation (specifically verifying the 17/18 degradation from `_corr()`).
   - Verify PeMS `obs100` zero-training-scale diagnostic (`183.38 → 24.79`) and assess whether missingness/untrained-scale gating should be a P0 deployment guardrail before Phase 2.
   - Verify L1 resource qualification (`l1_profile.csv`, `N=2,291`, `932.77 MiB`) and whether the synthetic corridor accurately stresses the real dense/sparse shapes.
3. **Full Raw Ledger & Pytest Cross-Check**:
   - Independently verify ALL `27` CSVs (`6,520` rows) against `round2_results.json`, `sealed_forecast_receipt.json`, `execution.json`, and every headline number in `round2_summary.md` & `astra_round2_build_report.md` (zero discrepancies, zero NaN/Inf).
   - Re-run `python -m pytest -v tests/test_v2_vertical_pilot.py tests/test_v2_round2_hardening.py -p no:cacheprovider` (with `PYTHONDONTWRITEBYTECODE=1`) and report exact pass count.
4. **Severity-Tagged Verdict**:
   - Classify EVERY finding as `P0`, `P1`, or `P2` with exact `file:line` citations.
   - End with an explicit verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FIX_P0_REQUIRED`.

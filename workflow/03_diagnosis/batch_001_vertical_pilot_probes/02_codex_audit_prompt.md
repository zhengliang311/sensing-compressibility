# Independent Read-Only Forensic Audit — Round 1 (`batch_001_vertical_pilot_probes`)

You are an **independent, adversarial read-only forensic auditor** for `sensing-compressibility` (`workflow/ROADMAP.md`). You did NOT write the code below; assume bugs, subtle temporal leakage, misaligned formulas, or silent shortcuts could exist until you prove otherwise directly from code and raw result files.

## Files to Audit (Read-Only)
1. `sensingcompress/v2/__init__.py`
2. `sensingcompress/v2/data_loading.py`
3. `sensingcompress/v2/representation.py`
4. `sensingcompress/v2/placement.py`
5. `sensingcompress/v2/decoders.py`
6. `sensingcompress/v2/prior_forecast.py`
7. `scripts/v2/run_vertical_pilot_probes.py`
8. `tests/test_v2_vertical_pilot.py`
9. `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_results.json`
10. `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_summary.md`
11. `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q*.csv` (all 5 CSVs)
12. `workflow/03_diagnosis/batch_001_vertical_pilot_probes/astra_build_report.md`

## Mandatory Forensic Audit Checklist
1. **Strict Zero-Leakage & Locked-Test Isolation**:
   - Audit `data_loading.py` line by line (`_DevCache`, `_webtris`, `_daily_pm`, `causal_fill`, split cutoffs, order of training vs validation reads). Confirm whether ANY validation or locked-test byte/statistic can leak into training normalization, multilayer graphs L1–L5, adaptive weights, covariance fusion, placement rankings, decoder fitting, or Q3 pre-deployment forecasting.
   - Audit `fault_stress` (`high_leverage` targeting, `geographic_cluster`, `random` outages): verify `high_leverage` targeting uses strictly training-only quantities (ZERO validation leakage!).
   - Audit `decoders.py` (`D0`–`D3`): verify NO validation target values leak into features or predictions, and verify `D3_causal_st_graph_ridge` uses strictly causal lags ($t, t-1, t-2, t-4$) of retained observed sensors only.
   - Assess the builder's disclosed exploratory `Data-access exception` (early pickle inspection on TAMU) vs production code isolation.
2. **Mathematical & Implementation Fidelity vs `workflow/ROADMAP.md` & `neon_astra_harness_prompt.md`**:
   - Verify `representation.py`: Proposition 1 white-noise floor, L1–L5 graph definitions, `R0_legacy` vs `R1_std_eq` vs `R2_std_optw`, inner-training adaptive weight selection, and Q2 out-of-window energy retention (including why adaptive beat equal on only 1/4 panels and whether EPA's $K_{\mathrm{std}} > K_{\mathrm{raw}}$ is mathematically genuine or a bug).
   - Verify `placement.py`: unified 10% fixed sentinel exclusion, inner-CV graph-covariance fusion grid (specifically inspect why `fusion='lw'` won on M25 and TAMU — check whether precision-fusion scaling or candidate grid had a mathematical flaw!), `legacy_unweighted_uk_qr` + frozen D-optimal tail, `P1`, `P2`, `P3`, `P4` Schur-complement updates.
   - Verify `prior_forecast.py`: availability-adjusted posterior variance formula, inner-training $\kappa_{\mathrm{drift}}$ calibration, and why `multilayer_graph_prior` outperformed `cov_only_prior` on EPA (6.5x) and PeMS (2.3x).
3. **Raw Ledger Cross-Check**:
   - Run a read-only Python verification script directly against `pilot_results.json` and the 5 CSVs (`4,900` rows) to verify EVERY number quoted in `pilot_summary.md` and `astra_build_report.md` matches raw files (zero hallucinated/rounded-wrong/cherry-picked claims, zero NaN/Inf, exact row completeness).
   - Re-run `python -m pytest -v tests/test_v2_vertical_pilot.py` in read-only mode (with `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`) to verify tests genuinely pass and aren't trivial mocks.
4. **Severity-Tagged Findings & Verdict**:
   - Classify EVERY finding strictly as:
     - **P0 (Blocker — must fix before Tier-W / scale-out)**: temporal leakage, math bug, wrong formula, ledger discrepancy, missing contract requirement.
     - **P1 (Scientific / Method Upgrade — for Round 2 or Tier-W discussion)**: e.g., adaptive weight objective, precision-fusion scaling, P4 resilience parameter sweep, D3 temporal ridge feature/regularization design.
     - **P2 (Minor polish)**.
   - End with an explicit verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FIX_P0_REQUIRED` plus exact file:line citations for every finding.

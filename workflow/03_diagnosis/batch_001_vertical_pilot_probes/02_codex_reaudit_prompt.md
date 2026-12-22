# Independent Read-Only Forensic Re-Audit — Round 1 Post-Fix (`batch_001_vertical_pilot_probes`)

You are an **independent, adversarial read-only forensic auditor** re-auditing `sensingcompress/v2/` after Fix Cycle 1 addressed the previous audit (`workflow/03_diagnosis/batch_001_vertical_pilot_probes/02_codex_audit.md`).

## Verification Scope (Read-Only)
Audit ALL files in:
- `scripts/v2/materialize_dev_splits.py`
- `sensingcompress/v2/{__init__,data_loading,representation,placement,decoders,prior_forecast}.py`
- `scripts/v2/run_vertical_pilot_probes.py`
- `tests/test_v2_vertical_pilot.py`
- `data/v2_splits/manifest.json` + inspect keys/date ranges inside `data/v2_splits/*/{meta,train,val}.npz`
- `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/{pilot_results.json,pilot_summary.md,pilot_report.html,q*.csv}`

## Mandatory Re-Audit Checklist
1. **Verify P0-1, P0-2, P0-3 Closure (Hard Physical File-Boundary Isolation)**:
   - Confirm `data_loading.py` (`load_training` / `load_validation`) NEVER opens legacy `.pkl` caches, 12-week `.csv.gz` files, or locked-test files.
   - Inspect `data/v2_splits/*/{meta,train,val}.npz` keys and date boundaries to confirm ZERO `W_corr`, ZERO full-period centering/statistics, ZERO validation dates in `train.npz`, ZERO locked-test dates in `val.npz`, and exact SHA-256 match with `manifest.json`.
   - Confirm `run_vertical_pilot_probes.py` finishes all training fits, placements, and Q3 forecasts BEFORE calling `load_validation()`.
   - Verify `P0-4`, `P1-6`, `P1-7` disclosures remain honestly stated in `pilot_summary.md`.
2. **Verify Mathematical Soundness of All 5 Cycle-1 Scientific Upgrades**:
   - **Q1–Q2 (`representation.py`)**: Verify the 12-candidate aligned fixed-bandwidth inner-CV adaptive weight selection has zero validation leakage and genuinely yields the reported 4/4 win over equal weights.
   - **Q3 (`prior_forecast.py`)**: Verify `kappa_graph` and `kappa_lw` are independently calibrated strictly on inner training holdout, uptime-weighted MSE is training-only, and the honest negative finding (independently calibrated `cov_only_prior` beats `multilayer_graph_prior` on EPA and PeMS) is accurately reported.
   - **Q4 (`placement.py` & `decoders.py`)**: Verify trace-matched precision fusion `(1-w)*P + w*(tr(P)/tr(prior))*prior`, T-scaled + multilayer-graph-smoothed `D3`, and expanded `D2` grid are leakage-free and bug-free.
   - **Q5 (`run_vertical_pilot_probes.py`)**: Verify `p_fail in (0.0, 0.05, 0.10, 0.20, 0.35)` Pareto frontier calculations (normal vs 30% post-outage RMSE & degradation) are exact and leakage-free.
3. **Full Raw Ledger & Test Verification**:
   - Independently verify `6,088` CSV rows vs `pilot_results.json` vs `pilot_summary.md` (zero discrepancies, all finite, all report links valid).
   - Run `python -m pytest -v tests/test_v2_vertical_pilot.py -p no:cacheprovider` (with `PYTHONDONTWRITEBYTECODE=1`) and report exact pass count.
4. **Final Verdict**:
   - Explicitly classify any remaining `P0`, `P1`, `P2` items with `file:line` citations.
   - End with an explicit verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FIX_P0_REQUIRED`.

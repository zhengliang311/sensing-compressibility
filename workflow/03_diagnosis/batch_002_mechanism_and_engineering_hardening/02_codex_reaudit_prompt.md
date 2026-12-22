# Independent Read-Only Forensic Re-Audit — Round 2 Post-Fix (`batch_002_mechanism_and_engineering_hardening`)

**Language Directive**: Write your entire audit report and final reply strictly in **English**.

You are an **independent, adversarial read-only forensic auditor** verifying Fix Cycle 1 of Round 2 against the previous audit (`workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/02_codex_audit.md`).

## Verification Scope (Read-Only)
Audit ALL modified/created files in Round 2:
- `scripts/v2/materialize_dev_splits.py`
- `sensingcompress/v2/{__init__,data_loading,representation,placement,decoders,prior_forecast,transformer_d4}.py`
- `scripts/v2/run_round2_hardening.py`
- `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py`
- `data/v2_splits/manifest.json` and all `.npz` split files under `data/v2_splits/`
- `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/{round2_summary.md,round2_results.json,sealed_forecast_receipt.json,execution.json,*.csv}`

## Mandatory Re-Audit Checklist
1. **Verify P0-2 Closure (Training-Only Input-Support Guardrail & Capacity Capping)**:
   - Inspect `supported_inputs()` and its integration into `Decoder.predict()`, `placement.py`, and `run_round2_hardening.py`. Confirm unsupported training sites (`n_obs < 2` or `std <= 1e-12`) are excluded from deployable inputs and suppressed automatically at decode time without altering target evaluation populations, and confirm `effective_b` capacity capping is exact.
   - Verify the PeMS `obs100` primary guarded RMSE (`19.08 / 19.87 / 22.23`) and verify original unguarded (`38.74 / 78.24 / 183.38`) & suppression-only (`21.47 / 21.14 / 24.79`) controls remain honestly preserved in `pems_support_diagnostic.csv`.
2. **Verify P0-1 Closure (Prospective Cutoff-Only Cohort Materializer & Parity Proof)**:
   - Audit `epa_us_cutoff2021_prospective` in `materialize_dev_splits.py` and `data/v2_splits/epa_us_cutoff2021_prospective/`: confirm site selection (1,160 sites, >=20% coverage over 2018-2021) and physical k-NN Gaussian graph construction use **ZERO 2022-2024 data**, and verify `prospective_cutoff_parity.csv` and `round2_summary.md` honestly label historical vs prospective cohorts.
3. **Verify P1-1 & P1-2 Closure (Manifest & Stage C Tamper-Proof Receipt Checks)**:
   - Verify 100% of `.npz` files under `data/v2_splits/` (`18/18`) are listed in `manifest.json` with exact SHA-256 matches.
   - Verify Stage C checks SHA-256 digests of ALL fit/profile metadata files (`chosen_parameters.json`, L1 profile, audits, etc.) against `sealed_forecast_receipt.json` before exporting, and verify the negative tamper test in `test_v2_round2_hardening.py` genuinely catches metadata tampering.
4. **Verify P2 Closures & Protected Directories**:
   - Confirm single canonical standardization yields `0.0` max abs Laplacian difference on EPA, wording fixes are accurate, and ZERO files in `workflow/03_diagnosis/batch_001_vertical_pilot_probes/` or legacy dirs were touched.
5. **Full Raw Ledger & Pytest Cross-Check**:
   - Independently reconcile ALL `28` CSVs (`6,581` rows, `101,695` fields) against `round2_results.json`, `sealed_forecast_receipt.json`, `execution.json`, and `round2_summary.md` (`0` discrepancies, `0` NaN/Inf).
   - Run `$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest -v tests/test_v2_vertical_pilot.py tests/test_v2_round2_hardening.py -p no:cacheprovider` and report exact pass count (`83/83`).
6. **Final Verdict**:
   - List any remaining `P0`, `P1`, or `P2` items with `file:line` citations.
   - End with an explicit verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FIX_P0_REQUIRED`.

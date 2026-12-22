# Triage Decision — Round 3 / Phase 2A (`batch_003_phase2a_real_canaries_and_decoupled_cv`)

- **Audited Code Commit**: `0849d3c8` | **Pushed Review HEAD**: `7f393d9ced72`
- **Tier-L Audit (`02_codex_audit.md`)**: **`AUDIT_VERDICT: PASS_NO_P0`** (`P0 = 0`, `78/78` synthetic tests, `30/30` receipt digests, `11,058/11,058` Stage C fields, `175/175` table cells, `49/49` placement orders, `0` NaN/Inf, `0` cold-restart drift)
- **Tier-W Review (`03_web_diagnosis.md`)**: **`VERDICT: milestone_passed`** (`P0 = 0`, `P1 = 3`, `P2 = 3`, **`GO for Phase 2B acquisition and cutoff-only qualification`**; `Phase2A_release_probes.py` verified locally)

## Disposition of Remaining Tier-W Findings (All Closed Pre-2B in `batch_004`)

| ID | Finding | Disposition | Concrete Implementation Plan (`batch_004`) |
| :--- | :--- | :--- | :--- |
| **P1-01** | Inner-CV `P2_std` weights all varying columns instead of fold-specific `fit.support`; `fit_window` trusts mask without finite intersection; placement CV uses layout-dependent unretained loss. | **ACCEPT — Fix Pre-2B** | Pass fold-specific `fit.support` into `tune_decoupled_covariance`; intersect `mask & np.isfinite(Y)` in `fit_window` and `_service`; evaluate inner placement CV on common held/sentinel targets alongside unretained loss. |
| **P1-02** | Constant-site numerical fallback `sd=1.0` enters `P2_phys` physical target weighting (`sd**2`), breaking unit invariance (`MW` vs `kW` flips first pick!). | **ACCEPT — Fix Pre-2B** | Separate numerical standardization scale (`sd_norm`, floor `1.0` for constant/unsupported sites) from physical target variance (`target_var`, strictly `0.0` for constant/unsupported sites); add explicit MW-vs-kW unit-invariance synthetic test. |
| **P1-03** | Stale carry-forward + temporally concentrated bursts (99 zeros + 1 spike + 1,900 trailing NaNs) pass 5% coverage and inflate filled second moment from `1.0` to `94.1` in `ledoit_wolf(f.z)`. | **ACCEPT — Fix Pre-2B** | Add temporal-spread criterion to `supported_inputs()` (e.g., observations in `>= 3` of `5` chronological training blocks) AND gap-age cap (`max_gap_steps`) resetting stale carry-forward back to training mean in `causal_fill`/`fit_window` + re-centering `z` before covariance fit; add synthetic spike+1900-NaN regression test. |
| **P2-01..03** | Threshold-boundary density (27/30 feasible at min budget), P5 outage level vs degradation wording, achieved-width trapezoidal primary summary & no mixed-unit cross-panel RMSE mean. | **ACCEPT — Adopt in Phase 2B+** | Expand Q3 threshold grid around empirical achievable quantiles; distinguish absolute outage service from degradation; report achieved-width integrated RMSE per native unit without mixed-unit averaging. |

## Next Milestone Authorized (`batch_004_phase2b_pre2b_polish_and_real_power_hydrology`)
1. Close **P1-01, P1-02, P1-03** cleanly in `sensingcompress/v2/` via Codex `gpt-6.3-astra @ ultra` with full synthetic regression tests (`MW` vs `kW` unit invariance, spike+1,900-NaN carry-forward bound, fold-aligned `P2_std` support).
2. Acquire & qualify real operational **EU DSO Power Grids** (**UKPN** & **NGED**, strictly separate cohorts, verified signed `MW` vs `MVA`, parallel transformer-bank grouping before sentinel split, UKPN exception-reporting gap mask audit) and **Directed Hydrological River Networks** (**US USGS NWIS + NHDPlus** L0/L1 & **EU LamaH-CE** L0 with restored `-999`/6h-gap provenance, directed routing control, and raw + standardized + specific-discharge + `log1p/asinh` sensitivity) — executing ALL data processing & experiments strictly on remote servers via `scheduleurm` MCP.
3. Keep all locked final test windows and **NOAA GHCNh (E1)** 100% sealed until Phase 2D SHA-freeze.

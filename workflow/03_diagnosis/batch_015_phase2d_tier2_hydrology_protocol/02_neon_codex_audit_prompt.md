# Tier-L Independent Read-Only Forensic Audit — Round 15 (`batch_015_phase2d_tier2_hydrology_protocol`)

You are an **independent, adversarial, read-only forensic auditor** (`gpt-6.3-astra @ ultra`, `sandbox = read-only`).
Audit ALL ten new Round 15 files implementing `phase2d_tier2_hydrology_v1` line-by-line against:
- `workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/web_attachments/Round14_Tier1C_Review.md` (§4 — all 7 non-negotiable Tier 2 Hydrology requirements)
- `configs/phase2d_exposure_registry.json` (`REGISTRY_SHA256 = cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977`)
- `sensingcompress/v2/phase2d_adapter.py` (`STAGE3B_FREEZE_SHA256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`)
- Existing authorized DEV manifests (`batch_005.../lamah_qc/*`, `batch_005.../usgs_det/*`, `batch_008.../usgs_conus_L2_q_manifest.json`, `usgs_mississippi_L1_q_manifest.json`, `hubeau_L1_q_manifest.json`)

Reply strictly in **English**. Do NOT edit any files.

## Files to Audit Line-by-Line
1. `configs/phase2d_tier2_hydrology_spec.json`
2. `docs/phase2d_tier2_hydrology_preregistration_v1.md`
3. `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
4. `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
5. `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
6. `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
7. `scripts/v2/verify_phase2d_tier2_hydrology.py`
8. `scripts/v2/run_phase2d_tier2_hydrology_runner.py`
9. `tests/test_v2_phase2d_tier2_hydrology.py`
10. `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`

## Mandatory Forensic Audit Dimensions

### 1. Immutability & Sealed-Data Boundary
- Verify `0` diff bytes across ALL existing tracked code/config/doc/test files (especially `47bedea2` Australia E1, `745e96da` Stage 3B, `80c9343b` `phase2d_adapter.py`, `phase2d_registry.py`, `configs/phase2d_exposure_registry.json`, and `batch_001`–`batch_014`).
- Verify `configs/phase2d_tier2_hydrology_spec.json` has `"access": "sealed"`, `"release_id": "phase2d_tier2_hydrology_v1"`, and ZERO network/provider/Tier-2/Tier-3 data access anywhere in the 10 files.

### 2. All 7 Round 14 Tier-W Protocol Requirements (Check Every Edge Case!)
1. **Scope, Hierarchy & Deduplication**: USGS CONUS primary + HUC-05/Mississippi nested sensitivities (`usgs` single parent, transitive alias reconciliation, physical gauge-date scored at most once in combined diagnostics, ONLY CONUS in primary); Hub'Eau primary (`routed: false`, explicitly barred from directed mechanism confirmation); unequal lead times (`1` yr vs `8` yr) & Stage 3B familiarity disclosed; stopping rule committed.
2. **Conditional LamaH-CE Clearance & `degimpact` Exclusion**: Exact line-number verification of `audit_phase2b_lamah_ce.py` and `materialize_phase2b_canaries.py` in `lamah_ce_exposure_clearance_report.json` (verify whether the reported line numbers match the actual files verbatim!); check `assert_no_degimpact_anywhere` for bypasses; verify `lamah_ce_L0_q` never has a deciding vote and drops cleanly via `excluded_unresolved_exposure`.
3. **Input Contract**: Exact 731-day leap calendars (`2024-02-29`, `2016-02-29`), unit conversions (`0.028316846592`, `/1000.0`, `1.0`), `0.0` valid vs `<0`/`-999`/`-999999` missing, duplicate tie-breaking & QC sensitivity masks (`approved_clean_mask`, `bonne_clean_mask`, `qc_strict`), absence vs transfer-failure stop rules, separate input-pool & held-target availability.
4. **Level-1 Zero-Refit Estimands**: Immutable Stage 3B `80baa188` via untouched `FrozenStage3BAdapter`, 36 targets/panel = 72 primary, zero-anchor separation, canonical capacity-capped integer grid, both nulls (`null_const_frac`, `null_size_only_hazard_matched_reg`), exact `joint = event + conditional_budget` decomposition, equal-parent pass rule + strict `replicated_both_parents` flag.
5. **Directed-Network Mechanism Controls & Real-Scale Feasibility (CRITICAL!)**:
   - Inspect `_retention()`, `_operators()`, `_operator_scores()`, `_sparse_switch()`, `_freeze_lags()`, `_causal_scores()`, and `directed_mechanism_passed()` for **BOTH mathematical bugs AND real-scale feasibility on `usgs_conus_L2_q` (`N = 7,780`, `6,653` edges, `1,127` weak components!)**:
     - **Check Q1 zero-eigenspace collapse**: On `usgs_conus_L2_q`, `n_components = 1,127 > k = ceil(0.10 * 7780) = 778`! Does `_retention()` compare a 1-component restart Chung Laplacian (`downstream_directed`) against a 1,127-component undirected Laplacian (`matched_rewired`) where ALL `k = 778` modes sit inside the identical 1,127-dim zero eigenspace (making all 25 rewiring seeds identical and triggering 26 dense `7780×7780` full `eigh` solves)?!
     - **Check `_operator_scores()` runtime & RAM on `N = 7,780`**: Estimating memory and CPU wall time for 29 dense `7780×7780` covariance inversions + `29 × 3 × 2 × 4 = 696` D1 evaluations at up to `b = 2,100` across 731 daily masks! Is there a mathematically exact optimization or protocol trap here?
     - **Check `_freeze_lags()` & `_causal_scores()`**: Verify zero future downstream input (`t+1`), check whether `causal_ridge` compares directed controls or only runs once per cell (without contrasting `downstream_directed` vs `reversed_directed` inside `causal_ridge` — check if `upstream` vs `reversed` covers lag-1 directionality adequately!).
     - **Check `hydrologic_strata()`**: Verify mainstem top-5% SD, Q4/Q1 drainage area, flood `>= Q95`, low-flow `<= Q10`, non-`degimpact` regulation; check edge cases (ties, missing area, `NaN` in `y_held >= q95`, etc.).
     - **Check `PairedUncertainty` & `synchronized_block_draws()`**: Verify exact year stratification (`365`/`366` days), synchronization across `2023–2024` parents, exact support check `>= 366` days & `>= 90%` held sites, and spatial deletion formulas!
6. **G3 Operational Decision Accounting**: Verify complete action ledger export (`nominal_b`, `effective_b`, `escalated`, `non_escalated_declared`, `escalated_declared`, `total_declared`, `abstained`), 24 complete 30-day blocks (`13` + `11`) + `11`-day partial (`720/731` vs `11/731`) + `731`-day shift, absent denominators, infeasible comparators (`calibrated_lw`, `historical_d1_replay`), delete-one-origin stability, and `random` seed handling across rotations.
7. **Custody Namespace & Production Readiness (`phase2d_tier2_hydrology_custody.py` & `runner.py`)**:
   - Check cross-namespace rejection (`phase2d_e1_australia_v1` rejected), journal chain integrity, durable `score_start`, O_EXCL lock, `0o444`/`0o555` POSIX checks, `all_frozen_parents_present`, and whether `run_freeze_stage` / `run_eval_stage` have ANY mismatch with actual DEV `meta.npz` / `train.npz` formats from `batch_005` / `batch_008` (e.g., `lamah_ce_L0_q` redacted `meta.npz` verification, `usgs_conus_L2_q` `huc2` metadata, `fit.support.all()` assumption in `_freeze_panel`, `stage3b.json` archive verification, or `Tier2Dispatch.verify()` / `run_phase2d_tier2_hydrology_runner.py` CLI bugs!).

## Required Output Format
Classify every finding cleanly by severity:
- **P0 (Blocking mathematical, security, custody, leakage, or real-scale crash/unfeasibility defect)**
- **P1 (Important correctness, fidelity, or protocol-completeness gap that should be fixed before Tier-W submission)**
- **P2 (Minor reporting / hygiene / non-blocking polish)**

End with this exact machine-readable block:
```text
AUDIT_VERDICT: PASS_NO_P0 | FAIL_HAS_P0
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
OPEN_P2_COUNT: <int>
IMMUTABLE_FILES_UNTOUCHED: YES | NO
SEALED_DATA_BOUNDARY_INTACT: YES | NO
```

# Round 10 Neon Surgical Harness Prompt — Phase 2D Pre-Registration Hardening & Positive Exposure Registry (`R10-P1-01` & `R10-P1-02`)

You are implementing **Round 10 (`batch_010_phase2d_preregistration_and_exposure_registry`)** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**STRICT CONSTRAINTS (ZERO EXCEPTIONS)**:
1. Reply strictly in **English**.
2. **ZERO BYTES MODIFIED in ANY existing frozen Stage 3B/3C file**:
   - Do NOT edit ANY existing file in `sensingcompress/v2/` (especially `exposure_ledger.py`, `scaling_protocol.py`, `phase2a.py`, `phase2c_controls.py`, `placement.py`, `representation.py`, `transformer_d4.py`, `receipts.py`, `data_loading.py`, `decoders.py`, `prior_forecast.py`, `phase2b_metrics.py`).
   - Do NOT edit ANY existing file in `scripts/v2/` or `workflow/03_diagnosis/batch_001*..batch_009*`.
3. **ZERO Phase 2D Data Acquisition / Zero External Network Access**: Do NOT download any NOAA GHCNh inventory/data, do NOT open any real `val.npz`, and do NOT touch any locked future windows. All tests must be 100% synthetic offline unit tests.
4. **File Whitelist (ALL NEW FILES ONLY)**:
   - `configs/phase2d_exposure_registry.json`
   - `configs/phase2d_e1_australia_spec.json`
   - `docs/phase2d_e1_australia_preregistration_v1.md`
   - `sensingcompress/v2/phase2d_registry.py`
   - `sensingcompress/v2/phase2d_adapter.py`
   - `sensingcompress/v2/phase2d_e1_harness.py`
   - `scripts/v2/verify_phase2d_preregistration.py`
   - `tests/test_v2_phase2d_registry.py`
   - `tests/test_v2_phase2d_protocol.py`
   - `workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c_reporting_sidecar.json`

---

## Specification — Prerequisite A (`R10-P1-01`): Date-Specific Positive Phase 2D Exposure Registry + Stage 3C Sidecar

### 1. `configs/phase2d_exposure_registry.json` & `sensingcompress/v2/phase2d_registry.py`
Design a standalone, fail-closed, date-specific positive Phase 2D exposure registry that supersedes blanket window designations without modifying `exposure_ledger.py`:
- **Schema**: Every entry carries: `entry_id`, `provider`, `product_version`, `panel_id`, `parent_group`, `station_alias_namespace`, `quantity`, `unit`, `time_convention` (e.g. `UTC`, `local_standard`, `UK_Europe_London_to_UTC`), `inclusive_date_start`, `inclusive_date_end`, `exposure_role` (`STRICT_BLIND_SEALED`, `SEALED_ELIGIBLE`, `CONDITIONAL_SEALED`, `SEALED_AFTER_OVERLAP_AUDIT`, `V2_SEALED_WITH_LEGACY_V1_OVERLAP`, `DEV_EXPOSED`, `DEV_ONLY`), `approved_purpose` (`strict_confirmation`, `conditional_confirmation`, `robustness_only`, `dev_only_prohibited`), `dev_model_provenance` (clearly separated from `outcome_authorization`), `evidence_refs`, and `constraints` (e.g. `degimpact_prohibited: true`, `single_nested_parent_group: "usgs"`).
- **Mandatory Audited Entries (Exact Round 9 Tier-W + Forensic CSV Rulings)**:
  1. `noaa_ghcnh_australia_e1_2022_2024`: `STRICT_BLIND_SEALED`, `strict_confirmation`, `2022-01-01..2024-12-31` (train `2018-01-01..2021-12-31` in `dev_model_provenance`, Australia mainland + Tasmania polygon, `SLP` / `air_temperature` / `sustained_wind_speed`, `UTC` 3-hourly).
  2. `usgs_conus_L2_q_2023_2024` (primary) + `usgs_huc05_L0_q_2023_2024` & `usgs_mississippi_L1_q_2023_2024` (nested sensitivities): `SEALED_ELIGIBLE`, `strict_confirmation`, `2023-01-01..2024-12-31`, `parent_group="usgs"` (explicit rule: treat as ONE nested parent; score each gauge-date at most once in any combined estimand, or use CONUS primary with HUC-05/Mississippi as nested sensitivities).
  3. `hubeau_L1_q_2023_2024`: `SEALED_ELIGIBLE`, `strict_confirmation`, `2023-01-01..2024-12-31`, `m3/s` (explicit `/1000.0` from `L/s`), distinct from routed USGS.
  4. `lamah_ce_L0_q_2016_2017`: `CONDITIONAL_SEALED`, `conditional_confirmation`, `2016-01-01..2017-12-31`, `degimpact_prohibited: true` across eligibility, features, tuning, and inference.
  5. `webtris_uk_2024_04_01_to_2024_06_30`: `SEALED_AFTER_OVERLAP_AUDIT`, `strict_confirmation`, finite pinned window `2024-04-01..2024-06-30` (strictly post-v1 `2024-03-24`, explicit UK BST->UTC clock-change handling); `webtris_uk_2024_03_04_to_2024_03_24`: `V2_SEALED_WITH_LEGACY_V1_OVERLAP`, `robustness_only`.
  6. `pems_d4_2026_05_11_to_2026_05_31`: `SEALED_AFTER_OVERLAP_AUDIT`, `strict_confirmation`, `2026-05-11..2026-05-31`; `pems_d4_2026_05_04_to_2026_05_10`: `V2_SEALED_WITH_LEGACY_V1_OVERLAP`, `robustness_only` (quarantined: overlaps legacy v1 week-4 test in `configs/submission_systems_18scale_20260828.csv` `20260413_20260510`).
  7. `epa_us_2023_2024`: **`V2_SEALED_WITH_LEGACY_V1_OVERLAP`**, `robustness_only`, `2023-01-01..2024-12-31` (explicit forensic evidence: `figures/revision/stage2_fullscale_split/epa_us_multiyear_year_holdout.csv` evaluated `test_years=2023-2024`, `stage2_masked_st_transformer_epa_hourly_dim8.csv` evaluated `2018-2024` `test_frac=0.30`, and Round 2 audit documented 689-site full-period eligibility screening); `epa_us_2022`: `DEV_EXPOSED`, `dev_only_prohibited`.
  8. `eea_europe_2023_2024`: `V2_SEALED_WITH_LEGACY_V1_OVERLAP`, `robustness_only` (`stage2_masked_st_transformer_eea_hourly_dim8.csv`, `val=2023, test=2024`).
  9. `tamu_and_simbench_q4_2016`: `V2_SEALED_WITH_LEGACY_V1_OVERLAP`, `robustness_only` (`2016-10-01..2016-12-31`, legacy `test_frac=0.30`).
  10. `feederbw_2024_11_to_2025_03`: `DEV_ONLY`, `dev_only_prohibited` (permanently excluded from blind confirmation; no post-hoc clean subset).
- **Mandatory Registry Enforcement Functions in `phase2d_registry.py`**:
  - `load_registry(path)` + `registry_sha256(registry)` (canonical JSON SHA-256).
  - `authorize_phase2d_request(registry, request, *, allow_conditional=frozenset(), require_source_sha256=True)`:
    - Fail-closed (`ValueError`) on unknown provider/panel/quantity/version, missing/empty `source_sha256` when required, duplicate station IDs, invalid/inverted date intervals, calendar extension beyond registered `inclusive_date_end`, or mixed-date files whose `(min_ts, max_ts)` spans any quarantined/non-eligible date (checking BOTH local timestamps AND UTC-converted timestamps for UTC-rollover spillover!).
    - Strictest overlapping status wins across ALL matching registry entries (including overlapping physical aliases) using strict precedence: `DEV_ONLY < DEV_EXPOSED < UNREGISTERED < V2_SEALED_WITH_LEGACY_V1_OVERLAP < CONDITIONAL_SEALED < SEALED_AFTER_OVERLAP_AUDIT < SEALED_ELIGIBLE < STRICT_BLIND_SEALED`.
    - For `strict_confirmation` requests: permit ONLY `STRICT_BLIND_SEALED`, `SEALED_ELIGIBLE`, `SEALED_AFTER_OVERLAP_AUDIT` (only when `overlap_audit_sha256` is provided), or `CONDITIONAL_SEALED` (only if explicitly in `allow_conditional` AND `degimpact_excluded=True`). Reject `V2_SEALED_WITH_LEGACY_V1_OVERLAP`, `DEV_EXPOSED`, `DEV_ONLY`, `UNREGISTERED`.
    - Enforce `dev_model_provenance` separation (cannot reuse an outcome-authorized window as training provenance or vice versa).
  - `validate_release_namespace(release_manifest)`: enforces a single preregistered `release_id` across all `scheduleurm` hosts, strict separation of `train` vs `eval` process roles, immutable attempt ledger retaining failed attempts, and pre-score attestation checks.

### 2. Machine-Readable Stage 3C Reporting Sidecar (`workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c_reporting_sidecar.json`)
Create a compact, verified sidecar closing Round 9 Tier-W `P2-01..P2-04` WITHOUT touching a single byte of `batch_009`:
- Compute directly from `batch_009.../results/stage3c_primary_5l2_scored_report.json`, `stage3c_path1_path2_analysis.json`, `stage3c_retro_epa_scored_report.json`, `stage3c_q3_and_tamu_audit.json`, `stage3c_usgs_conus_service_divergence_decomposition.json`, `stage3c2_option_a_d4_compact_summary.json`, and `stage3c2_option_a_d4_per_fit_provenance.json`.
- Explicitly supersede `strict_zero_v1_2_real` -> `eea_usgs_mixed_history`, report `usgs_conus_L2_q` as sole `strict_zero_v1_v2_novel` real L2 panel, separate `log_loss_wins_vs_all6_nulls`, `brier_wins_vs_all6_nulls`, and `joint_wins_vs_all6_nulls` for every stratum/panel/LOPO, record the exact additive decomposition `0.763021 = 0.249697 + (82/180)*1.126809` alongside parent-macro conditional mean `1.157316`, record USGS physical (`1.3196` vs `1.3140` `const_frac`) and all 4 USGS losses, record exact USGS drainage-area Q4 gain `98.33%–99.20%` and `layer_weights=[0,0,1,0,0]` (`screened_nonlinear_mi`), record Q3 Option B caveats (`+6` all from USGS, `1/8` USGS boundary, horizon mismatch, `max_delete_one_ff=5`, risk-coverage tradeoff vs `pooled_legacy`), and record `D4_signed_readout` exact head mechanism (`+0.25` centered affine row added to graph-biased softmax, retaining bias & configured output clipping; `17/21` novel LamaH & `27/27` novel PeMS paired wins over `D4_full`).

---

## Specification — Prerequisite B (`R10-P1-02`): Executable Level-2 E1 Australia Protocol + `<= 1e-10` Prediction-Only Frozen Stage 3B Adapter

### 3. `sensingcompress/v2/phase2d_adapter.py` (Prediction-Only Frozen Stage 3B Adapter)
- Inspect `sensingcompress/v2/scaling_protocol.py` (`_model_record`, `_ScalingModel._design`, `_IntervalModel._log_probabilities`, `DiscreteFirstHitHazardModel._interval`, `CensoredAFTScalingModel._interval`, `_summaries`, `_verify_freeze_digest`).
- Build `FrozenStage3BAdapter.from_frozen_suite(payload, *, expected_freeze_sha256="80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde")`:
  - Verifies `freeze_sha256` (both top-level and every slice!) using canonical SHA-256 identical to `scaling_protocol.py`.
  - Extracts ONLY serialized model records (`models` dict per `(metric, placement, eps_ratio)` slice).
  - **Explicitly disables ALL fitting entry points**: `fit`, `fit_models`, `refit` raise `RuntimeError("FrozenStage3BAdapter is strictly prediction-only; fitting is disabled.")`.
  - Implements exact forward log-probability evaluation matching `DiscreteFirstHitHazardModel` (proportional-odds interval hazard, using `size_field`, `mean`, `scale`, `groups`, `intercept`, `beta`, `sigma`, `risk_budgets`, `supported_count_range`) and `CensoredAFTScalingModel` (log-normal interval survival with `fixed_size_slope` support!) for ALL 10 serialized model names (`path_a`, `path_a_common_size_prior`, `path_b`, `path_b_capacity_size`, `null_const_frac`, `null_const_count`, `null_size_only`, `null_size_only_hazard`, `null_size_only_hazard_matched_reg`, `null_size_only_common_size_prior`).
  - Implements `discrete_central_interval(log_probabilities, effective_budgets, alpha=0.10)` returning the exact central 90% first-hit interval (`5th` and `95th` percentiles of the discrete distribution with the right-censored `no_hit` category ordered last, preserving the open tail when the 95th percentile falls in `no_hit`).
  - Implements `verify_frozen_suite_parity(frozen_suite_payload, *, expected_freeze_sha256=None, tol=1e-10)` asserting:
    - Exact target identity & `effective_budgets` equality across all `180` targets × `10` models (`1,800` model-target pairs).
    - Identical finite/nonfinite masks.
    - Max absolute error `<= tol` (`1e-10`) across ALL `log_probabilities` (including final right-censored tail log-mass!), `probabilities`, `no_hit_probability`, `achievability`, and `expected_log_budget`!
  - Implements `predict_level1_transfer(target_descriptor_rows, *, provenance_tag="level1_train_informed_transfer")` that strips/rejects any outcome fields (`_is_outcome`), freezes canonical SHA-256 predictions, and attaches central 90% intervals and `unseen_hazard_steps` without ever touching any test outcomes.

### 4. `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md` & `sensingcompress/v2/phase2d_e1_harness.py`
Implement the complete executable Level-2 pre-registration for **E1: NOAA GHCNh Australia** (zero real data access!):
- **Pinned Geography (`Australia Mainland + Tasmania`)**:
  - Pin exact closed polygon vertices (mainland Australia polygon + Tasmania polygon, excluding Lord Howe Island, Norfolk Island, Christmas/Cocos Islands, Macquarie Island, Heard/McDonald Islands, and offshore/mobile buoys/ships; also reject non-`AU` country codes or offshore/mobile station flags).
  - Prohibit switching geography to East Asia if support `< 300`.
- **Pinned Product & Parsing Rules (`NOAA GHCNh`, `2018-01-01T00:00:00Z .. 2021-12-31T21:00:00Z` train -> `2022-01-01T00:00:00Z .. 2024-12-31T21:00:00Z` test)**:
  - Variables: `sea_level_pressure` (`hPa`, `nonnegative=True`), `air_temperature` (`degC`, `nonnegative=False`), `sustained_wind_speed` (`m/s`, `nonnegative=True`).
  - Explicitly reject substitutions: never substitute `station_level_pressure` for `sea_level_pressure`, never substitute `wind_gust` for `sustained_wind_speed`, never coerce missing wind to `0.0`, handle calm-wind explicit zero (`0.0` with valid QC flag) separately from missing (`NaN` / `99999`), never apply any full-period (`2018-2024`) completeness filter!
  - Cadence: 3-hourly UTC synoptic ticks (`00:00, 03:00, ..., 21:00 UTC`), selecting a single deterministic report at or before the tick (`0 <= tick - report_time <= 30 min`), zero carry-forward across ticks, deterministic fixed `source_priority` / `report_type_priority` independent of measured values, strict QC flag whitelist (`passed`/`suspect-excluded`), duplicate station/timestamp deduplication & physical-relocation aliasing rule.
- **Strict Training-Only Eligibility & Deterministic Infeasibility**:
  - Require all 3 variables jointly valid at `>= 80%` of scheduled 2018–2021 ticks overall AND `>= 70%` in EACH individual training year (`2018, 2019, 2020, 2021`), positive training variance in all 3 variables, and unique physical-site group.
  - Minimum cohort support = **`300` common stations**. If `< 300`, emit deterministic infeasibility receipt (`status="infeasible_insufficient_common_sites"`, `eligible_count < 300`) and STOP (no fallback region, no threshold relaxation).
  - Main analysis uses ALL eligible common sites; deterministic spatially balanced nested subsamples of `300`, `1,000`, `3,000` (only when available) are predeclared solely as descriptive density checks.
- **Level-2 Pure Directional Predictions (Frozen Before Data Access)**:
  - `d_eff_std(wind) > d_eff_std(sea_level_pressure)` and `d_eff_std(wind) > d_eff_std(air_temperature)` on identical stations & common mask.
  - Lower fixed-geometry reconstruction skill (higher normalized RMSE) for `wind` than each of `sea_level_pressure` and `air_temperature`.
  - Higher physical-graph coupling excess (matched physical-graph retention minus spatially constrained rewired retention) for `sea_level_pressure` and `air_temperature` than `wind`.
  - Any reversed pair counts as an explicit failed directional prediction!
- **Executable G1–G4 Gates & Primary Level-1 External Scaling Endpoint**:
  - Implement exact functions `evaluate_g1_representation`, `evaluate_g2_placement`, `evaluate_g3_decision_sufficiency`, `evaluate_g4_resilience`, `evaluate_level1_scaling_transfer`, and `stratified_block_bootstrap` matching EVERY Tier-W default threshold in `batch_009.../web_attachments/Round9_TierW_Review.md` Section 4:
    - **G1**: `K = ceil(0.10 * n_supported)`, `>= +0.02` mean future retention gain over inner-selected strongest single layer, positive in `>= 2` variables; single-layer selection or tie yields `0` fusion credit; report PCA & rewired references regardless of sign.
    - **G2**: Fixed D1 & matched targets, RMSE divided by own training service scale averaged equally over `5, 10, 20, 30, 50, 70%` candidate capacity; `>= 5%` lower aggregate loss than strongest eligible comparator (`MI`, `LW-only P2`, `legacy_qr`, 100 seeded random orders, `spatial_coverage`) on each service, improvement on `>= 2` variables per service, no variable degraded `> 5%`.
    - **G3**: `option_b_regime_envelope` + `mask_averaged_mismatched_risk`, 12 physical threshold ratios, 6 disjoint 30-day training calibration blocks ending at 2021-12-31 + fixed non-overlapping 30-day evaluation blocks starting 2022-01-01 (no updating from test observations; final partial block descriptive; 3-year aggregate separate shift stress test); per-variable `FF/decl <= 5%`, `FA/ach <= 20%`, `>= 20` decl & `>= 20` ach, `>= 25%` boundary coverage when boundary queries exist, `>= +0.02` incremental successful-service coverage over calibrated LW and historical D1 replay at matched risk ceiling; delete-one-origin FF `<= 5%`; zero declarations -> `undefined` risk (never `0.0`).
    - **G4**: At equal `20%` capacity, training-selected positive-redundancy P4 vs P2 on identical targets/decoder/masks; normal-service normalized RMSE penalty `<= 0.01`, mixed outage normalized RMSE reduction `>= 0.02` (equal weight over random/leverage/geographic × 10/20/30% severities, 7-day contiguous persistent outages, 100 paired held-out scenario seeds, physical-space footprints independent of installed sensors); no hazard family degraded `> 0.01`; zero redundancy or identical layout fails automatically.
    - **Level-1 External Scaling Transfer**: `path_a` across 2 services × 3 placements × `0.25/0.50` × 3 rotations × 3 variables, averaged within variable then equally across variables; requires lower first-hit log loss than BOTH `null_const_frac` and `null_size_only_hazard_matched_reg`, no worse Brier than either, log-loss improvement on `>= 2` variables, all 3 variables evaluable (`>= 2` scored rotations/cell, `>= 90%` resolved held stations with `>= 50%` valid eval ticks for adequacy check).

### 5. `scripts/v2/verify_phase2d_preregistration.py` & Comprehensive Tests
- Build `scripts/v2/verify_phase2d_preregistration.py` with subcommands:
  - `check-registry`: validates `configs/phase2d_exposure_registry.json`, computes canonical SHA-256, verifies negative/quarantined rejections.
  - `verify-adapter --frozen-suite-json <path> --expected-freeze-sha256 <sha> --out-json <receipt>`: runs `verify_frozen_suite_parity(..., tol=1e-10)` with ZERO `val.npz` reads (install `sys.addaudithook` blocking any `.npz` read!) and writes a compact verification receipt.
  - `check-e1-spec`: validates `configs/phase2d_e1_australia_spec.json` + `docs/phase2d_e1_australia_preregistration_v1.md` digests and runs synthetic E1 dry-run.
- Build `tests/test_v2_phase2d_registry.py` and `tests/test_v2_phase2d_protocol.py` testing EVERY requirement above (including synthetic `<= 1e-10` parity against a real `export_frozen_predictions_suite` output, future-sentinel invariance where arbitrary hidden future sentinels cannot alter selection/forecasts/orders/thresholds, malformed GHCNh rows, UTC rollover, mixed-date rejection, `< 300` infeasibility, disabled `fit()`, G1–G4 pass/fail boundary tests, and Stage 3C reporting sidecar consistency).

---

## Mandatory Verification Before Finishing
Run locally using single-threaded BLAS + PyArrow PYTHONPATH:
```powershell
$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"
$env:PYTHONDONTWRITEBYTECODE="1"; $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
$env:OMP_NUM_THREADS="1"; $env:OPENBLAS_NUM_THREADS="1"; $env:MKL_NUM_THREADS="1"
pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py
git diff --stat 745e96da..HEAD -- sensingcompress/v2/data_loading.py sensingcompress/v2/decoders.py sensingcompress/v2/exposure_ledger.py sensingcompress/v2/phase2a.py sensingcompress/v2/phase2b_metrics.py sensingcompress/v2/phase2c_controls.py sensingcompress/v2/placement.py sensingcompress/v2/prior_forecast.py sensingcompress/v2/receipts.py sensingcompress/v2/representation.py sensingcompress/v2/scaling_protocol.py sensingcompress/v2/transformer_d4.py scripts/v2/run_stage3b_blind_freeze.py scripts/v2/run_phase2c_prescale_diagnostics.py scripts/v2/build_stage3b_roster_and_crosswalk.py scripts/v2/export_stage3b_descriptors.py
```
Return a concise English implementation report listing all created files, canonical SHA-256 digests, test counts, and confirmation that 0 bytes of frozen Stage 3B code changed.

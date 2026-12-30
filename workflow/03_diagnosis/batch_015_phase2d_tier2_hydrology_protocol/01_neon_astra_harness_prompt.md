# Neon Surgical Harness Contract — Round 15 (`batch_015_phase2d_tier2_hydrology_protocol`)

## Objective
Design, preregister, implement, and synthetically verify the complete isolated **Phase 2D Tier 2 Locked Hydrology Confirmation Protocol (`phase2d_tier2_hydrology_v1`)** satisfying **ALL SEVEN** non-negotiable requirements from Round 14 Tier-W review (`workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/web_attachments/Round14_Tier1C_Review.md` §4).

Reply in **English**.

---

## HARD INVARIANTS (ZERO EXCEPTIONS)

1. **ZERO DIFF ON ALL EXISTING / FROZEN FILES**:
   - You MUST NOT modify ANY existing file in this repository!
   - In particular, **0 diff bytes** in:
     - `configs/phase2d_exposure_registry.json` (`REGISTRY_SHA256 = cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977`)
     - `sensingcompress/v2/phase2d_adapter.py` (`STAGE3B_FREEZE_SHA256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`)
     - `sensingcompress/v2/phase2d_registry.py`
     - ALL Australia E1 files (`configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `sensingcompress/v2/phase2d_e1_*.py`, `sensingcompress/v2/phase2d_runner.py`, `scripts/v2/run_phase2d_e1_runner.py`, `scripts/v2/verify_phase2d_preregistration.py`, `tests/test_v2_phase2d_*.py`)
     - ALL frozen Stage 3B scientific files (`745e96da`) and ALL `workflow/03_diagnosis/batch_001`–`batch_014` files.
2. **STRICT SEALED-DATA BOUNDARY (ZERO TIER 2 / TIER 3 ACCESS)**:
   - NEVER make network requests, NEVER query USGS/Hub'Eau/Zenodo/WebTRIS/PeMS APIs, NEVER list/download/mount/read/score any locked Tier 2 (`2023–2024` or `2016–2017`) or Tier 3 (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) confirmation data.
   - `configs/phase2d_tier2_hydrology_spec.json` MUST set `"access": "sealed"` and `"release_id": "phase2d_tier2_hydrology_v1"`.
   - Round 15 operates EXCLUSIVELY on existing repo source files, existing authorized DEV receipts (`batch_005`, `batch_008`), and synthetic offline fixtures.
3. **EXACT 10-FILE CREATION WHITELIST (Create ONLY These Files)**:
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

---

## EXACT TECHNICAL SPECIFICATION (ALL 7 ROUND 14 REQUIREMENTS)

Read the following existing repo files first so every constant, hash, unit, and pattern matches the codebase verbatim:
- `configs/phase2d_exposure_registry.json`
- `sensingcompress/v2/phase2d_registry.py`
- `sensingcompress/v2/phase2d_adapter.py`
- `sensingcompress/v2/phase2d_e1_harness.py` (especially `distance_constrained_rewire`, `component_degree_nonspatial_rewire`, `freeze_g3_policies`, `evaluate_g3_decision_sufficiency`, `evaluate_level1_scaling_transfer`)
- `sensingcompress/v2/phase2d_runner.py` (custody / authority / grant / attestation / POSIX isolation / journal architecture)
- `sensingcompress/v2/phase2c_controls.py` (directed operators, `_sufficiency`, `canonical_budget_grid`, `variance_concentration`)
- `scripts/v2/audit_phase2b_lamah_ce.py` (line 99 calendar-line end-date streaming without discharge decoding)
- `scripts/v2/materialize_phase2b_canaries.py` (`_lamah_days` stopping at `2015-12-31`, `usgs_huc05_L0_q`, `lamah_ce_L0_q`)
- `scripts/v2/acquire_stage3a_hydrology.py` (`usgs_conus_L2_q`, `usgs_mississippi_L1_q`, `hubeau_L1_q` unit/QC/duplicate rules)
- `scripts/v2/verify_phase2d_preregistration.py`
- `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/usgs_conus_L2_q_manifest.json`, `usgs_mississippi_L1_q_manifest.json`, `hubeau_L1_q_manifest.json`
- `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/results/lamah_qc/lamah_qc_audit.json`, `manifest_phase2c_lamah_qc.json`, `usgs_det/manifest_phase2c_usgs_det.json`
- `workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/web_attachments/Round14_Tier1C_Review.md` (§4)

### Requirement 1 — Scope, Hierarchy, Parent Accounting, Unequal Lead Times & Stopping Rule
- Pin `REGISTRY_SHA256 = "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977"` and `STAGE3B_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"`.
- Register all 5 hydrology entries from `configs/phase2d_exposure_registry.json` with exact roles:
  - **Primary Parents (equal-parent primary confirmation table, 2 parents = 72 targets)**:
    1. `usgs_conus_L2_q_2023_2024`: `parent_group = "usgs"`, `panel_id = "usgs_conus_L2_q"`, `analysis_role = "primary"`, `routed = true`, `dev_train = ["2018-01-01", "2021-12-31"]`, `dev_val = ["2022-01-01", "2022-12-31"]`, `eval = ["2023-01-01", "2024-12-31"]` (`731` days), `lead_gap_years_from_train_end = 1`, `stage3b_familiarity = "stage3c_l2_target_with_nested_l0l1_in_stage3b_train"`.
    2. `hubeau_L1_q_2023_2024`: `parent_group = "hubeau"`, `panel_id = "hubeau_L1_q"`, `analysis_role = "primary"`, **`routed = false`**, `dev_train = ["2012-01-01", "2014-12-31"]`, `dev_val = ["2015-01-01", "2015-12-31"]`, `eval = ["2023-01-01", "2024-12-31"]` (`731` days), `lead_gap_years_from_train_end = 8`, `stage3b_familiarity = "stage3b_l1_train_panel_long_lead_temporal_transfer"`. Explicitly separate discharge transfer from directed mechanism confirmation (`hubeau_L1_q` CANNOT confirm or refute a directed-edge mechanism!).
  - **Nested US Sensitivities (same parent `"usgs"`, NEVER pooled into primary combined estimand)**:
    3. `usgs_huc05_L0_q_2023_2024`: `parent_group = "usgs"`, `analysis_role = "nested_sensitivity"`, `routed = true`, `eval = ["2023-01-01", "2024-12-31"]`, `stage3b_familiarity = "stage3b_l0_train_panel"`.
    4. `usgs_mississippi_L1_q_2023_2024`: `parent_group = "usgs"`, `analysis_role = "nested_sensitivity"`, `routed = true`, `eval = ["2023-01-01", "2024-12-31"]`, `stage3b_familiarity = "stage3b_l1_train_panel"`.
  - **Conditional EU Directed Sensitivity (separate, non-deciding-vote)**:
    5. `lamah_ce_L0_q_2016_2017`: `parent_group = "lamah"`, `panel_id = "lamah_ce_L0_q"`, `analysis_role = "conditional_secondary"`, `exposure_role = "CONDITIONAL_SEALED"`, `routed = true`, `dev_train = ["2011-01-01", "2014-12-31"]`, `dev_val = ["2015-01-01", "2015-12-31"]`, `eval = ["2016-01-01", "2017-12-31"]` (`731` days), `lead_gap_years_from_train_end = 1`, `stage3b_familiarity = "stage3b_l0_train_panel"`.
- Implement **transitive alias reconciliation & physical gauge-date deduplication** (`reconcile_usgs_nested_gauge_dates`) normalizing `usgs::`/`USGS-` IDs + optional explicit alias pairs via union-find, enforcing that each physical `(usgs_gauge, date)` contributes **at most once** to any combined estimate and outputting exact nested overlap diagnostics.
- Document and encode the **pre-committed stopping rule** in BOTH `configs/phase2d_tier2_hydrology_spec.json` and `docs/phase2d_tier2_hydrology_preregistration_v1.md`: after a valid custodian-verified Tier 2 Hydrology readout (regardless of sign), proceed directly to manuscript writing (`paper-writing-relay`) — NO post-hoc rescue escalation to Tier 3 Traffic (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11` remain deferred & sealed).

### Requirement 2 — Conditional `lamah_ce_L0_q_2016_2017` Exposure Clearance & `degimpact` Guard
- Implement `audit_lamah_ce_clearance(repo_root)` in `phase2d_tier2_hydrology_spec.py` (invoked by `verify_phase2d_tier2_hydrology.py check-lamah-clearance`):
  - Read-only static/code & authorized-receipt inspection ONLY (ZERO reading of locked `2016–2017` archive data!):
    - Inspect `scripts/v2/audit_phase2b_lamah_ce.py` (record SHA-256 and exact line numbers of `_read_daily` post-cutoff block where `day > cutoff` reads only the trailing line's 3 calendar integers `(YYYY, MM, DD)` without decoding `qobs` or computing any post-cutoff discharge/missingness statistics).
    - Inspect `scripts/v2/materialize_phase2b_canaries.py` (record SHA-256 and exact line numbers of `_lamah_days` stopping strictly on `when == end` = `2015-12-31`, and note where dev `meta.npz` stored passive `degimpact`).
    - Inspect `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/results/lamah_qc/lamah_qc_audit.json` (verify `230/230` dated gap members have `post_cutoff_payload_parsed == False`, `val_end == "2015-12-31"`, `raw_gauges == 882`, `kept_gauges == 874`).
  - Document the distinction clearly: calendar end-date metadata was read via line-prefix streaming (`audit_phase2b_lamah_ce.py`), whereas **zero `2016–2017` discharge values, missingness counts, or QC flags were ever decoded**. State honestly that final clearance for `lamah_ce_L0_q_2016_2017` rests with Tier-W review; if Tier-W flags unresolved exposure, the protocol automatically drops `lamah_ce_L0_q_2016_2017` (`status = "excluded_unresolved_exposure"`) without affecting primary `usgs_conus_L2_q` + `hubeau_L1_q`.
- Implement **structural `degimpact` prohibition guard** (`assert_no_degimpact_anywhere(payload)`): recursively scans dict keys & string fields across eligibility, features, tuning, inference, and staged metadata, raising `ValueError("degimpact prohibited")` if `degimpact` appears anywhere!
- Precommit `lamah_ce_L0_q_aspub` as primary conditional QC variant + `lamah_ce_L0_q_qc_strict` (excluding `qceq`/`qcol`) as paired QC sensitivity, with `B_basins_intermediate_all/1_attributes/Gauge_hierarchy.csv` `NEXTDOWNID` contracted DAG topology eligibility and explicit non-deciding-vote enforcement (`lamah_ce_L0_q` never enters primary `equal_parent` Level-1 pass/fail!).

### Requirement 3 — Exact Input Contract, Calendars, Units, Missingness, Strata & Stop Thresholds
- Exact provider calendar dates (inclusive, leap days preserved):
  - `2023-01-01..2024-12-31` = `731` days (includes `2024-02-29`).
  - `2016-01-01..2017-12-31` = `731` days (includes `2016-02-29`).
  - Reject any record outside the exact inclusive window or with malformed date.
- Exact unit conversions & validation (`normalize_hydrology_observations`):
  - **USGS (`USGS_00060_daily_v1`, param `00060`, stat `00003`)**: accept ONLY `ft^3/s` (aliases `ft3/s`, `cfs`), convert via `* 0.028316846592` -> `m^3/s`; reject any other unit. Negative / `-999999` / nonfinite -> `NaN`; exact `0.0` -> retained as valid `0.0`. Duplicate site-days resolved by exact Phase 2B/2C tier (`Approved` clean without `ICE`/`E`/`ESTIMATED`/`BACKWATER` = tier 2 > `Approved` = tier 1 > `Provisional` = tier 0; median within highest tier). Return BOTH operational all-valid mask AND `approved_clean_mask` (`Approved` excluding `ICE`/`E`/`ESTIMATED`) sensitivity!
  - **Hub'Eau (`HubEau_QmJ_v1`, `QmnJ`)**: accept ONLY `L/s` (`l/s`, `ls-1`), convert via `/ 1000.0` -> `m^3/s`; reject any other unit. Negative / nonfinite -> `NaN`; exact `0.0` -> retained as valid `0.0`. Track `qualification_obs_elab` counts and return BOTH operational all-valid mask AND `bonne_clean_mask` (`qualification_obs_elab == "Bonne"`) sensitivity!
  - **LamaH-CE (`LamaH_CE_Zenodo_5153305`, `qobs`)**: accept ONLY `m^3/s`, factor `1.0`. `-999` and `< 0` / nonfinite -> `NaN`; exact `0.0` -> retained as valid `0.0`. Return BOTH `aspub` operational mask AND `qc_strict` mask (excluding `qceq`/`qcol` flagged days) sensitivity!
- Strict roster, scale, mask, and absence taxonomy:
  - Keep station rosters, training `(mu, sd, support)`, graphs, rotations, orders, and scales 100% FIXED from authorized DEV training (zero re-selection on eval!).
  - Explicitly distinguish `genuine_site_absence` (discontinued/HTTP 404/empty series -> retained in denominators as all-`NaN`, zero substitutions) vs `transfer_failure` (HTTP 5xx/timeout/checksum error -> HARD STOP!) vs `insufficient_support` (per-site `< 366/731` valid days [<50%], rotation `< 90%` held sites resolved, or `< 2/3` rotations adequate).
  - Report **input-pool availability** and **held-target availability** separately (overall, by calendar year, and by 30-day block), retaining all missing sites in denominators!
  - Hard abort if `transfer_failure_count > 0` or if `genuine_absence_fraction > 0.20` (frozen pre-eval stop threshold).

### Requirement 4 — Level-1 Zero-Refit Scaling Transfer Estimands
- Bind strictly to immutable `STAGE3B_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"` via **untouched** `sensingcompress.v2.phase2d_adapter.FrozenStage3BAdapter` (prediction-only!).
- **`36` targets per panel** (`2` services `["physical", "equal_site_standardized"]` × `3` placements `["P2_phys", "P2_std", "MI"]` × `2` tolerances `[0.25, 0.50]` × `3` rotations `[0, 1, 2]`):
  - **Primary equal-parent table (`72` targets)**: `usgs_conus_L2_q` (`36`) + `hubeau_L1_q` (`36`), averaged equally across the 2 primary parents!
  - Nested US sensitivities (`usgs_huc05_L0_q`, `usgs_mississippi_L1_q`, `36` each) and conditional (`lamah_ce_L0_q`, `36` if cleared) scored identically and reported in separate tables (NEVER pooled into primary `equal_parent`!).
- Exact scoring mechanics:
  - Canonical capacity-capped integer budget grid (`canonical_budget_grid(C)` capped at `floor(0.70 * C)`), separate `b = 0` zero anchor tested first (zero-budget hits kept in nominal counts, excluded from positive-grid conditional scoring), first crossing `min {b : error(b) <= eps_abs}` without smoothing, right-censored `no_hit` mass, central 90% discrete intervals, `unseen_hazard_steps`, and descriptive `level2_prior`.
  - Compare `path_a` vs BOTH original nulls: `null_const_frac` and `null_size_only_hazard_matched_reg`.
  - **Primary `passed`**: equal-parent mean `path_a` log loss strictly `<` EACH null AND equal-parent mean `path_a` Brier `<=` EACH null (within `1e-12` tolerance), with adequacy passed on BOTH primary parents!
  - **`replicated_both_parents`**: `True` ONLY if `path_a` beats BOTH nulls (log loss `<` AND Brier `<=`) in **`usgs_conus_L2_q` individually AND in `hubeau_L1_q` individually**!
  - **Mandatory Exact Event + Conditional-Budget Decomposition**: For every parent, every service (`physical` & `equal_site_standardized` reported side-by-side!), and equal-parent macro, compute `joint_log_loss`, `event_log_loss = mean(-log(p if hit else 1-p))`, and `conditional_budget_contribution = joint_log_loss - event_log_loss`, plus `path_a - null` delta decomposition for both nulls!

### Requirement 5 — Directed-Network Mechanism Controls (Verified Routed Panels ONLY!)
- Enforce hard routing gate: on any panel with `routed == False` (including `hubeau_L1_q`), return `{"status": "unavailable_no_routing", "routed": False, "directed_controls_eligible": False}` and NEVER fabricate a geodesic proxy!
- On verified routed DAG panels (`usgs_conus_L2_q` primary routed, `usgs_mississippi_L1_q`/`usgs_huc05_L0_q` nested, conditional `lamah_ce_L0_q` if cleared):
  - **Five Matched Controls (identical candidate pool, capacity, budget fractions `[0.05, 0.10, 0.20, 0.30]`, target masks, and D1 decoder covariance fusion weight `0.25`, `beta = 0.01`, `fusion = "covariance"`)**:
    1. `downstream_directed`: Chung routing Laplacian on `W_phys_directed` (upstream -> downstream).
    2. `reversed_directed`: Chung routing Laplacian on `W_phys_directed.T` (reversed flow).
    3. `symmetrized`: Undirected symmetric normalized Laplacian on `W_phys_sym`.
    4. `covariance_only`: Graph-free Ledoit-Wolf covariance (`weight = 0.0`).
    5. `matched_rewired`: **25-seed** (`seeds = 20261231..20261255`) **degree-, component-, and distance-bin-matched rewiring** (`5` equal-count geodesic distance bins, `max_attempts_factor = 40`) implemented in memory-safe sparse/coordinate-vector form (computing great-circle distances on-the-fly from WGS84 unit vectors so memory is `O(N + M)` even at `N = 7,780`, verified numerically identical to `phase2d_e1_harness.distance_constrained_rewire` on small graphs!) with a **hard no-mixing stop rule**: require `changed_edge_fraction >= 0.50` on EVERY seed; if ANY seed falls below `0.50`, emit `status = "unresolved_insufficient_rewiring_mixing"` with ZERO silent fallback! (Also record parallel unconstrained component+degree rewiring with `>= 0.80` turnover as a diagnostic companion.)
  - **Frozen Travel-Time Lag & Strict Time-of-Issue Boundary (`<= t`, ZERO Future Downstream Input!)**:
    - Instantaneous D1 spatial reconstruction (`lag_days = 0`): uses ONLY same-day `Y[t, S]` to predict `Y[t, H]`.
    - Strictly causal 1-day lagged propagation contrast (`lag_days = 1`, `time_of_issue <= t`): using a frozen training-fitted causal ridge decoder on `[Y[t, S], Y[t-1, S]]` (and a dedicated lagged-propagation comparison contrasting causal upstream `W_phys_directed` vs reversed `W_phys_directed.T` on `Y[t-1] -> Y[t]`), explicitly enforcing `max_input_day_index <= target_day_index` and **zero future downstream `t + 1` input**!
  - **Predefined Minimum Directed-Mechanism Effect (`directed_mechanism_passed`)**:
    - `downstream_directed` achieves strictly lower normalized RMSE than `reversed_directed`, `matched_rewired` (25-seed mean, when resolved), and `covariance_only` with `>= 0.01` (`1%`) relative improvement on at least one of `{physical, equal_site_standardized}` service without worsening the other by `> 0.01`, AND higher Q1 spectral retention than `matched_rewired` with empirical `p <= 0.05` across all 25 seeds!
  - **Mandatory Hydrologic Strata (defined strictly from DEV training distributions & metadata — ZERO eval peeking & ZERO `degimpact`!)**:
    - `mainstem_top5_sd` (top 5% training-SD held gauges),
    - `large_basin_q4_area` (largest drainage-area quartile `>= train Q75`, where drainage area exists),
    - `small_basin_q1_area` (smallest drainage-area quartile `<= train Q25`, where drainage area exists),
    - `flood_days_ge_q95` (eval site-days where realized `y >= train_q95[j]`),
    - `low_flow_days_le_q10` (eval site-days where realized `y <= train_q10[j]`),
    - `regulation_stratum` (non-`degimpact` provider regulation/HUC metadata where available; explicitly `not_applicable_degimpact_excluded` on LamaH-CE!).
  - **Synchronized Basin & Contiguous Time-Block Uncertainty**:
    - `1,000` shared 30-day contiguous moving-block bootstrap replicates stratified by calendar year (`seed = 20261231`), preserving exact year length (`365` / `366` days) and synchronized across placements, services, tolerances, rotations, and calendar-aligned parents (`2023–2024` shared across USGS + Hub'Eau!). Report usable & unresolved counts out of `1,000`.
    - Basin spatial deletion: delete one hydrologic basin group at a time (HUC-2 on USGS CONUS L2; weak-component / HUC-4 on nested US & LamaH-CE; 2-degree lat-lon cell on unrouted Hub'Eau L1), holding all models/scales/forecasts fixed and reporting persistence across all effective deletions!

### Requirement 6 — Operational Decision Accounting (G3 — Complete Escalated Action Ledger!)
- **Daily-Flow Confirmation Calendar (`731` days)**:
  - `24` complete consecutive 30-day blocks (`720` days: day `0..719`; year-1 starts = `13` blocks, year-2 starts = `11` blocks),
  - `1` separate residual `partial` block (`11` days: day `720..730`, explicitly recording `complete_day_weight = 720/731`, `partial_day_weight = 11/731`, NEVER pooled into primary 24-block FF!),
  - `1` separate whole-window `shift` stress block (`731` days: day `0..730`).
  - Training calibration calendar: `6` consecutive 30-day blocks ending on the DEV training cutoff preceded by `1` 30-day replay warmup block.
- **Complete Action Ledger Export (`freeze_tier2_g3_policies` & `evaluate_tier2_g3_decision_sufficiency`)**:
  - For EVERY `(panel, rotation, method, placement, ratio)`, export the COMPLETE per-query ledger row: `placement`, `ratio`, `epsilon`, `nominal_b`, `effective_b`, `escalated`, `declared` (`effective_b is not None`), `abstained` (`effective_b is None`), `raw_predicted_rmse`, `upper_bound_rmse`, PLUS explicit per-method summary counts: `queries`, `non_escalated_declared`, `escalated_declared`, `total_declared` (asserting `total_declared == non_escalated_declared + escalated_declared`), and `abstained`!
  - Methods (7 total, matching Australia E1): `option_b_regime_envelope` (primary), `option_a_partial_pool`, `latest_three_max`, `all_six_max`, `pooled_legacy`, `calibrated_lw`, `historical_d1_replay`.
  - **Strict Edge-Case & Infeasible-Comparator Handling**:
    - Absent denominators: `declarations == 0` -> `ff_rate = None`, `feasible = False`; `achievable == 0` -> `fa_rate = None`, `success_coverage = None`, `feasible = False`.
    - Risk-coverage limits: `max_ff = 0.05`, `max_fa = 0.20`, `min_declarations = 20`, `min_achievable = 20`, `min_boundary_coverage = 0.25`, `min_success_gain = 0.02`, delete-one-origin stability (`all(ff <= 0.05)`).
    - Infeasible comparators: if `calibrated_lw` OR `historical_d1_replay` is not `feasible`, comparative gain against that comparator is `None`, status marks `infeasible_comparator`, and `g3.passed` MUST be `False` (never silently waived!).
    - Separate service-claim verdict (`g3.passed` strictly independent of `level1.passed` and `directed_mechanism.passed`)!

### Requirement 7 — Fresh `phase2d_tier2_hydrology_v1` Custody Namespace
- Implement `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`:
  - `TIER2_RELEASE_ID = "phase2d_tier2_hydrology_v1"`.
  - Reject any authority, grant, attestation, or journal with `release_id != TIER2_RELEASE_ID` (specifically rejecting `phase2d_e1_australia_v1`!).
  - `Tier2ReleaseJournal`: atomic `O_CREAT | O_EXCL` `.lock` + `.tmp` + `os.fsync` + `os.replace`, hash-chained events (`prior_journal_sha256` -> `journal_sha256`), roles strictly `{"freeze", "eval"}`, durable `score_start` required before terminal `eval` completion, preserving failed attempts & affected outcomes, allowing ONLY logged `byte_identical_recovery` on technical (`OSError`) failures, and enforcing **all registered parents frozen in a single committed external freeze manifest BEFORE any eval readout**!
  - `Tier2Dispatch`: verifies `verify_phase2d_tier2_hydrology.check_spec()` (`access == "sealed"`), `REGISTRY_SHA256`, `STAGE3B_FREEZE_SHA256`, `code_ref == git HEAD`, `environment()`, non-writable POSIX `0o444`/`0o555` staging isolation (`require_strict_posix_isolation` non-root check), external custodian `authority.json` (`authority_version == "phase2d_tier2_custodian_authority_v1"`, roles `{"freeze", "eval"}`), time-limited canonical `stage_grant.json` (`grant_version == "phase2d_tier2_stage_grant_v1"`, binding `registry_sha256`, `spec_sha256`, `document_sha256`, `stage3b_freeze_sha256`, `authorized_host`, `authorized_job_id`, `expected_prior_journal_sha256`, `authorized_inputs_ref`, and for `eval`: `freeze_attempt_id`, `freeze_journal_sha256`, `freeze_manifest_sha256`, `freeze_receipt_sha256`, `tier2_freeze_authorization_review_sha256`, `allowed_panels`, `allow_conditional_panels`), and `pre_score_attestation.json` (`freeze_committed_at <= attested_at < first_outcome_access_at <= score_start <= ended_at <= expires_at`).
  - `phase2d_tier2_hydrology_runner.py` + `scripts/v2/run_phase2d_tier2_hydrology_runner.py`:
    - `--role freeze`: Reads ONLY authorized DEV `meta.npz`/`train.npz` (and optional authorized Stage 3A/3B DEV metadata) inside explicit training cutoffs (`<= 2021-12-31` USGS, `<= 2014-12-31` Hub'Eau & LamaH-CE), verifies every parent against `configs/phase2d_exposure_registry.json`, produces external `freeze_manifest.json` (`0o444`), `freeze_receipt.json`, `physical_isolation_receipt.json`, and advances `release_journal.json`!
    - `--role eval`: Verifies frozen manifest + custodian eval-only grant + attestation + roster-only strict confirmation date filters (`2023-01-01..2024-12-31` / `2016-01-01..2017-12-31`), enforces `all_frozen_parents_present` before scoring, executes single-shot zero-refit offline scoring via `FrozenStage3BAdapter`, writes `evaluation.json` (`0o444`), and appends `eval ready -> score_start -> completed` to `release_journal.json`!
    - Note: In `scripts/v2/verify_phase2d_tier2_hydrology.py`, compute and pin the EXACT SHA-256 digests `TIER2_SPEC_SHA256` (canonical JSON SHA-256 of `configs/phase2d_tier2_hydrology_spec.json`) and `TIER2_DOCUMENT_SHA256` (raw UTF-8 file SHA-256 of `docs/phase2d_tier2_hydrology_preregistration_v1.md`) after finalizing both files, and verify them strictly in `check-spec`!

---

## MANDATORY VERIFICATION BEFORE REPORTING DONE

Run ALL of the following commands (using Windows offline pytest env) and report exact exit codes & summaries:
1. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-spec`
2. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-registry-bindings`
3. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-lamah-clearance --out-json workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`
4. `python scripts/v2/verify_phase2d_tier2_hydrology.py run-synthetic-rehearsal` (writes strictly to a temporary directory outside the repo and prints JSON summary with `status == "passed"`)
5. Offline `pytest`:
   ```powershell
   $env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"
   $env:PYTHONDONTWRITEBYTECODE="1"
   $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
   $env:OMP_NUM_THREADS="1"; $env:OPENBLAS_NUM_THREADS="1"; $env:MKL_NUM_THREADS="1"
   python -m pytest -p no:cacheprovider -q tests/test_v2_phase2d_tier2_hydrology.py tests/test_v2_phase2d_preregistration.py tests/test_v2_phase2d_runner_rehearsal.py
   ```
6. Immutability check:
   ```powershell
   git diff --stat 47bedea2c0919fc038a555c153782bf8a5ce7a74 -- configs/phase2d_exposure_registry.json configs/phase2d_e1_australia_spec.json docs/phase2d_e1_australia_preregistration_v1.md sensingcompress/v2/phase2d_adapter.py sensingcompress/v2/phase2d_registry.py sensingcompress/v2/phase2d_e1_spec.py sensingcompress/v2/phase2d_e1_harness.py sensingcompress/v2/phase2d_runner.py scripts/v2/run_phase2d_e1_runner.py scripts/v2/verify_phase2d_preregistration.py tests/test_v2_phase2d_preregistration.py tests/test_v2_phase2d_runner_rehearsal.py
   ```
   (MUST print empty output — 0 diff bytes!)
7. Existing Australia verifier regression check:
   - `python scripts/v2/verify_phase2d_preregistration.py check-registry`
   - `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`

# Round 8 Integration & P0/P1 Remediation Contract (Cycle 1)

You are executing an authorized `workspace-write` remediation pass on `sensing-compressibility` (`main` @ `1b25843a`) to resolve ALL findings from the Round 8 Tier-L Pre-Execution Forensic Audit (`workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/04_codex_pre_exec_audit_report.md`): **1 P0 (`P0-01`)**, **5 P1s (`P1-01..P1-05`)**, and the documented §4/§5 Q3/USGS audit cleanups.

Reply strictly in **English**. Do NOT touch real remote servers, SSH, `scheduleurm`, network, real data directories, or `batch_001`..`batch_007`.

---

## Authorized File Whitelist (Edit ONLY These Files)
- `sensingcompress/v2/exposure_ledger.py`
- `sensingcompress/v2/scaling_protocol.py`
- `sensingcompress/v2/phase2c_controls.py`
- `scripts/v2/build_stage3b_roster_and_crosswalk.py`
- `scripts/v2/export_stage3b_descriptors.py`
- `scripts/v2/run_phase2c_prescale_diagnostics.py`
- `scripts/v2/run_phase2c_l0_controls.py`
- `scripts/v2/acquire_phase2b_usgs_l0.py`
- `scripts/v2/acquire_stage3a_hydrology.py`
- `tests/test_v2_stage3b_roster_and_freeze.py`
- `tests/test_v2_phase2c_scaling_and_exposure.py`
- `tests/test_v2_phase2c_controls.py`
- `tests/test_v2_phase2c_prescale_diagnostics.py`
- `tests/test_v2_stage3a_materializers.py`
- `tests/test_v2_phase2c_sparse_production.py`

Do NOT modify any other files (leave `workflow/loop_active.json` untouched). Do NOT create a git commit — leave verified edits in the working tree for Neon review.

---

## Required Fixes (Exact Contracts)

### 1. `P0-01` — Fail-Closed Stage 3C L2 Access Gate (`run_phase2c_prescale_diagnostics.py`, `run_phase2c_l0_controls.py`, `exposure_ledger.py`)
- In BOTH `scripts/v2/run_phase2c_prescale_diagnostics.py` (ALL modes: `mechanistic`, `d4-diagnostics`, `grouped-d4-canary`, `option-a-d4`) AND `scripts/v2/run_phase2c_l0_controls.py`:
  - `--allow-l2` alone MUST NEVER permit opening ANY L2 `val.npz`!
  - Add Stage 3C authorization arguments to both CLIs (and matching keyword arguments to `mechanistic()` / `_d4_group()` / `run_phase2c_l0_controls` helpers):
    - `--roster-json <Path>`: committed Stage 3B roster JSON from `build_stage3b_roster_and_crosswalk.py` (verify its `roster_sha256` against canonical JSON before trusting!).
    - `--stage3c-allowlist-json <Path>`: JSON list or dict of approved Stage 3C development `{panel_id, window_start, window_end, role}` entries.
    - `--frozen-predictions-json <Path>`: committed Stage 3B frozen predictions payload from `scaling_protocol.py`.
    - `--expected-freeze-sha256 <str>`: independently retained SHA-256 hex digest of the frozen predictions payload.
  - Whenever ANY requested panel is L2 (`"L2" in _panel_levels(panel, meta)`):
    1. Require `--allow-l2` AND all four Stage 3C authorization inputs (`roster`, `allowlist`, `frozen_predictions`, `expected_freeze_sha256`). Fail closed with `ValueError` BEFORE opening `_validation()` if ANY is missing!
    2. Verify `roster["roster_sha256"]` canonical digest.
    3. Build the panel's eligibility record combining `train.metadata` and `roster["prior_use_crosswalk"][panel]` (preserving ALL status fields from both `train.metadata` and roster so any sealed embargo status such as `STRICT_BLIND_SEALED`, `SEALED_ELIGIBLE`, `CONDITIONAL_SEALED`, `SEALED_AFTER_OVERLAP_AUDIT` on either source is caught!). Call `exposure_ledger.check_stage3c_dev_eligibility([record], allowlist)` BEFORE opening `_validation()`.
    4. Verify `frozen_predictions` canonical SHA-256 matches BOTH `frozen_predictions["freeze_sha256"]` AND `expected_freeze_sha256` (handle both single-slice payloads from `export_frozen_predictions()` and multi-slice suite payloads from `export_frozen_predictions_suite()`!).
    5. Verify that `panel` is present in `frozen_predictions` with matching `panel_id`, `window_start`, `window_end`, `role`, and `roster_sha256` BEFORE opening `_validation()`.
    6. In `mechanistic` mode (and whenever evaluating L2 against frozen predictions), verify that the training-derived `supported_site_ids`, per-rotation `held_site_ids`, `candidate_site_ids`, and `installation_order` match the frozen predictions BEFORE opening `_validation()`!
  - L0 and L1 panels MUST continue to run without requiring `--allow-l2`, allowlist, or frozen predictions (while still optionally accepting `--roster-json` when passed).
  - Inspect all existing tests in `tests/test_v2_*.py` that pass `--allow-l2` or `allow_l2=True` and update them cleanly so they verify BOTH fail-closed rejection without full Stage 3C authorization (including `STRICT_BLIND_SEALED`) AND authorized Stage 3C pass-through.

### 2. `P1-01` — Production Evaluator Consumes Committed Novel Sentinel Rotations (`phase2c_controls.py`, `run_phase2c_prescale_diagnostics.py`, `export_stage3b_descriptors.py`)
- Create a single shared rotation-resolution helper (e.g., `resolve_committed_rotations(train, panel, roster)` in `phase2c_controls.py` and reuse it in `export_stage3b_descriptors.py`) that validates `roster["prior_use_crosswalk"][panel]` (exact `panel_id`, `eligible_site_count`, `site_ids`, `variable`, `window_start`, `window_end`, `raw_roster_count`) and loads `roster["novel_sentinel_rotations"][panel]` (exact 3 rotations `0, 1, 2`, disjoint novel `held_site_ids` subset of `novel_target_site_ids`, group integrity, full index partition).
- Update `phase2c_controls.fit_prescale_mechanisms(..., roster=None, meta=None)` so that when `roster` is supplied:
  - It consumes the committed `(pool, held)` pairs from `resolve_committed_rotations(train, panel, roster)` instead of regenerating `selection_cohort()` default rotations!
  - Verify `fit.support` agrees with `[site["supported"] for site in target["sites"]]` from the committed roster.
  - Ensure `MI` (and deterministic `random`, with rotation 0 keeping exact seed `20261223` and rotations `1, 2` using `20261223 + rotation`) is computed on ALL 3 rotations when `scaling_grid is not None` (so `canonical_curves` has `P2_phys`, `P2_std`, AND `MI` on all 3 rotations `0, 1, 2`, matching `export_stage3b_descriptors.py` and closing audit §5 P2-02!). Check any existing test asserting exact `len(canonical_curves)` and update cleanly if needed without breaking Round 7 saved-state replay invariants.
  - Record `held_site_ids`, `candidate_site_ids`, `supported_site_ids`, `installation_order` (for each placement), `raw_roster_count`, `installation_capacity`, `d_eff`, `c_sigma` (via `variance_concentration`), `missing_rate`, `missing_cells`, `missing_denominator`, and panel metadata on each canonical curve row so mechanistic outputs connect cleanly to `scaling_protocol.py`.

### 3. `P1-02` — Seamless Producer -> Roster -> Descriptor -> Freeze -> Scoring Integration (`build_stage3b_roster_and_crosswalk.py`, `export_stage3b_descriptors.py`, `scaling_protocol.py`, `exposure_ledger.py`)
- **Canonical `level` derivation**: Derive explicit `"L0"`/`"L1"`/`"L2"` consistently in `build_stage3b_roster_and_crosswalk.py` and `export_stage3b_descriptors.py` (using `meta.get("level")` or `run_phase2c_l0_controls._panel_levels(panel, meta)` — fail closed if empty or ambiguous!).
- **Explicit `is_l2_derived_thinning`**: Emit explicit boolean `is_l2_derived_thinning` in roster and descriptor exports (preserving any explicit boolean in metadata, defaulting to `False` for verified native Stage 3A cutoff panels, never omitting it!).
- **Physical held-target membership in `_normalize_evaluation` / `exposure_ledger`**:
  - Ensure that when a row provides `held_site_ids` and does not already specify `physical_station_ids` or `site_ids`, `_normalize_evaluation()` populates `physical_station_ids` from qualified `held_site_ids` so `AliasCrosswalk.check_transfer_split_leakage()` verifies exact physical disjointness of L2 held targets against L0/L1 `site_ids` (resolving `"Unresolved physical overlap within parent_group"` for novel-target L2 extrapolation while still rejecting ANY shared physical station on overlapping windows!).
- **Producer-to-Freeze Target Expansion**:
  - Provide a clean public helper `expand_descriptor_targets(exported, *, metrics=("physical", "equal_site_standardized"), placements=("P2_phys", "P2_std", "MI"), eps_ratios=(0.25, 0.50))` (in `scaling_protocol.py`, re-exported/callable cleanly with `export_stage3b_descriptors.py` outputs!) that turns `export_stage3b_descriptors.py` output (`result` dict OR list of rotation dicts) directly into explicit single-service, single-placement, single-threshold target rows carrying `metric`, `placement`, `eps_ratio`, `baseline_scale` (physical vs standardized), `eps_abs`, `installation_order` (exact list for that placement), `zero_anchor=0`, `level`, `is_l2_derived_thinning`, `parent_group`, `provider`, `domain`, `panel_id`, `variable`, `window_start`, `window_end`, `rotation`, `raw_roster_count`, `n_supported`, `installation_capacity`, `n_candidates`, `held_site_ids`, `candidate_site_ids`, `supported_site_ids`, `d_eff`, `c_sigma`, `missing_rate`, `role`, `roster_sha256`, `original_embargo_status`, `exposure_status`, `embargo_status`, `partition_commitment_sha256`, `descriptor_sha256`, `mask_rule_id`, `budgets`, and `effective_budgets`!
  - Also provide a clean helper `build_outcome_records(mechanistic_result, panel_meta, *, metrics=..., placements=..., eps_ratios=..., roster=None, partition_commitment_sha256=None)` (or in `scaling_protocol.py`) that extracts matching single-service outcome rows from `mechanistic()` output for direct scoring via `score_frozen_predictions()` / `score_frozen_predictions_suite()`!
- **Bind ALL Audit-Flagged Identity Fields in `_IDENTITY_FIELDS` (`scaling_protocol.py`)**:
  - Add `"role"`, `"candidate_site_ids"`, `"original_embargo_status"`, `"roster_sha256"`, `"is_l2_derived_thinning"` to `_IDENTITY_FIELDS` so `score_frozen_predictions()` rejects ANY post-freeze tampering with those fields under `expected_freeze_sha256`!

### 4. `P1-03` — Dual-Service Canonical Curve Splitting & Strict Service Alignment (`scaling_protocol.py`, `phase2c_controls.py`)
- **Clean dual-curve projection without weakening tampering detection**:
  - In `project_service_curve(row, metric=None)`:
    - When `row` is an **unlabelled dual canonical curve** (`"metric" not in row` and `"physical_errors" in row` and `"standardized_errors" in row`) and `metric == "equal_site_standardized"`:
      - If `"errors"` is present, verify `"errors"` matches `"physical_errors"` (rejecting any corrupted curve), then project `"standardized_errors"` and `"standardized_baseline_scale"` (raising `ValueError("Dual curves require standardized_baseline_scale")` if missing!).
    - When `"metric"` IS already present on `row` (a labelled curve, e.g., during scoring or tampered inputs), ANY conflict between `"errors"` and `key` (`physical_errors` or `standardized_errors`) MUST STILL raise `ValueError(f"Conflicting errors and {key}")`!
    - Keep `Round7_TierW_Probes.py::protocol()` passing 100%!
  - Add public helper `split_canonical_service_curves(curves, *, metrics=("physical", "equal_site_standardized"), eps_ratios=None, panel_meta=None)` to convert mechanistic dual `canonical_curves` into explicit single-service records ready for `export_frozen_predictions()` / `export_frozen_predictions_suite()` / `score_frozen_predictions()`.
- **Enforce Strict Service (and Threshold/Placement) Alignment in `export_frozen_predictions()`**:
  - Inside `export_frozen_predictions()`:
    - Normalize `metric` on `train` and `targets`.
    - Require homogeneous service alignment: if ANY target or train row specifies `metric`, ALL train rows and ALL target rows MUST specify the EXACT same canonical `metric` (`"physical"` or `"equal_site_standardized"`). Reject unlabelled train rows paired with labelled targets, or `"physical"` train rows paired with `"equal_site_standardized"` targets, with a clear `ValueError`!
    - Also reject mismatched `eps_ratio` or `placement` across train vs targets when both specify them unless they match (i.e. if all targets share one `eps_ratio` and train rows specify `eps_ratio`, reject train rows with a different `eps_ratio`; if targets span multiple `metric` or `eps_ratio` or `placement` slices, require callers to use the multi-slice suite API `export_frozen_predictions_suite()`!).
  - Add `export_frozen_predictions_suite(train_rows, target_descriptor_rows, *, slice_keys=("metric", "placement", "eps_ratio"), ...)` and `score_frozen_predictions_suite(frozen_suite, observed_target_outcomes, *, expected_freeze_sha256=None)`:
    - Groups `train_rows` and `target_descriptor_rows` by `slice_keys`, verifies every target slice has matched training rows with the exact same `(metric, placement, eps_ratio)`, runs `export_frozen_predictions()` per slice, and binds the entire suite under a single canonical top-level `freeze_sha256` (while also retaining per-slice `freeze_sha256`).
    - `score_frozen_predictions_suite()` verifies `expected_freeze_sha256` against the top-level canonical payload AND scores each slice via `score_frozen_predictions(..., expected_freeze_sha256=slice_digest)` without refitting!

### 5. `P1-04` — Unify `c_sigma` to Registered `variance_concentration()` (`export_stage3b_descriptors.py`)
- In `scripts/v2/export_stage3b_descriptors.py`:
  - Compute `c_sigma = float(controls.variance_concentration(scales))` (using `sensingcompress.v2.phase2c_controls.variance_concentration`, exact formula $1 - H(p)/\log N_{\mathrm{supported}} \in [0, 1]$ with $p_i = \sigma_i^2 / \sum_j \sigma_j^2$).
  - Retain `scale_cv = float(scales.std() / scales.mean())` under the distinct key `scale_cv` for diagnostics.
  - Update tests in `tests/test_v2_stage3b_roster_and_freeze.py` to assert exact agreement (`< 1e-12`) between `export_panel()` `c_sigma` and `phase2c_controls.variance_concentration(fit.sd[fit.support])`.

### 6. `P1-05` — Add Matched `null_size_only_common_size_prior` Comparator (`scaling_protocol.py`)
- In `fit_null_comparators()` in `sensingcompress/v2/scaling_protocol.py`:
  - Add:
    ```python
    models["null_size_only_common_size_prior"] = DiscreteFirstHitHazardModel(
        ("log_n",), l2_reg=l2_reg, prior_mode="common_size_prior"
    ).fit(X, hit_indices, grid)
    ```
  - Verify that on one-sided/all-right-censored folds with `features=("log_n",)` (empty structural feature set), `path_a_common_size_prior` and `null_size_only_common_size_prior` produce bit-identical probabilities and achievability (`max_abs_diff == 0.0`).
  - Keep ALL 9 existing comparator/model names untouched (now 10 total frozen models per fold).

### 7. §4 & §5 Audit Cleanups (Close All Residual Bookkeeping Gaps)
- **Nonmonotone Q3 Reversal Partition (`sensingcompress/v2/phase2c_controls.py:_sufficiency`)**:
  - Change `underbudget_errors` from `ff - infeasible` to `ff - infeasible - earlier_only` so `false_feasible == infeasible_errors + underbudget_errors + earlier_only_errors` is an exact mutually exclusive partition (on errors `[0.30, 0.45]`, budgets `[1, 3]`, threshold `0.40`, declared `3`: `infeasible_errors=0`, `underbudget_errors=0`, `earlier_only_errors=1`, `false_feasible=1`).
- **Pre-Issue Q3 Season & Horizon-Match Stratification (`sensingcompress/v2/phase2c_controls.py`)**:
  - In `_forecast_policies()` / `_calibrate()`, include strictly training-only `origin_months` / `origin_seasons` (from `train.dates`), `issue_month` / `issue_season`, and `horizon_step_ratio` / `horizon_matched` (whether all calibration blocks match the issue calibration horizon width) inside `shift_stratification` whenever `train.dates` is available (gracefully `None` for synthetic dict calls without dates).
- **Phase 2B L0 Cache Audit (`scripts/v2/acquire_phase2b_usgs_l0.py:449-468, 563-568`)**:
  - Enforce strict `[train_start, val_end]` date-window validation and confirmed `"ft^3/s"` unit validation inside `_site_counts()` / `daily()` (rejecting missing/wrong unit and out-of-window rows instead of counting them as valid days!).
- **Stage 3A OGC Attempt Count (`scripts/v2/acquire_stage3a_hydrology.py:682-689`)**:
  - Preserve BOTH `pages` (received HTTP responses) AND `attempts` (total HTTP attempts including failed/retried transport calls) in `downloads.audit` and the Stage 3A receipt.

---

## Required Verification Before Finishing

1. Add a **decisive end-to-end synthetic rehearsal test** in `tests/test_v2_stage3b_roster_and_freeze.py` exercising the ACTUAL chain:
   `mechanistic()` (L0 + L1) -> `split_canonical_service_curves()` -> `build_stage3b_roster_and_crosswalk.build_roster()` (nested L2 + `STRICT_BLIND_SEALED` L2) -> `export_stage3b_descriptors.export_panel()` -> `expand_descriptor_targets()` -> `export_frozen_predictions_suite()` (dual services `physical` + `equal_site_standardized`, 3 placements `P2_phys`/`P2_std`/`MI`, 2 thresholds) -> Stage 3C guarded `mechanistic()` & `option-a-d4` & `run_phase2c_l0_controls` -> `score_frozen_predictions_suite(..., expected_freeze_sha256=...)`, proving:
   - `val_files_opened == 0` in roster & descriptor steps;
   - `0` L0/L1 overlap in evaluated L2 novel sentinel rotations (and identical `held_site_ids`, `candidate_site_ids`, `supported_site_ids`, `c_sigma`, `d_eff`, and `installation_order` across descriptor, freeze, and L2 evaluation);
   - byte-identical freeze under hidden L2 `val.npz` perturbation;
   - fail-closed rejection on: missing Stage 3C authorization (`--allow-l2` alone), `STRICT_BLIND_SEALED` panel even with `--allow-l2`, wrong `expected_freeze_sha256`, physical-train vs standardized-target mismatch, and tampered `role`/`candidate_site_ids`/`original_embargo_status`/`roster_sha256` during scoring;
   - exact zero gap between `path_a_common_size_prior` and `null_size_only_common_size_prior` on an 8-row all-right-censored `log_n`-only fold;
   - exact disjoint Q3 error partition on `[0.30, 0.45]` nonmonotone reversal;
   - Phase 2B L0 cache audit rejection of wrong/missing unit & out-of-window date + Stage 3A OGC `attempts` retention.
2. Run the COMPLETE 13-module offline synthetic test suite with single-threaded BLAS and cached PyArrow `23.0.1` (`$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"`, `-k "not real"`, `0` failures, `0` skipped) AND run `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Probes.py` (`exit 0`).
3. Summarize every edited file, every resolved finding (`P0-01`, `P1-01..P1-05`, §4/§5 cleanups), and exact test counts in your final report.

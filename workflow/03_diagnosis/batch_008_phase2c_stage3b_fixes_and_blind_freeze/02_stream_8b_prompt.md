# Round 8 Stream 8B — Neon Surgical Harness Prompt (`R7-P1-03` Dual-Service Freeze Identity & External Digest + `R7-P1-04` Hazard Regularization Attribution)

You are implementing two targeted fixes on isolated git worktree branch `r8-stream-b` in `sensing-compressibility` addressing **`R7-P1-03`** and **`R7-P1-04`** from `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Review.md` and `Round7_TierW_Probes.py`.

**Strict File Whitelist (modify ONLY these 2 files — disjoint from parallel Streams 8A and 8C):**
1. `sensingcompress/v2/scaling_protocol.py`
2. `tests/test_v2_phase2c_scaling_and_exposure.py`

**Strict Rules:**
- Do NOT touch any file outside the whitelist above (do NOT edit `exposure_ledger.py`, `representation.py`, `phase2c_controls.py`, `scripts/`, or any `workflow/` files).
- NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Run ONLY offline synthetic verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`).
- Reply **strictly in English**.

---

## Specification 1 — `R7-P1-03`: Dual-Service Adapter, Unique Composite Freeze Identity & External Digest Verification (`scaling_protocol.py`)

Reproduced vulnerabilities in `Round7_TierW_Probes.py::protocol()`:
1. `metric` is NOT in `_IDENTITY_FIELDS`, so `export_frozen_predictions` omitted `metric` and `score_frozen_predictions` accepted a physical error series substituted for a standardized target under the SAME valid `freeze_sha256` (changing `n_hits` from `0` to `1`!).
2. Duplicate target IDs (`[t, t]`) were silently accepted by `export_frozen_predictions`.
3. `score_frozen_predictions` checks only the payload's internal `freeze_sha256` — an internally consistent replacement payload with a different digest could pass if no external expected digest is checked.
4. `log_n` supplied directly in a row can accidentally override `n_supported` or `n_candidates`, and `raw_roster_count` vs `n_supported` vs `installation_capacity` (`n_candidates` / `C`) need strict non-ambiguous separation.

Required fixes in `sensingcompress/v2/scaling_protocol.py`:
1. **Explicit Dual-Service Adapter (`project_service_curve(row, metric=None)`)**:
   - Canonical service names: `"physical"` and `"equal_site_standardized"` (accept `"standardized"` as an input alias and normalize cleanly — or preserve explicit `"standardized"`/`"equal_site_standardized"` consistently while treating `"standardized"` and `"equal_site_standardized"` as the same standardized service!).
   - When `metric == "physical"`:
     - If `"physical_errors"` is present, project `physical_errors` -> `errors` (and if `"errors"` is ALSO present, assert `np.allclose(errors, physical_errors, rtol=1e-12, atol=1e-12)`, raising `ValueError` on mismatch!).
     - Use `baseline_scale` (requiring finite positive `baseline_scale` when scoring errors).
   - When `metric in ("standardized", "equal_site_standardized")`:
     - If `"standardized_errors"` is present, project `standardized_errors` -> `errors` (and if `"errors"` is ALSO present, assert `np.allclose(errors, standardized_errors, rtol=1e-12, atol=1e-12)`, raising `ValueError` on mismatch — catching physical-substituted-for-standardized immediately!).
     - If `"standardized_baseline_scale"` is present, project `standardized_baseline_scale` -> `baseline_scale` (and if `"baseline_scale"` is ALSO present on a dual-curve record with both `physical_errors` and `standardized_errors`, require `standardized_baseline_scale` rather than silently reusing physical `baseline_scale`!).
   - Apply this projection cleanly in `_observation()`, `export_frozen_predictions()`, and `score_frozen_predictions()` so dual-service records NEVER cross-contaminate physical vs. standardized error curves or baselines!
2. **Unique Composite Target Identity & Complete Binding**:
   - Expand `_IDENTITY_FIELDS` to include:
     `"metric"`, `"endpoint"`, `"raw_roster_count"`, `"installation_capacity"`, `"held_site_ids"`, `"supported_site_ids"`, `"installation_order"`, `"descriptor_sha256"`, `"mask_rule_id"`, `"partition_commitment_sha256"`, `"fold_id"`.
   - In `export_frozen_predictions`:
     - Normalize `"metric"` cleanly (`"standardized"` -> `"equal_site_standardized"` or consistent canonical key) and require `"metric"` to be preserved in every exported prediction whenever supplied on targets (and if ANY target supplies `"metric"`, ALL targets must supply it!).
     - Reject duplicate target identities! Build a composite identity key for each target from `(fold/split, target_id, row_id, panel_id, variable, window_start, window_end, metric, placement, rotation, eps_ratio, endpoint)` (using all present key fields, with `target_id` uniqueness strictly enforced whenever `target_id` is present, and composite tuple uniqueness always enforced so `[t, t]` ALWAYS raises `ValueError("Duplicate target identity in frozen prediction export")`!).
     - Bind `installation_order`, `held_site_ids`, `supported_site_ids`, `descriptor_sha256`, `mask_rule_id`, `partition_commitment_sha256`, `eps_abs`, `baseline_scale`, `budgets`, `effective_budgets` whenever supplied, AND strip all outcome fields (`errors`, `physical_errors`, `standardized_errors`, `physical_cells`, `standardized_cells`, `hit_index`, etc. — update `_is_outcome` to strip ALL outcome/validation keys!) so hidden-response perturbation leaves the entire frozen JSON **byte-identical**.
   - In `score_frozen_predictions(frozen_payload, observed_target_outcomes, *, expected_freeze_sha256=None)`:
     - If `expected_freeze_sha256 is not None`, verify `digest == expected_freeze_sha256` BEFORE checking internal hash (forcing rejection of an internally consistent replacement payload with a different external digest!).
     - Verify exact unique composite target identity alignment (rejecting missing, extra, reordered, or duplicated outcome rows, swapped `metric`, altered `eps_ratio`/`eps_abs`/`baseline_scale`, changed `installation_order`, changed `held_site_ids`, changed `supported_site_ids`, or altered `descriptor_sha256`/`partition_commitment_sha256`!).
     - Score raw zero-inclusive error curves strictly against the frozen `eps_abs` and frozen `metric`!
3. **Strict Capacity / Size Separation & Forbidding Accidental `log_n` Overrides**:
   - In `_feature(row, name, size_field)`:
     - If `raw_roster_count` is supplied, NEVER fall back to `raw_roster_count` as `C` or `N_supported`.
     - If `installation_capacity` is supplied alongside `n_candidates`, verify they agree (`raise ValueError` if inconsistent); allow `installation_capacity` as canonical alias for `n_candidates` (`C`).
     - If `log_n` is explicitly supplied in a row that ALSO supplies `size_field` (`n_candidates` / `installation_capacity` for Path A or `n_supported` for Path B), verify `np.isclose(row["log_n"], math.log(size_val), rtol=1e-10, atol=1e-10)` and **raise `ValueError("Conflicting explicit log_n and size field")` on disagreement** instead of silently overriding! (If a row supplies ONLY `log_n` with neither size field, continue supporting legacy synthetic tests cleanly.)

---

## Specification 2 — `R7-P1-04`: Separate Size Regularization from Structural Predictor Evidence (`scaling_protocol.py`)

Reproduced methodological finding in `Round7_TierW_Probes.py::protocol()`:
- In `DiscreteFirstHitHazardModel._ridge`, the size-only regime (`len(varying) == 1 and varying[0] == log_n`) received special bounded elasticity `(0, scale)`, `weights[0] = 0`, and resolution scale prior `-log(sqrt(12) * max_count)`, whereas introducing ANY second varying feature (e.g., irrelevant alternating `1%/2%` missingness) turned off that branch and caused correct-bin probability at `C = 9,000` (`b = 1,800`) to drop from **`0.999741`** to **`5.60e-13`**!

Required fixes in `sensingcompress/v2/scaling_protocol.py`:
1. Add `prior_mode="auto"` to `DiscreteFirstHitHazardModel.__init__(..., prior_mode="auto", size_field=None)` with three explicit, documented, validated modes:
   - `"auto"` (default, preserves registered backward-compatible behavior for existing tests): current special size-only prior when only `log_n` varies, generic ridge otherwise.
   - `"generic_ridge"`: uses `_IntervalModel._ridge` uniformly regardless of how many features vary (matched to the multi-feature structural fit!).
   - `"common_size_prior"`: applies the exact same bounded size elasticity `(0.0, scale_log_n)` (with `prior[j_log_n] = scale_log_n` when intervals admit no common count), unpenalized intercept (`weights[0] = 0` when two-sided), and count-resolution scale prior (`prior[-1] = -log(sqrt(12) * max_count)`, `weights[-1] = 0.1`, `bounds[-1] = (-16, 6)`) to the `log_n` parameter **for BOTH size-only AND multi-feature structural fits**, while applying standard ridge regularization `l2_reg` (centered at `0`) to all non-size structural features!
2. Also allow optional `size_field` override (`"n_candidates"` vs `"n_supported"`) on BOTH `DiscreteFirstHitHazardModel` and `CensoredAFTScalingModel` so Path A and Path B can be compared on an identical size basis (`common_size` sensitivity)!
3. Update `fit_null_comparators(X, hit_indices=None, grid=None, *, l2_reg=0.1)` and `_fit_models(...)`:
   - Keep all 4 existing nulls (`null_const_frac`, `null_const_count`, `null_size_only`, `null_size_only_hazard`) AND add **`null_size_only_hazard_matched_reg`** (`DiscreteFirstHitHazardModel(("log_n",), l2_reg=l2_reg, prior_mode="generic_ridge")`) so the structural `path_a` is ALWAYS compared against an otherwise identical size-only hazard with the EXACT same regularization!
   - In `_fit_models`, also fit **`path_a_common_size_prior`** (`DiscreteFirstHitHazardModel(..., prior_mode="common_size_prior")`) and **`path_b_capacity_size`** (`CensoredAFTScalingModel(..., size_field="n_candidates")`) (plus ensure `_report` computes deltas cleanly for `path_a`, `path_a_common_size_prior`, `path_b`, and `path_b_capacity_size` against all `null_*` comparators — preserving all existing keys `path_a`, `path_b`, `null_*` in `metrics` and `deltas`!).
   - Persist `prior_mode` and `size_field` inside `_model_record(model)` so frozen predictions record the exact model hierarchy!
4. Add exhaustive tests in `tests/test_v2_phase2c_scaling_and_exposure.py`:
   - Reproduce Astra Pro's `C/5` alternating `1%/2%` missingness challenge (`C=60..786 -> 9,000`): verify `path_a_common_size_prior` recovers `P(1800) > 0.99` even with alternating `1%/2%` nuisance missingness (NO collapse to `5.60e-13`!), and verify `null_size_only_hazard_matched_reg` matches `GenericRidge` identically!
   - Test near-boundary counts (`0.20*C +/- 0.5`), off-grid requirements, right-censoring, and parent-level leverage (`leave_one_family_influence`).
   - Test ALL `R7-P1-03` adversarial challenges (duplicate targets, metric swap physical->standardized, missing/extra/reordered outcomes, altered threshold/order/support/descriptor digest, internally consistent forged payload rejected by `expected_freeze_sha256`, hidden-label byte invariance, `log_n` override conflict rejected).

---

## Verification Before Completion
Run and report exact output for:
1. Targeted suite: `tests/test_v2_phase2c_scaling_and_exposure.py`.
2. Full 12-module offline synthetic suite (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`, with cached PyArrow if available).
3. `git diff --stat` and `git diff --check` verifying ONLY the 2 whitelisted files changed.

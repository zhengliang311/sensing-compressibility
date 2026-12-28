# Round 10 Surgical Fix Harness Prompt (Codex `gpt-6.3-astra @ ultra`, `workspace-write`)

Reply strictly in **English**.

## Objective
Fix ALL **1 P0 (`P0-01`)**, **4 P1s (`P1-01..P1-04`)**, and **1 P2 (`P2-01`)** identified in the independent Round 10 Tier-L forensic audit (`workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/02_codex_audit.md`) cleanly, minimally, and deterministically, maintaining **100% Python 3.10+ compatibility** (`timezone.utc`, trailing-`Z` ISO 8601 handling — NO Python 3.11-only imports/APIs) and **ZERO bytes modified in any frozen Stage 3B/3C file or `batch_001`–`batch_009`**.

---

## Strict File Whitelist (ONLY These 7 Files May Be Edited)
1. `sensingcompress/v2/phase2d_registry.py`
2. `sensingcompress/v2/phase2d_adapter.py`
3. `sensingcompress/v2/phase2d_e1_harness.py`
4. `configs/phase2d_e1_australia_spec.json`
5. `docs/phase2d_e1_australia_preregistration_v1.md`
6. `scripts/v2/verify_phase2d_preregistration.py`
7. `tests/test_v2_phase2d_registry.py` and `tests/test_v2_phase2d_protocol.py` (counted as test pair — 8 files total including both test modules)

**HARD ANTI-DRIFT BAN**:
- Do NOT touch ANY other file in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, or `workflow/03_diagnosis/batch_001..009/`.
- Do NOT touch `configs/phase2d_exposure_registry.json` (all 15 dated entries passed Check 2 100%).
- Do NOT download any external files or open any real `val.npz` files.
- Keep `access: "sealed"` and all 4 pinned NOAA GHCNh v1.1.0 documentation SHA-256 hashes verbatim in `configs/phase2d_e1_australia_spec.json` and `docs/phase2d_e1_australia_preregistration_v1.md`.

---

## Required Surgical Fixes

### Fix 1 — `P0-01`: Release-Namespace Attempt Lifecycle (`sensingcompress/v2/phase2d_registry.py`)
1. In `validate_release_namespace(release_manifest)`:
   - Preserve exact immutability of ALL terminal (`"completed"`, `"failed"`) attempts in `prior_attempts`: every prior terminal attempt must appear identically at the same prefix index in `attempts`.
   - Allow ONLY a trailing `"ready"` attempt in `prior_attempts` (at most one, only as `prior[-1]` when `prior` is non-empty and `prior[-1]["status"] == "ready"`) to either stay identically `"ready"` OR transition in-place at the same index to a single terminal status (`"completed"` or `"failed"`):
     - Immutable identity & custody fields (`attempt_id`, `host`, `process_id`, `role`, `release_id`, `environment`, `code_ref`, `inputs_ref`, `can_read_outcomes`, `pre_score_attestation`, `score_start`, and `recovery_of` / `byte_identical_recovery` if present) MUST remain byte-identical to `prior[-1]`.
     - If transitioning to `"completed"`, `failure_reason` and `affected_outcomes` must NOT be added.
     - If transitioning to `"failed"`, require valid `failure_reason` and nonempty/list `affected_outcomes` (and if a subsequent technical recovery attempt is appended after it, validate the recovery chain normally).
     - Any non-trailing `"ready"` attempt in `prior_attempts` or any attempt to mutate a prior `"completed"`/`"failed"` record, or to transition `"completed"`/`"failed"` -> `"ready"`, MUST raise `ValueError`.
     - If an active `"ready"` attempt exists for a role, NO new attempt for that same role may be appended until the `"ready"` attempt has transitioned to `"failed"` (`failure_reason == "technical"`).
   - **Temporal Ordering on Recovery Chains**: When `attempt` is a technical recovery (`recovery_of == previous["attempt_id"]`) of a failed `eval` attempt:
     - Require `_parse_iso(attempt["score_start"]) > _parse_iso(previous["score_start"])` AND `_parse_iso(attempt["pre_score_attestation"]["attested_at"]) >= _parse_iso(previous["score_start"])` (rejecting any recovery dated before or simultaneous with the predecessor's start).
2. Add comprehensive unit tests in `tests/test_v2_phase2d_registry.py` covering:
   - `ready -> completed` transition from archived `prior_attempts` (PASS)
   - `ready -> failed` transition + subsequent byte-identical technical recovery (PASS)
   - Mutation of immutable fields during `ready -> completed`/`failed` (FAIL)
   - Mutation of a prior terminal (`completed`/`failed`) attempt (FAIL)
   - `completed -> failed` or `failed -> completed` in-place mutation (FAIL)
   - Recovery with `score_start <= previous.score_start` or `attested_at < previous.score_start` (FAIL)

### Fix 2 — `P1-01`: Unconditional Primary Freeze Binding (`sensingcompress/v2/phase2d_adapter.py`, `scripts/v2/verify_phase2d_preregistration.py`)
1. In `verify_frozen_suite_parity(frozen_suite_payload, *, expected_freeze_sha256=STAGE3B_FREEZE_SHA256, tol=1e-10)`:
   - Change default from `expected_freeze_sha256=None` to `expected_freeze_sha256=STAGE3B_FREEZE_SHA256` (`80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`).
   - Require `expected_freeze_sha256` to be a valid 64-hex string (reject `None` or empty string!).
   - Production calls without overriding `expected_freeze_sha256` unconditionally enforce `STAGE3B_FREEZE_SHA256`; synthetic unit tests may pass `expected_freeze_sha256=suite["freeze_sha256"]` explicitly.
2. In `scripts/v2/verify_phase2d_preregistration.py` (`verify-adapter` subcommand):
   - Default `--expected-freeze-sha256` to `STAGE3B_FREEZE_SHA256`.
   - Reject any `--expected-freeze-sha256 != STAGE3B_FREEZE_SHA256` with `ValueError` UNLESS `--allow-synthetic-freeze` is explicitly passed (and record `"is_production_primary_freeze": bool(expected == STAGE3B_FREEZE_SHA256)` in the emitted receipt JSON!).
3. Update `tests/test_v2_phase2d_protocol.py` so default `verify_frozen_suite_parity(suite)` raises `ValueError` on synthetic digest, explicit `expected_freeze_sha256=suite["freeze_sha256"]` passes, CLI `verify-adapter` rejects synthetic digest without `--allow-synthetic-freeze`, and succeeds with `--allow-synthetic-freeze`.

### Fix 3 — `P1-02`: Numerically Stable Discrete Quantiles on Exact CDF Ties (`sensingcompress/v2/phase2d_adapter.py`)
1. In `discrete_central_interval(log_probabilities, effective_budgets, alpha=0.10)`:
   - Check probability sum `isclose(p.sum(), 1.0, atol=1e-12, rtol=0)` and normalize `p = p / p.sum()` after verifying sum closeness.
   - Compute lower endpoint `lo` using left cumulative probabilities with tie tolerance `1e-12`: smallest category index `k` with `cdf[k] >= alpha / 2 - 1e-12` (i.e., `np.searchsorted(cdf[:-1], alpha / 2 - 1e-12, side="left")`).
   - Compute upper endpoint `hi` using exact right-tail survival sums `tail_after[k] = sum_{j > k} p[j]` (`np.cumsum(p[:0:-1])[::-1]`, avoiding `1 - F` floating cancellation near 1.0!): `hi` is the smallest `k in 0..len(grid)-1` with `tail_after[k] <= alpha / 2 + 1e-12`, else `len(grid)` (`None`, `open_tail=True`).
2. Add BOTH exact regression cases from `02_codex_audit.md` to `tests/test_v2_phase2d_protocol.py`:
   - Level-2 prior at `C=380, eps_ratio=0.25` (`F(10) = 0.05` exact analytical tie -> `lower == 10`, NOT `19`!)
   - Masses `[0.25, 0.35, 0.35, 0.05]` on grid `[1, 2, 5]` (`F(5) = 0.95` exact tie -> `upper == 5`, `open_tail is False`!)
   - Plus non-tie cases slightly below (`F(5) = 0.9499` -> `open_tail is True`) and slightly below `0.05` (`F(10) = 0.0499` -> next budget).

### Fix 4 — `P1-03`: Report Coordinate Reconciliation Against Registered Physical Epoch (`sensingcompress/v2/phase2d_e1_harness.py`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`)
1. In `configs/phase2d_e1_australia_spec.json` (`geography`), add `"coordinate_tolerance_deg": 0.001` (~111 m WGS84, tolerating standard 3–4 decimal rounding while catching any station relocation!). Document this exact tolerance in `docs/phase2d_e1_australia_preregistration_v1.md`.
2. In `align_reports(catalog, rows, *, role="train")`:
   - Unpack `aliases, locations = _station_index(catalog)`.
   - For every report row, if `"longitude"` or `"latitude"` is present in `row` (and remember `normalize_ghcnh_v110_row` preserves them whenever present; if only one of longitude/latitude is present or either is non-finite, raise `ValueError`), verify `abs(float(row["longitude"]) - lon0) <= tol` AND `abs(float(row["latitude"]) - lat0) <= tol` where `(lon0, lat0) = locations[site]` and `tol = SPEC["geography"]["coordinate_tolerance_deg"]`. On mismatch, raise `ValueError("Report coordinates disagree with registered physical epoch; relocation reconciliation required")`.
3. Add regression tests in `tests/test_v2_phase2d_protocol.py` confirming a 13-degree (and 0.01-degree) coordinate conflict on the same `Station_ID` raises `ValueError`, while matching coordinates within `0.001` deg pass.

### Fix 5 — `P1-04` + `P2-01`: Preregistered G3 Canonical Capacity-Capped Budget Grid & Risk–Coverage Frontier (`configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `sensingcompress/v2/phase2d_e1_harness.py`)
1. In `configs/phase2d_e1_australia_spec.json` (`g3`), explicitly add:
   - `"budget_grid": "canonical_capacity_capped"` (meaning `sc.canonical_budget_grid(n_candidates)["effective_budgets"]`, identical to Level-1 positive budgets capped at `floor(0.70 * n_candidates)` so every frozen installation order of length `floor(0.70 * C)` covers the exact G3 budget grid with zero truncation mismatch!).
   - Document this explicitly in `docs/phase2d_e1_australia_preregistration_v1.md` under **G3. Service decisions**.
2. In `freeze_g3_policies(origins, raw, budgets, training_scale, activity, graph_weight, *, n_candidates)`:
   - Require `n_candidates` (integer `>= 1`, matching the rotation's candidate pool size `C = N - ceil(0.10*N)`).
   - Validate `list(sc._budgets(budgets)) == sc.canonical_budget_grid(n_candidates)["effective_budgets"]` (rejecting arbitrary/legacy mismatched budget grids!). Store `n_candidates` in the frozen G3 policy dict and re-verify in `evaluate_g3_decision_sufficiency`.
3. **P2-01 (Risk–Coverage Frontier)**:
   - In `evaluate_g3_decision_sufficiency`, emit BOTH per-variable `risk_coverage_frontier` (list of dicts for every comparator in `(method, "option_a_partial_pool", "latest_three_max", "all_six_max", "pooled_legacy", "calibrated_lw", "historical_d1_replay")` with `method, ff_rate, fa_rate, success_coverage, declarations, achievable, boundary_coverage, feasible, passed`) AND top-level equal-field macro `risk_coverage_frontier` across the 3 variables (reporting mean `ff_rate`, mean `fa_rate`, mean `success_coverage`, total `declarations`/`achievable`, and `all_variables_feasible`).
4. Update `SPEC_SHA256` and `DOCUMENT_SHA256` in `scripts/v2/verify_phase2d_preregistration.py` to match the updated `configs/phase2d_e1_australia_spec.json` and `docs/phase2d_e1_australia_preregistration_v1.md`, and update/expand `tests/test_v2_phase2d_protocol.py` for G3 canonical budget enforcement (including rejecting legacy `N`-based / non-canonical budgets!) and `risk_coverage_frontier` assertions.

---

## Mandatory Verification Commands (Run Before Finishing)
Run with single-threaded BLAS + PyArrow PYTHONPATH (`$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"`, `$env:PYTHONDONTWRITEBYTECODE="1"`, `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"`, `$env:OMP_NUM_THREADS="1"`, `$env:OPENBLAS_NUM_THREADS="1"`, `$env:MKL_NUM_THREADS="1"`):
1. `python scripts/v2/verify_phase2d_preregistration.py check-registry`
2. `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`
3. `python -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py`
4. `git diff --stat 745e96da -- sensingcompress/v2/data_loading.py sensingcompress/v2/decoders.py sensingcompress/v2/exposure_ledger.py sensingcompress/v2/phase2a.py sensingcompress/v2/phase2b.py sensingcompress/v2/phase2c_controls.py sensingcompress/v2/placement.py sensingcompress/v2/prior_forecast.py sensingcompress/v2/receipts.py sensingcompress/v2/representation.py sensingcompress/v2/scaling_protocol.py sensingcompress/v2/transformer_d4.py scripts/v2/run_stage3b_blind_freeze.py scripts/v2/run_phase2c_prescale_diagnostics.py scripts/v2/build_stage3b_roster_and_crosswalk.py scripts/v2/export_stage3b_descriptors.py` (MUST be empty!)

Write a concise English implementation report listing updated digests, exact fixes, and verification results.

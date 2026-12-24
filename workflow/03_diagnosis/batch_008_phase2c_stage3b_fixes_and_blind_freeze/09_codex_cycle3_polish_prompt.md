# Round 8 Cycle 3 Final Polish Contract (Closing Last 2 P1s + Empirical Real-Data `evd` Fallback Bound)

You are executing a tiny, surgical `workspace-write` polish pass on `sensing-compressibility` (`main` @ `932003a9`) to close the FINAL **2 P1s (`P1-01`, `P1-02`)** from `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/08_codex_final_clearance_report.md` (which already confirmed **`OPEN_P0_COUNT: 0`**!) PLUS one empirical real-data `R7-P1-05` refinement observed live on `usgs_mississippi_L1_q` (`N=2,508`, `638` exact degenerate eigenvalues at `1.0` under Linux OpenBLAS `0.3.27` / SciPy `1.13.1`).

Reply strictly in **English**. Do NOT touch network, SSH, `scheduleurm`, real data, or `batch_001`..`batch_007`. Do NOT create a git commit.

---

## Authorized File Whitelist (Edit ONLY These Files)
- `sensingcompress/v2/scaling_protocol.py`
- `sensingcompress/v2/representation.py`
- `tests/test_v2_phase2c_scaling_and_exposure.py`
- `tests/test_v2_stage3b_roster_and_freeze.py`
- `tests/test_v2_phase2c_sparse_production.py`

Leave `workflow/loop_active.json` untouched.

---

## Exact Required Fixes

### 1. `P1-01` — Reject Unlabelled `errors` Substitution Even When `standardized_baseline_scale` Is Present (`sensingcompress/v2/scaling_protocol.py:128-164`)
- Audit finding: When an unlabelled record has generic `errors` (e.g., from default physical projection joined back with a rotation descriptor that restores `standardized_baseline_scale`), `project_service_curve(row, "equal_site_standardized")` accepted it because `"standardized_baseline_scale"` was present even though `"standardized_errors"` was absent, substituting physical errors under a standardized freeze.
- Required fix in `project_service_curve(row, metric=None)`:
  - When `"metric" not in row` and target `metric == "equal_site_standardized"` and `"errors" in row` and `"standardized_errors" not in row`:
    - **REJECT immediately** with `ValueError("Cannot project unlabelled record with generic errors as equal_site_standardized without standardized_errors")`!
  - Preserve BOTH:
    - Descriptor-only standardized projection (`"errors" not in row` and `"standardized_baseline_scale" in row`, as in `export_frozen_predictions()` / `expand_descriptor_targets()`),
    - Dual-curve standardized projection (`"standardized_errors" in row` and `"standardized_baseline_scale" in row`), AND
    - Correctly labelled single-service standardized records (`row.get("metric") in ("standardized", "equal_site_standardized")` with `"errors" in row` and `"baseline_scale" in row`).

### 2. `P1-02` — Graceful Training-Side Unestimable Rotation Exclusion in Stage 3B Freezing (`sensingcompress/v2/scaling_protocol.py:670, 1073`)
- Audit finding: When a lower-scale L0/L1 training panel has a sentinel rotation with `0` observed validation cells (`unestimable_service=True` / `None` in `errors`), passing unmodified outputs of `mechanistic()` + `split_canonical_service_curves()` into `export_frozen_predictions()` / `export_frozen_predictions_suite()` crashed inside `_first_hit_at_threshold()` (`ValueError: Each budget needs a finite error and threshold`), failing `0/12` slices.
- Required fix in `export_frozen_predictions()` (and ensure `export_frozen_predictions_suite()` propagates it cleanly):
  1. Keep ALL `train` rows (including unestimable ones!) through `_normalize_evaluation()` and `_check_split()` so every training station/window identity still participates in exposure & transfer leakage checks.
  2. Before calling `_observation(r, endpoint)` on training rows, classify any training row whose service is explicitly unavailable/unestimable (exact same predicate used in scoring: `r.get("unestimable_service") is True`, OR `r.get("physical_cells") == 0` for physical, OR `r.get("standardized_sites") == 0` for standardized, OR `"errors" in r` containing `None`/non-finite values) as **unestimable** — NEVER right-censored!
  3. Exclude those `train_unestimable_indices` before `_observation()` / model fitting, and record explicit training denominators in `payload["fold"]`:
     - `train_total_count`: `len(train)`
     - `train_unestimable_indices`: list of excluded indices
     - `train_unestimable_count`: `len(train_unestimable_indices)`
     - `train_estimable_count`: `len(train) - len(train_unestimable_indices)`
     - `train_zero_hit_indices`: indices excluded due to observed climatology zero-hit
     - `train_indices`: indices actually used to fit positive-grid models (preserving exact existing semantics!).
  4. If zero estimable positive-grid training observations remain after exclusion (`not train_ids`), raise a clear `ValueError("No estimable positive-grid training observations remain after excluding unestimable and zero-hit rows")`!

### 3. Real-Data `R7-P1-05` `evd` Fallback Bound Refinement (`sensingcompress/v2/representation.py:14`)
- Empirical observation from `gpu1` (`OpenBLAS 0.3.27` / `SciPy 1.13.1`) on real `usgs_mississippi_L1_q` (`N=2,508` normalized river-tree Laplacian with `638` exact degenerate eigenvalues at `1.0` and `29` zero modes):
  - `eigh(..., subset_by_index=(0, k-1), driver="evr")` returned corrupted eigenvectors with residual `6.04e-03` (`evx`: `1.19`), which our `R7-P1-05` `_valid_eigenpairs()` guard accurately caught!
  - Full divide-and-conquer `eigh(..., driver="evd")` ran **faster** (`2.47s` vs `2.83s`) and achieved **`5.10e-15`** machine-precision residual, using only `50 MB` RAM — but was blocked by `DENSE_FALLBACK_MAX_N = 2048`.
- Required fix in `sensingcompress/v2/representation.py`:
  - Raise the declared production dense-fallback size bound from `DENSE_FALLBACK_MAX_N = 2048` to `DENSE_FALLBACK_MAX_N = 6144` (documented `~288 MiB` float64 matrix bound, covering all real L0/L1 networks up to `simbench_L1` `N=5,477` while still failing closed on unresolved giant `N > 6144` L2 matrices!).
  - Preserve `_valid_eigenpairs()` verification on BOTH subset and `evd` fallback, and preserve monkeypatching `DENSE_FALLBACK_MAX_N` in `tests/test_v2_phase2c_sparse_production.py`.

---

## Required Tests & Verification
1. Add regression tests for:
   - `P1-01`: Unlabelled record combining physical `errors` + descriptor `standardized_baseline_scale` (without `standardized_errors`) is REJECTED by `project_service_curve(..., "equal_site_standardized")`, while descriptor-only (`"errors"` absent) and dual-curve (`"standardized_errors"` present) projections succeed.
   - `P1-02`: Nested synthetic EEA L0/L1/L2 rehearsal where L1 rotation 1 has `0` observed validation sentinel cells (`unestimable_service=True`, `RMSE=None`): unmodified producer outputs pass through `export_frozen_predictions_suite()` cleanly across ALL `12/12` slices with `train_total_count=6, train_unestimable_count=1, train_estimable_count=5`, `0` L2 validation opens, AND a slice with ALL training rows unestimable raises `ValueError` cleanly!
   - `R7-P1-05`: Verify `DENSE_FALLBACK_MAX_N == 6144` and that a simulated `evr` residual failure on a degenerate tree-like matrix cleanly falls back to verified `driver="evd"` within bound and still raises `RuntimeError` above `DENSE_FALLBACK_MAX_N`.
2. Run the COMPLETE 13-module offline synthetic `pytest` suite (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs --tb=short -k "not real"`, single-threaded BLAS) and verify `0 failed, 0 skipped`.
3. Run `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Probes.py` (`exit 0`) and `git diff --check` (`exit 0`).

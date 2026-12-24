# Round 8 Cycle 2 Surgical Remediation Contract (Closing Final 1 P0, 2 P1, 1 P2)

You are executing a narrowly scoped `workspace-write` Cycle 2 remediation on `sensing-compressibility` (`main` @ `df019e0b`) to close EVERY remaining finding from `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/06_codex_reaudit_report.md`: **1 P0 (`P0-01`)**, **2 P1 (`P1-01`, `P1-02`)**, and **1 P2 (`P2-01`)**.

Reply strictly in **English**. Preserve ALL passing Cycle 1 behavior (including the 725-site producer-to-scoring rehearsal, 105 standard authorization checks, `variance_concentration()` `c_sigma`, `null_size_only_common_size_prior`, Q3 reversal partition, and USGS cache/attempt accounting). Do NOT touch network, SSH, `scheduleurm`, real data, or `batch_001`..`batch_007`. Do NOT create a git commit.

---

## Authorized File Whitelist (Edit ONLY These Files)
- `scripts/v2/run_phase2c_prescale_diagnostics.py`
- `sensingcompress/v2/scaling_protocol.py`
- `sensingcompress/v2/phase2c_controls.py`
- `tests/test_v2_stage3b_roster_and_freeze.py`
- `tests/test_v2_phase2c_scaling_and_exposure.py`
- `tests/test_v2_phase2c_prescale_diagnostics.py`

Leave `workflow/loop_active.json` untouched.

---

## Exact Required Fixes

### 1. `P0-01` — Active Manifest & Cryptographic Validation Archive Verification in ALL Prescale Modes (`scripts/v2/run_phase2c_prescale_diagnostics.py`)
- Audit finding: `run_phase2c_prescale_diagnostics.py` (`mechanistic`, `option-a-d4`, `grouped-d4-canary`, `d4-diagnostics`) checked recorded `partition_commitment_sha256` strings when available, but opened `val.npz` without verifying the actual `val.npz` file on disk against the active split manifest and frozen commitment (allowing both a replaced `val.npz` archive and a withdrawn panel removed from the active manifest).
- Required fix (mirroring `scripts/v2/run_phase2c_l0_controls.py:343-357`):
  - Before `_validation(panel, root)` is called for ANY L2 panel across ALL FOUR modes (`mechanistic`, `option-a-d4`, `grouped-d4-canary`, `d4-diagnostics`):
    1. Locate and load the active split manifest in `root` (using the same manifest discovery/resolution logic as `run_phase2c_l0_controls.py`, or accepting an explicit `--manifest-path` override when multiple manifests exist; fail closed with `ValueError` if missing, ambiguous, or if `f"{panel}/val.npz"` / `f"{panel}/train.npz"` / `f"{panel}/meta.npz"` is absent/withdrawn from `manifest["sha256"]`!).
    2. Require that the active manifest's `sha256[f"{panel}/val.npz"]` equals the frozen `partition_commitment_sha256` from the verified frozen predictions payload (fail closed if missing or mismatched!).
    3. Verify actual on-disk file digests via `receipts.verify(root / panel / filename, manifest["sha256"][f"{panel}/{filename}"])` for `train.npz`, `meta.npz`, AND `val.npz` BEFORE opening `_validation(panel, root)`!
  - Verify that replacing `val.npz` on disk (e.g., 2023 observations at 7x scale under an unchanged freeze) OR withdrawing the panel from the active manifest fails closed with `ValueError` and ZERO calls to `_validation()` across ALL FOUR prescale modes (`mechanistic`, `option-a-d4`, `grouped-d4-canary`, `d4-diagnostics`).

### 2. `P1-01` — Reject Cross-Service Reprojection of Labelled Single-Service Records (`sensingcompress/v2/scaling_protocol.py`)
- Audit finding: Passing an already-projected single-service record (e.g., `metric="physical"`, carrying `errors` and `baseline_scale` without `standardized_errors`) into `project_service_curve(row, "equal_site_standardized")` silently relabelled its physical errors as standardized errors and passed scoring under a standardized freeze.
- Required fix in `project_service_curve(row, metric=None)`:
  - Normalize both the existing `row.get("metric")` (if present) and the requested `metric` (`"standardized"` -> `"equal_site_standardized"`).
  - If `"metric" in row` AND `metric is not None` AND the requested canonical `metric` differs from the existing canonical `row["metric"]`:
    - **REJECT immediately** with `ValueError(f"Cannot reproject labelled {existing_metric} record as {metric}")`! (Do NOT silently reuse `errors` or `baseline_scale` from another service!)
  - Also, if `"metric" not in row` and `metric == "equal_site_standardized"` and NEITHER `"standardized_errors"` NOR `"standardized_baseline_scale"` is present while `"errors"` is present (i.e., an unlabelled physical-only single-curve record without dual standardized fields):
    - Reject with `ValueError("Cannot project unlabelled physical-only record as equal_site_standardized without standardized_errors and standardized_baseline_scale")`!
  - Preserve 100% of valid unlabelled dual-curve projections (`physical_errors` + `standardized_errors` + `baseline_scale` + `standardized_baseline_scale`, including when legacy `errors == physical_errors` is present) AND preserve valid same-service projections (e.g., `project_service_curve(phys_row, "physical")`, `project_service_curve(std_row, "equal_site_standardized")`, and `Round7_TierW_Probes.py::protocol()`!).

### 3. `P1-02` — Graceful Unestimable-Service Handling When a Sentinel Rotation Has Zero Observed Validation Cells (`sensingcompress/v2/scaling_protocol.py`, `sensingcompress/v2/phase2c_controls.py`)
- Audit finding: When a committed sentinel rotation has `0` observed validation cells (so RMSE entries in `physical_errors` / `standardized_errors` are `None` or non-finite), `build_outcome_records()` crashed inside `np.allclose()` (`TypeError: unsupported operand type(s) for -: 'NoneType' and 'NoneType'`), aborting scoring of the remaining estimable rotations.
- Required fix:
  - In `project_service_curve()`, `split_canonical_service_curves()`, and `build_outcome_records()`:
    - Compare arrays safely when `None` or non-finite values may appear in `errors`/`physical_errors`/`standardized_errors` (never crash with `TypeError` in `np.allclose`; check equal shape and elementwise `None` equality / finite `np.isclose`).
    - Explicitly detect when a projected outcome has missing/unavailable service observations (any `None` or non-finite error, or `physical_cells == 0` for `physical`, or `standardized_sites == 0` for `equal_site_standardized`): preserve EVERY frozen identity field, retain the raw curve/diagnostics, and mark `unestimable_service=True` and `unestimable_reason="no_observed_validation_targets"` (or `"incomplete_validation_curve"`).
  - In `score_frozen_predictions()` and `score_frozen_predictions_suite()`:
    - Still run ALL identity, digest, threshold, metric, and budget verification checks on EVERY target including unestimable ones!
    - Separate outcomes into three disjoint groups: `scored` (estimable positive-grid targets), `zero_hits` (estimable climatology hits), and `unestimable_indices` (targets with `unestimable_service=True` or `None`/non-finite raw errors).
    - **NEVER** classify an unavailable/unestimable service as right-censored (`no_hit=True`)!
    - Exclude `unestimable_indices` from numerical loss computation, score all remaining estimable targets cleanly (if `len(scored) == 0`, return `None`/`NaN` loss summaries cleanly without crashing), and report explicit denominators in the returned report: `n_targets`, `n_estimable`, `n_unestimable`, `unestimable_indices`, `n_zero_hits`, `n_scored`!
    - Ensure `score_frozen_predictions_suite()` aggregates across slices cleanly even when one rotation (or an entire slice) is unestimable, preserving scoring of all estimable rotations!

### 4. `P2-01` — Ordinary Non-Lexicographic Candidate Ordering in Authorized D4 (`scripts/v2/run_phase2c_prescale_diagnostics.py`)
- Audit finding: For ordinary (non-novel) descriptive/retrospective rotations with non-lexicographic station IDs (e.g., `bus_0, bus_10, bus_11` vs matrix order `bus_0, bus_2, bus_3`), `_d4_group()` compared `candidate_site_ids` by exact list order instead of set membership, rejecting valid authorized TAMU-style runs even though the candidate sets and installation prefixes matched identically.
- Required fix in `scripts/v2/run_phase2c_prescale_diagnostics.py`:
  - In `_d4_group()` (and verify consistency in `mechanistic()`):
    - Compare `candidate_site_ids` as duplicate-free sets (exact same cardinality and identical elements, e.g. `len(a) == len(b) == len(set(a)) and set(a) == set(b)`), AND verify `held_site_ids` equality and exact ordered prefix equality on `installation_order` (retained site IDs in exact placement order)!
    - Confirm authorized `option-a-d4` (all 3 rotations), `grouped-d4-canary`, and `d4-diagnostics` all pass cleanly on non-lexicographic `bus_0, bus_10, bus_11`-style ordinary rotations while STILL rejecting any altered candidate set membership, held set, or installation order!

---

## Required Tests & Verification
1. Add targeted regression tests covering EVERY one of the 4 items above:
   - Replaced `val.npz` archive (7x scale) AND withdrawn panel from active manifest rejected with `0` `_validation()` calls across ALL FOUR prescale modes (`mechanistic`, `option-a-d4`, `grouped-d4-canary`, `d4-diagnostics`).
   - Physical-only record reprojected as `equal_site_standardized` rejected (both labelled `metric="physical"` and unlabelled physical-only), while unlabelled dual curves still project cleanly (`15/15`).
   - Synthetic 3-rotation panel where rotation 1 has `0` observed validation cells (`RMSE=None`) completes `mechanistic()` -> `build_outcome_records()` -> `score_frozen_predictions_suite()`, classifies rotation 1 as `unestimable` (NOT right-censored), reports exact denominators (`n_targets=3, n_unestimable=1, n_estimable=2`), and scores rotations 0 and 2 cleanly.
   - Non-lexicographic TAMU-style ordinary rotations (`bus_0, bus_10, bus_11...`) pass authorized `option-a-d4` (all 3 rotations), `grouped-d4-canary`, and `d4-diagnostics`, while altered candidate membership or altered installation order still fails closed.
2. Run the COMPLETE 13-module offline synthetic `pytest` suite (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs --tb=short -k "not real"`, single-threaded BLAS) and confirm `0 failed, 0 skipped`.
3. Run `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Probes.py` (`exit 0`) and `git diff --check` (`exit 0`).

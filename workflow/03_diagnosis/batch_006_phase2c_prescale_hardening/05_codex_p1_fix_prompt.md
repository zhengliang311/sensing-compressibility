# Round 6 Pre-Execution P1/P2 Fix Pass (`batch_006_phase2c_prescale_hardening`)

Our Tier-L read-only code audit (`workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/04_codex_pre_exec_audit_report.md`) verified `0` P0 issues but reproduced **7 P1 issues** and **2 actionable P2 issues** across the merged Round 6 pre-scale-out build.

Please resolve **all 7 P1 findings (`P1-01` through `P1-07`) and `P2-01` / `P2-02`** cleanly in a single coherent pass inside `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`, adding deterministic regression tests that directly reproduce and lock down every single audit counterexample.

**Language & Safety Rules**:
- Respond strictly in **English**.
- Do NOT touch any locked confirmation windows (`NOAA GHCNh E1`, `USGS 2023-2024`, `EPA 2023-2024`, `LamaH 2016-2017` payload) or immutable `workflow/03_diagnosis/batch_001*`..`batch_005*` files.
- Do NOT run real-data experiments, remote SSH/SCP, or Scheduleurm jobs. Local execution is strictly offline synthetic unit/regression tests (`pytest -p no:cacheprovider`).
- Preserve all existing public dense APIs and legacy Round 5 tests (`214/214` currently passing) with zero regressions.

---

## Exact Fix Specifications

### 1. Fix `P1-02` & `P2-01` (`sensingcompress/v2/scaling_protocol.py` + `tests/test_v2_phase2c_scaling_and_exposure.py`)
- **P1-02 (Zero-inclusive first-hit index shift)**:
  - Separate zero-sensor climatology (`b == 0` / `climatology_passed: bool`) cleanly from the positive budget grid (`effective_budgets` strictly `> 0`) across `extract_first_hit_outcome`, `_observation`, hazard fitting, censored AFT fitting, and `evaluate_scaling_protocol`.
  - In `extract_first_hit_outcome(budgets, scores, threshold, ...)`: explicitly return `positive_budgets`, `climatology_passed` (if budget `0` was provided and passed, or `None` if `0` not provided), `first_hit_budget`, `positive_hit_index` (0-based index into `positive_budgets`, or `None` if right-censored or if budget `0` passed), AND keep `hit_index` unambiguous (or explicitly derive/validate the positive-grid index from `first_hit_budget` inside `_observation` and raise `ValueError` if an inconsistent index/budget pair is passed!).
  - Lock down the exact audit counterexample: `g = canonical_budget_grid(100)`, `x = g['effective_budgets']`, `o = extract_first_hit_outcome([0] + x, [1.0] + [0.4]*len(x), 0.5, 1)` MUST map to `first_hit_budget == 5` and positive-grid index `0` (`positive_budgets[0] == 5`), NOT `10`; and when budget `0` passes (`scores[0] <= threshold`), represent climatology hit explicitly without corrupting positive-budget indices.
- **P2-01 (Path A unseen hazard-step implicit `0.5` prior)**:
  - In `DiscreteFirstHitHazardModel.predict`: when a held-out grid has more positive budget steps than seen in training (`J_test > J_train`), carry forward the last fitted step intercept `alpha_[-1]` (instead of padding `0.0`, which created a spurious `0.5` conditional hazard per unseen step and jumped all-right-censored `38.1% -> 92.3%`), AND explicitly record `unseen_hazard_steps` in the prediction metadata.

### 2. Fix `P1-03` (`sensingcompress/v2/scaling_protocol.py` + `sensingcompress/v2/exposure_ledger.py` + `tests/test_v2_phase2c_scaling_and_exposure.py`)
- Wire physical-gauge alias crosswalk, parent-group/alias-component isolation, evaluation-label overlap rejection, and exposure-ledger checks directly into `evaluate_scaling_protocol` across ALL transfer schemes (`lopo`, `loprovider`, `lodomain`, `l0l1_to_l2`):
  - For every outer fold `(train_idx, test_idx)`, invoke `exposure_ledger.check_transfer_split_leakage` (or unified guard) checking: (a) disjoint `alias_component` / `parent_group` (when present), (b) disjoint `evaluation_labels` / overlapping physical station IDs across train and test, and (c) `DEV_EXPOSED` / `DEV_ONLY` embargo enforcement when `strict_confirmation=True`.
  - When `require_thinning_provenance=True` (default `True` for `l0l1_to_l2`, configurable for synthetic benchmarks), reject records missing explicit boolean `is_l2_derived_thinning` instead of silently defaulting to `False`, and ensure L2-derived records cannot leak into training folds of any transfer scheme (exclude or raise `ValueError` on overlap).
  - Lock down the exact audit counterexample (2 records with different `provider`, same `parent_group`/`alias_component`/`evaluation_labels`, `is_l2_derived_thinning=True` under `loprovider`): `evaluate_scaling_protocol` MUST reject/exclude the leaking fold rather than accepting `[train=1, test=0]`.

### 3. Fix `P1-04` (`sensingcompress/v2/representation.py` + `tests/test_v2_phase2c_sparse_production.py`)
- **Reproduced discrete count-data dense-vs-sparse parity failure**:
  - Establish a shared deterministic tie-breaking rule for neighbor selection used identically by BOTH dense `_neighbors` and sparse top-k neighbor builders (`sparse_layer_adjacencies` / Pearson, Lagged, Stability, Nonlinear MI):
    - Quantize/round candidate neighbor similarity scores to a deterministic tie grid (e.g., `1e-12` or `np.round(scores, 12)`) before top-k selection, and break exact ties deterministically by ascending column index `j` (never leaving boundary tie ordering to arbitrary `np.argpartition` / BLAS ULP drift!).
    - Ensure that for continuous non-tied signals (all existing tests), behavior matches existing tests with zero regressions, AND for discrete Poisson count signals (`rng(123).poisson(0.2, (120, 100))`, repeated columns, zero-variance columns), dense `layers(z, W)` and `sparse_layers(z, W, block_size=17)` match to `< 1e-12` across ALL 5 layers (`physical`, `pearson`, `mi`, `lagged`, `stability`), AND downstream `P2_phys` & `P2_std` placement orders match **100% identically** (`0` index flips, RMSE diff `< 1e-12`).
  - Add a dedicated discrete Poisson count + repeated-signal parity regression test in `tests/test_v2_phase2c_sparse_production.py` reproducing the exact audit counterexample (`seed=123, N=100, T=120, Poisson(0.2)` + repeated columns).

### 4. Fix `P1-05` (`sensingcompress/v2/placement.py` + `scripts/v2/benchmark_phase2c_d4_and_l2.py` + `tests/test_v2_phase2c_sparse_production.py`)
- **CSR covariance integration failure (`TypeError: sparse array length is ambiguous`)**:
  - Update `sensingcompress/v2/placement.py` (`fit_covariance`, `_fused`, `_inverse`, and any helper calling `len(graph)` or `graph + beta * np.eye(...)`) to natively support both dense `np.ndarray` AND `scipy.sparse.spmatrix` / `sparray` Laplacians (`n = graph.shape[0]`, adding `beta` onto the diagonal via `scipy.sparse.eye(n, format="csr")` or sparse-to-dense conversion only at the exact dense matrix inversion boundary without breaking sparse APIs).
  - Remove the duplicate private `_sparse_fusion` workaround in `scripts/v2/benchmark_phase2c_d4_and_l2.py` and call `placement.fit_covariance` directly on `fit_representation(..., sparse_graph_layers=True).L`!
  - Extend `--mode sparse-parity` (and `tests/test_v2_phase2c_sparse_production.py`) to verify **end-to-end dense-vs-sparse parity through `fit_representation` -> `placement.fit_covariance` -> `P2_phys`/`P2_std` orders -> retention curve -> Q3 decision calls (`option_a` & `option_b`)**!

### 5. Fix `P1-06` & `P2-02` (`sensingcompress/v2/phase2c_controls.py` + `scripts/v2/run_phase2c_prescale_diagnostics.py` + `tests/test_v2_phase2c_prescale_mechanisms.py`)
- **P1-06 (Q3 achieved-budget alignment)**:
  - Before computing `option_b_regime_envelope`, `latest_three_max`, `all_six_max`, or `delete_one_block_sensitivity` across calibration origins, align historical origin residuals strictly by **achieved budget count** (matching each final achieved budget `b` to the corresponding achieved budget `b` in each historical origin, recording which origins matched/were missing for `b`, and preserving original origin IDs rather than indexing blindly by positional array index!). Raise or drop unaligned entries explicitly with full audit counts (never silently mixing a 3-sensor historical residual into a 7-sensor final envelope!).
  - Add a synthetic regression test with `[1, 3, 3]` historical achieved budgets vs `[1, 3, 7]` final achieved budgets verifying zero cross-budget contamination.
- **P2-02 (Direct recency-equivalence counts)**:
  - Retain compact direct pairwise comparison counters between `option_b_regime_envelope` and `latest_three_max` (and `all_six_max`) inside `phase2c_controls.py` and `run_phase2c_prescale_diagnostics.py`: `upper_bound_exact_match_count / total`, `decision_exact_match_count / total`, `median_layout_exact_match_count / total`, `max_abs_upper_diff`.

### 6. Fix `P1-01` (`sensingcompress/v2/scaling_protocol.py` + `scripts/v2/run_phase2c_prescale_diagnostics.py` + `tests/test_v2_phase2c_prescale_mechanisms.py`)
- Wire `canonical_budget_grid(n_candidates)` cleanly into `scripts/v2/run_phase2c_prescale_diagnostics.py` (tagging every diagnostic output with explicit `budget_convention` metadata: `"round5_legacy_ceil_total"` for historical comparability outputs AND `"canonical_supported_floor_with_anchors"` for canonical scaling-protocol outputs, plus evaluating/emitting canonical-grid budget curves alongside Round 5 comparability curves so downstream scaling ingestion uses `canonical_budget_grid` directly!).

### 7. Fix `P1-07` & Avoidable Training-Prep RAM Spike (`sensingcompress/v2/data_loading.py`, `sensingcompress/v2/representation.py`, `scripts/v2/benchmark_phase2c_d4_and_l2.py`, `tests/test_v2_phase2c_sparse_production.py`)
- **P1-07 (Qualification silent skip)**:
  - In `scripts/v2/benchmark_phase2c_d4_and_l2.py`: add `--require-all-ok` CLI flag (exiting non-zero if ANY requested row has `status != "ok"` or `restart_exact_match is not True` in `production-l2` mode) AND keep `--max-ram-gb` explicitly configurable (default `12.0` is fine for local dev, while remote `gpu2`/HPC passes `--max-ram-gb 48 --require-all-ok`). Never report a `skipped` row as qualified.
- **Memory-spike reduction (Section 5.2 of audit)**:
  - In `sensingcompress/v2/data_loading.py` (`window_stats` / observed scale calculation) and `sensingcompress/v2/representation.py` (`standardize_window`), compute column-wise mean/variance and standardization in bounded column chunks (e.g., 512 columns at a time) when `Y.size >= 1_000_000`, avoiding the 4× simultaneous `T×N` float64 `np.where(valid, Y - mean, 0.)` temporary peak (`11.64 GiB` -> `~6 GiB` at `T=35,136 × N=10,458`) while remaining numerically identical (`< 1e-14`) to the unchunked formula!

---

## Mandatory Verification Before Finishing
1. Run all 3 Round 6 test files (`tests/test_v2_phase2c_scaling_and_exposure.py`, `tests/test_v2_phase2c_prescale_mechanisms.py`, `tests/test_v2_phase2c_sparse_production.py`) -> **0 failures, 0 skips**.
2. Run the full offline synthetic v2 test suite (`tests/test_v2_*.py -k "not real"`, `-p no:cacheprovider`) -> **0 failures, 0 skips**.
3. Run an inline verification snippet directly testing ALL 7 audit counterexamples (`P1-01`..`P1-07` + `P2-01` + `P2-02`) and print exact pass receipts.
4. Provide a concise English completion summary listing modified files, counterexample verification results, and test counts.

# Neon Surgical Harness Prompt — Workstream P3-A & P3-B (Full-Portfolio Q5 Fault Robustness, L2 Summary Extractor & PeMS L2 Additive Wrapper)

Reply strictly in **English**.

## 1. Strict File Whitelist & Non-Contamination Contract
- You are working inside an isolated git worktree (`work/phase3-q5-l2`) of `sensing-compressibility`.
- **ZERO modifications allowed** to any existing file in `sensingcompress/v2/`, `scripts/v2/`, `configs/`, `tests/`, `paper/`, or `workflow/03_diagnosis/batch_001..017/`. Every file you create MUST be strictly new (100% additive):
  1. `sensingcompress/v2/phase3_fault_robustness.py`
  2. `scripts/v2/run_phase3_fault_robustness.py`
  3. `scripts/v2/extract_phase3_l2_summary.py`
  4. `scripts/v2/materialize_phase3_pems_l2.py`
  5. `tests/test_phase3_fault_robustness.py`
- Do NOT run real-data experiments locally (only fast synthetic `pytest` unit tests!).

## 2. Exact Technical Specifications

### A. `sensingcompress/v2/phase3_fault_robustness.py` & `scripts/v2/run_phase3_fault_robustness.py`
Inspect `sensingcompress/v2/placement.py`, `sensingcompress/v2/phase2a.py`, `sensingcompress/v2/phase2c_controls.py`, `sensingcompress/v2/decoders.py`, `sensingcompress/v2/representation.py`, and `scripts/v2/run_round2_hardening.py` first so you reuse existing verified functions (`a_optimal`, `block_a_optimal`, `mi_greedy`, `sentinel_rotations`, `fit_covariance`, `conditional_predict`, `phase2a._prefix`, `phase2c_controls.selection_cohort`, etc.) identically!

Implement a clean, fast, exact, zero-leakage full-portfolio Q5 Fault Robustness & Accuracy-Redundancy Pareto module:
1. **Strict Train-Only Fitting (No Validation Peeking)**:
   - Load ONLY `train.npz` and `meta.npz` during fitting (never touch `val.npz` until all placements, leverage rankings, and design/eval block footprints are finalized).
   - Compute training prefix `fit = phase2a._prefix(train, len(train.y))`, support mask `fit.support`, normalized physical graph Laplacian `L = laplacian(W_phys, normed=True).tocsr()`, and fused covariance `cov_std = placement.fit_covariance(fit.z, L if sparse_layers else L.toarray(), params).std` with default `params = {"fusion": "precision_raw", "weight": 0.15, "beta": 0.01}` (matching `run_phase2c_prescale_diagnostics.py` and allowing CLI override).
   - Use exact `sentinel_rotations` (and grouped `voltage_group_ids` / `group_ids` for FeederBW panels via `phase2c_controls.selection_cohort` or metadata check so zero group leakage occurs).
   - Compute adaptive multilayer basis `rep` (or physical basis when `--sparse-layers` is used on L2) cleanly so `P1_weighted_qr` (energy-weighted spectral modes) is available on every panel (and `legacy_qr` on panels with dense/available raw basis; gracefully skip `legacy_qr` with explicit `status="skipped_l2_sparse"` ONLY when `N > 3500` dense raw eigendecomposition is prohibitive, while keeping `P2_phys`, `P2_std`, `P4_010`, `P4_020`, `P4_030`, `P5_block_a_opt`, `MI`, `spatial_coverage`, `random_5seed` on EVERY panel including `N=10,458`!).
2. **Generalized Disjoint Block-Outage Hazard Generator (`disjoint_panel_hazards(W_phys, coords, site_ids)`)**:
   - Strictly deterministic, training-metadata-only, independent of placement and validation data!
   - If `coords` is finite (`coords is not None` and `np.isfinite(coords).all()`): compute great-circle distance matrix (or for `N > 4000`, compute distances on-the-fly from selected centers to all sites to avoid `O(N^2)` RAM!). Wait: **CRITICAL FOR L2 (`N=10,458`)**: NEVER allocate an `N x N` dense distance matrix when `N > 3000`! Compute greedy maximin centers iteratively (`12` rows of length `N`, `O(12*N)` memory and `< 0.05s`!) for BOTH haversine coords AND unweighted BFS shortest-path hops (`scipy.sparse.csgraph.shortest_path(..., indices=[c])`!).
   - Calibrate footprint radius `r` strictly from the 12 center distance profiles so the median footprint covers ~10% of sites (`target_frac = 0.10`, clamped so every footprint has `>= 3` sites and `<= 25%` of sites; for discrete hop graphs choose smallest integer hop `h >= 1` whose median neighborhood fraction is `>= 0.06` and `<= 0.25`, falling back cleanly to exact BFS top-`round(0.10 * N)` nearest nodes if a single hop jumps from `<3%` to `>35%` so block outages are well-calibrated across all network diameters!).
   - Split the 12 maximally separated centers strictly into **6 design footprints** (`centers[0::2]`) and **6 held-out evaluation footprints** (`centers[1::2]`). Log exact `radius_type` (`km` or `hops` or `bfs_knn`), `radius_value`, footprint sizes, and exact design-vs-eval Jaccard/overlap fraction!
3. **Competing Train-Only Placements** (at canonical operational fractions `fractions = (0.05, 0.10, 0.20, 0.30, 0.50)` capped at `effective_b <= len(candidates)`, plus `b = 0` climatology):
   - `P2_phys`: `a_optimal(cov_std, candidates, p_fail=0.0, max_budget=b_max, target_weights=fit.target_var)`
   - `P2_std`: `a_optimal(cov_std, candidates, p_fail=0.0, max_budget=b_max, target_weights=fit.support.astype(float))`
   - `P4_010`: `a_optimal(cov_std, candidates, p_fail=0.10, max_budget=b_max, target_weights=fit.target_var)`
   - `P4_020`: `a_optimal(cov_std, candidates, p_fail=0.20, max_budget=b_max, target_weights=fit.target_var)`
   - `P4_030`: `a_optimal(cov_std, candidates, p_fail=0.30, max_budget=b_max, target_weights=fit.target_var)`
   - `P5_block_a_opt`: `block_a_optimal(cov_std, candidates, [[]] + design_footprints, [0.5] + [0.5/len(design_footprints)]*len(design_footprints), max_budget=b_max, target_weights=fit.target_var)`
   - `MI`: `mi_greedy(cov_std, candidates, max_budget=b_max)`
   - `spatial_coverage`: greedy maximin coverage computed with `O(b * N)` memory (NO `N x N` distance matrix on `N > 3000`!)
   - `random_5seed`: 5 deterministic permutations (`rng_seed = 20261223 + s`, `s = 0..4`), averaged at each `(budget, regime)`.
   - `P1_weighted_qr`: pivoted QR on energy-weighted eigenvectors when `N <= 3500` (optional `--skip-qr-above 3500` flag).
   - **Performance check for L2 (`N=5k..10k`)**: Ensure `_schur_order` / `a_optimal` / `block_a_optimal` / `mi_greedy` work cleanly and track exact wall-clock & peak RSS! Note: for `P5_block_a_opt` with 6 design footprints + 1 normal case = 7 scenarios (`7 * 10000 * 9000 * 8B = 5.0 GB` RAM, easily fits in 180 GB RAM!). Allow `--max-budget-cap` (default None = full 50% grid!) and `--rotations 0` or `0,1,2`.
4. **Fast Exact Outage Evaluation on Validation Sentinels (Zero Approximation!)**:
   - Open `val.npz` ONLY after all orders, leverage rankings, and footprints are sealed.
   - Use identical fixed `D1` decoder (`conditional_predict` with `cov_std`, `mu`, `sd`, `nonnegative`, unsupported zeroing matching `phase2b._predict` / `run_round2_hardening.py`).
   - **Important Optimization**: To avoid redundant `(T, N)` full-network matrix multiplications when scoring ONLY sentinel columns `H`, verify `conditional_predict` computes ONLY sentinel outputs `H` (or implement exact `_predict_sentinels(cov_std, fit, y_val, mask_val, S_live, H)` that produces **bit-for-bit identical** predictions on `H` to `phase2b._predict` while being 10× faster because `|H| = 0.1 * N`! Unit-test exact parity `max_abs_diff <= 1e-11` against `phase2b._predict`!).
   - Score **both** `physical_rmse` (observed sentinel cells in physical units) AND `equal_site_standardized_rmse` (equal weight over supported observed sentinels) across all **4 regimes**:
     1. `normal` (`0%` outage)
     2. `random_persistent`: `p_out in (0.10, 0.20, 0.30)`, `n_seeds = 10` (default, CLI configurable). For each seed `s = 0..9`, drop `k_drop = int(round(p_out * len(S)))` positions sampled deterministically with `np.random.default_rng(20261231 + s * 1009 + int(round(p_out*100)))` on indices `0..len(S)-1` so every placement faces the exact same paired outage indices at each `(b, p_out, s)`!
     3. `targeted_leverage`: for each placement `S` at budget `b`, compute the **training-only** single-sensor leave-one-out posterior trace increase $\Delta_j = \mathrm{tr}(\tilde\Sigma_{V\mid S\setminus\{j\}}) - \mathrm{tr}(\tilde\Sigma_{V\mid S})$ (which has exact closed-form Schur/precision formula from $A = \tilde\Sigma_{SS}^{-1}$ and $B = \tilde\Sigma_{VS} A$: removing column $j$ increases trace by $\|B_{:, j}\|_W^2 / A_{jj}$ — **exact `O(b^2 + N*b)`**, ZERO loops over `b` inversions!! Verify this exact closed-form identity via unit test against brute-force leave-one-out matrix inversions to `<= 1e-10`!). Drop top `round(0.10 * b)` and top `round(0.20 * b)` highest-leverage retained sensors!
     4. `block_eval`: for each of the 6 held-out evaluation footprints `F_k`, remove `S ∩ F_k` and score on `H`, recording per-footprint RMSE, `mean_rmse`, `worst_footprint_rmse`, `mean_degradation`, and `mean_fraction_lost`.
   - Compute summary tables in output JSON:
     - `curves`: every `(rotation, placement, b, regime)` metric
     - `pareto_summary`: width-integrated physical & standardized RMSE under `normal`, `random_10`, `random_20`, `random_30`, `leverage_10`, `leverage_20`, `block_eval_mean`, `block_eval_worst` for every placement, plus exact pairwise deltas of `P4_*` and `P5_block_a_opt` vs `P2_phys` and `MI` (normal cost vs outage gain = Accuracy–Redundancy Pareto tradeoff!).
   - CLI (`scripts/v2/run_phase3_fault_robustness.py`): accepts `--splits-root` (repeatable), `--panels` (comma-separated), `--rotations` (default `0`), `--fractions` (default `0.05,0.10,0.20,0.30,0.50`), `--outage-seeds` (default `10`), `--sparse-layers`, `--threads` (default `4`), `--out-dir`, `--skip-existing` (idempotent resume!). Writes atomic `q5_<panel>.json` + `.sha256` receipt!

### B. `scripts/v2/extract_phase3_l2_summary.py`
- Read-only extractor taking `--mech-json` (repeatable) and `--descriptors-json` (`stage3b_l2_descriptors.json`) and optional `--custody-dir`, verifying SHA-256 of every input file, and producing a compact JSON matching the exact schema of `batch_008/results/l0_l1_20panel_compact_summary.json` (`d_eff`, `c_sigma`, `scale_cv`, `K_optw`, `K_phys`, `K_phys_only`, `matched_rewiring` full block with 25-seed stats & empirical p-value, `curves_summary` across `P2_phys`/`P2_std`/`MI`/`random` at all budgets for both physical and standardized RMSE, and `q3` summary) so all 6 existing L2 panels have 100% Stage 1 + Stage 2 parity with L0/L1 and ZERO `NR` entries!

### C. `scripts/v2/materialize_phase3_pems_l2.py`
- Clean additive CLI script that materializes ONLY `pems_04050607_mainline_L2` (`2026-04-13..2026-05-03`, 21 dev days: 14 train + 7 val, strictly asserting ZERO files with dates `>= 2026-05-04` exist in `--pems-dev-dir`!) by reusing `_pems_district`, `_panel`, `pems_graph`, and `verify_panel_builder_invariance` from `scripts/v2/materialize_stage3a_hpc.py` (ZERO edits to `materialize_stage3a_hpc.py`!).
- Writes `out_root/pems_04050607_mainline_L2/{meta.npz, train.npz, val.npz}` + `pems_l2_manifest.json` with SHA-256 digests and `future_row_invariance` audit proof!

### D. `tests/test_phase3_fault_robustness.py`
Comprehensive fast offline synthetic pytest covering:
1. Exact parity (`<= 1e-11`) between fast `_predict_sentinels` and `phase2b._predict` (with missing masks & nonnegativity).
2. Exact parity (`<= 1e-10`) between fast closed-form leave-one-out leverage ranking $\|B_{:,j}\|_W^2 / A_{jj}$ and brute-force matrix inversion loop.
3. `disjoint_panel_hazards` on BOTH coordinate panels and graph-hop panels (verifying zero validation access, deterministic output, reasonable footprint sizes, no `N x N` dense distance allocation path).
4. End-to-end synthetic Q5 run (`N=60`, `T=120`) verifying all 9 placements, all 4 outage regimes, Pareto summary, idempotent `--skip-existing`, atomic JSON + SHA-256 write, and zero NaN/Inf.
5. `extract_phase3_l2_summary.py` unit test on mock `mechanistic_*.json` + `stage3b_l2_descriptors.json`.
6. `materialize_phase3_pems_l2.py` unit test on synthetic 4-district PeMS 21-day files (and asserting fail-closed rejection if any `2026_05_04` file is present in `--pems-dev-dir`!).

## 3. Acceptance & Reporting
Run `pytest tests/test_phase3_fault_robustness.py -q` and `git status -s` + `git diff --stat` (verifying ZERO modified tracked files, ONLY the 5 new whitelisted files). Return a concise English engineering report with exact test counts and verified invariants.

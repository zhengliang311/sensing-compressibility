# Neon Surgical Fix Harness (Fix Cycle 1) — Workstreams P3-A, P3-B, P3-C

Reply strictly in **English**.

You are closing Tier-L Read-Only Codex audit findings in an isolated git worktree (`work/phase3-fix-abc`).
**Strict File Whitelist** — modify ONLY these Phase 3 files (ZERO edits to any historical frozen `5d82fe94` file!):
1. `sensingcompress/v2/phase3_fault_robustness.py`
2. `scripts/v2/run_phase3_fault_robustness.py`
3. `scripts/v2/extract_phase3_l2_summary.py`
4. `scripts/v2/materialize_phase3_pems_l2.py`
5. `tests/test_phase3_fault_robustness.py`
6. `sensingcompress/v2/phase3_d4_scalable.py`
7. `tests/test_phase3_d4_scalable.py`

## Mandatory Fixes to Implement & Test

### 1. Close `P0-01` & `P1-01` & `P1-10` & `P1-09` (`phase3_fault_robustness.py` & `run_phase3_fault_robustness.py`)
- **`P0-01` (Adaptive multilayer Laplacian + decoupled placement/decoder covariance)**:
  - Inspect `sensingcompress/v2/phase2a.py` (`fit_decoupled_model` / lines 73-123) and `sensingcompress/v2/phase2c_controls.py` (`fit_prescale_mechanisms`).
  - Replace the single hardcoded physical-Laplacian fixed-param covariance in `phase3_fault_robustness.py` with the **exact frozen training-only adaptive multilayer Laplacian $\bar L_w$ + decoupled placement/decoder covariance selection**!
  - Specifically:
    - When `sparse_layers=False` (or `N <= 3000`): compute adaptive multilayer weights `w` strictly on inner training split via `rep.choose_weights(...)`, build combined multilayer Laplacian $\bar L_w = \text{rep.combine}(\text{layers}, w)$, and run decoupled CV (`pl.tune_decoupled_covariance(...)` + `pl.select_standardized_p2_cv(...)` on inner training folds, matching `phase2c_controls.fit_prescale_mechanisms`!) to obtain distinct `decoder_cov` (for `D1` evaluation), `placement_cov` (for `P2_phys`, `P4_*`, `P5_block_a_opt`, `MI`, and training leverage ranking!), and `std_placement_cov` (for `P2_std`), falling back cleanly to `DEFAULT_PARAMS` ONLY if inner CV fails due to degenerate tiny synthetic fold, and recording exact `covariance_selection_mode`, `layer_weights`, `decoder_params`, `placement_params`, and `std_placement_params` in the output JSON!
    - When `sparse_layers=True` (large L2 panels `N > 3000`): match `phase2c_controls.fit_prescale_mechanisms(..., sparse_graph_layers=True)` cleanly (using sparse CSR multilayer/physical graph layers + training-only decoupled CV with bounded RAM, never silently dropping decoupled selection!). Verify in unit tests that `decoder_cov` and `placement_cov` can differ and that `val.npz` is NEVER opened during adaptive layer weighting or decoupled CV!
- **`P1-01` (FeederBW sentinel cohort alignment)**:
  - Reuse `controls.selection_cohort(train, weather)` (passing `weather` loaded from `origin_weather_graphs.json` when `controls.is_feederbw(train, panel)` is True, matching `run_phase3_decoders_d4.py` and `run_phase2c_prescale_diagnostics.py` identically!) for `N <= 3000`, and keep `_streamed_rotations` strictly for `N > 3000` (non-FeederBW L2 panels). Add a unit test verifying exact sentinel cohort parity with `controls.selection_cohort`!
- **`P1-10` (Input split identity in `--skip-existing`)**:
  - Record `train_npz_sha256`, `meta_npz_sha256`, and `val_npz_sha256` (or file size + mtime + SHA-256 of `train.npz`/`meta.npz`/`val.npz`) in `q5_<panel>.json`, and require exact match on `--skip-existing` so rematerialized splits NEVER reuse stale outputs!
- **`P1-09` (Across-panel paired win matrix aggregator)**:
  - Add a clean helper `aggregate_q5_portfolio(panel_jsons)` (and CLI flag `--aggregate-dir <dir> --aggregate-out <json>` in `run_phase3_fault_robustness.py`) that builds the across-panel paired win matrices (`wins / losses / ties`, mean/median relative RMSE deltas, normal-cost vs outage-gain Pareto table) across any set of completed `q5_*.json` panel outputs! Add a unit test verifying aggregation across multiple synthetic panels.

### 2. Close `P0-02` (`disjoint_panel_hazards` in `phase3_fault_robustness.py`)
- **Zero unreachable members**: Restrict every center's candidate members strictly to finite-distance nodes (`np.isfinite(row)`). NEVER put an `inf`-distance isolated node into a footprint! If a center is isolated (`finite_count < 3`), exclude isolated components (`component_size < 3`) from center selection (choosing centers only from components with `>= 3` sites, falling back gracefully only if the whole graph has no component `>= 3`). Assert `max(unreachable_counts) == 0` in tests!
- **Calibrate hop radius toward 10%**: Among integer hops `h >= 1` whose median coverage lies in `[0.06, 0.25]`, pick the hop whose median coverage is **closest to `0.10`** (NOT simply the first hop `>= 0.06`!). Fall back to `bfs_knn` (`k = round(0.10 * n)` within finite reachable nodes) only if no integer hop lies in `[0.06, 0.25]`.
- **Enforce Disjoint Design vs Evaluation Membership**:
  - First form the 6 design footprints (`centers[0::2]`, target size per footprint calibrated to ~10% of sites, capped at `<= floor(0.25 * n)`). Let `design_union` be the union of all 6 design footprints.
  - For each of the 6 evaluation centers (`centers[1::2]`): select its footprint strictly from **finite-distance nodes NOT in `design_union`** (`available = sites[finite & ~in_design_union]`), taking all nodes within `radius` (capped at `maximum`, or up to `min(target_size, len(available))` nearest finite nodes outside `design_union` if within-radius count `< 3`!).
  - Guarantee **`overlap_sites == 0` (`jaccard == 0.0`, `overlap_fraction == 0.0`)** whenever at least `3` finite non-design sites exist in each evaluation center's component! Log `disjoint_enforced: True`, `overlap_sites`, `overlap_fraction`, and `jaccard`.
  - Add unit tests on a 60-node path, a 10,458-node path (verifying hop radius near 10% coverage & 0 overlap), a 10,458-node geographic grid (verifying 0 overlap!), and a 59-node path + 1 isolated node (verifying `0` unreachable members!).

### 3. Close `P1-07` & `P1-08` (`scripts/v2/extract_phase3_l2_summary.py`)
- **`P1-07`**: Export ALL placements present in `canonical_curves` (including `P2_std__true_std_cv`, `P2_phys`, `P2_std`, `MI`, `random` — ALL 15 canonical curves per panel, zero silent omissions!).
- **`P1-08`**: When `--remote-ledger-txt` (or `--expected-export-sha256` / `--custody-dir`) is supplied, ALWAYS enforce unconditional verification against the pinned ledger/custody SHA-256 (fail closed on any mismatch — never conditionally skip verification when canonical digest differs!).

### 4. Close `P2-01` (`scripts/v2/materialize_phase3_pems_l2.py`)
- Stamp explicit metadata fields in both `meta.npz` metadata and `pems_l2_manifest.json`:
  - `"phase3_role": "post_stage3b_l2_extension"`
  - `"alters_frozen_stage3b_5l2_score": false`
  - `"historical_5l2_freeze_sha256": "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"`

### 5. Close `P1-05` (`sensingcompress/v2/phase3_d4_scalable.py`)
- Add a clean Jacobi-preconditioned Conjugate Gradient solver (`rtol=1e-8`, exact matrix-free matvec `Phi.T @ (Phi @ v) + alpha * v`) as the automatic fallback in `ScalableDecoder` whenever BOTH `T_eff > 12000` AND `p > 12000` (or when `--d3-solver cg` / `solver="cg"` is requested), so even an extreme 80% L2 budget NEVER forms a `13 GB` dense Gram matrix!
- Add a unit test in `tests/test_phase3_d4_scalable.py` verifying CG parity `max_abs_diff <= 1e-6` against direct Cholesky on `D3_inst`, `D3_lag`, and `D3_graph`!

## Verification
Run `pytest tests/test_phase3_fault_robustness.py tests/test_phase3_d4_scalable.py -q`, `git status -s`, and verify `0` diff in all frozen historical files. Return a concise English summary of every closed finding.

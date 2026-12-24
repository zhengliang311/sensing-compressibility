# Round 7 Stream 7B — Round 6.1 Spectral Multiplicity, Dual Curves, Sparse Runner Propagation & 7-Variant D4 Canary (`R6.1-P1-03`, `R6.1-P1-04`, `R6.1-P1-05`)

Please implement the exact Round 6.1 fixes for `R6.1-P1-03`, `R6.1-P1-04`, and `R6.1-P1-05` prescribed in `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Review.md` and reproduced by `Round6_PathA_Probes.py`.

**Language & Strict File Whitelist Rules**:
- Respond strictly in **English**.
- You may ONLY edit files within this exact whitelist (zero edits to `scaling_protocol.py`, `exposure_ledger.py`, or `test_v2_phase2c_scaling_and_exposure.py` — owned by sibling Stream 7A!):
  1. `sensingcompress/v2/representation.py`
  2. `sensingcompress/v2/placement.py`
  3. `sensingcompress/v2/phase2a.py`
  4. `sensingcompress/v2/phase2c_controls.py`
  5. `sensingcompress/v2/transformer_d4.py`
  6. `scripts/v2/run_phase2c_l0_controls.py`
  7. `scripts/v2/run_phase2c_prescale_diagnostics.py`
  8. `tests/test_v2_phase2c_prescale_mechanisms.py`
  9. `tests/test_v2_phase2c_sparse_production.py`
- Do NOT touch any locked confirmation windows, `batch_001`..`batch_006` artifacts, or run any remote/real-data jobs.
- Preserve all existing public dense/legacy APIs and pass the full offline v2 suite (`-k "not real"`, `-p no:cacheprovider`) with 0 failures and 0 skips.

---

## Exact Required Fixes

### 1. Spectral Degenerate-Eigenvalue `K95` Boundary Closure (`representation.py` + `tests/test_v2_phase2c_sparse_production.py`, closes `R6.1-P1-04`)
- Reproduce and fix Astra Pro's exact counterexample from `Round6_PathA_Probes.py`:
  - Four disconnected 400-node cycles (`N = 1,600`, so `3 * 512 < 1600` genuinely exercises the partial `eigsh` branch!), training signal alternating `[1, -1, -1, 1]` across components, validation signal common-mode `ones(1600)`.
  - Previously, cutting at `K95` inside the 4-dimensional repeated zero-eigenvalue space gave `K95 = 4` vs `2` and validation retention `1.0000` vs `0.1064` depending on arbitrary rotation of the degenerate eigenspace!
- Fix BOTH dense (`_k95` / `fit_representation`) and partial (`sparse_basis_and_bandwidth`):
  - Pass eigenvalues `evals` into `_k95_with_ties(energy, evals, tie_tol=1e-8)` (keeping `_k95(energy)` backwards-compatible for callers that don't pass `evals`, and upgrading `fit_representation` + `sparse_basis_and_bandwidth` to use the tie-aware version!).
  - When the cumulative 95% energy cutoff lands at index `k_raw` (`1`-based), check whether `|evals[j] - evals[k_raw - 1]| <= tie_tol * max(1.0, abs(evals[k_raw - 1]))` for subsequent eigenvalues `j >= k_raw`; if so, **expand `k_resolved` to include the ENTIRE tied eigenspace** (and in `sparse_basis_and_bandwidth`, if the tied cluster hits the end of the currently computed partial spectrum, request additional modes so the complete tied block is resolved!).
  - Record `k_raw_before_tie`, `k_resolved`, `boundary_multiplicity`, `boundary_gap`, and `expanded_for_tie` in the spectral diagnostics dict!
  - Add deterministic tests in `tests/test_v2_phase2c_sparse_production.py`:
    - Exact 4 disconnected 400-node cycles (`N = 1,600`): BOTH dense and partial `eigsh` MUST return `K95 == 4` and validation retention **`1.0000`** (`abs(diff) < 1e-12`)!
    - Solver-independent basis-rotation test (`[u, v]` vs `[v, u]` in the 4D nullspace): BOTH basis orderings MUST return `K95 == 2` (complete tied block) and identical validation retention **`1.0000`**!
    - Near-degenerate graph test above `N = 1,536` verifying partial `eigsh` matches dense `eigh` to `< 1e-12`!

### 2. Dual Physical & Equal-Site Standardized Canonical Curves (`phase2c_controls.py` + `tests/test_v2_phase2c_prescale_mechanisms.py`, closes `R6.1-P1-03`)
- In `phase2c_controls.py` canonical curve exporter (`canonical_curves`):
  - Export **BOTH** physical RMSE (`errors` / `physical_errors`, with `baseline_scale` = physical training climatology RMSE) **AND** equal-site standardized RMSE (`standardized_errors`, with `standardized_baseline_scale` = equal-site standardized training climatology RMSE) at EVERY canonical budget including `b = 0` climatology, for BOTH `P2_phys` and `P2_std` (`P2_std__true_std_cv`)!
  - Record `standardized_sites` and unsupported target counts explicitly on every curve.
  - Note: Stream 7A is updating `canonical_budget_grid` defaults to `(0, 1, 2, 5, 10, 20, 40)` capped at `floor(max_frac * n_cand)`. In `phase2c_controls.py`, call the supplied `scaling_grid(n_cand)` cleanly without hardcoding old anchor assumptions so merging Stream 7A + 7B works seamlessly!

### 3. Sparse Backend Propagation Through the Scientific Runner (`phase2a.py`, `phase2c_controls.py`, `placement.py`, `run_phase2c_l0_controls.py`, `run_phase2c_prescale_diagnostics.py`, closes `R6.1-P1-05`)
- Thread `sparse_graph_layers: bool = False` cleanly through:
  - `phase2a.py` (`fit_phase2a` / representation + CV helper calls),
  - `phase2c_controls.py` (`fit_prescale_mechanisms` / Q3 / representation / controls),
  - `scripts/v2/run_phase2c_l0_controls.py` (`--sparse-layers` CLI flag, default `False`),
  - `scripts/v2/run_phase2c_prescale_diagnostics.py` (`--sparse-layers` CLI flag, default `False`).
- Record `realized_backend: "sparse_csr" | "dense"` in output metadata/receipts.
- Add an end-to-end synthetic parity test verifying that `run_phase2c_l0_controls` / `fit_prescale_mechanisms` with `sparse_graph_layers=True` matches `sparse_graph_layers=False` across CV selections, placement orders, service curves, and Q3 decisions!

### 4. Explicit 7-Variant `D4` Manifest, Constrained-Only Scoring & Grouped CUDA Canary Mode (`transformer_d4.py` + `run_phase2c_prescale_diagnostics.py`)
- In `sensingcompress/v2/transformer_d4.py`:
  - Define explicit `D4_OPTION_A_7_NAMES = ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only", "D4_spatial_only_no_history", "D4_topology_constrained", "D4_signed_readout")` (preserving `D4_ALL_NAMES` (6) and `D4_EXTENDED_NAMES` (8) untouched for legacy compatibility!).
  - In `score_d4_suite` / per-seed metrics, compute and log:
    - `constrained_only_rmse` (RMSE restricted strictly to sentinels whose mask actually constrained accessible sites, or `None` if 0 constrained),
    - `fallback_only_rmse` (RMSE restricted strictly to fallback sentinels where $k$-hop mask fell back to full support, or `None` if 0 fallback),
    - `sentinel_negative_weight_mass_mean` & `sentinel_negative_weight_mass_max` (for `D4_signed_readout`).
- In `scripts/v2/run_phase2c_prescale_diagnostics.py`:
  - Add `--mode grouped-d4-canary` (alongside existing `mechanistic` and `d4-diagnostics`):
    - Evaluates the exact **`D4_OPTION_A_7_NAMES`** 7-variant suite (default `--epochs 80`, `--seeds 3`, configurable `--budget-fracs 0.20,0.50` so we can verify up to 50% retention as required by Astra Pro!) on FeederBW grouped 28-sentinel (`feederbw_4ch_p_mean` + `feederbw_4ch_abs_p_mean` sharing identical retained layout) and `lamah_ce_L0_q_aspub`,
    - Computes **`D1` (`graph_reg_lmmse`) and `D3` (`causal_st_graph_ridge`)** on the EXACT SAME sentinel IDs, masks, and retained sets for direct comparison,
    - Supports `--compare-cpu` (or `--device cuda` / `--device cpu`) so we can run paired CUDA + CPU parity receipts on `gpu2` with per-seed stop epochs, `cuda_peak_mb`, wall time, and constrained-only vs fallback-only RMSE!

---

## Mandatory Verification Before Finishing
1. Run `pytest -p no:cacheprovider -q tests/test_v2_phase2c_prescale_mechanisms.py tests/test_v2_phase2c_sparse_production.py` -> **0 failures, 0 skips**.
2. Run the full offline v2 suite (`tests/test_v2_*.py -k "not real"`, `-p no:cacheprovider`) -> **0 failures, 0 skips**.
3. Verify Astra Pro's exact `N = 1,600` 4-cycle degenerate spectral counterexample + basis-rotation test and print exact numbers in English.

# Neon Surgical Harness Prompt — Round 6 Stream C: Production-Path Sparse-Layer Memory Refactor & `N=10,458` Qualification (`P1-07`)

**Role**: Eliminate the 10-simultaneous-dense-matrix memory bottleneck in `representation.py` (`~8.15 GiB` at `N=10,458`) and upgrade `benchmark_phase2c_d4_and_l2.py` to qualify the ACTUAL production 5-layer representation + covariance + placement + restart path with stage-level failure logging and dense-vs-sparse scientific parity. Reply strictly in **English**.

## File Whitelist (STRICT — Do NOT touch any file outside this list!)
1. `sensingcompress/v2/representation.py`
2. `scripts/v2/benchmark_phase2c_d4_and_l2.py`
3. NEW: `tests/test_v2_phase2c_sparse_production.py`

## Anti-Drift & Backward-Compatibility Rules
- **100% Backward Compatibility**: Do NOT break ANY existing test in `tests/test_v2_*.py` (all 164 existing tests MUST remain green!). Preserve existing `layers(Z, W_phys)`, `combine(Ls, w)`, `choose_weights(...)`, `fit_representation(...)`, `retention(...)`, `proposition_one()` behavior and return types for existing callers.
- NEVER modify `placement.py`, `phase2c_controls.py`, `transformer_d4.py`, `scaling_protocol.py`, or `exposure_ledger.py` (owned by Streams A & B!).
- Never touch `batch_001`–`batch_005`.

## Exact Technical Specification

### 1. `sensingcompress/v2/representation.py` (Eliminate 10 Dense $N \times N$ Float64 Matrices)
1. **Chunked Sparse 5-Layer Graph Construction (`sparse_layer_adjacencies` & `sparse_layers`)**:
   - Implement `sparse_layer_adjacencies(Z, W_phys, *, block_size=512)` returning 5 **`scipy.sparse.csr_matrix`** symmetric adjacency matrices `(physical, pearson, nonlinear, lagged, stability)` **WITHOUT EVER allocating an $N \times N$ dense matrix!**
     - `physical`: keep `W_phys` as `csr_matrix` (float64).
     - `pearson` & top-64 `screen`: compute row chunks `x[i0:i1].T @ x` (`(block_size, N)`) to extract top-64 `abs(corr)` neighbors AND top-8 positive `corr` neighbors directly into sparse COO/CSR, symmetrizing with `W.maximum(W.T)`!
     - `nonlinear` (histogram MI): compute histogram MI strictly on the upper-triangular sparse `screen` CSR pairs `(i, j)` (identical 16-bin quantile lookup table as `_mutual_information`), keep top-8 positive per row into CSR, symmetrize with `.maximum(.T)`!
     - `lagged` (partial $R^2$): compute `auto` diagonal (`O(T*N)`) and compute lag & concurrent correlation ONLY on the sparse `screen` pairs `(i, j)` in row chunks, keep top-8 positive per row into CSR, symmetrize with `.maximum(.T)`!
     - `stability`: for each of the 5 chronological splits `np.array_split(Z, 5)`, compute chunked top-8 positive Pearson CSR adjacency and accumulate `((A_b > 0).astype(float) / 5.0)` in sparse CSR!
   - Implement `sparse_laplacian(W_csr) -> scipy.sparse.csr_matrix` computing exact symmetric normalized Laplacian $I - D^{-1/2} W D^{-1/2}$ in sparse CSR!
   - Implement `sparse_layers(Z, W_phys, *, block_size=512) -> list[scipy.sparse.csr_matrix]`.
   - Implement `combine_sparse(Ls_csr, w) -> scipy.sparse.csr_matrix`.
   - **Exact Equivalence Verification**: On any moderate `N` (e.g., `N=60..200`), `sparse_layers(Z, W_phys)` converted `.toarray()` MUST match dense `layers(Z, W_phys)` to `< 1e-12` (handling tie-breaks identically or documenting exact float precision; verify `max_abs_diff < 1e-12` on continuous non-tied signals)!
2. **Sparse-Aware Spectral Decomposition & Adaptive `eigsh` Parity (`sparse_basis_and_bandwidth`)**:
   - Implement `sparse_basis_and_bandwidth(L_csr, Z_fit, *, target_energy=0.95, k_init=512, k_step=256, k_max=None)`:
     - Computes low-frequency eigenvectors via `scipy.sparse.linalg.eigsh(L_csr, k=k, which="SM", ...)` (or shift-invert / `sigma=-1e-6, which="LM"` with safe fallback to `which="SM"` when needed, ensuring fast convergence on sparse normalized Laplacians!).
     - **Adaptive $K$ Growth Guard (Resolves Astra Pro's EPA `K=921` Warning!)**: Checks cumulative retained training energy `sum(energy[:k])`; if `< target_energy` and `k < k_max`, grows `k` (or switches to dense `eigh` if `k_max` exceeds sparse efficiency threshold) and logs `k_requested`, `k_resolved`, `energy_captured`, `used_sparse`, `truncated_below_target: bool` — NEVER silently truncating below 95% energy!
   - Also allow `fit_representation(..., sparse_graph_layers=False)` (default `False` for 100% backward compatibility; when `sparse_graph_layers=True`, constructs the 5 graph layers and Laplacians in sparse CSR and forms only ONE combined Laplacian at a time, releasing intermediates cleanly with `gc.collect()`!).
   - Also implement `rewire_degree_preserving_sparse(W_csr, rng) -> scipy.sparse.csr_matrix` (working directly on sparse edge lists without `W.toarray()` so rewiring at `N=10,458` takes `< 5 MiB` instead of `875 MiB`!).

### 2. `scripts/v2/benchmark_phase2c_d4_and_l2.py` (Production-Path Qualification & Stage Telemetry)
1. **Stage-Level Failure & Memory Instrumentation**:
   - Add `faulthandler.enable()` AND write a live stage-progress JSON heartbeat (`stage_progress.json`, flushed to disk BEFORE and AFTER each stage!) inside worker subprocesses so if ANY future large size terminates abruptly (`BrokenProcessPool`), the exact failing size, active stage, last RSS, and exit code / signal are permanently recorded on disk (NEVER `failure_category=UNKNOWN` blind!).
2. **New `--mode production-l2` (Production-Path Memory, Runtime & Restart Qualification)**:
   - Profiles the **ACTUAL** production path (`sparse_layers(Z, W_phys)` -> `combine_sparse` -> spectral `eigsh` / `eigh` -> covariance / Ledoit-Wolf + sparse-Laplacian fusion -> A-optimal placement at max budget -> cold-restart state round-trip) at realistic target dimensions (supporting `--sizes`, `--train-rows`, e.g., `N=1000, 2000, 5000, 10458` with configurable `--train-rows 2000` or `35136`, `--max-budget-frac 0.70`, `--sparse-layers`, `--threads`).
   - Measures and records per-stage `wall_seconds`, `stage_rss_mb` (current RSS via `/proc/self/status` `VmRSS` on Linux or `peak_rss_mb`), `cumulative_peak_rss_mb`, `layer_nnz` across all 5 layers, and `restart_exact_match: bool`.
3. **New `--mode sparse-parity` (Dense-vs-Sparse Scientific Parity Verifier)**:
   - At matched sizes (e.g., `N=200, 600, 1000`), compares full dense `layers` + dense `eigh` vs `sparse_layers` + `sparse_basis_and_bandwidth` through:
     - `max_abs_laplacian_diff` across all 5 layers;
     - `K_std` & `K_optw` exact integer equality;
     - `R1_std_eq` & `R2_std_optw` validation retention `max_abs_diff`;
     - Downstream `P2_phys` & `P2_std` placement order exact match / Jaccard AND validation RMSE `max_abs_diff`!
   - Keep existing `--mode d4-canary` and `--mode l2-memory` 100% backward-compatible!

### 3. `tests/test_v2_phase2c_sparse_production.py`
Write deterministic synthetic unit tests verifying:
- `sparse_layers(Z, W_phys)` matches dense `layers(Z, W_phys)` to `< 1e-12` across all 5 layers (`physical`, `pearson`, `nonlinear`, `lagged`, `stability`) and `combine_sparse` matches dense `combine` to `< 1e-12`!
- `rewire_degree_preserving_sparse` preserves exact degree sequence, edge-weight multiset, symmetry, and zero self-loops without densifying!
- `sparse_basis_and_bandwidth` adaptive $k$ growth captures `>= 95%` energy even when `k_init < K_true` (specifically testing `k_init=10` when true `K=25` so it MUST grow and match dense `K` exactly!).
- `fit_representation(..., sparse_graph_layers=True)` matches dense `fit_representation(...)` on `K_raw`, `K_std`, `K_optw`, `d_eff`, `d95`, and validation retention!
- `benchmark_phase2c_d4_and_l2.py --mode production-l2` (small synthetic `N=80,160`) and `--mode sparse-parity` (`N=80`) run cleanly, write `stage_progress.json`, and achieve exact parity (`0` discrepancies).
- Verify ALL 164 existing offline tests remain 100% green (`pytest tests/test_v2_*.py -k "not real"`).

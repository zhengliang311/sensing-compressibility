# Neon Surgical Harness Prompt — Workstream P3-C (Zero-Approximation Scalable GPU D4 & Full-Portfolio D1/D2/D3/D4 Runner)

Reply strictly in **English**.

## 1. Strict File Whitelist & Non-Contamination Contract
- You are working inside an isolated git worktree (`work/phase3-d4-scalable`) of `sensing-compressibility`.
- **ZERO modifications allowed** to any existing file in `sensingcompress/v2/`, `scripts/v2/`, `configs/`, `tests/`, `paper/`, or `workflow/03_diagnosis/batch_001..017/`. Every file you create MUST be strictly new (100% additive):
  1. `sensingcompress/v2/phase3_d4_scalable.py`
  2. `scripts/v2/run_phase3_decoders_d4.py`
  3. `tests/test_phase3_d4_scalable.py`
- Do NOT run real-data experiments locally (only fast synthetic `pytest` unit tests!).

## 2. Exact Technical Specifications

Inspect `sensingcompress/v2/transformer_d4.py`, `sensingcompress/v2/decoders.py`, `sensingcompress/v2/placement.py`, `sensingcompress/v2/phase2a.py`, `sensingcompress/v2/phase2c_controls.py`, and `scripts/v2/run_phase2c_prescale_diagnostics.py` thoroughly before coding.

### A. `sensingcompress/v2/phase3_d4_scalable.py`
Build an exact, mathematically equivalent, memory-scalable implementation of `CausalGraphTemporalTransformer` + linear decoders (`D1`, `D2`, `D3_inst`, `D3_lag`, `D3_graph`) that handles ALL network scales from L0 ($N=55$) up to L2 ($N=10{,}458$, $b \le 5{,}229$) on an 11 GB CUDA GPU (`node007` / `gpu2`) with **ZERO approximation, ZERO subsampling, and ZERO architectural drift**:

1. **Exact Sparse-Safe `ScalableCausalGraphTemporalTransformer`**:
   - Supports all 7 Option A variants (`D4_full`, `D4_graph_free`, `D4_shuffled_graph`, `D4_temporal_only`, `D4_spatial_only_no_history`, `D4_topology_constrained`, `D4_signed_readout`) plus `D4_matched_random_mask`.
   - **CRITICAL FIX #1 (Zero Dense `N × N` Allocation on Sparse Graphs)**:
     - When `L` is `scipy.sparse`, NEVER call `L.toarray()`!
     - Extract nonnegative adjacency in sparse CSR: `adj_csr = (-L).maximum(0).tocsr()` (eliminating zeros).
     - For `D4_shuffled_graph`: generate the EXACT same permutation `order = torch.randperm(N, generator=torch.Generator().manual_seed(seed)).numpy()` and permute CSR indices `adj_csr = adj_csr[order][:, order]`.
     - Compute `edges = adj_csr[:, S].toarray().astype(np.float32)` (shape `(N, b)`, NOT `(N, N)`!). Compute `bias` identically: `2 * edges / edges.amax(1, keepdim=True).clamp_min(1e-6)` (zeroed for `D4_graph_free`/`D4_temporal_only`).
     - For `TOPOLOGY_CONSTRAINED` / `MATCHED_RANDOM_MASK`: compute exact `k_hops` reachability via CSR matrix multiplication `(step @ mask_s_float) > 0` where `step = (adj_csr > 0).astype(np.float32) + sparse.eye(N, format="csr", dtype=np.float32)` and `mask_s` has shape `(N, b)`! Zero dense `N × N` matrix ever formed!
   - **CRITICAL FIX #2 (On-the-Fly Mini-Batch Window Extraction — Exact Equivalence, < 400 MB VRAM at `N=10,458`)**:
     - Do NOT materialize the full `(T, b, h+1, 3)` float32 tensor in GPU memory!
     - Keep only `z_s` (`(T, b)`, float32) and `m_s` (`(T, b)`, bool) on device (`35,136 × 5,229 × 4B = 735 MB` max, or keep `z_s`/`m_s` on CPU when `T*b > 1e8` and transfer each mini-batch's `(batch_size + h, b)` slice to GPU!).
     - Provide helper `extract_windows_for_rows(z_s, m_s, row_indices, history, spatial_only)` that builds the EXACT `(len(row_indices), b, h+1, 3)` window tensor (with identical `x`, `m`, and `age = (t - (m * t).cummax(-1).values) / (h + 1)` semantics!) strictly for the current mini-batch `row_indices`!
     - Preserve the EXACT parameter initialization order (`project`, `position`, `query`, `key`, `value`, `spatial`), `AdamW`, chronological early-stopping split (`val_fraction=0.15`, `patience=6`), `torch.randperm(len(train_idx), generator=gen)`, and `score_d4` streaming inference so that on any identical input, `fit_d4_scalable` and `score_d4_scalable` match frozen `transformer_d4.fit_d4` and `transformer_d4.score_d4` to **`max_abs_diff <= 1e-5`** (exact floating-point parity!).
   - Also support returning BOTH physical RMSE AND equal-site standardized RMSE on sentinel targets `H` (and optional `constrained_only` / `fallback_only` breakdown matching `run_phase2c_prescale_diagnostics.py`).

2. **Exact Scalable Linear Decoders (`D1`, `D2`, `D3_inst`, `D3_lag`, `D3_graph`)**:
   - Inspect `sensingcompress/v2/decoders.py` carefully so every linear baseline (`D1_graph_reg_lmmse`, `D2_tikhonov`, `D3_inst`, `D3_lag`, `D3_graph`) matches the exact mathematical formulation of `decoders.py`!
   - **Scalability for `D2` (`tikhonov`) on L2 (`N=10,458`)**: Ensure `D2` uses sparse CSR Cholesky / `spsolve` (`scipy.sparse.linalg.spsolve` on the unobserved submatrix of `L + reg * I`) instead of dense `N × N` Cholesky when `L` is sparse and `N > 2500`! Verify exact parity `<= 1e-8` against `decoders.py` on synthetic graphs (including disconnected components!).
   - **Scalability for `D3` (`D3_inst`, `D3_lag`, `D3_graph`) on L2 (`N=10,458, b=5,000, lags=4 -> p=25,000`)**:
     - Notice in `decoders.py`, `D3` fits regularized ridge regression with design matrix `Phi` of shape `(T_eff, p)` (where `p = b * (lags + 1) + 1` or standardized zero-mean without intercept — check `decoders.py` exact code!) predicting all targets (or sentinel targets `H` plus graph smoothing!).
     - When `p <= 2500`, run the exact direct Cholesky solve from `decoders.py`.
     - When `p > 2500` (e.g., L1/L2 large budgets): use **exact Woodbury / Dual Ridge** when `T_eff < p` (`(Phi @ Phi.T + alpha * I)^{-1}` size `T_eff × T_eff`, or chunked/batched GPU `torch.linalg.solve` / preconditioned Conjugate Gradient on `(Phi.T @ Phi + alpha * I) W = Phi.T @ Y` with `rtol=1e-7`, solving directly on `device="cuda"` when GPU is available — a `5000 × 5000` float64/float32 matvec on CUDA takes milliseconds!).
     - **CRITICAL**: Always verify exact equivalence (`max_abs_diff <= 1e-5`) between the scalable solver and `decoders.py`'s reference `D3_inst`, `D3_lag`, and `D3_graph` (including graph smoothing `(I + gamma * L)^{-1}` computed via exact sparse `spsolve` when `L` is sparse!) on synthetic tests!

### B. `scripts/v2/run_phase3_decoders_d4.py`
Clean CLI runner for remote `scheduleurm` dispatch on `node007` (CUDA) and `gpu2` (CUDA):
- Arguments:
  - `--splits-root` (repeatable)
  - `--panels` (comma-separated panel names)
  - `--rotations` (default `0`; supports `0,1,2`)
  - `--budget-fracs` (default `0.10,0.20,0.50`)
  - `--variants` (default all 7 `D4_OPTION_A_7_NAMES`, or subset)
  - `--linear-baselines` (default `D1,D2,D3_inst,D3_lag,D3_graph`)
  - `--seeds` (default `3`, starting at `20261222`)
  - `--epochs` (default `80`), `--batch-size` (default `64`), `--patience` (default `6`), `--device` (default `cuda`), `--threads` (default `4`), `--sparse-layers`
  - `--out-dir`, `--skip-existing` (idempotent per-panel-rotation resume!), `--ckpt-dir` (optional per-budget checkpoint resume so long L2 runs can resume mid-panel cleanly if interrupted!).
- Strict train-only fit -> placement via `P2_phys` (exact same `precision_raw, w=0.15, beta=0.01` & `sentinel_rotations` as `run_phase2c_prescale_diagnostics.py` so Round 9 anchor panels match seamlessly!) -> fit all linear baselines + D4 variants -> open `val.npz` ONCE -> score BOTH physical RMSE and equal-site standardized RMSE on sentinels `H` + subset-aligned (`constrained_only` / `fallback_only`) metrics + peak VRAM/RSS + wall seconds.
- Writes atomic `phase3_d4_<panel>_r<rot>.json` + `.sha256` receipt!

### C. `tests/test_phase3_d4_scalable.py`
Fast offline synthetic pytest suite covering:
1. **Bit-for-bit / Tight-Tolerance Parity vs Frozen `transformer_d4.py`**: Run ALL 7 Option A variants (+ `D4_matched_random_mask`) on synthetic data (`N=36, T=80, b=8`) using BOTH dense and sparse CSR `L`, asserting `max_abs_diff <= 1e-5` on forward outputs, trained weights, stop epochs, and validation RMSE compared directly against `sensingcompress.v2.transformer_d4.fit_d4` & `score_d4`!
2. **Exact Parity of Scalable `D2` (sparse CSR `spsolve`, including disconnected graphs!) and Scalable `D3` (`D3_inst`, `D3_lag`, `D3_graph` via dual/CG + sparse smoothing)** vs `sensingcompress.v2.decoders.Decoder` (`max_abs_diff <= 1e-5`)!
3. **Strict Causality & Zero Future Leakage Test**: Perturb future timestamps `t > t0` in `val.npz` and verify predictions at `t <= t0` change by `0.0`!
4. **Large-Sparse Smoke Test (CPU, `N=1200, b=120, T=60, epochs=2`)**: Verify CSR sparse path runs with low RSS and zero dense `N × N` conversion.
5. **CLI Runner End-to-End Test**: Run `run_phase3_decoders_d4.py` on a temporary synthetic split (`meta.npz`/`train.npz`/`val.npz`), verifying JSON schema, SHA-256 receipt, both physical & standardized RMSE, and `--skip-existing` idempotent resume.

## 3. Acceptance & Reporting
Run `pytest tests/test_phase3_d4_scalable.py -q` and `git status -s` + `git diff --stat` (verifying ZERO modified tracked files, ONLY the 3 new whitelisted files). Return a concise English engineering report with exact test counts and verified parity tolerances.

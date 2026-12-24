# Round 8 Real-Data Edge-Case Remediation (`representation.py` + `run_phase2c_l0_controls.py`)

You are applying two narrowly scoped, empirically discovered real-data fixes on `sensing-compressibility` (`main` @ `d5fa1bf1`):

1. **Real `webtris_major_motorways_L1` (`3,105` sites) subnormal Gaussian bridge (`min_nz = 4.941e-324`) in `sensingcompress/v2/representation.py`**:
   - In real `webtris_major_motorways_L1`, `freeway_topology` creates a `4.941e-324` edge weight between distant motorway sensors, so `connected_components()` merges them into one component while the component actually has a second numerical zero mode (`<= eps`) and causes `ARPACK` `ArpackNoConvergence` or `values.min() <= np.finfo(float).eps` inside `_positive_modes()`.
   - Additionally, `_low_modes()` line 643 still had a hardcoded `driver="evd" if n <= 2048 else "evr"` without `_valid_eigenpairs` verification.
2. **Real `feederbw_4ch_*` canonical level mapping in `scripts/v2/run_phase2c_l0_controls.py`**:
   - `feederbw_4ch_p_mean`, `feederbw_4ch_s_mean`, `feederbw_4ch_abs_p_mean`, `feederbw_4ch_mean_abs_p` lack an `_L0` suffix in their panel names, causing `_canonical_level()` to raise `ValueError: feederbw_4ch_p_mean: missing or ambiguous panel level []` during `build_stage3b_roster_and_crosswalk.py` and `run_stage3b_blind_freeze.py`.

Reply strictly in **English**. Do NOT create a git commit. Do NOT touch network, SSH, `scheduleurm`, real data, or `batch_001`..`batch_007`.

---

## Authorized File Whitelist (Edit ONLY These Files)
- `sensingcompress/v2/representation.py`
- `scripts/v2/run_phase2c_l0_controls.py`
- `tests/test_v2_phase2c_sparse_production.py`
- `tests/test_v2_stage3b_roster_and_freeze.py`

Leave `workflow/loop_active.json` untouched.

---

## Exact Required Changes

### 1. Deflated Verified Dense Fallback & `ArpackError` Handling (`sensingcompress/v2/representation.py`)
- Add a clean helper `_deflated_dense_fallback(lap, k, zero)`:
  - Checks `n = lap.shape[0]; if n > DENSE_FALLBACK_MAX_N: raise RuntimeError(...)` (preserving the exact `DENSE_FALLBACK_MAX_N` memory bound!).
  - Materializes `dense = lap.toarray(order="F") if sparse.issparse(lap) else np.array(lap, dtype=float, copy=True, order="F")`.
  - If `zero is not None`: computes `shift = 1.0 + float(np.linalg.norm(dense, ord=np.inf))` and forms `shifted = dense + shift * np.outer(zero, zero)` so `zero` is shifted strictly above the spectrum while the entire orthogonal complement `zero^\perp` is preserved identically!
  - Calls `vals, vecs = _eigh(shifted if zero is not None else dense)`, takes `vals_k, vecs_k = vals[:k], vecs[:, :k]`, and verifies `_valid_eigenpairs(dense, vals_k, vecs_k, k)` AND (if `zero is not None`) `np.max(np.abs(zero @ vecs_k)) <= 1e-10`! Raises `RuntimeError` if invalid.
  - Returns `vals_k, vecs_k`.
- In `_positive_modes(lap, k, zero)`:
  - Wrap BOTH `sparse.linalg.eigsh(...)` calls (initial solve and complement-deflation loop) in `try ... except sparse.linalg.ArpackError:` -> return `_deflated_dense_fallback(lap, k, zero)`!
  - When `_valid_eigenpairs(lap, values, u, k, norm_inf)` fails OR `values.min() <= np.finfo(float).eps` (a numerical sub-machine-precision zero/Fiedler mode inside a weakly bridged component):
    - If `n <= DENSE_FALLBACK_MAX_N`: return `_deflated_dense_fallback(lap, k, zero)`!
    - Otherwise (when `n > DENSE_FALLBACK_MAX_N` and `values.min() <= np.finfo(float).eps`): raise `RuntimeError("Unresolved zero mode after component deflation above dense fallback bound")`.
  - Also use `_deflated_dense_fallback(lap, k, zero)` when the complement-deflation loop fails `_valid_eigenpairs`.
  - In the `not _prefer_partial(n, k)` branch at the top of `_positive_modes()`: use the same `zero`-deflated `_eigh` when `zero is not None` so even in that branch the returned `k` vectors are guaranteed strictly orthogonal to `zero` when `lap` has multiple zero/near-zero modes!
- In `_low_modes(lap, k, *, graph=None)` line ~643 (the `not _prefer_partial(n, k)` branch):
  - Replace hardcoded `driver="evd" if n <= 2048 else "evr"` with verified solving: convert `dense = lap.toarray(order="F")`, if `k == n` or `n <= DENSE_FALLBACK_MAX_N` call `_eigh(dense)` (verified by `_valid_eigenpairs`!), else call `_checked_eigh_subset(dense, 0, k - 1)`.

### 2. Canonical L0 Mapping for `feederbw_4ch_*` (`scripts/v2/run_phase2c_l0_controls.py`)
- Extend `TAMU_LEVELS` (keeping `TAMU_LEVELS` exported for backward compatibility!) or add `KNOWN_PANEL_LEVELS` including:
  - `"feederbw_4ch_p_mean": "L0"`,
  - `"feederbw_4ch_s_mean": "L0"`,
  - `"feederbw_4ch_abs_p_mean": "L0"`,
  - `"feederbw_4ch_mean_abs_p": "L0"`,
  so `_panel_levels()` and `_canonical_level()` cleanly resolve all 4 Phase 2C FeederBW 4-channel panels to `"L0"`.

---

## Required Tests & Verification
1. Add regression tests in `tests/test_v2_phase2c_sparse_production.py`:
   - Construct a two-block graph joined by a subnormal `1e-300` (or `4.94e-324`) bridge edge (reproducing `webtris_major_motorways_L1`): verify `fit_representation(..., sparse_graph_layers=True)` matches dense `fit_representation(..., sparse_graph_layers=False)` to `< 1e-12` on `K_optw`, `K_std`, `d_eff`, `retention`, AND verify `_low_modes()` produces exact orthonormal `u.T @ u == I` (`< 1e-12`) and residual `< 1e-12`!
   - Test `ArpackNoConvergence` injection in `_positive_modes()` cleanly falls back to `_deflated_dense_fallback()` within `DENSE_FALLBACK_MAX_N` and raises `RuntimeError` above `DENSE_FALLBACK_MAX_N`.
2. Add regression test in `tests/test_v2_stage3b_roster_and_freeze.py`:
   - Confirm `_canonical_level("feederbw_4ch_p_mean", {}) == "L0"` (and all 4 `feederbw_4ch_*` channels) and `build_roster()` accepts `feederbw_4ch_p_mean` cleanly.
3. Run the COMPLETE 14-module offline synthetic `pytest` suite (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs --tb=short -k "not real"`, single-threaded BLAS) and verify `0 failed, 0 skipped` and `git diff --check` exit 0.

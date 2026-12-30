# Neon Surgical Harness Contract — Round 15 Fix Cycle 2 (Close Final 1 P0 + 2 P1 + 1 P2 Findings)

## Objective
Close ALL FOUR remaining findings from `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/02_codex_audit.md` (`P0-01`, `P1-03`, `P1-08`, `P2-01`) PLUS the two Linux/CONUS readiness improvements in §7 of `02_codex_audit.md` (native unmocked POSIX isolation test on Linux + grouped missing-mask lag-regression fast path), strictly within ONLY the 10 Round 15 files, re-pin `TIER2_SPEC_SHA256` & `TIER2_DOCUMENT_SHA256`, and pass all checks.

Reply in **English**.

---

## HARD INVARIANTS (ZERO EXCEPTIONS)

1. **ZERO DIFF ON ALL IMMUTABLE / EXISTING TRACKED FILES**:
   - Edit ONLY these 10 Round 15 files (0 diff bytes across ALL other tracked files including `47bedea2`, `745e96da`, `80c9343b`, `cd94ff8c...`, `batch_001`–`batch_014`):
     1. `configs/phase2d_tier2_hydrology_spec.json`
     2. `docs/phase2d_tier2_hydrology_preregistration_v1.md`
     3. `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
     4. `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
     5. `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
     6. `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
     7. `scripts/v2/verify_phase2d_tier2_hydrology.py`
     8. `scripts/v2/run_phase2d_tier2_hydrology_runner.py`
     9. `tests/test_v2_phase2d_tier2_hydrology.py`
     10. `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`
2. **STRICT SEALED-DATA BOUNDARY**: `"access": "sealed"`, ZERO network/provider/Tier-2/Tier-3 access. Python 3.10 compatibility maintained across all 7 Python files.

---

## EXACT REQUIRED FIXES

### 1. Close `P0-01` — Eliminate Common-Signal & Zero-Mode Weighted-Degree Confounding in Directed Mechanism Test
- **Root cause reproduced in `02_codex_audit.md`**:
  1. For `L_sym = I - D^{-1/2} W D^{-1/2}`, the zero eigenvector of component `C` is proportional to `D^{1/2} 1_C`. Rewiring alters individual weighted degrees, so even a spatially identical signal `y[t, i] = f(t)` (or `f(t) + iid noise`) retains slightly more zero-mode energy on `symmetrized` than on rewired graphs (`p = 1/26`), AND
  2. Downstream Chung stationary mass can reconstruct a spatially identical common signal ~2% better than reversed Chung (`0.3658` vs `0.3734`), producing a false-positive `directed_mechanism_passed == True` with ZERO directional propagation!
- **Exact mathematically airtight fix (both Q1 AND predictive reconstruction)**:
  1. **Q1 Topology Test strictly on Spatially Demeaned Non-Trivial Positive Modes (`Q1_spatial_nontrivial`)**:
     - Given standardized evaluation matrix `z` (`(T, N)`, missing/unsupported = `0`, with observed supported boolean mask `obs_sup`):
       - **Step A (Remove daily cross-sectional spatial common mode)**: For each day `t`, compute the mean `z_bar[t]` across all observed supported sites (`obs_sup[t]`), and set `z_perp[t, j] = z[t, j] - z_bar[t]` on observed supported sites (`0.0` elsewhere). If total squared norm `np.square(z_perp).sum() <= 1e-12` (zero spatial variation!), `Q1_spatial_nontrivial` is `None` (cannot pass!).
       - **Step B (Project strictly onto strictly-positive modes orthogonal to `ker(L_sym)`)**: Decompose each connected component `C` of `W_sym` via `linalg.eigh(L_sym_C)`:
         - For every component of size `>= 2`, drop the single zero mode (`lambda_0 <= 1e-10`, eigenvector `v_0` proportional to `sqrt(d_C)`), project `z_perp[:, C]` orthogonal to `v_0` (i.e., retain ONLY the strictly positive eigenvectors `V_+` with `lambda > 1e-10`, which equals `z_perp[:, C] @ V_+` directly since `V_+` is orthonormal and orthogonal to `v_0`!).
         - For isolated 1-node components (`lambda = 1.0 > 0`), retain their single eigenvalue `1.0` and projection `z_perp[:, c]`.
         - Let `total_pos_energy = sum(mode_energies_all_positive_modes)`. If `total_pos_energy <= 1e-12`, return `None`.
         - Let `n_pos = n - n_zero` (`n_zero = number of connected components with size >= 2`) and `k_pos = ceil(0.10 * n_pos)`. Merge all positive eigenvalues globally and evaluate `e1.tied_retention(pos_evals, pos_energies / total_pos_energy, k_pos)`!
       - **Why this is 100% immune to weighted-degree Jensen bias**: Zero modes `D^{1/2} 1_C` are completely removed AND daily cross-sectional common signals are removed before measuring topology retention!
       - Compare `symmetrized` `Q1_spatial_nontrivial` against all 25 `matched_rewired` `Q1_spatial_nontrivial` values via `Q1_topology_empirical_p = (1 + sum(null >= obs - 1e-12)) / 26` (retain `Q1_raw` & same-family `Q1_downstream_chung` / `Q1_reversed_chung` as diagnostics only!).
  2. **Causal Installed-Only Common-Mode Baseline (`common_mode_only`) in Predictive Mechanism Control**:
     - For every cell `(rotation, layout, fraction)` with installed sites `S` and held targets `H`:
       - Compute strictly from observed installed sensors `S` at day `t` (ZERO held-target leakage!):
         `z_bar_S[t] = mean(z[t, s] for s in S if obs[t, s])` (default `0.0` if no installed sensor observed at day `t`), and predict `y_hat_common[t, h] = max(0.0, mu[h] + sd[h] * z_bar_S[t])`!
       - Score `common_mode_only` identically alongside `downstream_directed`, `reversed_directed`, `symmetrized`, `covariance_only`, and `matched_rewired` (including paired bootstrap & spatial deletion uncertainty!).
     - Update `directed_mechanism_passed` in `spec.json`, `preregistration_v1.md`, and `phase2d_tier2_hydrology_harness.py`:
       - Require `Q1_topology_empirical_p <= 0.05` AND `symmetrized_Q1_spatial_nontrivial > mean(matched_rewired_Q1_spatial_nontrivial)`, **AND**
       - On D1 reconstruction NRMSE, require `downstream_directed` to achieve `>= 0.01` (`1%`) relative improvement over **ALL FOUR** comparators — **`reversed_directed`, `matched_rewired` (25-seed mean), `covariance_only`, AND `common_mode_only`** — on at least one of `{physical, equal_site_standardized}`, with at most `0.01` deterioration against EACH of those four comparators on the other service!
  3. **Mandatory Full-Pipeline Regression Tests (Reproduce BOTH Counterexamples from `02_codex_audit.md` §2!)**:
     - Add BOTH exact fixtures from `02_codex_audit.md` (128-node two-path distance-weighted forest with `eval_y = tile(10 + sin(t))` AND `eval_y = tile(10 + sin(t)) + normal(0, 0.1)`), running the actual `_freeze_panel()` + `evaluate_directed_mechanism()` end-to-end, asserting **`passed == False`** on BOTH (and checking `common_mode_only` NRMSE < `downstream_directed` NRMSE AND `Q1_spatial_nontrivial` is `None` / non-significant)!
     - Also keep a positive directional-propagation synthetic test verifying a genuinely spatially propagating river network CAN achieve `Q1_topology_empirical_p <= 0.05` and beat all 4 comparators cleanly!

### 2. Close `P1-03` — Enforce Prospective Provider Snapshot Cutoff on Dated Revisions
- Update `normalize_hydrology_observations(..., snapshot_utc=None)` in `phase2d_tier2_hydrology_spec.py` and `run_eval_stage()` in `runner.py`:
  - Parse `snapshot_utc` as explicit UTC `datetime` (`_moment` / ISO parser); in `Tier2ReleaseJournal` & `Tier2Dispatch.verify_frozen()` verify `snapshot_utc <= acquisition_completed_at` for EVERY provider in `custodian_acquisition_receipt["snapshot_utc_by_provider"]`!
  - Whenever ANY observation row (including a singleton record!) carries a dated `revision` label (ISO date `YYYY-MM-DD` or ISO datetime, e.g., `2025-06-01` or `2025-06-01T12:00:00Z`), compare it against `snapshot_utc`:
    - For date-only revisions `YYYY-MM-DD`, interpret as UTC start-of-day `YYYY-MM-DDT00:00:00Z` (or compare date against `snapshot_utc.date()` so `2025-06-01 > 2025-01-01T00:00:00Z` is strictly rejected; `2024-12-31 <= 2025-01-01T00:00:00Z` is accepted!).
    - If `revision_moment > snapshot_moment`, raise `ValueError("Revision newer than registered provider snapshot")`!
  - In `run_eval_stage()`, always pass `snapshot_utc=acquisition_receipt["snapshot_utc_by_provider"][provider]` into `normalize_hydrology_observations()`.
  - Add Codex's exact regression tests:
    - `snapshot_utc = "2025-01-01T00:00:00Z"`, paired `2024-12-31` (`10`) + `2025-06-01` (`30`) -> **REJECTED**!
    - `snapshot_utc = "2025-01-01T00:00:00Z"`, singleton `2025-06-01` (`30`) -> **REJECTED**!
    - `snapshot_utc > acquisition_completed_at` -> **REJECTED**!

### 3. Close `P1-08` — Preserve Committed Evaluation Bytes on Post-Commit Publication Failure
- Update `run_eval_stage()` in `phase2d_tier2_hydrology_runner.py` and `Tier2ReleaseJournal._commit()` in `phase2d_tier2_hydrology_custody.py`:
  1. Write the serialized evaluation payload to `pending = job.out_dir / "evaluation.json.tmp"`, `flush()` + `os.fsync()`, **`pending.chmod(0o444)` BEFORE calling `job.finish()`**, and compute `digest = receipts.digest(pending)`.
  2. Check expiry before calling `job.finish()`. Track `committed = False`.
  3. Call `job.finish(journal, evaluation_sha256=digest)`; immediately set `committed = True`.
  4. In `except BaseException`: if `not committed`, chmod writable & unlink `pending` and call `job.failed(journal, exc)`. If `committed` (e.g., `os.replace(pending, final)` raised `OSError`!), **DO NOT unlink `pending` and DO NOT call `job.failed()`** — re-raise while preserving the `0o444` verified committed bytes at `evaluation.json.tmp`!
  5. Add a small helper `publish_committed_evaluation(out_dir, journal_path)` in `phase2d_tier2_hydrology_custody.py`: loads `journal.snapshot()`, verifies latest eval attempt has `status == "completed"` and `evaluation_sha256`, verifies `evaluation.json.tmp` digest equals committed `evaluation_sha256`, and atomically `os.replace`s it to `evaluation.json` (`0o444`) with ZERO re-scoring!
  6. In `Tier2ReleaseJournal._commit()`: after `os.replace(pending, self.path)` succeeds, wrap the optional POSIX parent-dir `os.fsync` so an `OSError` there cannot falsely look like an uncommitted journal write.
  7. Add Codex's exact regression test: monkeypatch `os.replace` to raise `OSError` on `evaluation.json` -> assert journal is `completed`, `evaluation.json.tmp` exists and matches committed SHA-256, and `publish_committed_evaluation()` recovers `evaluation.json` cleanly without rescoring!

### 4. Close `P2-01` — Rotation-Specific Random Seed (`20261223 + r`) Across Warmup & ALL 6 G3 Calibration Origins
- In `calibrate_tier2_g3()` (`phase2d_tier2_hydrology_harness.py`):
  - At warmup AND all 6 calibration origins, compute `ranking = a._rank(model, pool, grid)` AND immediately set `eligible_pool = pl.eligible_candidates(pool, model.support)` and `ranking["orders"]["random"] = np.random.default_rng(20261223 + r).permutation(eligible_pool)[:grid[-1]]` BEFORE computing predictions and realized calibration errors!
  - Document in `spec.json` and `preregistration_v1.md` that `random` uses `20261223 + rotation` consistently across warmup, all 6 calibration origins, and final frozen orders.
  - Add a regression test verifying that for rotations `0, 1, 2`, ALL 7 replay origins (warmup + 6 calibration blocks) AND final frozen order use `20261223 + r`!

### 5. Pre-Qualification Polish (From Audit §7)
- **Grouped Missing-Mask Fast Path in `_freeze_lags()`**: Group incomplete held targets by their identical boolean observation mask `obs.tobytes()` so targets sharing the same missingness pattern share one Cholesky/linear solve instead of solving column-by-column redundantly (mathematically identical to `< 1e-13`, verified by unit test!).
- **Native Unmocked POSIX Isolation Test**: Add a dedicated test in `tests/test_v2_phase2d_tier2_hydrology.py` marked `@pytest.mark.skipif(os.name != "posix" or (hasattr(os, "geteuid") and os.geteuid() == 0), reason="requires non-root POSIX")` that executes a real end-to-end `run_freeze_stage` -> `run_eval_stage` using **NO monkeypatches on `_nonroot` or `_readonly`**, real `0o444` files and `0o555` staging directories, real `custodian_acquisition_receipt.json`, and verifies `strict_posix_isolation == True` natively on Linux! (On Windows it skips cleanly; on `gpu2` Linux it executes for real!)

---

## MANDATORY RE-PINNING & VERIFICATION BEFORE REPORTING DONE

1. Update `TIER2_SPEC_SHA256` and `TIER2_DOCUMENT_SHA256` in `scripts/v2/verify_phase2d_tier2_hydrology.py` to match the finalized `configs/phase2d_tier2_hydrology_spec.json` and `docs/phase2d_tier2_hydrology_preregistration_v1.md`.
2. Run ALL verification commands and report exact exit codes & summaries:
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py check-spec`
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py check-registry-bindings`
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py check-lamah-clearance --out-json workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py run-synthetic-rehearsal`
   - Offline `pytest`:
     ```powershell
     $env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"
     $env:PYTHONDONTWRITEBYTECODE="1"
     $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
     $env:OMP_NUM_THREADS="1"; $env:OPENBLAS_NUM_THREADS="1"; $env:MKL_NUM_THREADS="1"
     python -m pytest -p no:cacheprovider -q tests/test_v2_phase2d_tier2_hydrology.py tests/test_v2_phase2d_runner_rehearsal.py tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py
     ```
   - `python scripts/v2/verify_phase2d_preregistration.py check-registry`
   - `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`
   - `git diff --stat` (confirming ZERO diff in any protected tracked file!)

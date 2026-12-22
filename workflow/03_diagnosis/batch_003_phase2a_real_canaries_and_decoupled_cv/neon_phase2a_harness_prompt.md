# Neon Surgical Harness Prompt — Round 3 / Phase 2A CODE & SYNTHETIC TESTS ONLY (`batch_003_phase2a_real_canaries_and_decoupled_cv`)

**Language Directive**: Write ALL code, comments, reports, commit notes, and your final reply strictly in **English**.

**CRITICAL EXECUTION POLICY (USER MANDATE)**:
- **DO NOT run ANY real dataset materialization, canary execution, model training, or evaluation locally on this Windows machine!**
- ALL real computations (`materialize_phase2a_canaries.py`, `run_phase2a_canaries.py`) will be dispatched via **`scheduleurm`** to the remote Linux HPC cluster (`node001`–`node007`, Python 3.10 `/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python`).
- Your job in this session is strictly **CODE COMPLETION + FAST SYNTHETIC UNIT TESTS ONLY** (total local `pytest` runtime `< 15s`, zero real dataset execution!).

---

## Context & Existing Partial Progress
An earlier interrupted session already edited/created:
- `sensingcompress/v2/data_loading.py`
- `sensingcompress/v2/placement.py`
- `sensingcompress/v2/representation.py`
- `sensingcompress/v2/transformer_d4.py`
- `sensingcompress/v2/receipts.py`
- `scripts/v2/materialize_phase2a_canaries.py`

Inspect those files first, verify every line is clean, bug-free, **Python 3.10+ compatible** (NOTE: HPC `scomp-py310` runs **Python 3.10**! Avoid Python 3.11+ or 3.12+-only syntax/stdlib APIs; verify `np.trapezoid` vs `np.trapz` compatibility with NumPy 1.26/2.x via a tiny helper `_trapezoid = getattr(np, "trapezoid", np.trapz)`!), and complete all remaining deliverables below.

## Strict File Whitelist
You may ONLY create/edit files inside:
1. `sensingcompress/v2/*.py` (keep 100% backward compatibility with all 83 existing tests in `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py`!)
2. `scripts/v2/materialize_phase2a_canaries.py`
3. `scripts/v2/run_phase2a_canaries.py`
4. `tests/test_v2_phase2a_canaries.py`

**ABSOLUTE BANS**:
- Do NOT execute `materialize_phase2a_canaries.py` or `run_phase2a_canaries.py` on real local data!
- Do NOT modify ANY file in `batch_001_*`, `batch_002_*`, `scripts/revision/`, `docs/`, `manuscript/`, `configs/`, or legacy `sensingcompress/*.py`.
- Do NOT invoke `scheduleurm` or SSH.

---

## Exact Technical Deliverables

### 1. Verify & Complete Engine Upgrades (`sensingcompress/v2/`)
1. **Python 3.10 + NumPy 1.26/2.x Portability**:
   - Ensure zero Python 3.11+-only features across `sensingcompress/v2/*.py` and `scripts/v2/*phase2a*.py`, and provide a clean `_trapezoid` fallback (`getattr(np, "trapezoid", np.trapz)`) so code runs identically on both local Python 3.13/NumPy 2.x and remote HPC `scomp-py310` (Python 3.10)!
2. **P1-1 — Rank-Safe `legacy_qr` (`placement.py`)**:
   - Numerical rank detection when candidate exclusion removes a basis mode's support; build frozen D-optimal tail cleanly in the `eff_rank`-dimensional orthonormal span `Q[:eff_rank]` with deterministic ascending fallback for zero-projection candidates.
3. **P1-2 — Extended Tamper-Proof Receipt Schema (`receipts.py`)**:
   - Hash & verify: (a) complete `manifest.json` SHA-256, (b) frozen run config JSON SHA-256, (c) all Stage A sealed artifacts, AND (d) independently hashed Stage B validation score artifacts (`stage_b_scores_receipt.json`) checked by Stage C before export!
4. **P1-3 — Training-Supported Representation Energy Sensitivity (`representation.py`)**:
   - `retention(rep, Z_val, supported_mask=None)` reports `*_supported_only` alongside full-network energy ratios.
5. **P1-4 & Q2 — Decoupled Chronological Inner-CV Placement & Decoder Covariance Selection (`placement.py`)**:
   - `tune_decoupled_covariance(...)` selects **decoder covariance** and **placement covariance** separately on chronological inner training folds over `{lw, covariance(0.15, 0.40, 0.50), precision_raw(0.15, 0.40), precision_corr(0.40) [ablation]}`, keeping legacy `tune_covariance()` untouched.
6. **Q3 — `D4_spatial_only_no_history` (`transformer_d4.py`)**:
   - 5th matched-capacity ablation (zero lag history, current live retained observations + mask + graph-biased spatial attention) supporting `--device cpu|cuda` cleanly for remote `node007` GPU runs!

### 2. Server-Ready Parameterized CLI Scripts (`scripts/v2/`)
1. **`scripts/v2/materialize_phase2a_canaries.py`**:
   - CLI args: `--data-root` (default `<repo>/data`), `--splits-root` (default `<repo>/data/v2_splits`), `--panels` (comma-separated subset from `webtris_m25_L0_cutoff_w6,pems_d4_L1_cutoff_aspub,pems_d4_L1_cutoff_obs100`, default all 3), `--manifest-path` (default `<splits-root>/manifest_phase2a.json`, updating SHA-256 checksums cleanly without corrupting Round 2's manifest!).
   - **Strict Zero-Locked-Test Access**:
     - `webtris_m25_L0_cutoff_w6`: Reads ONLY Weeks 1–6 (`2024-01-01..2024-02-11`) for eligibility (`coverage >= 0.70` & `std > 1e-12`) and training; Weeks 7–9 (`2024-02-12..2024-03-03`) into `val.npz` ONLY for frozen training-selected site IDs; NEVER parses Weeks 10–12 (`>= 2024-03-04`).
     - `pems_d4_L1_cutoff_aspub` & `pems_d4_L1_cutoff_obs100`: Reads static metadata `d04_text_meta_2026_04_08.txt` + ONLY development daily files `2026_04_13..2026_04_26` (train) and `2026_04_27..2026_05_03` (val); NEVER opens May 4–10 files! Builds directed physical freeway graph `W_phys_directed` (consecutive mainline stations along `(Fwy, Dir)` in flow direction + <=2 km interchange links) alongside `W_phys_sym`.
2. **`scripts/v2/run_phase2a_canaries.py`**:
   - CLI args: `--splits-root`, `--manifest-path`, `--checkpoint-root`, `--out-dir`, `--panels` (comma-separated, so `scheduleurm` can run each panel as an independent parallel job across `node001`–`node006`!), `--stage` (`all|fit|score|aggregate|restart-check`), `--threads` (sets BLAS/OMP threads), `--device` (`cpu|cuda` for D4 smoke), `--skip-d4` (optional for pure CPU shards).
   - Implements full **Stage A (`fit_and_seal`) → Stage B (`score_validation`) → Stage C (`aggregate_and_summarize`)** with peak RSS (`resource.getrusage` on Linux + Windows `GetProcessMemoryInfo` fallback!), wall-clock per operation, unique missing-pattern counts, `n_supported / N`, `capacity_capped` budgets, decoupled CV selections, 3 disjoint stratified rotations reporting **BOTH equal-weight rotation mean AND pooled observed-cell RMSE**, Q3 raw point-forecasting vs calibrated decision-risk separation, M25 `P5_block_a_opt` with non-overlapping 8 km disks where feasible, and 5-way `D4` smoke including `D4_spatial_only_no_history`.

### 3. Fast Synthetic Verification Tests (`tests/test_v2_phase2a_canaries.py`)
Write comprehensive, fast (`< 10s` total) **synthetic in-memory** tests verifying:
1. `legacy_qr` rank-safe recovery when candidate exclusion removes full support of a basis mode (no `LinAlgError`, exact permutation).
2. Extended receipt tamper detection: Stage C raises `ValueError` if `manifest.json`, config JSON, Stage A metadata, OR `stage_b_scores_receipt.json` is modified.
3. `retention(..., supported_mask=...)` isolates training-supported energy cleanly even when an unsupported site explodes to `1e6` in validation.
4. `tune_decoupled_covariance(...)` cleanly selects distinct placement vs decoder covariances (`lw`, `covariance(0.50)`, `precision_raw`, `precision_corr` ablation) on synthetic data with zero leakage.
5. `D4_spatial_only_no_history` strict causality + zero-future + zero-target + **zero-past-lag** mutation invariance (`< 1e-6`), plus matched parameter count check against `D4_full`.
6. End-to-end synthetic 3-stage `run_phase2a_canaries.py` smoke test (`N=24, T_train=80, T_val=32` in `tmp_path`) proving Stage A → Stage B → Stage C AND independent Stage B+C restart produce `0` changed scientific fields!

### 4. Local Verification Gate (SYNTHETIC TESTS ONLY!)
1. Run `$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest -v tests/test_v2_vertical_pilot.py tests/test_v2_round2_hardening.py tests/test_v2_phase2a_canaries.py -p no:cacheprovider` — ALL tests MUST pass locally (fast, `< 25s`).
2. Confirm `python -m py_compile` passes on every file in `sensingcompress/v2/` and `scripts/v2/*phase2a*.py`, and confirm ZERO real dataset runs were executed locally.
3. Report concisely in **English** exact test pass count, modified/added files, and the exact remote CLI commands ready for `scheduleurm` dispatch on `node001`–`node007`!

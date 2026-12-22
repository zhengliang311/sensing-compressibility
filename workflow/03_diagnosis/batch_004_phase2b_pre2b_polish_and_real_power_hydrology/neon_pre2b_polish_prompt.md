# Neon Surgical Harness Prompt — Round 4 / Phase 2B Pre-Flight Pipeline Polish (`batch_004_phase2b_pre2b_polish_and_real_power_hydrology`)

**Language Directive**: Write ALL code, comments, tests, reports, and your final reply strictly in **English**.

**CRITICAL EXECUTION POLICY (USER MANDATE)**:
- **DO NOT run ANY real dataset materialization, model training, or real-data pytest locally on this Windows machine!**
- ALL real-data executions run exclusively on the remote Linux HPC cluster via `scheduleurm` (Python `3.10.14`, NumPy `2.1.3`, SciPy `1.13.1`, Pandas `2.2.3`, PyTorch `2.5.1`).
- Keep ALL code **Python 3.10+ compatible** and **NumPy 1.26/2.x compatible**.
- Run **ONLY** fast synthetic unit tests locally (`pytest tests/test_v2_phase2a_canaries.py tests/test_v2_phase2b_polish.py` + synthetic-only subset of `test_v2_vertical_pilot.py` / `test_v2_round2_hardening.py`).

---

## Objective
Close ALL three Phase 2A Tier-W P1 pipeline findings (`P1-01`, `P1-02`, `P1-03` from `batch_003_phase2a_real_canaries_and_decoupled_cv/03_web_diagnosis.md` and `web_attachments/Phase2A_release_probes.py`) AND add clean hooks for Phase 2B real signed power grids (`UKPN`/`NGED`, `nonnegative=False`, transformer-bank grouped sentinels) and directed heavy-tailed hydrology (`USGS NWIS+NHDPlus` / `LamaH-CE`, directed routing layer control, achieved-width curve summary & expanded boundary thresholds).

## Strict File Whitelist
You may ONLY edit/create files inside:
1. `sensingcompress/v2/data_loading.py`
2. `sensingcompress/v2/placement.py`
3. `sensingcompress/v2/representation.py`
4. `sensingcompress/v2/prior_forecast.py`
5. `sensingcompress/v2/phase2a.py` (keep backward compatibility with all existing Phase 2A tests & scripts!)
6. `sensingcompress/v2/decoders.py` (only if needed for finite-mask intersection / signed bounds safety)
7. `tests/test_v2_phase2b_polish.py` (NEW comprehensive synthetic test suite!)

**ABSOLUTE BANS**:
- Do NOT break ANY of the 78 existing synthetic tests in `tests/test_v2_vertical_pilot.py`, `tests/test_v2_round2_hardening.py`, or `tests/test_v2_phase2a_canaries.py`! Keep default values of existing function signatures 100% backward-compatible.
- Do NOT modify any files in `batch_001_*`, `batch_002_*`, `batch_003_*`, `scripts/revision/`, `docs/`, or `data/`.
- Do NOT execute any real dataset script or invoke `scheduleurm` / SSH.

---

## Exact Technical Requirements

### 1. Close `P1-01` — Fold-Specific `P2_std` Support Alignment, Finite-Mask Intersection & Common-Target Inner Placement CV
1. **Finite-mask intersection everywhere**:
   - In `data_loading.py:fit_window(Y, mask, ...)`, intersect `valid = np.asarray(mask, dtype=bool) & np.isfinite(Y)` BEFORE computing `counts`, `mean`, `causal_fill`, and `sd` — so an inconsistent mask marking a `NaN` as `True` can NEVER produce `NaN` means or variances!
   - In `phase2a.py:_service()`, intersect `live = mask[:, sites] & np.isfinite(y[:, sites])` and `valid = mask[:, held] & np.isfinite(y[:, held])` before scoring.
2. **Fold-specific `P2_std` support alignment**:
   - In `placement.py:tune_decoupled_covariance(...)`, accept optional `support_mask=None` per fold (or optional 9th tuple element in each fold / explicit `support_masks` kwarg, keeping 8-tuple callers 100% backward-compatible!).
   - When `support_mask` is provided, use `support_mask.astype(float)` as `target_weights` for `P2_std` (matching final placement in `phase2a.py`!), and use `target_var` (see `P1-02`) for `P2_phys`!
   - Update `phase2a.py:select_models()` to pass each fold's exact `fit.support` (and `fit.target_var`!) into `tune_decoupled_covariance(...)`.
3. **Common-target inner placement CV (alongside unretained loss)**:
   - In `placement.py:tune_decoupled_covariance(...)`, allow passing a common held target index set (`eval_targets=None`) per fold (e.g., an internal disjoint subset or common validation targets held out from the placement candidate pool inside each inner fold!) so competing placement covariances are scored on **identical targets** rather than layout-dependent unretained sets, while still recording `unretained_mse` for transparency when `eval_targets is None`.

### 2. Close `P1-02` — Strict Unit Invariance (Separate Numerical Standardization Fallback from Physical Target Variance)
- Reproduce & fix Astra Pro's exact counterexample (`Phase2A_release_probes.py:145–153`):
  - Two orthogonal variable feeders (`MW`: `0.01`, `0.02`; `kW`: `10`, `20`) plus one constant graph-linked site (`0`).
  - Previously `sd = [0.01, 0.02, 1.0]`, so `P2_phys` weighted the constant site by `1.0**2 = 1.0`, flipping the first pick between `MW` (pick 0) and `kW` (pick 1)!
- **Required Fix**:
  - In `data_loading.py`, add a clean helper (or return/compute `target_var` in `phase2a.py:_prefix`) where:
    - Numerical standardization denominator `sd` keeps safe floor `1.0` for constant/unsupported sites so `(y - mu) / sd` is always finite.
    - Physical target variance `target_var` equals `obs_var` for supported sites (`fit.support`) and **strictly `0.0` for constant or unsupported sites**!
  - In `phase2a.py` (`_rank`, `_hazards`, `select_models`), use `fit.target_var` (NOT `fit.sd**2`!) for `P2_phys`, `P4`, and `P5_block_a_opt`!
  - Note: What about `P2_phys` when `fit.target_var` is multiplied by any positive constant `c^2` (e.g. `MW -> kW`, `c = 1000`)? Every greedy Schur-complement trace reduction scales uniformly by `c^2`, making the entire sensor placement order **100% unit-invariant**!
  - Also check `scale_tol`: in `supported_inputs()` and `fit_window(observed_scale=True)`, use a **relative** scale check alongside absolute floor (`std_tol`) or check scale invariance under rescaling `x -> 1000 * x` (note: if `std_tol=1e-12` is used on `MW`, `0.01 > 1e-12` and `10 > 1e-12` both pass; document resolution/unit floor clearly!).

### 3. Close `P1-03` — Stale Carry-Forward Cap & Temporal Spread Requirement
- Reproduce & fix Astra Pro's exact counterexample (`Phase2A_release_probes.py:155–161`):
  - A station with 99 zeros, 1 spike (`1.0`), and 1,900 trailing `NaN`s (`5%` coverage) previously passed `supported_inputs(..., min_coverage=0.05)` and inflated `ledoit_wolf(f.z)` diagonal from `1.0` to **`94.1`**!
- **Required Fix**:
  1. **Gap-age cap (`max_gap_steps`) in `causal_fill` & `fit_window`**:
     - Add optional `max_gap_steps: int | None = None` to `causal_fill(Y_raw, mask, init_mean, max_gap_steps=None)` and `fit_window(Y, mask, *, observed_scale=False, max_gap_steps=None)`.
     - Track per-site consecutive missing steps since last observed reading (`gap_age`); whenever `not valid[j]` and `gap_age[j] > max_gap_steps`, reset `last[j] = init_mean[j]`! (Default `max_gap_steps=None` preserves 100% backward compatibility with Round 1/2!)
     - In `phase2a.py:_prefix()`, set a clean default cap (e.g., `max_gap_steps = max(4, min(48, stop // 20))` — at most 48 steps or 5% of the fit window, capping stale spikes strictly!) AND apply the exact same `max_gap_steps` in `_later()` (carrying `fit.mu` as reset mean so stale validation gaps also decay to `fit.mu` instead of carrying an arbitrary spike forever!).
  2. **Temporal-spread check in `supported_inputs`**:
     - Add optional `min_active_blocks: int = 1, n_blocks: int = 5` to `supported_inputs(Y_train, mask_train, min_obs=2, std_tol=1e-12, min_coverage=0.0, min_active_blocks=1, n_blocks=5)`.
     - Partition `observed` along time into `n_blocks` contiguous blocks via `np.array_split`; require each supported site to have at least 1 valid observation in at least `min_active_blocks` blocks (default `1` = 100% backward compatible; in `phase2a.py:_prefix()`, require `min_active_blocks=3` out of `5` chronological blocks when `stop >= 25`!).
  3. **Zero unsupported columns in `f.z` before covariance/layer fitting**:
     - In `phase2a.py:_prefix()`, zero `z[:, ~support] = 0.0` (and verify that for supported sites, gap-capped `z` is centered/bounded so `ledoit_wolf(f.z)` cannot suffer `94.1x` stale-spike explosion!). Wait: check that `test_three_stage_restart_on_synthetic_24_sites` in `tests/test_v2_phase2a_canaries.py` STILL passes 100% cleanly! (In `synthetic_run`, `t=80`, missingness is uniform 17%, so all 14 supported sites easily pass 5/5 active blocks and `max_gap_steps`!)

### 4. Phase 2B Readiness Hooks (Clean, Lightweight, Strictly Tested on Synthetic Data)
1. **Group-Aware Sentinel Rotations (`placement.py:sentinel_rotations`)**:
   - Add optional `group_ids=None` to `sentinel_rotations(site_ids, W_phys, coords=None, *, stratify_all=False, group_ids=None)`.
   - When `group_ids` is provided (e.g., UKPN/NGED substation IDs grouping parallel transformers!), assign **entire groups atomically** to the same sentinel draw or candidate pool — guaranteeing **ZERO parallel transformer-bank leakage** across train-retained and held-sentinel sets!
2. **Directed Routing Layer Control (`representation.py`)**:
   - Add optional `directed_W=None` (or clean helper `directed_routing_laplacian(W_phys_directed)`) so hydrology networks (USGS / LamaH-CE) can include an explicit **directed-routing asymmetry control** (e.g., Chung directed/PageRank-symmetrized random-walk Laplacian `L_dir` derived from `W_phys_directed` vs undirected `W_phys_sym`), cleanly testable on synthetic directed river trees!
3. **Achieved-Width Integrated Curve Summary + Heavy-Tail / Boundary Helpers (`phase2a.py` / `prior_forecast.py`)**:
   - In `phase2a.py:summarize_rotations()`, also compute per-arm **achieved-width trapezoidal RMSE** (`achieved_width_rmse`, matching `Phase2A_release_probes.py:100–110`) alongside per-budget `equal_weight_rmse` and `pooled_observed_cell_rmse`.
   - Ensure `phase2a.py` cleanly handles `nonnegative=False` (signed MW power flow — zero clamping!) in BOTH `D1` (`_service`), `tune_decoupled_covariance`, AND `D4` (`score_smoke(..., nonnegative=f.nonnegative)`).

### 5. Comprehensive Synthetic Test Suite (`tests/test_v2_phase2b_polish.py`)
Write crisp, fast, deterministic synthetic tests proving:
1. `test_p1_01_fold_support_alignment_and_nan_mask_safety`: Reproduces Codex's counterexample (5/101 varying column) and proves inner-CV `P2_std` matches final `fit.support`, PLUS verifies `fit_window` and `_service` return finite outputs even if `mask` erroneously flags a `NaN` entry as `True`, AND verifies common-target inner placement CV.
2. `test_p1_02_unit_invariance_mw_vs_kw_with_constant_site`: Runs Astra Pro's exact 3-site MW vs kW (`1000x` scaling) counterexample and asserts **bit-for-bit identical** `P2_phys`, `P2_std`, `P4`, and `P5_block_a_opt` sensor orders!
3. `test_p1_03_stale_carry_forward_cap_and_temporal_spread`: Runs Astra Pro's exact `99 zeros + 1 spike + 1900 NaNs` counterexample and proves: (a) `supported_inputs(..., min_coverage=0.05, min_active_blocks=3)` rejects it (`False`), AND (b) `causal_fill` with `max_gap_steps` caps the filled second moment near `<= 2.0` instead of `94.1`!
4. `test_group_aware_sentinel_rotations_prevent_transformer_bank_leakage`: Synthetic multi-transformer substation network where every rotation has **0** substations split across retained candidates and held sentinels!
5. `test_signed_nonnegative_false_end_to_end_three_stage`: Synthetic signed bidirectional power flow (`nonnegative=False`, negative & positive MW) runs full `fit -> score -> aggregate -> restart-check` with `0` clipping of negative estimates and `0` restart drift!
6. `test_directed_river_tree_routing_laplacian`: Synthetic directed acyclic river tree verifying directed routing Laplacian differs non-trivially from naive undirected symmetry and preserves finite PSD spectrum!

## Verification Required Before Returning
1. Run `pytest tests/test_v2_phase2a_canaries.py tests/test_v2_phase2b_polish.py -p no:cacheprovider -v` (MUST pass 100%!).
2. Run ALL synthetic tests in `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py` (deselecting ONLY the 17 real-data tests so ZERO local real data is touched!) and confirm 100% pass!
3. Run `py_compile` + Python 3.10 AST syntax check on all modified/added files.
4. Write a concise English report summarizing all edits, test counts, and before/after counterexample outputs to:
   `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/astra_pre2b_polish_report.md`

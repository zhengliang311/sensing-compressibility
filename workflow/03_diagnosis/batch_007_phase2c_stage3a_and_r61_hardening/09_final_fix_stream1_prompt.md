# Round 7 Final Clearance Fix Stream 1 — P1-03, P1-06, P1-07, P1-08/09, P1-14

You are working in an isolated git worktree (`d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\wt_r7_final_a`, branch `r7-final-a`) to close ALL FIVE remaining P1 defects (**P1-03, P1-06, P1-07, P1-08/09, P1-14**) identified in `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/08_codex_pre_exec_reaudit_report.md`.

**STRICT RULES:**
- Reply **strictly in English**.
- **STRICT FILE WHITELIST (modify ONLY these 7 files — ZERO other files may be touched!):**
  1. `sensingcompress/v2/scaling_protocol.py`
  2. `sensingcompress/v2/exposure_ledger.py`
  3. `sensingcompress/v2/representation.py`
  4. `sensingcompress/v2/phase2c_controls.py`
  5. `tests/test_v2_phase2c_scaling_and_exposure.py`
  6. `tests/test_v2_phase2c_sparse_production.py`
  7. `tests/test_v2_phase2c_prescale_mechanisms.py`
- Pure offline synthetic verification ONLY (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -k "not real"`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Read `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/08_codex_pre_exec_reaudit_report.md` first for exact reproduction details of every defect.

## Required Fixes

1. **P1-03 — Freeze and verify native producer evaluation identity (`sensingcompress/v2/scaling_protocol.py`)**:
   - Normalize ALL native materializer/hydrology descriptor fields into the frozen evaluation identity BEFORE fitting and BEFORE SHA-256 hashing in `export_frozen_predictions`, AND verify them identically in `score_frozen_predictions`:
     - `val_date_range` (`[start, end]`) and `val_start` / `val_end` -> canonical `window_start`, `window_end` (reject if both native and canonical disagree!)
     - `site_ids` -> canonical sorted `physical_station_ids` (reject if both native and canonical disagree!)
     - `panel` / `panel_id` -> canonical `panel_id` (reject if changed!)
     - `provider_ids` / `reach_ids` -> canonical frozen alias/reach identity sets!
   - Also strip any validation-derived fields if present in native producer dicts while freezing the static evaluation identity!
   - Add Tier-L's exact regression test: freezing a synthetic 2022 USGS target using native fields (`panel`, `val_start`, `val_end`, `val_date_range`, `site_ids`, `provider_ids`, `reach_ids`) and changing `val_date_range`/`val_start`/`val_end` to 2018 OR changing `site_ids` OR changing `panel` MUST raise `ValueError` in `score_frozen_predictions`!

2. **P1-06 — Normalize legacy L0 provider identifiers identically to Stage 3A (`sensingcompress/v2/exposure_ledger.py`)**:
   - In `_station_key` / provider normalization:
     - Strip USGS OGC prefix `USGS-` (case-insensitive) -> canonical `usgs::<id>` so `USGS-001` equals `usgs::001`!
     - Canonicalize descriptive provider/source/dataset/panel strings (e.g., `"UK National Highways WebTRIS..."` or `dataset="webtris"` -> `"webtris"`, `"PeMS..."` -> `"pems"`, `"USGS..."` -> `"usgs"`, `"LamaH..."` -> `"lamah"`, `"Hub'Eau..."` -> `"hubeau"`, `"UK EA..."` -> `"ukea"`, `"EStreams..."` -> `"estreams"`, `"EPA..."` -> `"epa"`, `"EEA..."` -> `"eea"`, `"SimBench..."` -> `"simbench"`, `"TAMU..."` -> `"tamu"`, `"FeederBW..."` -> `"feederbw"`) so bare `735` with a descriptive WebTRIS source canonicalizes identically to `webtris::735`!
   - Add Tier-L's exact regression tests: BOTH `evaluate_scaling_protocol` and `export_frozen_predictions` MUST reject same-window transfer overlap between L0 `USGS-001` and Stage 3A `usgs::001`, AND between L0 `735` (descriptive WebTRIS source) and Stage 3A `webtris::735`!

3. **P1-07 — Recognize `panel` and `panel_id` in TAMU/panel harmonization (`exposure_ledger.py`, `scaling_protocol.py`)**:
   - In `validate_panel_harmonization` and the shared split validation helper in `scaling_protocol.py`, inspect `dataset`, `panel`, AND `panel_id` (and `family`/`provider`) so mixed TAMU `MW` and `pu` on the same `ladder_id` are ALWAYS rejected whether identified via `dataset`, `panel`, or `panel_id`!
   - Add Tier-L's exact regression tests covering all three keys (`dataset`, `panel`, `panel_id`) in BOTH `evaluate_scaling_protocol` and `export_frozen_predictions`!

4. **P1-08/09 — Complete resolution of repeated POSITIVE eigenspaces in partial `eigsh` (`sensingcompress/v2/representation.py`)**:
   - Tier-L constructed a connected 61-node synthetic river tree (6 equal-length tributaries of length 10 draining to 1 outlet via `materialize_phase2b_canaries._routing` / symmetric Laplacian) where the FIRST POSITIVE eigenvalue has multiplicity **5**, and `eigsh` missed 1 of the 5 modes (returning `K95=5` instead of `6`, and causing `fit_panel`/`score_panel` CSR physical retention at rank 6 to be `0.97756715` vs dense `0.97959834`)!
   - Root cause: ARPACK single-vector Lanczos can silently omit one eigenvector inside a repeated positive eigenvalue cluster even when a visible gap follows!
   - **Mathematically airtight fix (guaranteed by Courant-Fischer min-max theorem!)**:
     - After assembling the nullspace $U_0$ and initial positive eigenpairs $(\lambda, U_+)$ from `eigsh`, let $U_{\text{found}} = [U_0, U_+]$ be all eigenvectors found with eigenvalue $\le \lambda_{\text{bound}} + \text{tie\_tol}$ (where $\lambda_{\text{bound}}$ is the largest eigenvalue needed up to the target `K95` / requested rank `k`, including any tied block).
     - Verify completeness of EVERY eigenspace $\le \lambda_{\text{bound}}$ using **orthogonal deflation**:
       - Define the deflated symmetric `LinearOperator` $A_{\text{def}} v = P_\perp L P_\perp v + \mu (U_{\text{found}} (U_{\text{found}}^\top v))$ where $P_\perp v = v - U_{\text{found}} (U_{\text{found}}^\top v)$ and $\mu > \lambda_{\max}(L)$ (e.g., for normalized Laplacian $\mu = 4.0$; for general Laplacian $\mu = 2.0 \cdot \max(\text{diag}(L)) + 2.0$ via Gershgorin bound!).
       - Run `eigsh(A_def, k=min(4, N - U_found.shape[1] - 1), which="SA", tol=1e-10)` (or shift-invert / `which="SA"` on the deflated operator)!
       - By Courant-Fischer, if ANY eigenvalue $\le \lambda_{\text{bound}} + \text{tie\_tol}$ was missed by the initial `eigsh` call, the smallest eigenvalue of $A_{\text{def}}$ MUST satisfy $\lambda_{\text{extra}} \le \lambda_{\text{bound}} + \text{tie\_tol}$!
       - Whenever any returned mode satisfies $\lambda_{\text{extra}} \le \lambda_{\text{bound}} + \text{tie\_tol}$, orthogonalize against $U_{\text{found}}$, append it, and repeat the deflated check until $\lambda_{\min}(A_{\text{def}}) > \lambda_{\text{bound}} + \text{tie\_tol}$ (or full rank is reached)!
       - Then re-sort all found eigenpairs cleanly by eigenvalue and run Rayleigh-Ritz on the full found subspace so orthogonality and residuals are machine-precision (`< 1e-13`)!
     - **Performance check**: When `eigsh` didn't miss any mode (normal graphs), the deflation check does just ONE cheap `k=1` (or `k=2`) check (and for small $N \le 256$ or when `k_requested` approaches $N$, dense `eigh` is already faster — verify `eigsh` path is still exercised cleanly on the 61-node tree when partial mode is forced/tested AND on large sparse graphs like `N=1,600` without blowing up wall-time!).
     - Add Tier-L's EXACT 61-node 6-tributary river tree regression test verifying:
       1. Dense and partial `eigsh` BOTH find first positive eigenvalue multiplicity = **5** and `K95 = 6`!
       2. `fit_panel` and `score_panel` dense vs CSR produce identical `K_optw`, `K_std`, `K_phys_only`, and physical retention at rank 6 (`max abs diff < 1e-12`)!

5. **P1-14 — Mark physical-only bandwidth and matched physical rewiring unavailable when routing graph is empty (`sensingcompress/v2/phase2c_controls.py`)**:
   - When `W_phys` has `nnz == 0` (no routing edges, e.g., Hub'Eau / UK EA):
     - Do NOT report a degenerate `K_phys_only = N` or `matched_rewiring` with `0` attempts / `p = 1.0` / artificial `8/12` retention!
     - Mark `matched_rewiring = {"status": "unavailable_no_routing", "n_edges": 0, "K_phys_only": None}` and mark physical-only spectral bandwidth `K_phys_only = None` / `physical_topology_status = "unavailable_no_routing"` alongside `directed_controls_status = "unavailable_no_routing"`!
   - Add Tier-L's exact 12-gauge zero-routing Hub'Eau regression test verifying directed controls, `top_area`, `K_phys_only`, and `matched_rewiring` are ALL cleanly marked unavailable!

## Verification

Run:
1. `python -B -m pytest -p no:cacheprovider -q tests/test_v2_phase2c_scaling_and_exposure.py tests/test_v2_phase2c_sparse_production.py tests/test_v2_phase2c_prescale_mechanisms.py`
2. Full offline synthetic suite `python -B -m pytest -p no:cacheprovider -q tests/test_v2_*.py -k "not real"` verifying **0 failures, 0 skipped** (or exact PyArrow status) and `git status --short` shows ONLY files within the 7-file whitelist!
3. Report concise summary with exact numerical verification of the 61-node 6-tributary river tree (multiplicity=5, K95=6, dense vs CSR retention diff `< 1e-12`).

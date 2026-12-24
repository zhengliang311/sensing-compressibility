# Round 7 Fix Stream B — Spectral Multiplicity, Basis-Invariant Controls & Stage 3A Runner Hardening

You are working in an isolated git worktree (`d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\wt_r7_fix_b`, branch `r7-fix-b`) to resolve Tier-L pre-execution audit defects **P1-08, P1-09, P1-10, P1-11, P1-14 (runner/controls side), P1-15 (runner/controls side), P2-02 (runner side), and P2-03** cleanly and completely.

**STRICT RULES:**
- Reply **strictly in English**.
- **STRICT FILE WHITELIST (modify ONLY these 7 files — ZERO other files may be touched!):**
  1. `sensingcompress/v2/representation.py`
  2. `sensingcompress/v2/phase2a.py`
  3. `sensingcompress/v2/phase2c_controls.py`
  4. `scripts/v2/run_phase2c_l0_controls.py`
  5. `scripts/v2/run_phase2c_prescale_diagnostics.py`
  6. `tests/test_v2_phase2c_prescale_mechanisms.py`
  7. `tests/test_v2_phase2c_sparse_production.py`
- Pure offline synthetic verification ONLY (`PYTHONDONTWRITEBYTECODE=1`, `pytest -p no:cacheprovider`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Read `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/04_codex_pre_exec_audit_report.md` first for exact reproduction details of every defect below.

## Required Fixes

1. **P1-08 — Partial eigensolving must NEVER miss a member of a repeated nullspace (`sensingcompress/v2/representation.py`)**:
   - Tier-L reproduced ARPACK `eigsh` omitting one of the 4 zero modes on 4 disconnected 40-node cycles (`k_init=5`, normalized Laplacian, alternating component signals), returning `K95=3` (retention `0.943715`) while dense returned `K95=4` (retention `1.000000`)!
   - Root cause: `eigsh` with shift-invert or smallest-magnitude (`SM`/`SA`) can drop repeated eigenvectors in a degenerate nullspace even when a subsequent spectral gap is visible!
   - Fix:
     - Determine the exact connected components of the symmetric graph `W` via `scipy.sparse.csgraph.connected_components(W, directed=False)`.
     - Analytically construct the exact orthonormal zero-eigenvalue nullspace basis $U_0 \in \mathbb{R}^{N \times c}$ for the $c$ connected components:
       - For unnormalized Laplacian $L = D - W$: constant indicator vector $u_m \propto \mathbf{1}_{C_m}$ per component $C_m$.
       - For symmetric normalized Laplacian $L_{\text{sym}} = I - D^{-1/2} W D^{-1/2}$: $u_m \propto d^{1/2} \odot \mathbf{1}_{C_m}$ for components with positive degree (and $\mathbf{1}_{C_m}$ for isolated singletons whose diagonal is 0; match the exact `laplacian()` convention used in `representation.py`!).
     - Verify `||L U_0||` is numerically zero (`< 1e-12`).
     - In partial `eigsh`, ensure the complete $c$-dimensional analytical nullspace $U_0$ is ALWAYS included as the first $c$ modes, and use `eigsh` (with deflation or orthogonalization against $U_0$ / requesting extra modes and discarding any duplicate zero modes already spanned by $U_0$) strictly for the strictly-positive eigenvalues $\lambda > \text{tol}$!
     - Verify on Tier-L's exact counterexample (4 disconnected 40-node cycles, `k_init=5`, normalized Laplacian, alternating component signals) that BOTH dense and partial return `K95=4`, validation retention `1.000000` (within `1e-12`), and `boundary_multiplicity=4`! Add this exact regression test!

2. **P1-09 — Fixed-width spectral retention / energy controls must be basis-invariant across tied eigenspaces (`representation.py`, `phase2a.py`, `phase2c_controls.py`)**:
   - Tier-L reproduced dense vs CSR divergence on a deterministic 4×10-cycle graph (`seed=12`, CV stops `[80, 90, 100, 110]`): dense picked layer weights `[1,0,0,0,0]` / `cov 0.5` / `prec 0.4`, while CSR picked `[.5,0,0,.5,0]` / `prec 0.4` / `Ledoit-Wolf`, because slicing `U[:, :K]` split a tied eigenspace arbitrarily depending on solver rotation!
   - Fix:
     - Whenever evaluating fixed-width energy/retention at rank $K$ on an eigensystem `(evals, U)` (for CV layer scoring, matched rewiring, `K_phys_only`, PCA/spectral comparison, etc.), group eigenvalues into tied blocks within `tie_tol` (`1e-10 * max(1.0, |lambda|)`).
     - For complete blocks below rank $K$, sum full block projector energy $\|U_B^\top X\|_F^2$ (inherently basis-invariant!).
     - If rank $K$ splits a tied block $B$ of multiplicity $m$ taking $r \in (0, m)$ modes, allocate the rotation-invariant **proportional block projection energy** $(r / m) \|U_B^\top X\|_F^2$ (and where a projector/subspace reconstruction is needed without breaking invariance, either close the tied block when comparing subspaces or document/apply proportional isotropic shrinkage `sqrt(r/m)` on the tied block projector so the score is strictly $O(m)$-invariant!).
     - Verify on Tier-L's exact 4×10-cycle (`seed=12`, stops `[80,90,100,110]`) counterexample that dense and CSR produce 100% identical layer weights, decoder covariance, placement covariance, service curves, and Q3 decisions! Add this exact regression test!

3. **P1-10 — Guard `run_phase2c_l0_controls.py` against accidental L2 scoring on mixed Stage 3A manifests**:
   - Add `--allow-l2` flag (default `False`).
   - Refuse (`ValueError` / `SystemExit`) to score any panel whose name/metadata indicates L2 (e.g., `_L2` or `level == "L2"`) unless `--allow-l2` is explicitly passed!
   - When loading a Stage 3A manifest (`stage3a_hpc_manifest.json` or multi-level manifest), require explicit `--panels` selection (do NOT silently default to scoring all panels including L2)!
   - Add unit test verifying a mixed SimBench L0/L1/L2 manifest fails loudly without `--panels` and rejects `simbench_L2` without `--allow-l2`, while succeeding cleanly for `--panels simbench_L1`!

4. **P1-11 — Restrict FeederBW weather graph requirement & enable Stage 3A panels in `phase2c_controls.py` and `run_phase2c_prescale_diagnostics.py`**:
   - Restrict the origin-specific weather graph requirement strictly to `feederbw_*` panels (check panel name/metadata, NOT `domain == "power"`!), so SimBench and TAMU power panels run cleanly without FeederBW weather graphs!
   - Allow `run_phase2c_prescale_diagnostics.py` to accept explicit `--panels` and `--splits-root` for Stage 3A panels (e.g. `simbench_L1`, `pems_d4_all_mainline_L1`, `webtris_major_motorways_L1`, etc.) cleanly without being hardcoded only to the 5 L0 panels!
   - Add unit test running `mechanistic()` / `fit_prescale_mechanisms()` on a synthetic SimBench/TAMU power panel without weather graphs!

5. **P1-14 (controls side), P1-15 (controls side), P2-02 (runner side), and P2-03**:
   - **P1-14**: In `phase2c_controls.py`, when `W_phys_directed` is `None` or has `nnz == 0` (e.g., Hub'Eau / UK EA without river routing topology), do NOT run directed factorial / reversed-flow comparisons as valid directed experiments; set `directed_controls_status = "unavailable_no_routing"` and omit/skip directed factorial cleanly!
   - **P2-03**: Return immediately in directed validation scoring when `fit.directed` is empty (do NOT allocate an unnecessary dense validation Gram matrix!).
   - **P1-15**: In `phase2c_controls.py`, only construct the `top_area` placement comparator when `drainage_area_km2` exists AND contains at least 2 finite positive values (do NOT create an ID-ordered `top_area` control from all-`None` / non-positive areas!).
   - **P2-02**: In `run_phase2c_l0_controls.py`, read `approved_clean_mask` directly from `val.npz` when embedded there (falling back to separate flag files when absent), so Stage 3A USGS panels get clean approved-mask scoring automatically!
   - Add focused unit tests for P1-14, P1-15, P2-02, and P2-03!

## Verification

Run:
1. `pytest -p no:cacheprovider -q tests/test_v2_phase2c_prescale_mechanisms.py tests/test_v2_phase2c_sparse_production.py`
2. Full offline v2 suite (`tests/test_v2_*.py -k "not real"` excluding any historical-data tests if still unmarked in this branch) verifying 0 failures and verifying `git status --short` shows ONLY files within the 7-file whitelist!
3. Report concise verification summary including exact numerical checks on P1-08 (4×40 cycles) and P1-09 (4×10 cycles seed=12).

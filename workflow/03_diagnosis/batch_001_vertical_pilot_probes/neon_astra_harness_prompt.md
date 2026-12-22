# Neon Surgical Harness Prompt — Round 1 (`batch_001_vertical_pilot_probes`)

You are implementing and running **Phase 1 (Vertical End-to-End Pilot + 3 Mechanism Probes)** of `workflow/ROADMAP.md` for `sensing-compressibility`.

## Objective
Build a **clean, lean, modular, strictly leakage-free** `sensingcompress/v2/` engine (NO 2,000-line SHA-256 contract bureaucracy, NO legacy micro-script clutter!) and execute the complete **Q1–Q5 Vertical End-to-End Pilot** on **`webtris_m25_L0`** plus **Cross-Domain Mechanism Verification Probes** on **`tamu_load_N1125`**, **`epa_us_multiyear_N689`**, and **`pems_d4_fwy101_L0`**, keeping ALL final test blocks **100% locked and untouched**.

---

## Strict File Whitelist (DO NOT modify any existing legacy file!)
You may ONLY create/edit files inside:
1. `sensingcompress/v2/__init__.py`
2. `sensingcompress/v2/data_loading.py`
3. `sensingcompress/v2/representation.py`
4. `sensingcompress/v2/placement.py`
5. `sensingcompress/v2/decoders.py`
6. `sensingcompress/v2/prior_forecast.py`
7. `scripts/v2/run_vertical_pilot_probes.py`
8. `tests/test_v2_vertical_pilot.py`
9. Outputs ONLY under `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/`

**Anti-Drift Ban**:
- Do NOT modify any file in `scripts/revision/`, `docs/`, `manuscript/`, `configs/`, `logs/`, or legacy `sensingcompress/*.py` modules.
- Do NOT touch or evaluate the locked final test split of ANY dataset (asserted in tests!).
- Do NOT invoke `scheduleurm` or SSH to remote hosts — run 100% locally on CPU, keeping total pilot wall-clock **under 5 minutes** (optimize inner loops with vectorized NumPy/SciPy; profile if any step exceeds 60s).
- Do NOT cherry-pick favorable budgets or hide negative results — report ALL budgets, ALL comparators, ALL views honestly!

---

## Exact Technical Specifications

### 1. `sensingcompress/v2/data_loading.py` — Zero-Leakage Data & Splits
Provide a unified `DatasetSplit` dataclass returning:
- `scale_id`, `domain`, `unit`, `nonnegative: bool` (True for traffic/air/load)
- `Y_train_raw`, `mask_train` (raw observed values in **original physical units**, boolean valid mask)
- `Y_val_raw`, `mask_val` (original physical units, boolean valid mask)
- `n_test_locked: int` (ONLY metadata count — do NOT even load/return test numeric arrays during dev/val mode!)
- `W_phys` (fixed symmetric sparse physical/distance topology, zero diagonal), `coords` (lat/lon or 2D coordinates for spatial coverage & geographic cluster outages), `dates_train`, `dates_val`

Dataset-specific loading rules:
1. **`webtris_m25_L0`** (Primary real operational vertical pilot):
   - Use site list, `coords` (`latitude`, `longitude`), and fixed `W_road` from `data/path_b_cache_external/webtris_m25_L0_20240101_20240324.pkl` ($N=735$, 12 weeks = 8,064 15-min steps, 2024-01-01 to 2024-03-24).
   - **CRITICAL ZERO-LEAKAGE REQUIREMENT**: Read **raw un-interpolated** per-site `Total Volume` directly from `data/webtris/raw/m25_L0/20240101_20240324/site_<site_id>_20240101_20240324.csv.gz` matched by `site_id` (and `(Report Date, Time Interval)` aligned to the 8,064 15-min grid) so `mask_train` and `mask_val` reflect **100% genuine raw sensor availability** (zero bidirectional-interpolation leakage!). Verify alignment with `expm1(X_raw)` on non-missing entries (report match rate in metadata).
   - Temporal split (12 weeks @ 672 steps/week): **Train = Weeks 1–6 (`[0:4032]`)**, **Validation = Weeks 7–9 (`[4032:6048]`)**, **Locked Test = Weeks 10–12 (`[6048:8064]`, UNTOUCHED)**.
   - Causal train-only filling helper `causal_fill(Y_raw, mask, init_mean)`: forward-fills strictly forward in time starting from training-only per-node mean (NEVER uses future values!).
2. **`tamu_load_N1125`** (Power load probe):
   - Load `data/path_b_cache_fullscale/tamu_full2016_N1125.pkl` (`X_raw` in MW, $T=8784, N=1125$, 0% missing, `W_road` / `W_dist` electrical topology, `coords`).
   - Temporal split: **Train = Jan–Jun (`[0:4368]`)**, **Val = Jul–Sep (`[4368:6576]`)**, **Locked Test = Oct–Dec (`[6576:8784]`, UNTOUCHED)**.
3. **`epa_us_multiyear_N689`** (Real US air quality probe):
   - Load `data/path_b_cache/epa_us_multiyear_N689.pkl` ($T=2557, N=689$, daily 2018–2024, `X` in $\mu\text{g/m}^3$, `W_dist`, `coords`). Note: since `X` is centered in this cache, shift back or record clearly whether `nonnegative=False` for centered signal (do NOT invent unverified offsets; keep exact cache units and note in report that hourly 88101 raw files live on HPC while this local cache validates the mechanism!).
   - Temporal split: **Train = 2018–2021 (`dates.year <= 2021`)**, **Val = 2022 (`dates.year == 2022`)**, **Locked Test = 2023–2024 (UNTOUCHED)**.
4. **`pems_d4_fwy101_L0`** (Cross-continent real US traffic probe):
   - Load `data/path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl` ($T=8064, N=673$, 4 weeks @ 5-min, `expm1(X_raw)` in veh/5min, `W_road`, `coords`).
   - Temporal split: **Train = Weeks 1–2 (`[0:4032]`)**, **Val = Week 3 (`[4032:6048]`)**, **Locked Test = Week 4 (`[6048:8064]`, UNTOUCHED)**.

### 2. `sensingcompress/v2/representation.py` — Q1 & Q2 Upgraded Stage 1A/1B
1. **Strict Train-Only 5-Layer Multilayer Graph Builder**:
   - `L1`: Fixed physical topology (`W_phys`, normalized Laplacian).
   - `L2`: Train-only positive Pearson correlation top-$k$ ($k=8$, symmetrized).
   - `L3`: Train-only nonlinear Mutual Information top-$k$ ($k=8$, screened over top-64 Pearson + physical neighbors using fast quantile-binned MI or exact Gaussian-copula/histogram MI with $B=16$ bins so $N=1125$ runs in $< 3$ seconds while capturing genuine nonlinear dependence!).
   - `L4`: Train-only lagged dependence / Granger proxy top-$k$ ($k=8$, fast vectorized lag-1 partial $R^2$ / $F$-stat over top-64 screened candidates, symmetrized).
   - `L5`: Train-only temporal stability layer (split `train` into 4–6 equal contiguous time blocks, compute per-block top-$k$ Pearson adjacency, average edge persistence weights across blocks).
   - Convert every adjacency $W_\ell$ to symmetric normalized Laplacian $L_\ell = I - D^{-1/2} W_\ell D^{-1/2}$.
2. **Proposition 1 Verification Utility**:
   - Compute strong-coupling ($\omega=10$) 5-layer supra-Laplacian vs physical-node collapsed Laplacian on a small synthetic white-noise test ($N=60, L=5$) to quantitatively verify the $1 - 1/L = 0.80$ pseudo-compressibility floor.
3. **Three Competing Node-Domain Representations (ALL train-only)**:
   - `R0_legacy`: Unstandardized mean-centered training signal ($X_{\mathrm{tr}} - \mu_{\mathrm{tr}}$) + equal-weight $\bar L = \frac{1}{L}\sum L_\ell$. Compute $K_{\mathrm{op}}^{\mathrm{raw}}(0.05)$ (smallest $K$ capturing $\ge 95\%$ training energy).
   - `R1_std_eq`: Train-standardized signal ($\tilde X_{\mathrm{tr}} = (X_{\mathrm{tr}} - \mu_{\mathrm{tr}})/\sigma_{\mathrm{tr}}$) + equal-weight $\bar L$. Compute $K_{\mathrm{op}}^{\mathrm{std}}(0.05)$.
   - `R2_std_optw`: Train-standardized signal + **train-only adaptive layer weights** $w_\ell \ge 0, \sum w_\ell = 1$ selected on an internal training roll-forward split (first 75% of train fits layers, last 25% of train scores candidate simplex weights—including all 5 single layers, equal-weight, and Dirichlet/grid blends—by maximizing low-frequency subspace energy retention at a fixed target bandwidth such as $\min(0.2N, d_{95})$ or minimizing normalized Dirichlet smoothness $\mathrm{tr}(\tilde X_{\mathrm{inner\_val}}^\top L_w \tilde X_{\mathrm{inner\_val}})/\|\tilde X_{\mathrm{inner\_val}}\|_F^2$ with mild entropy regularization so it never overfits!). Compute $K_{\mathrm{op}}^{\mathrm{optw}}(0.05)$ and full eigenbasis $U_{\mathrm{optw}}$ + per-mode training energy $e_m = \|U_{\mathrm{optw},:,m}^\top \tilde X_{\mathrm{tr}}^\top\|_2^2 / \|\tilde X_{\mathrm{tr}}\|_F^2$.
4. **Intrinsic Dimensionality & Q2 Out-of-Window Energy Retention**:
   - Report training standardized covariance effective rank $d_{\mathrm{eff}} = \exp(-\sum p_i \log p_i)$ and $d_{95}$ (number of PCs for 95% variance).
   - Evaluate Q2 roll-forward energy retention on `val` (using fixed train center/scale/basis/dimension) comparing `R2_std_optw` vs `R1_std_eq`, `physical_only`, `best_train_single_layer`, and `random_subspace_mean` (20 random orthonormal bases of same dimension).

### 3. `sensingcompress/v2/placement.py` — Q4 & Q5 Upgraded Placement Rules
- **Unified Fixed Sentinel Policy**: Draw a fixed random 10% sentinel set (`rng = np.random.default_rng(20261222)`) excluded from the deployable candidate pool for ALL methods on EVERY dataset.
- **Graph-Regularized Empirical Bayes Covariance $\tilde\Sigma_{\mathrm{std}}$** (fitted strictly on training data):
  - Compute standardized training sample covariance $\hat\Sigma_{\mathrm{std}}$ and Ledoit-Wolf shrinkage covariance $\hat\Sigma_{\mathrm{lw}}$.
  - Fuse with Stage 1 multilayer graph Laplacian $\bar L_w$ via precision/covariance graph shrinkage:
    $$\Omega_{\mathrm{graph}}(\beta, \gamma) = (\beta I + \gamma \bar L_w), \qquad \tilde\Sigma_{\mathrm{std}}(\alpha, \gamma) = \text{or } \big(\hat\Sigma_{\mathrm{lw}}^{-1} + \gamma \bar L_w\big)^{-1}\text{ rescaled to unit/empirical variance}$$
    Wait: test cleanly whether **precision-prior fusion** $P = (1-\lambda)\hat\Sigma_{\mathrm{lw}}^{-1} + \lambda (\beta I + \bar L_w)$ (or direct **covariance convex blend** $\tilde\Sigma_{\mathrm{std}} = (1-\lambda)\hat\Sigma_{\mathrm{lw}} + \lambda \, \mathrm{corr}((\beta I + \bar L_w)^{-1})$) gives lower inner-training-roll-forward reconstruction MSE! Select $(\lambda, \beta)$ strictly via inner training roll-forward validation (e.g., last 25% of train at $b = 0.10N, 0.20N$ on random subsets) — ZERO validation leakage!
  - Convert to physical-scale covariance $\tilde\Sigma_{\mathrm{phys}} = D_\sigma \tilde\Sigma_{\mathrm{std}} D_\sigma$ so A-optimal trace directly targets **original-unit MSE**!
- **All Competing Placement Methods** (each returns a complete nested permutation of `candidate_idx`):
  1. `random_mean`: 20 deterministic random permutations (evaluate each and average MSE + report median/p25/p75).
  2. `physical_degree`: Descending weighted degree in `W_phys`.
  3. `spatial_coverage`: Farthest-first traversal on pairwise distance (Haversine from lat/lon if available, else shortest-path on `W_phys`) starting from candidate medoid.
  4. `legacy_unweighted_uk_qr`: Exact legacy Stage 2 rule — row-pivoted QR on unweighted `U_raw[:, :K_op_raw]` + frozen D-optimal tail.
  5. **`weighted_spectral_qr` (P1)**: Row-pivoted QR on energy-weighted standardized multilayer basis $V = U_{\mathrm{optw}} \operatorname{diag}(\sqrt{e_1}, \dots, \sqrt{e_N})$ (selects nodes sequentially maximizing residual squared row norm in the energy-weighted space — naturally prioritizes dominant modes at small $b$ without any hard $K$ cutoff!).
  6. **`graph_bayes_a_optimal` (P2 — Primary Method)**: Exact Schur-complement A-optimal greedy minimizing $\mathrm{tr}(\tilde\Sigma_{\mathrm{phys}, V \mid S})$! At step $t$, given current residual covariance $R$, picking candidate $v$ reduces total posterior trace by $\|R_{:, v}\|_2^2 / R_{v,v}$ — exact $O(N^2)$ rank-1 update `R -= np.outer(r_v, r_v) / r_vv`! (Can score trace over ALL nodes $V$ or candidate+sentinel — strictly using training $\tilde\Sigma_{\mathrm{phys}}$, NEVER knowing which nodes are sentinels? Wait: to prevent ANY sentinel leakage, minimize trace over ALL $N$ physical nodes $\mathrm{tr}(\tilde\Sigma_{\mathrm{phys}, V \mid S})$ restricting selection to `candidate_idx`!)
  7. **`mi_greedy` (P3)**: Krause Gaussian MI-greedy on $\tilde\Sigma_{\mathrm{std}}$ restricted to `candidate_idx`.
  8. **`fault_resilient_a_optimal` (P4 — Q5 Resilient Placement)**: At each greedy step $t$, compute the A-optimal gain $\|R_{:, v}\|_2^2 / R_{v,v}$ PLUS a single-node-loss redundancy bonus: given the already-selected set $S$, identify the posterior covariance if each previously selected high-impact sensor were dropped (or equivalently maintain a **2-coverage / soft-redundancy regularized A-optimal** objective: blend $\mathrm{tr}(\tilde\Sigma_{V\mid S})$ with expected trace under independent Bernoulli sensor dropout probability $p_{\mathrm{fail}} = 0.20$ approximated cleanly via diagonal noise inflation $\tilde\Sigma_{S,S} + \eta I$ where $\eta = \frac{p_{\mathrm{fail}}}{1-p_{\mathrm{fail}}} \mathrm{diag}(\tilde\Sigma_{S,S})$!!).
     - **MATHEMATICAL GEM**: Think about that identity! Under independent sensor failure / observation noise with survival probability $1 - p$, the expected effective Fisher information of sensor $v$ is scaled down, equivalent to computing A-optimal Schur complement with inflated sensor observation noise $\tau_{\mathrm{res}} = \frac{p_{\mathrm{fail}}}{1 - p_{\mathrm{fail}}} \sigma_v^2$ (so picking a single node does NOT drop its residual variance to 0 — it leaves residual variance $\frac{p}{1} \sigma_v^2$, which **automatically incentivizes placing backup sensors near the highest-leverage hubs** while remaining exact $O(N^2)$ Schur updates!!). Implement and verify this exact closed-form `fault_resilient_a_optimal` rule!

### 4. `sensingcompress/v2/decoders.py` — Q4 Decoder Disentanglement & M25 Fix
All decoders take training data only for fitting, and at evaluation time take ONLY `Y_val_raw[:, S]` + `mask_val[:, S]` (grouped by exact availability bit-patterns). Return raw predictions `Y_hat` for all $N$ nodes (never copying truth inside the decoder).
Implement 4 decoders:
1. `D0_legacy_log_lmmse` (for traffic datasets `webtris_m25_L0`, `pems_d4_fwy101_L0`): Exact legacy spherical Ledoit-Wolf shrinkage on `log1p(Y)` + unbounded `expm1` inverse transform (directly reproduces M25 492/520 blow-up!).
2. `D1_graph_reg_lmmse` (Primary upgraded linear decoder): Standardized original-unit LMMSE using the train-only **multilayer-graph-regularized covariance** $\tilde\Sigma_{\mathrm{std}}$ (with inner-CV tuned $(\lambda, \beta)$), mapped back via $\hat Y = \mu_{\mathrm{tr}} + \sigma_{\mathrm{tr}} \hat Z$, with physical non-negativity clamp `np.maximum(0.0, ...)` when `nonnegative=True`.
3. `D2_tikhonov`: Graph Laplacian Tikhonov reconstruction (`(I_S + \lambda \bar L_w)` solve on standardized signal, $\lambda$ tuned via inner training CV over log-grid `[1e-4, 1e-3, 1e-2, 1e-1, 1.0]`, mapped back to physical units with non-negativity clamp if `nonnegative=True`).
4. `D3_causal_st_graph_ridge`: Causal Spatio-Temporal linear decoder using current available retained sensors at $t$ PLUS causal lag features ($t-1, t-2, t-4$) of the retained sensors (causally filled from prior retained observations only, NEVER using unobserved nodes or future steps!), fit via Ridge regression (`alpha` tuned on inner training CV) in standardized space and mapped back to physical units.

### 5. `sensingcompress/v2/prior_forecast.py` — Q3 First-Principles Pre-Deployment Service Forecast
For each budget $b$ and placement $S_b$, BEFORE touching `Y_val_raw`:
- Compute theoretical posterior variance at every node $i \in V_{\mathrm{eval}}$ under expected sensor availability (using observed training missing rate $m_j$ per sensor via diagonal noise inflation $\frac{m_j}{1-m_j}\sigma_j^2$ or Monte Carlo averaging over 30 sampled training availability masks!).
- Calibrate a single scalar drift inflation factor $\kappa_{\mathrm{drift}}$ strictly inside training (fit on first 75% of train, evaluate actual/theoretical RMSE ratio on last 25% of train across budgets).
- Compare 3 pre-deployment curve predictors on the validation curve (reporting integrated absolute normalized RMSE error + original-unit MAE/RMSE + worst underestimate):
  1. `multilayer_graph_prior` (uses $\tilde\Sigma_{\mathrm{phys}}$ with multilayer graph prior + $\kappa_{\mathrm{drift}}$)
  2. `cov_only_prior` (uses pure Ledoit-Wolf $\hat\Sigma_{\mathrm{lw,phys}}$ + $\kappa_{\mathrm{drift}}$)
  3. `naive_scale_baseline` (simple $\sqrt{1 - b/N} \cdot s_{\mathrm{tr}}$ or constant training std)

### 6. `scripts/v2/run_vertical_pilot_probes.py` — End-to-End Pilot Runner
- Budget grid: `q = [0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70]` (for `webtris_m25_L0`, also ensure `b=372, 492, 520` are explicitly evaluated!).
- **Primary Full Vertical Pilot (`webtris_m25_L0`)**: Run Q1, Q2, Q3, Q4 (all 7 placement rules × `D1_graph_reg_lmmse` + fixed-placement decoder comparison `D0` vs `D1` vs `D2` vs `D3`), and **Q5 Fault Stress Test** (0%, 10%, 20%, 30% persistent outages: 20 fixed random permutations, high-leverage targeted outages, and contiguous geographic cluster outages starting from central/dense regions, comparing `legacy_unweighted_uk_qr` vs `graph_bayes_a_optimal` vs `fault_resilient_a_optimal`!).
- **Cross-Domain Probes (`tamu_load_N1125`, `epa_us_multiyear_N689`, `pems_d4_fwy101_L0`)**: Run Q1, Q2, Q3, Q4 (all placement rules × `D1_graph_reg_lmmse` + decoder comparison `D0/D1/D2/D3` at core budgets `[0.05, 0.10, 0.20, 0.30, 0.50, 0.70]`).
- Save structured JSON (`pilot_results.json`), tidy CSV tables (`q1_q2_representation.csv`, `q3_prior_forecast.csv`, `q4_placement_comparison.csv`, `q4_decoder_comparison.csv`, `q5_fault_resilience.csv`), and a clear, concise **`pilot_summary.md`** under `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/`.

---

## Verification & Acceptance Tests Required
1. Run `python -m pytest -v tests/test_v2_vertical_pilot.py` — ALL tests must pass (including zero-leakage mutation invariance test, Proposition 1 white-noise floor test, Schur-complement exactness test, M25 outlier-explosion immunity test, and locked-test non-access test).
2. Run `python scripts/v2/run_vertical_pilot_probes.py` end-to-end and verify clean exit 0, wall-clock `< 300s`, finite outputs, and complete `pilot_summary.md`.
3. Report exact wall-clock runtime, test pass counts, and headline numerical tables (including any adverse/mixed cases honestly!) in your final output.

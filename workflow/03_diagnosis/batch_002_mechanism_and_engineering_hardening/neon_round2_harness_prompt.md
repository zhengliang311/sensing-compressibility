# Neon Surgical Harness Prompt — Round 2 (`batch_002_mechanism_and_engineering_hardening`)

You are implementing and executing **Round 2 (Phase 1.5 — Focused Local Mechanism & Engineering Hardening)** of `workflow/ROADMAP.md`, directly addressing every `P0`, `P1`, and `P2` item accepted in `workflow/03_diagnosis/batch_001_vertical_pilot_probes/04_triage_decision.md` (following ChatGPT Web `6.3 Astra Pro`'s Tier-W review `Sensing_R1_Referee_Review.md`).

## Core Guardrails (STRICT)
- **File Whitelist** — You may ONLY create/edit files inside:
  1. `sensingcompress/v2/*.py` (existing 6 modules + new `sensingcompress/v2/transformer_d4.py`)
  2. `scripts/v2/materialize_dev_splits.py`
  3. `scripts/v2/run_round2_hardening.py` (NEW Round 2 runner — keep `scripts/v2/run_vertical_pilot_probes.py` backward-compatible!)
  4. `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py` (NEW comprehensive Round 2 tests)
  5. Outputs ONLY under `data/v2_splits/` (local gitignored `/data/`) and `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/`
- **IMMUTABILITY BAN**:
  - Do NOT modify ANY file in `workflow/03_diagnosis/batch_001_vertical_pilot_probes/` (keep Round 1 baseline 100% immutable!).
  - Do NOT modify any legacy file in `scripts/revision/`, `docs/`, `manuscript/`, `configs/`, or legacy `sensingcompress/*.py`.
  - Do NOT access, deserialize, or evaluate ANY locked final test window (`M25` Weeks 10–12, `TAMU` Oct–Dec, `EPA` 2023–2024, `PeMS` May 4–10) or acquire NOAA E1 data.
  - Do NOT launch any remote/HPC jobs (`scheduleurm`/SSH) — run 100% locally on CPU (`torch 2.11.0+cpu` available).
  - Target total Round 2 runner wall-clock: **under 480 seconds** (keep every inner loop vectorized and bounded!).

---

## Work Packages to Implement & Execute

### WP1 (P0-1 & P0-2): Transfer-Safe Engine & Data Provenance Hardening
1. **Variable-Aware & Topology-Preserving Splits (`scripts/v2/materialize_dev_splits.py` + `sensingcompress/v2/data_loading.py`)**:
   - Upgrade `meta.npz` schema (preserving 100% backward compatibility with existing 41 tests):
     - Explicit per-variable `nonnegative: bool` (never hardcoded `True` for signed signals like temperature or bidirectional power flows).
     - Store BOTH `W_phys_sym` (for symmetric Laplacians) AND `W_phys_directed` (exact original asymmetric edges without `W.maximum(W.T)` erasure!).
     - Persist stable `site_ids` (1D string array) in `meta.npz` so sentinel splits never depend on row ordering.
   - Add **PeMS observed-only sensitivity cohort (`pems_d4_fwy101_L0_obs100`)**:
     - Read ONLY development-period raw PeMS files `data/pems/d04_text_station_5min_2026_04_13.txt.gz` through `2026_05_03.txt.gz` (Train = Apr 13–26, Val = Apr 27–May 3; **NEVER open May 4–10 files!**) matched to the 673 stations via persistent `site_ids`.
     - Mark an observation cell valid ONLY when `pct_observed == 100` AND `samples > 0` AND finite flow (record exact train/val valid fractions vs `as-published` and vs `pct_observed > 0`).
     - Also run a **cutoff-only eligibility audit** (reporting how many sites in M25, EPA, PeMS_obs100 meet training-only coverage thresholds such as $\ge 80\%$ in train vs legacy full-period panels) AND an **EPA daily negative-value / duplicate-record audit** directly on 2018–2022 raw daily files (quantifying exact negative PM2.5 rates and why retained-site clipping created 0.445% SSE at EPA `b=483`).
2. **Decoder Transfer Safety & Memory Scaling (`sensingcompress/v2/decoders.py`)**:
   - **Fix `D2_tikhonov` unanchored disconnected-component crash (`LinAlgError`)**:
     - Compute connected components of `L` (via `scipy.sparse.csgraph.connected_components` on off-diagonal nonzeros).
     - For any component containing at least one live observed sensor at time $t$, solve the restricted SPD subsystem cleanly (and handle dynamic loss of a component's last live anchor when missing masks vary across $t$!); for any component with ZERO live observed sensors, output standardized `0.0` (training mean fallback) without crashing!
   - **Fix retained-site measurement clipping**:
     - Add `preserve_measured: bool = True` to `Decoder.predict()`: when `preserve_measured=True`, exact live observed retained cells `(t, s)` where `mask[t, j]` is True keep their exact measured value `Y_observed[t, j]` (never altered by nonnegativity clamping or numerical drift!), while clamping unretained predictions only when `nonnegative=True`.
   - **Memory-bounded `D3` + `D3` Disentanglement**:
     - Add clean `D3_inst_ridge` (lags=(), gamma=0.0), `D3_lag_only` (lags=(1,2,4), gamma=0.0), and `D3_causal_st_graph_ridge` (lags=(1,2,4), tuned `gamma >= 0`).
     - Ensure `D3` uses primal-dual Woodbury/SVD fallback or avoids caching giant dense `(4b, 4b)` matrices across budgets so memory stays strictly bounded for large $N, b$.
3. **Truncated Greedy Placements & Target-Weighted Objectives (`sensingcompress/v2/placement.py`)**:
   - Support `max_budget: int | None = None` in `a_optimal`, `mi_greedy`, and new `block_a_optimal` so greedy selection stops at `max_budget` instead of wasting $O(N^3)$ on unused tails (preserving full permutation when `max_budget=None`).
   - Support explicit diagonal target weight vector `target_weights: np.ndarray | None = None` in `a_optimal`:
     - **`P2_phys`**: $W = D_\sigma^2$ (physical variance trace across all nodes, existing default).
     - **`P2_std`**: $W = I$ on standardized covariance (equal standardized site error across valid nonconstant sites).
     - **`P2_target`**: known-target/sentinel weighted diagnostic $W_{ii} = 1\{i \in H\}\hat u_i$, paired with matched target-aware MI comparator **`MI_target`** maximizing $I(z_S; z_H)$!
   - Implement Astra Pro's exact greedy **expected block-dropout Schur placement (`block_a_optimal` / `P5_block_a_opt`)**:
     - Given scenario hazard footprints $\{F_\omega\}$ with nonnegative weights $\{a_\omega\}$ ($\sum a_\omega = 1$, including no-failure scenario $F_0 = \emptyset$) and physical covariance $C$ + target weights $W$:
     - Maintain scenario residual covariances $R_\omega$ initialized to $C$; at each step select candidate $j$ maximizing $\Delta_j = \sum_{\omega : j \notin F_\omega} a_\omega \frac{R_{\omega, :j}^\top W R_{\omega, :j}}{R_{\omega, jj}}$ (skipping $R_{\omega, jj} \le 10^{-12}$) and apply rank-1 Schur update `dger` to each surviving $R_\omega$ where $j \notin F_\omega$.
4. **Representation Controls (`sensingcompress/v2/representation.py`)**:
   - Add **training PCA frontier** (top-$K$ standardized principal components) and **degree-preserving rewired graph null** (configuration-model / double-edge-swap rewiring of `W_phys` + learned layers preserving degree sequence) to Q1–Q2 `retention()`!
5. **Restartable 3-Stage Architecture (`P0-3`)**:
   - Structure `scripts/v2/run_round2_hardening.py` cleanly into three separated stages with disk checkpoints:
     - **Stage A (`fit_and_seal`)**: Runs strictly on `load_training()` (ZERO validation access!), writes `sealed_forecast_receipt.json` (containing SHA-256 hashes of all pre-deployment forecast arrays, placement orders, chosen hyperparameters, and decision calls) BEFORE Stage B begins!
     - **Stage B (`score_validation`)**: Loads `val.npz` + verifies `sealed_forecast_receipt.json` SHA-256, scores all validation experiments without modifying any fit artifact.
     - **Stage C (`aggregate_and_summarize`)**: Writes `round2_results.json`, tidy CSVs, and `round2_summary.md`.
   - Freeze **width-weighted trapezoidal curve mean over the common retention grid** as primary curve summary alongside equal-point mean!

---

### WP2 (P1-1): Q3 Exact Mismatched-Risk, Mask-Aware & Historical-Replay Forecasting + Decision Risk
In `sensingcompress/v2/prior_forecast.py` and `scripts/v2/run_round2_hardening.py`:
1. Implement exact **mismatched linear risk** function `mismatched_risk(A_rec, M_eval, scale, S, target_weights, mask_weights=None)` computing:
   $$R_M(B_A) = \mathrm{tr}\big(Q(I - B_A H_S) M (I - B_A H_S)^\top\big) = R_M(B_M) + \|Q^{1/2}(B_A - B_M)(H_S M H_S^\top)^{1/2}\|_F^2$$
   and verify both sides match to `< 1e-10` in unit tests!
2. Across **expanding chronological training origins** (at least 2 inner chronological origins per panel where calendar supports, e.g., EPA fit 2018–2019→2020 & 2018–2020→2021; M25/TAMU/PeMS 50%→67% & 67%→100% of train), compare **5 pre-deployment predictors** on identical placements (`P2_phys`, `MI`, `random`) and budgets (using both width-weighted & equal-point summaries):
   1. `graph_posterior` (current uptime-inflated Schur on `cov.std`, calibrated with its own $\kappa$)
   2. `lw_posterior` (current uptime-inflated Schur on `cov.lw`, independently calibrated)
   3. `mismatched_graph_under_lw` (deployed `D1` graph gain $B_A$ evaluated under empirical LW second moments $M = \hat\Sigma_{\mathrm{lw}}$, with independent calibration)
   4. `mask_averaged_mismatched_risk` (averaged over 25 sampled real training availability masks $H_m$ using actual mask-adapted gain $B_{A,m}$ evaluated under $\hat\Sigma_{\mathrm{lw}}$, independently calibrated)
   5. `oof_historical_d1_replay` (direct out-of-fold historical replay of the actual deployed `D1` decoder including clipping & real training masks on the inner holdout blocks!)
   - Include uncalibrated versions AND calibrated scale baseline as controls.
3. Score **operational decision-risk metrics** across predeclared dimensionless service thresholds $\epsilon \in \{0.15, 0.25, 0.35, 0.50\} \times \mathrm{RMS}_{\mathrm{train}}$:
   - **False feasibility rate** (fraction of declared feasible calls whose realized RMSE exceeds $\epsilon$),
   - **Excess sensors** on true-feasible calls ($b_{\mathrm{pred}} - b_{\mathrm{actual}}$),
   - **Abstention accuracy** (correctly flagging unattainable thresholds),
   - **Layout selection regret** (realized RMSE ratio when choosing best placement by forecast vs oracle best placement).

---

### WP3 (P1-2): EPA $4\times 4$ Crossed Covariance Ablation + 3-Rotation Stratified Sentinel Study
1. **EPA $4\times 4$ Crossed Covariance Experiment**:
   - On EPA across calendar-aligned chronological folds (**Origin 1**: fit 2018–2019 → score 2020; **Origin 2**: fit 2018–2020 → score 2021; plus dev validation 2022) under **frozen graph weights** (refitted strictly inside each origin!), cross the 4 placement covariances `{LW, Prec(0.40), Cov(0.40), Cov(0.50)}` with the 4 decoder covariances `{LW, Prec(0.40), Cov(0.40), Cov(0.50)}` (all 16 cells!) plus `random` and `MI` anchors!
   - Also run the **`_corr()` normalization ablation** on `Prec(0.40)` (normalized vs unnormalized inverse fused precision, logging diagonal scale drift, trace multiplier, condition number, and gain norm!).
2. **3-Rotation Disjoint Stratified Sentinel Study (`P2_phys` vs `P2_std` vs `P2_target` vs `MI` vs `MI_target`)**:
   - On M25, TAMU, EPA, PeMS (as-published), and **PeMS_obs100**, construct **3 disjoint stratified 10% sentinel rotations** (indexed by persistent `site_id`: Rotation 0 = original seed for continuity, Rotations 1 & 2 = disjoint stratified sets) — re-running placement selection freshly for each exclusion set!
   - Report both **physical-unit** and **standardized-unit** width-weighted and equal-point sentinel RMSE across all 3 rotations!

---

### WP4 (P1-3): M25 Exogenous Multi-Center Geographic Block-Dropout Resilience
- On M25 (`webtris_m25_L0`), define **exogenous physical geographic hazard footprints $F_\omega \subseteq V$** completely independent of sensor placement (all network sites within fixed geodesic radii $r \in \{8\text{ km}, 15\text{ km}\}$ of fixed geographic centers):
  - **Training design centers**: 6 spatially spread centers covering M25 quadrants (never used in evaluation!).
  - **Disjoint held-out evaluation centers**: 6 geographically disjoint centers on M25 (`min` separation from training centers maximized).
- Train **`P5_block_a_opt`** strictly on the 6 training footprints + normal-service weight (`a_0 = 0.5`, each training hazard `0.5/12` across 6 centers × 2 radii), with exact physical covariance $C$.
- Compare `P2_phys`, `P4(0.05)`, `P4(0.20)`, **`P5_block_a_opt`**, `spatial_coverage`, and `legacy_qr` on:
  - Normal service RMSE (fixed sentinels, width-weighted & equal-point over core budgets `[5, 10, 20, 30, 50, 70]%`),
  - Held-out 6-center × 2-radius geographic outage RMSE (mean across centers, **worst-center tail RMSE**, mean degradation, and realized fraction of retained sensors knocked out!).

---

### WP5 (P1-4 & P2-2): `D3` Disentanglement + Minimal Causal `D4` Smoke Prototype + L1 Resource Qualification
1. **`D3` Disentanglement on BOTH `P2_phys` and `legacy_qr` Layouts**:
   - On M25, TAMU, EPA, PeMS, compare `D1_graph_reg_lmmse`, `D3_inst_ridge` (no lags, no graph), `D3_lag_only` (lags, `gamma=0`), and `D3_causal_st_graph_ridge` (lags + tuned graph smoothing) on **BOTH `P2_phys` and `legacy_qr`** at core budgets!
2. **Minimal Strictly Causal `D4` (`CausalGraphTemporalTransformer`) Smoke Prototype (`sensingcompress/v2/transformer_d4.py`)**:
   - Implement a lightweight, clean, strictly causal PyTorch model operating on current live retained observations + causal lag window (`L_hist = 4` or `8` steps of retained sensors only, with explicit observation mask & staleness/age channels; **ZERO unobserved-node history and ZERO future tokens**!).
   - Provide 4 matched-parameter/matched-compute ablations:
     - `D4_full` (graph-biased attention / message-passing using train-only adaptive multilayer graph + causal temporal self-attention)
     - `D4_graph_free` (identical architecture with zero graph bias)
     - `D4_shuffled_graph` (identical architecture with randomly permuted node graph adjacency)
     - `D4_temporal_only` (per-node temporal encoder + linear spatial readout, no spatial attention)
   - Run a fast local CPU smoke test on M25 (`b in {74, 147, 368}` on `P2_phys` layout, e.g., 15–25 epochs with AdamW on mini-batches, target `< 60s` total on CPU!) reporting parameter count, latency, peak RSS, and validation RMSE vs `D1` & `D3` (honestly reporting whether a tiny CPU smoke run beats `D1`/`D3` or simply validates causality & GPU readiness!).
   - **Mandatory Mutation-Invariance Test**: Mutate EVERY unobserved target cell and EVERY future timestamp ($> t$) in a test batch and assert `D4` output at time $t$ changes by `< 1e-6`!
3. **Realistic L1 Resource Qualification**:
   - Using the training-only prefix of local `data/path_b_cache/pems_d4_L1_N2291.pkl` (`N=2,291`, first `1,500` training steps ONLY — never touching validation/test rows via `_DevCache` or safe slice!) OR a clean `N=2,291` realistic qualification harness, profile and log exact wall-clock seconds and peak resident memory (RSS MB via `psutil` or `tracemalloc`/Windows `GetProcessMemoryInfo`) for:
     - Multilayer L1–L5 construction + eigendecomposition,
     - Truncated `P2_phys`, `MI`, and `P5_block_a_opt` up to `max_budget = ceil(0.70 * N)`,
     - Memory-bounded `D1`, `D2` (component-safe), and `D3`!

---

## Verification & Acceptance Tests Required
1. ALL original 41 tests in `tests/test_v2_vertical_pilot.py` MUST continue to pass (`41/41`).
2. ALL new tests in `tests/test_v2_round2_hardening.py` MUST pass, including:
   - Disconnected-component `D2` static & dynamic anchor-loss tests (reproducing and passing Astra Pro's 2-component example!),
   - Signed-variable (`nonnegative=False`), directed-graph preservation, persistent `site_ids`, and `preserve_measured=True` tests,
   - Exact mismatched-risk identity $R_M(B_A) = R_M(B_M) + \|Q^{1/2}(B_A-B_M)(H_S M H_S^\top)^{1/2}\|_F^2$ (`atol=1e-10`),
   - Exact `block_a_optimal` greedy gain matching direct scenario-weighted trace recomputation (`atol=1e-10`),
   - Restartable 3-stage `sealed_forecast_receipt.json` SHA-256 verification & zero-validation-access during Stage A,
   - `D4` strict causality & unobserved-target mutation-invariance test (`< 1e-6`).
3. Run `python scripts/v2/run_round2_hardening.py` end-to-end (clean exit 0, `< 480s`, all outputs finite, zero NaN/Inf) and generate `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/round2_summary.md` + `round2_results.json` + `sealed_forecast_receipt.json` + tidy CSV tables.
4. Report exact wall-clock time, test counts, L1 peak RSS, and honest numerical findings (including every null/adverse result!).

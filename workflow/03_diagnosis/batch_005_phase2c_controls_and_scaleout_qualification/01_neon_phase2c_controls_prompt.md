# Neon Surgical Harness Prompt — Phase 2C Stream 1: Mechanistic Controls, Continuous Objective Interpolation R_alpha(S), Placement Fairness & Decision-Aware Q3 Calibration

You are implementing Phase 2C Stream 1 under Neon's contract (`gpt-6.3-astra @ ultra`, `sandbox: workspace-write`). Reply strictly in **English**.

## Scientific Context (Authorized by Round 4 Tier-W `milestone_passed` & `ROADMAP.md`)
Phase 2B proved replicated dual-objective separation on US/EU hydrology (`P2_phys` 34/36 individual physical wins, `P2_std` 28/36 standardized wins) and a crucial operational boundary case on German LV power grid `FeederBW` (`P2_phys` 6/6 reverse active-power export wins, Q3 historical replay leading threshold-budget decisions while LW/mismatched lead point forecasts & layout selection).
Stream 1 builds the complete, self-contained **Phase 2C Mechanistic Control, Placement Fairness, and Decision-Aware Q3 Calibration Engine** without breaking ANY frozen Phase 1.5/2A/2B modules or tests.

---

## Strict File Whitelist (CREATE ONLY THESE 3 NEW FILES — DO NOT EDIT ANY EXISTING FILES)
1. `sensingcompress/v2/phase2c_controls.py`
2. `scripts/v2/run_phase2c_l0_controls.py`
3. `tests/test_v2_phase2c_controls.py`

**HARD ANTI-DRIFT BAN**:
- Do NOT modify ANY existing file in `sensingcompress/`, `scripts/`, `tests/`, or `workflow/`! (Another parallel Codex worker owns `transformer_d4.py` and `materialize_phase2c_controls.py` — strict file disjointness is mandatory!)
- Do NOT access the network, SSH, SCP, or `scheduleurm`.
- Maintain strict Python 3.10+ compatibility (`ast.parse(..., feature_version=(3, 10))`).
- Import and reuse verified primitives from `sensingcompress.v2.{data_loading,representation,placement,decoders,prior_forecast,phase2a,phase2b,receipts}` cleanly.

---

## Exact Required Specifications

### 1. `sensingcompress/v2/phase2c_controls.py`
Implement five rigorously tested scientific modules:

#### Module A — Flagship Continuous Objective Interpolation $R_\alpha(S)$ & Variance Concentration $H_\sigma$
- `variance_concentration(scale, supported_mask)`: compute training-only variance heterogeneity descriptors from $v_i = \sigma_i^2$ over `supported_mask`:
  - `h_sigma_entropy`: normalized Shannon entropy $-\sum p_i \log p_i / \log n_{\mathrm{sup}} \in [0, 1]$ where $p_i = v_i / \sum v_j$, AND concentration $C_\sigma = 1 - H_\sigma \in [0, 1]$ (higher = more concentrated).
  - `gini_var`: Gini coefficient of $v_i$.
  - `top10_var_share`: fraction of total variance carried by the top 10% highest-variance supported sites.
  - `sd_log10_iqr` and `sd_p95_p05_ratio`: robust scale-span ratios.
  - Strictly scale-invariant (identical under `MW` vs `kW` rescaling!).
- `alpha_objective_sweep(cov_std, scale, supported_mask, candidate_idx, max_budget, alphas=(0.0, 0.25, 0.5, 0.75, 1.0))`:
  - Define scale-invariant reference $\sigma_{\mathrm{ref}} = \mathrm{median}(\sigma_{\mathrm{supported}})$ (fallback `1.0` if empty/zero).
  - For each $\alpha \in \mathrm{alphas}$, set target weights $w_i(\alpha) = (\sigma_i / \sigma_{\mathrm{ref}})^{2\alpha}$ on supported nodes (`0.0` on unsupported nodes), and compute greedy A-optimal placement via `placement.a_optimal(cov_std, candidate_idx, p_fail=0.0, max_budget=max_budget, target_weights=w_alpha)`.
  - Mathematical invariance property: at $\alpha = 0.0$, $R_0(S) = \operatorname{tr}(C_{V\mid S})$ (matches `P2_std`); at $\alpha = 1.0$, $R_1(S) = \sigma_{\mathrm{ref}}^{-2}\operatorname{tr}(D_\sigma^2 C_{V\mid S})$ (matches `P2_phys`, strictly invariant to multiplying units by any $c > 0$!).
  - Provide `score_alpha_sweep(...)` evaluating every $\alpha$ across all 3 sentinel rotations × all budgets on:
    - physical `rmse` & `achieved_width_rmse`, `equal_site_standardized_rmse`,
    - Jaccard overlap of retained prefix $S_b(\alpha)$ with $S_b(0.0)$ and $S_b(1.0)$,
    - downstream/area concentration (mean percentile rank & Spearman correlation between selection priority and `drainage_area_km2` when present in `meta`),
    - specific discharge `mm/day` (when `drainage_area_km2` present), flood tail (`>= train_q95`), and reverse-export regime (`P < 0` when `nonnegative=False`).

#### Module B — Matched 1-Layer Physical-Only Rewiring (`R4-P1-03` / `P1-02`)
- `rewire_physical_preserving_components(W_sym, rng, swaps_per_edge=10)`:
  - Takes a single symmetric nonnegative adjacency matrix `W_sym` (sparse CSR or dense), identifies connected components, and performs degree-preserving double-edge swaps STRICTLY WITHIN each connected component (preserving: (i) exact node degrees / topology connectivity count, (ii) exact multiset of edge weights, and (iii) exact connected-component membership!). Keep zero diagonal and exact symmetry.
- `matched_physical_rewiring_control(rep, W_sym, Z_val, supported_mask, n_seeds=25, seed=20261223)`:
  - Evaluates `physical_only` energy retention at the EXACT same bandwidth `K = rep.K_optw` (and also `K_phys` = `rep.K_std` if distinct — report clearly at `K_optw` so it matches Q1!).
  - Runs `n_seeds` independent matched 1-layer rewirings of `W_sym` ONLY (never mixing in correlation/MI/lag layers!), computes each seed's out-of-window retention at the identical bandwidth `K`, and returns:
    - `physical_only_retention`, `rewired_1layer_mean`, `rewired_1layer_std`, `rewired_1layer_q05`, `rewired_1layer_q95`, `delta_mean`, `empirical_p_value` (`(1 + count(rewired >= physical_only)) / (n_seeds + 1)`), `n_seeds`, and `component_preserved=True`.

#### Module C — Downstream Directed River Operators (`R4-P1-03`)
- `directed_operator_laplacians(W_phys_directed, W_phys_sym)`:
  - Constructs four explicitly distinct normalized physical-layer operators (all symmetric PSD `N x N` matrices usable in both spectral representation AND `fit_covariance` graph-regularized placement/decoding, so downstream impact is tested end-to-end!):
    1. `symmetric`: standard symmetric normalized Laplacian of `W_phys_sym`.
    2. `forward_directed`: `representation.directed_routing_laplacian(W_phys_directed)` (note: document that normalized random walk cancels weights at out-degree-1 nodes).
    3. `reversed_directed`: `representation.directed_routing_laplacian(W_phys_directed.T)` (upstream-reversed control!).
    4. `travel_time_weighted_directed`: weight-preserving directed flow operator that DOES NOT cancel `exp(-km/50)` edge weights at unit out-degree nodes! Specifically, let $W_d = W_{\mathrm{phys,directed}}$ scaled by its median nonzero weight $\bar w$ (unitless), form the directed flow incidence operator $B_d$ where edge $e=(u\to v)$ has weight $w_e = (W_d)_{uv}/\bar w$, or equivalently construct the Hermitian/symmetrized travel-time directed flow energy $L_{\mathrm{tt}} = D_{\mathrm{out}} - \frac{1}{2}(W_d + W_d^\top) + \frac{1}{2}(D_{\mathrm{in}} - D_{\mathrm{out}})_{\text{clipped}}$ — BETTER AND STRICTLY PSD + NON-CANCELLING: let $L_{\mathrm{tt\_unnorm}} = \mathrm{diag}(W_d \mathbf{1} + W_d^\top \mathbf{1}) - (W_d + W_d^\top)$ normalized by a SINGLE global scalar $\lambda_{\max}$ (so relative edge weights $w_e = \exp(-km/50)$ are 100% PRESERVED even when out-degree = 1!), PLUS a directional asymmetry penalty via $L_{\mathrm{flow}} = \frac{1}{2} L_{\mathrm{tt\_scaled}} + \frac{1}{2} (I - \tilde P_{\mathrm{fwd}})^\top (I - \tilde P_{\mathrm{fwd}})$ where $\tilde P_{\mathrm{fwd}} = D_{\max}^{-1} W_d$ uses global $D_{\max} = \max_i (\text{out-deg}_i)$ so out-degree-1 edge weights NEVER cancel! Verify `L_tt` is strictly symmetric PSD AND strictly sensitive to BOTH reversing edge direction (`W_d` vs `W_d.T`) AND changing edge weights on a directed chain (`u -> v -> w` with `w1 != w2`)!
- `evaluate_directed_operators(...)`: evaluates all 4 operators on (a) Q1 out-of-window retention (`K_optw`), AND (b) downstream `fit_covariance` (using each operator as `L_phys` with the panel's selected fusion family/weight) -> `P2_phys` & `P2_std` placement -> `D1` validation RMSE across all 3 sentinel rotations × all budgets!

#### Module D — Placement Fairness & Objective-Specific Covariance CV (`R4-P1-05`)
- `tune_independent_mi_covariance(...)`: runs the EXACT same blocked-time `CV_GRID` (excluding `ablation=True`) over the EXACT same folds and common eval targets, scoring `mi_greedy(cov_std, ...)` directly on both physical MSE (`MI_indep_phys_cv`) and standardized MSE (`MI_indep_std_cv`), so `MI` receives equal search budget instead of inheriting `P2`'s covariance!
- `select_objective_specific_covariances(cv_records)`: selects separate `P2_phys_only_cv` (minimizing `P2_phys_mse` alone), `P2_std_only_cv` (minimizing `P2_std_mse` alone), and `joint_cv` (existing combined criterion), and evaluates each downstream!
- Additional fair placement baselines (all strictly train-only, sentinel-excluded, capacity-capped):
  - `MI_indep_phys`: `mi_greedy` using `MI_indep_phys_cv` covariance.
  - `MI_target`: `placement.mi_greedy(cov_std, candidate_idx, max_budget, target_idx=held_or_eval_targets)` (Wait: NEVER peek at validation sentinel IDs if we claim general deployment, OR clearly label `MI_target_sentinel` alongside `P2_target_sentinel` as matched target-aware upper bounds targeting the declared held set `H`, identically matching Round 2 `MI_target` vs `P2_target`!).
  - `P2_target_phys`: `placement.a_optimal` with target weights supported on `H` (matched comparator for `MI_target_sentinel`).
  - `top_var`: deterministic descending ranking by training variance $\sigma_i^2$ (supported sites first).
  - `top_area`: deterministic descending ranking by `drainage_area_km2` when available in metadata (hydrology physical heuristic baseline!).
  - `random_repeated`: `n_random_seeds=10` deterministic random draws (reporting mean, std, min, max across the 10 draws).

#### Module E — Q3 Three-Endpoint Separation & Layout-Aware Residual Calibration (`R4-P1-04`)
- `calibrate_q3_decision_aware(train, stops, selection, pool, held, requested_budgets, *, n_origins=None, shrinkage_tau=2.0, alpha_upper=0.10, layouts=("P2_phys", "MI", "random"))`:
  - Builds rolling chronological training origins (`n_origins` up to 4–6 if training length allows, falling back gracefully to available stops >= 2; strictly causal: every origin `o` uses ONLY `train[:stop_o]` for fitting and `train[stop_o:next_stop_o]` as pseudo-validation!).
  - For every origin `o`, layout `l`, budget `b`, and base predictor `p in ("graph_posterior", "lw_posterior", "mismatched_graph_under_lw", "mask_averaged_mismatched_risk", "oof_historical_d1_replay")`, collects realized pseudo-val RMSE $R^{\mathrm{actual}}_{o,l,b}$ and uncalibrated forecast $\widehat R_{o,l,b,p}$, yielding log-ratio residual $r_{o,l,b,p} = \log((R^{\mathrm{actual}}_{o,l,b} + 10^{-12}) / (\widehat R_{o,l,b,p} + 10^{-12}))$.
  - **Option A — Partially Pooled Layout-Aware Residual Calibration (`partial_pool_layout`)**:
    - Computes pooled mean $\bar r_p$ and layout-specific mean $\bar r_{l,p}$ across $n_{l,p}$ origin-budget pairs, shrinks $\hat\mu_{l,p} = \frac{n_{l,p}}{n_{l,p} + \tau}\bar r_{l,p} + \frac{\tau}{n_{l,p} + \tau}\bar r_p$.
    - Computes centered residuals $e_{o,l,b,p} = r_{o,l,b,p} - \hat\mu_{l,p}$ (plus optional regularized linear slope in retention fraction $b/N$ when $n_{l,p} \ge 4$!) and one-sided upper quantile $q_{1-\alpha, l, p}$ (partially pooled between layout and global residual quantiles).
    - Produces:
      - Point forecast: $\widehat R^{\mathrm{pt}}_{l,b,p} = \widehat R_{l,b,p} \exp(\hat\mu_{l,p})$
      - Conservative decision upper bound: $\widehat R^{\mathrm{dec}}_{l,b,p} = \widehat R_{l,b,p} \exp(\hat\mu_{l,p} + q_{1-\alpha, l, p})$
    - **Non-monotone explicit budget search**: searches ALL candidate budgets $b_1 < b_2 < \dots < b_m$ and selects the SMALLEST $b$ satisfying $\widehat R^{\mathrm{dec}}_{l,b,p} \le \varepsilon$ (and never assumes curves are strictly decreasing!).
  - **Option B — Regime-Stratified Rolling-Origin Empirical Envelopes (`regime_envelope`)**:
    - Computes strictly pre-origin observable variance/activity descriptor $s_o$ for each origin `o` (e.g., training tail/RMS ratio of the preceding block), partitions origins into high-variance vs baseline strata (or uses all origins when $< 4$), and computes the empirical upper envelope $\max_{o \in \text{stratum}} \exp(r_{o,l,b,p})$ per `(l, b, p)`.
    - **Escalation-before-abstention rule**: if the nominal budget fails the envelope bound, explicitly escalates to the smallest larger budget $b' > b$ whose envelope bound satisfies $\le \varepsilon$ before abstaining!
  - **Separated Three-Endpoint Scoring (`score_q3_three_endpoints`)**:
    - Compares `pooled_legacy`, `option_a_partial_pool`, `option_b_regime_envelope`, `oof_historical_d1_replay`, and fixed-layout controls (`fixed_P2_phys`, `fixed_MI`) across all 12 thresholds on THREE strictly separated tables:
      1. `point_forecasts`: `wMAE`, `discrete_mae`, `wNRMSE` (`wMAE / rms_train`),
      2. `layout_selection`: `exact_oracle`, `mean_regret`, `regret_vs_fixed_P2_phys`, `regret_vs_fixed_MI`,
      3. `budget_sufficiency`: `queries`, `declarations`, `achievable`, `false_feasible`, `ff_rate_given_declared`, `false_abstain`, `fa_rate_given_achievable`, `correct_abstention`, `avg_excess_sensors`, `boundary_queries`, `boundary_ff_rate` (thresholds strictly within `[min_actual, max_actual]`).

### 2. `scripts/v2/run_phase2c_l0_controls.py`
- Clean 4-stage cold-process CLI runner (`--stage fit|score|aggregate|restart-check|all`) matching `run_phase2b_canaries.py`'s cryptographic SHA-256 sealing & restart-check standard (`0` changed scientific fields!), accepting `--splits-root`, `--manifest-path`, `--out-dir`, `--panels`, `--threads 1`, `--n-rewire-seeds 25`, `--n-random-seeds 10`.
- Also supports `--origin-weather-graphs <json>` (optional path to origin-specific FeederBW weather graphs produced by Stream 2, defaulting cleanly to fixed `W_phys` when omitted).

### 3. `tests/test_v2_phase2c_controls.py`
- Comprehensive offline synthetic unit test suite covering ALL five modules + full 4-stage cold runner with `0` restart drift:
  - $R_\alpha(S)$: verify $\alpha=0$ matches `P2_std`, $\alpha=1$ matches `P2_phys`, exact `MW`-vs-`kW` unit invariance of $H_\sigma$ and $R_\alpha$ orders, and monotonic tradeoff between physical & standardized error on heteroskedastic synthetic network.
  - Matched 1-layer physical rewiring: verify exact degree sequence, exact edge-weight multiset, exact connected-component preservation, zero self-loops, exact symmetry, and `empirical_p_value` bounds.
  - Downstream directed river operators: verify all 4 operators are symmetric PSD AND `travel_time_weighted_directed` is strictly sensitive to BOTH reversing edge direction AND changing edge weights on a directed chain where every node has out-degree $\le 1$!
  - Placement fairness: verify `MI_indep_phys_cv` tunes independently over `CV_GRID`, `P2_phys_only_cv` selects strictly by `P2_phys_mse`, `top_var` / `top_area` / `random_repeated` exclude sentinels and obey capacity caps.
  - Q3 decision-aware calibration: construct synthetic layout-heterogeneous miscalibration (where `P2_phys` has ratio `~1.0` and `MI`/`random` have ratio `~1.6`!) and verify Option A (`partial_pool_layout`) eliminates `MI`/`random` false-feasible violations relative to `pooled_legacy` while keeping `P2_phys` sharp, and verify explicit non-monotone budget search and 3-endpoint denominator arithmetic.
  - End-to-end 4-stage cold runner (`fit -> score -> aggregate -> restart-check`) verifies `changed_scientific_fields == 0` and receipt tamper rejection.

---

## Mandatory Offline Verification Before Returning
1. `python -m py_compile sensingcompress/v2/phase2c_controls.py scripts/v2/run_phase2c_l0_controls.py tests/test_v2_phase2c_controls.py`
2. Python 3.10 AST check (`ast.parse(..., feature_version=(3, 10))`) on all 3 files.
3. Run `pytest tests/test_v2_phase2c_controls.py -q` AND confirm zero regressions on `tests/test_v2_phase2b_polish.py tests/test_v2_phase2a_canaries.py`.
4. Confirm `git status` shows ONLY your 3 new files (no edits to existing files!).

Return a concise English implementation & verification summary.

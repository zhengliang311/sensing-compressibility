# Research Roadmap — Sensing Compressibility of Large-Scale Infrastructure Networks

- **Project Root**: `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`
- **GitHub Remote**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`, clean repository excluding large raw/cache data, binary weights/archives, ephemeral logs, and secrets; full historical archive preserved locally on `revision-ncomms-final-contract-20260827` @ `ba1be7db`).
- **Target Venues**: *Nature Communications* / *Nature Cities* / *Nature Machine Intelligence* (Method + Mechanism dual contribution)
- **Git / Review Policy**: Standard `research-relay-workflow` flow — commit & push verified code/results to `origin main` (never push large binaries, raw caches, or `.env`/credentials), and pass the repo URL + pushed SHA + `01_handoff.md` + `05_plan_fidelity_and_integrity_audit.md` + summary artifacts to ChatGPT Web `6.3 Astra Pro` (max) at milestones.
- **Baseline Checkpoint Commit**: `ba1be7db` (local full pre-import checkpoint); imported historical chats & design files (sanitized) in `imported_history_and_designs/`.

---

## 1. Preserved Original Vision & Upgraded Scientific Spine

We preserve BOTH the original proposal's transformative ambition (*From Over-Sensing to Smart-Sensing* across heterogeneous infrastructure domains) AND the 2026-12-13 six-question scientific backbone (**Q1–Q6**), while **surgically upgrading the mathematical operators, placement algorithms, decoders, pre-deployment forecasting mechanism, and execution architecture** so the framework delivers genuine positive breakthroughs alongside rigorous mechanism boundaries.

### Core Research Question (Q1–Q6 Chain)
> **When does an infrastructure network's historical sensing compressibility prospectively predict how many sensors can be retired at a declared service standard — and when does that inference fail (requiring principled abstention)?**
>
> Our framework explicitly disentangles four quantities that can diverge substantially in real-world systems: **(1) signal compressibility**, **(2) sensor observability**, **(3) reconstruction accuracy**, and **(4) prospective decision risk under realistic availability and failure processes**.

| Core Question | Scientific Target | Upgraded Methodology (`sensingcompress/v2/`) |
| :--- | :--- | :--- |
| **Q1. Representation & Redundancy (Stage 1A/1B)** | Quantify true physical-node compressibility; separate intrinsic low-rank signal dimensionality from multilayer graph alignment. | **Proposition 1** (expose strong-coupling $1-1/L$ layer-division artifact); train-only **standardized signal space** ($\tilde x_i = (x_i-\mu_i)/\sigma_i$); compare equal-weight $\bar L$ vs **train-only adaptive layer-weighted** $\bar L_w = \sum_\ell w_\ell L_\ell$; track both intrinsic covariance effective rank $d_{\mathrm{eff}}$ and physical graph bandwidth $K_{\mathrm{op}}^{\mathrm{std}}$. |
| **Q2. Cross-Time Transfer & Layer Attribution (Stage 1B)** | Test whether training-derived multilayer subspaces persist out-of-window and beat matched random, physical-only, and best single-layer controls. | Strict roll-forward temporal blocks; same nodes, same center/scale, same denominator; adaptive layer weights learned strictly within training inner folds. |
| **Q3. Pre-Deployment Service Curve Forecasting (Replaces rank-saturated V3)** | Predict the full validation RMSE curve $\mathrm{RMSE}(b)$ **before seeing validation outcomes**, without cross-family overfitting. | **First-Principles Zero-Cross-Regression Forecasting**: compute expected posterior RMSE from training multilayer-graph-regularized covariance $\tilde\Sigma$ under observed training availability, calibrated solely by internal training roll-forward drift factor $\kappa_{\mathrm{drift}}$. Compare `multilayer_graph_prior` vs `cov_only_prior` vs `naive_scale_baseline`. |
| **Q4. Placement vs. Decoder Disentanglement (Stage 2A)** | Separate sensor-location gain from decoder gain across budgets, exposing linear ceilings vs. nonlinear spatio-temporal gains. | **Competing Placements** (all strict train-only, unified fixed random 10% sentinel set + full-network + unretained views): `random_mean`, `physical_degree`, `spatial_coverage`, `legacy_unweighted_uk_qr` vs **Upgraded Candidates**: **(P1)** `weighted_spectral_qr` ($U\operatorname{diag}(\sqrt{e_m})$), **(P2)** `graph_bayes_a_optimal` (Schur-complement A-optimal greedy on $\tilde\Sigma(\bar L_w)$), **(P3)** `mi_greedy`. **Competing Decoders**: `legacy_log_lmmse` (diagnostic baseline), **(D1)** `graph_reg_lmmse` (standardized original-space graph-precision-regularized LMMSE with physical bounds), **(D2)** `tikhonov`, **(D3)** `causal_st_graph_ridge`, and **(D4, GPU phase)** `CausalGraphTemporalTransformer` vs graph-free/spectral-only ablations. |
| **Q5. Service Sufficiency & Fault Resilience (Stage 2B)** | Quantify accuracy–redundancy tradeoffs under random, high-leverage, and geographic-cluster persistent outages. | Compare `legacy_unweighted_uk_qr`, `graph_bayes_a_optimal`, and **(P4)** `fault_resilient_a_optimal` (optimizing expected post-outage trace $\mathbb{E}_F[\mathrm{tr}(\tilde\Sigma_{V\mid S\setminus F})]$) across 0/10/20/30% outages to establish an explicit **Accuracy–Redundancy Pareto Frontier**. |
| **Q6. Locked Future & Independent External Confirmation (E1)** | Confirm frozen validation selections once on locked future windows AND on independent real operational networks (including **real operational power grid** + 4th physical domain). | Zero peeking at locked test windows during dev/val. Blind evaluation on vetted E1 candidates (awaiting user selection among UKPN/NGED real power substations, USGS NWIS river gauges, NOAA ISD weather network). |

---

## 2. Competing Hypotheses & Negative-Result Memory

### Active Competing Hypotheses (Evaluated Head-to-Head Under Identical Protocols)
1. **Representation (`R0_legacy` vs `R1_std_eq` vs `R2_std_optw`)**: Does per-node standardization + adaptive layer weighting collapse the 120× TAMU bandwidth distortion ($K_{\mathrm{op}}=951 \to \ll 300$) and improve roll-forward subspace retention across traffic, air, and power?
2. **Placement (`legacy_unweighted_uk_qr` vs `P1 weighted_spectral_qr` vs `P2 graph_bayes_a_optimal` vs `P3 mi_greedy` vs simple controls)**: Does weighting modes by energy (P1) or unifying multilayer graph prior with Bayesian A-optimal posterior trace minimization (P2) reverse the EPA/TAMU/EEA losses and consistently beat random, degree, and spatial coverage?
3. **Decoder (`D0 legacy_log_lmmse` vs `D1 graph_reg_lmmse` vs `D2 tikhonov` vs `D3 causal_st_graph_ridge` [+ `D4 GPU Transformer`])**: Does graph-precision regularization in standardized physical space eliminate the WebTRIS 492/520 blow-up (`21,807` → monotonic low RMSE) while causal temporal lags / Graph-Temporal Transformer beat instantaneous linear ceilings?
4. **Pre-Deployment Forecasting (`multilayer_graph_prior` vs `cov_only_prior` vs `naive_baseline`)**: Does incorporating the multilayer graph prior + internal roll-forward drift calibration yield accurate pre-deployment RMSE curve forecasts without cross-family regression?

### Archived Falsified / Discontinued Paths (NEVER Repeat Under New Names)
- **F-01**: Dividing strongly coupled supra-Laplacian dimension $r^\ast$ by layer count $L$ to define $\rho_\omega(\varepsilon)$ (mathematically floored at $\ge 1-1/L = 0.80$ even for white noise; kept solely as Proposition 1 methodological caution).
- **F-02**: Unstandardized raw-unit collapsed graph Laplacian bandwidth (`_TRAIN_SIGNAL_NORMALIZATION = "none"`), which treats correlated heteroskedastic nodes (e.g., 50 MW vs 0.5 MW TAMU load) as high-frequency noise (`K_op=951` vs `erank=7.9`).
- **F-03**: Unweighted full-$K_{\mathrm{op}}$ pivoted QR single prefix evaluated at $b \ll K_{\mathrm{op}}$ (high-frequency localized modes hijack leverage scores; kept strictly as negative ablation baseline).
- **F-04**: Unbounded `log1p → spherical Ledoit-Wolf LMMSE → expm1` extrapolation (causes physical absurdity of $1.86\times 10^7$ veh/15min on WebTRIS M25).
- **F-05**: 3-family 8-parameter V3 cross-network ridge regression (rank-saturated design matrix, zero statistical power).
- **F-06**: Continuing TAMU V10k 40,000×40,000 SLEPc interval slicing, continuing 4,822 remaining EPA old-QR fault shards, and 1-script-per-task micro-dispatch bureaucracy.

---

## 3. Execution Plan: Vertical Pilot First, Then Multi-Scale Expansion

### Phase 1 (COMPLETED — Round 1): Vertical End-to-End Pilot (`sensingcompress/v2/`)
- **Status**: Accepted as verified development baseline (`commit 8e98d1873`, `41/41` pytest, `6,088/6,088` verified rows, Tier-L `PASS_NO_P0`, Tier-W ChatGPT `6.3 Astra Pro` verdict `targeted_round2_recommended`). Locked final test windows remain 100% untouched.

### Phase 1.5 (ACTIVE — Round 2): Focused Local Mechanism & Engineering Hardening (`batch_002_mechanism_and_engineering_hardening`)
- **Goal**: Resolve all 3 prospective transfer P0s + 4 decisive scientific P1 mechanism experiments + L1 resource qualification BEFORE dispatching the 24-configuration Phase 2 HPC sweep:
  1. **P0 Transfer & Data Hardening**: Per-variable `nonnegative` flag; preserve `W_phys_directed` alongside `W_phys_sym`; persist stable `site_ids`; fix `D2` disconnected-component Cholesky crash (solve anchored components, train-mean fallback on unanchored components, dynamic anchor-loss test); preserve exact measured retained values (`preserve_measured=True`); build cutoff-only eligibility + **PeMS observed-only sensitivity (`pct_observed == 100` vs `as-published`)** + EPA monitor/negative-value audit; split runner into independently restartable `fit -> sealed_forecast_receipt (SHA-256) -> score` stages; freeze width-weighted trapezoidal curve summary over common retention grid.
  2. **P1-1 Q3 Mismatched-Risk & Historical-Replay Forecasting**: Implement exact risk decomposition $R_M(B_A) = R_M(B_M) + \|Q^{1/2}(B_A-B_M)(H_S M H_S^\top)^{1/2}\|_F^2$ and compare 5 pre-deployment predictors (graph posterior, LW posterior, mismatched graph-gain-under-LW, mask-averaged mismatched risk, out-of-fold historical D1 replay with clipping) across expanding chronological training origins; add operational decision scores (**false feasibility rate, excess sensors, abstention accuracy, layout regret**).
  3. **P1-2 Q4 EPA $4\times 4$ Crossed Covariance & Target-Weighted Placement**: Cross `{LW, Prec(0.40), Cov(0.40), Cov(0.50)}` placement × decoder covariances on calendar-aligned chronological EPA folds (`2020`, `2021` origins); compare `P2_phys`, `P2_std`, `P2_target`, and `MI` across **3 disjoint stratified sentinel rotations** (by `site_id`).
  4. **P1-3 Q5 Exogenous Multi-Center Geographic Block-Dropout Placement (`P5_block_a_opt`)**: Implement exact greedy expected block-dropout Schur update on exogenous physical footprints $F_\omega$ (trained on training centers, evaluated on disjoint held-out centers & radii on M25).
  5. **P1-4 Attribution, `D3` Disentanglement, Minimal Causal `D4` Smoke Prototype & L1 Resource Qualification**: Add PCA frontier + degree-preserving rewired null to Q1–Q2; disentangle `D3` (instantaneous ridge vs lag-only vs lag+graph) on both legacy and `P2` placements; run minimal strictly causal, mutation-invariance-tested **`D4` (`CausalGraphTemporalTransformer`) smoke prototype** on M25 (vs graph-free, shuffled-graph, temporal-only); truncate greedy orders to `max(budgets)` and qualify memory/runtime on a realistic L1 scale (`N≈2,000–2,291`).

### Phase 2 (HELD UNTIL ROUND 2 RELEASE): Clean Scale-Out via `scheduleurm` (US & Europe × 4 Physical Domains × 3 Scales)
- **Regions**: **US and Europe (including UK)** — treated as **8 nominal region–domain families** (NOT 24 independent statistical draws; track parent-network and provider IDs, and treat additional real DSOs as separate transfer cohorts). Every primary panel uses **cutoff-only eligibility** and native + matched temporal aggregation sensitivities (15-min traffic, 1-hr power, daily air/hydrology).
  1. **Traffic (Real Operational)**: US PeMS (observed-only 100% + as-published tiers, L0–L2) | EU WebTRIS UK (L0–L2)
  2. **Air Quality (Real Operational)**: US EPA AQS PM2.5 (frozen monitor/POC/88101 rules; verified support per level) | EU EEA PM2.5 (L0–L2)
  3. **Power Grid (Synthetic Full-Scale + Real Operational DSO Transfer Cohorts)**:
     - US Synthetic Transmission: TAMU ACTIVSg (explicitly distinguish bus counts vs eligible active load signals)
     - EU Synthetic Distribution: SimBench (L0–L2)
     - **EU Real Operational Distribution Grid (Candidate 1)**: **UKPN** (*Primary Transformer Power Flow*, CC BY 4.0) + **NGED** (4 UK license areas, open SCADA; keep operators separate first, verify signed MW/import-export conventions) [+ optional **FeederBW** (Netze BW/KIT, 200 LV feeders)].
  4. **Hydrological River Networks (4th Physical Domain — Candidate 2, Preserved Directed Topology!)**:
     - **US (USGS NWIS + NHDPlus, Public Domain, zero-auth)**: L0 (single HUC-2 basin, ~300–500) → L1 (Mississippi–Missouri–Ohio mega-basin, ~2,000–3,000) → L2 (all eligible CONUS continuous gauges + validated directed NHDPlus reaches).
     - **EU (Symmetrical European Hydrology)**: L0 (**LamaH-CE**, 859 gauged basins, explicit directed topology + hourly/daily, Zenodo) → L1 (**France Hub'Eau Hydrométrie** / **CAMELS-DE** / **UK EA Hydrology**, deduplicated) → L2 (**EStreams**, *Scientific Data* 2024, adjacent routed gauge graph derived from `estreams_catchments_hierarchy.csv`).
- **Rigorous Scaling-Law Design**: Explicitly separate **(a) Fixed geographic extent, changing sensor density** (thinning a common population) from **(b) Expanding geographic extent, comparable density**; require leave-parent-network, leave-provider, leave-domain-out, and **L0–L1 fitted → L2 predicted** extrapolation tests compared against constant-retention and constant-sensor-count nulls.

### Phase 3 (STRICTLY SEALED): Pre-Registered Third-Continent Blind Extrapolation (E1: NOAA GHCNh) & Locked Test Evaluation
- **Candidate 3 (`NOAA GHCNh` — official successor to ISD, Public Domain)**: Strictly pin ONE geographically disjoint third-continent region (**East Asia** or **Australia** — NOT Canada, which is North America), exact product version, country list, quality flags, and training-only eligibility BEFORE acquisition (SHA-pinned pre-registration commit!).
- **Two-Level Scientific Blind Extrapolation Protocol**:
  - **Level 2 FIRST (Before Seeing E1 Signal Histories)**: Commit executable prediction functions / numerical intervals for scaling, ordering, and falsifiable physical hypotheses BEFORE inspecting E1 observations (recognizing that scaling on $N$ alone cannot separate co-located variables on identical stations — variable-specific differences require independently declared physical descriptors or pre-registered directional hypotheses, separating higher spatial bandwidth from nonlinear temporal predictability).
  - **Level 1 NEXT (Frozen-Pipeline Single-Shot Confirmation)**: Run the exact frozen `v2` pipeline on E1 `2018–2021` (logging local training fits), hash all predictions/sensor orders/masks before opening `2022–2024`, and evaluate ONCE on `2022–2024` (co-located **sea-level pressure / temperature vs wind speed** using identical training-selected stations + paired common-mask contrast alongside native operational masks + train-deseasonalized anomaly check) against pre-registered falsifiable gates G1–G4 (including PCA reference, MI/LW comparators, false-feasibility control, and positive-redundancy threshold).
- Simultaneously unseal and evaluate the **locked future test windows** on original US and European panels ONCE with zero cross-feedback.

### Phase 4: Paper Writing Handoff (`paper-writing-relay`)
- Synthesize all verified tables, Nature-grade vector figures, Proposition 1 + theoretical bounds, and manuscript into submission package.

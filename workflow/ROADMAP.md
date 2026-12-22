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
> **Given a real-world infrastructure sensor network's historical observations and multilayer relational structure, how can we (1) separate true signal compressibility from graph-representation artifacts, (2) translate multilayer structure into provably superior, fault-resilient sensor placements and spatio-temporal reconstructions, and (3) forecast the full retention–service curve BEFORE deployment and confirm it on frozen future windows and independent real-world networks?**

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

### Phase 1 (ACTIVE — Round 1): Vertical End-to-End Pilot (`sensingcompress/v2/`)
- **Primary Vertical Pilot System**: **`webtris_m25_L0`** (100% real UK operational motorway, $N\approx 735$, 12 weeks @ 15-min, raw un-interpolated `.csv.gz` available locally -> exact real missing masks and leakage-free train-only causal filling!).
  - End-to-end Q1 → Q2 → Q3 → Q4 → Q5 execution on Train (Weeks 1–6) / Validation (Weeks 7–9), with **Test (Weeks 10–12) strictly locked**.
- **Rapid Cross-Domain Mechanism Verification Probes (Same Clean `v2` Codebase)**:
  - **`tamu_load_N1125`** (power load, $N=1,125$, hourly full year): Verify Probe 1 (standardization collapsing $K_{\mathrm{op}}$ from 951 + P1/P2 reversing the 5/5 loss to physical degree) + Probe 3 (first-principles prior curve forecast).
  - **`epa_us_multiyear_N689`** (real US air quality, $N=689$, 7 years 2018–2024): Verify Probe 1 (reversing EPA placement loss under standardized graph-Bayes A-optimal / weighted QR) + Probe 3 + causal temporal gain.
  - **`pems_d4_fwy101_L0`** (real US freeway, $N=673$, 4 weeks @ 5-min): Cross-continent traffic consistency check!
- **Gate after Phase 1**:
  1. Unit tests + zero-leakage verification pass.
  2. **Tier-L Local Codex Read-Only Forensic Audit** (verify zero leakage, zero cheating, real mechanism activation, honest raw numbers).
  3. **Tier-W Push & ChatGPT Web `6.3 Astra Pro` (max) Milestone Review** (commit & push to `https://github.com/zhengliang311/sensing-compressibility.git`, pass repo URL + pushed SHA + `01_handoff.md` + `05_plan_fidelity_and_integrity_audit.md` + `pilot_summary.md`, get deep analytical critique and confirm readiness to scale).

### Phase 2: Clean Scale-Out via `scheduleurm` (18 Scales + GPU Graph-Temporal Transformer + Fault Resilience)
- Scale the verified, consolidated `sensingcompress/v2/` pipeline to all US/EU scales (PeMS L0–L2, WebTRIS L0–L2, EPA hourly L0–L2, EEA hourly L0–L2, TAMU, SimBench) as clean batch jobs on `node001–006` (CPU) and `node007` (GPU for `CausalGraphTemporalTransformer` budget curves).

### Phase 3: Real Power Grid / Independent External Network (E1) Blind Confirmation & Locked Test Evaluation
- Acquire user-selected E1 candidate(s) (e.g., UKPN/NGED real operational substations and/or USGS NWIS real river gauge network), freeze all models/forecasts strictly before touching evaluation windows, run single-shot blind confirmation + locked test windows on original panels.

### Phase 4: Paper Writing Handoff (`paper-writing-relay`)
- Synthesize all verified tables, Nature-grade vector figures, Proposition 1 + theoretical bounds, and manuscript into submission package.

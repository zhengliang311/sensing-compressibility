# Tier-W Milestone Review Handoff — Round 1 (`batch_001_vertical_pilot_probes`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`; exact pushed commit SHA attached in repo context header)
- **Target Venue**: *Nature Communications* / *Nature Cities* / *Nature Machine Intelligence* (Method + Mechanism dual contribution)
- **Roadmap**: `workflow/ROADMAP.md` (Preserved 2026-12-13 Q1–Q6 backbone + upgraded `sensingcompress/v2/` operators + 2-Continent × 4-Domain × 3-Scale matrix + pre-registered 3rd-continent E1 blind extrapolation)
- **Key Files to Inspect in Repo**:
  - `workflow/ROADMAP.md`
  - `workflow/03_diagnosis/batch_001_vertical_pilot_probes/05_plan_fidelity_and_integrity_audit.md`
  - `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_summary.md`
  - `workflow/03_diagnosis/batch_001_vertical_pilot_probes/02_codex_reaudit.md`
  - `sensingcompress/v2/{data_loading,representation,placement,decoders,prior_forecast}.py`
  - `scripts/v2/{materialize_dev_splits,run_vertical_pilot_probes}.py`
  - `tests/test_v2_vertical_pilot.py`

---

## 1. Executive Summary of Verified Round 1 Pilot Results

After building `sensingcompress/v2/` (~1,500 clean lines total vs 2,019 lines for a single legacy script), running an independent Tier-L Read-Only Codex forensic audit (`02_codex_audit.md`), executing Fix Cycle 1 (closing 3 physical file-boundary P0s + 5 scientific P1s), passing independent Tier-L Re-Audit (`02_codex_reaudit.md`, **`AUDIT_VERDICT: PASS_NO_P0`**), and closing the remaining constant-block stability dust bug (`P1-8`), the final Round 1 pilot verified:
- **Tests & Integrity**: `41/41` pytest pass (`2.35s`, including OS-level `open()` boundary isolation assertions proving `load_training()` opens ONLY `data/v2_splits/<scale_id>/{meta,train}.npz` and never `val.npz`, legacy pickles, or locked tests), `12/12` SHA-256 split checksums, **`6,088/6,088` CSV rows / `116,136/116,136` fields matching `pilot_results.json`**, `82,657/82,657` finite values, total CPU wall time = **`197.06s`** (`exit 0`). All locked final test windows remain 100% untouched.

### Headline Quantitative Tables (Chronological Validation; Locked Final Tests Untouched)

#### A. Q1–Q2 Representation & Out-of-Window Energy Transfer (Dimensionless Standardized Full-Network Energy)
- **Proposition 1 verified**: 5-layer strong-coupling ($\omega=10$) white noise gives apparent compressibility **`0.8067`** (structural floor `0.80`) vs physical-node **`0.0333`**.
- **Adaptive weighting beats Equal on 4/4 panels, Physical on 4/4, Best Single on 3/1/0 (win/tie/loss), Random on 4/4**:

| Panel | $K_{\mathrm{raw}}$ / $K_{\mathrm{std}}$ / $K_{\mathrm{optw}}$ | $d_{\mathrm{eff}}$ | $d_{95}$ | Adaptive (`R2`) | Equal (`R1`) | Physical | Best Single | Random |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `webtris_m25_L0` ($N=735$) | 129 / 52 / **33** | 2.10 | 8 | **0.9383** | 0.9281 | 0.9109 | 0.9383 | 0.0454 |
| `tamu_load_N1125` ($N=1125$) | 982 / 154 / **119** | 9.17 | 28 | **0.9702** | 0.9623 | 0.7874 | 0.9654 | 0.1030 |
| `epa_us_multiyear_N689` ($N=689$) | 489 / 527 / **523** | 68.08 | 249 | **0.9359** | 0.9336 | 0.9172 | 0.9185 | 0.7581 |
| `pems_d4_fwy101_L0` ($N=673$) | 131 / 84 / **80** | 2.90 | 12 | **0.9320** | 0.9316 | 0.9098 | 0.9220 | 0.1173 |

#### B. Q4 Placement Comparison (Mean Validation RMSE across Budgets on Fixed 10% Sentinels, Physical Units)
- `P2` beats `random_mean` on **30/35** sentinel budgets (**35/35** full-network & unretained) and `physical_degree` on **34/35**.

| Panel | Unit | Random | Degree | Spatial | Legacy QR | P1 (W-QR) | P2 (A-Opt) | P3 (MI) | P4 ($p=0.20$) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `webtris_m25_L0` | veh/15min | 57.72 | 71.22 | 57.57 | 60.14 | 56.35 | 55.50 | **54.21** | 57.21 |
| `tamu_load_N1125` | MW | 1.748 | 1.580 | 1.833 | 1.771 | 1.125 | **0.936** | 1.346 | 1.066 |
| `epa_us_multiyear_N689` | $\mu\text{g/m}^3$ | 4.119 | 4.413 | 4.720 | 4.158 | 3.957 | 4.009 | **3.898** | 3.999 |
| `pems_d4_fwy101_L0` | veh/5min | 34.62 | 38.64 | 33.95 | 34.71 | 34.10 | 31.25 | 32.31 | **31.19** |

#### C. Q4 Decoder Disentanglement (Fixed Legacy QR Locations, Fixed Sentinels)
- Legacy `D0` on M25 exploded to **`RMSE = 6,503.88`** at `b=74` (max predicted flow **`2,046,197` veh/15min**); `D1` completely eliminated the blow-up. `D3` (T-scaled + multilayer-graph-smoothed causal ST ridge) beat `D1` overall on M25 (**`59.06` vs `60.14`**; **`48.19` vs `53.26`** at `b=520`, -9.5%), while winning `7/29` matched budgets across all 4 panels.

| Panel / M25 Budget | `D0` (Legacy) | `D1` (Graph-Reg LMMSE) | `D2` (Tikhonov) | `D3` (Causal ST Graph Ridge) |
|---|---:|---:|---:|---:|
| `webtris_m25_L0` (11 budgets) | 754.7 | 60.14 | 71.64 | **59.06** |
| `tamu_load_N1125` (6 budgets) | 1.403 | **1.270** | 5.787 | 1.392 |
| `epa_us_multiyear_N689` (6 budgets) | 4.160 | **4.032** | 4.073 | 4.142 |
| `pems_d4_fwy101_L0` (6 budgets) | 46.85 | **31.02** | 45.01 | 31.50 |
| M25 `b=372 / 492 / 520` | 332.3 / 110.4 / 107.9 | 56.31 / 52.39 / 53.26 | 57.29 / 57.88 / 57.47 | **54.62 / 48.82 / 48.19** |

#### D. Q3 First-Principles Pre-Deployment Forecasting (Honest Negative Graph-vs-LW Finding!)
- **Massive positive**: Zero-cross-regression curve forecasting beats naive scale baseline by **15×–28×** across all 4 domains without any cross-family regression!
- **Critical honest negative finding**: Under **fair independent training-only drift calibration** (`kappa_graph` vs `kappa_lw`), `cov_only_prior` beats `multilayer_graph_prior` on BOTH panels where inner CV actively chose graph fusion for reconstruction covariance (`EPA` inner CV chose `precision 0.40`, `PeMS` chose `covariance 0.15`):

| Panel | Inner-CV Fusion Winner | `kappa_graph` | `kappa_lw` | Graph Curve RMSE | Indep. LW Curve RMSE | Naive Scale RMSE |
|---|---|---:|---:|---:|---:|---:|
| `webtris_m25_L0` | `lw (0)` | 1.299 | 1.299 | 11.654 | 11.654 | 237.48 |
| `tamu_load_N1125` | `lw (0)` | 1.418 | 1.418 | 0.428 | 0.428 | 8.670 |
| `epa_us_multiyear_N689` | `precision (0.40, 0.01)` | 0.670 | 1.040 | 0.444 | **0.208** | 3.165 |
| `pems_d4_fwy101_L0` | `covariance (0.15, 0.01)` | 0.645 | 1.564 | 6.344 | **4.977** | 90.517 |

#### E. Q5 M25 Accuracy–Redundancy Pareto Frontier (30% Persistent Outages, Mean Sentinel RMSE)
- `p_fail=0.05` enters the strict Pareto frontier for 30% targeted high-leverage outages (**`57.744` vs `58.234`** for P2, cutting outage penalty nearly in half from `+2.736` to **`+1.404`**), whereas `p_fail=0.00` remains optimal on budget-means for random and geographic-cluster outages.

| Placement | $p_{\mathrm{fail}}$ | Normal | Random 30% | High-Leverage 30% | Geographic 30% |
|---|---:|---:|---:|---:|---:|
| Legacy QR | — | 60.142 | 61.684 (+1.541) | 65.815 (+5.673) | 71.626 (+11.484) |
| `P2` | 0.00 | **55.498** | **57.086** (+1.588) | 58.234 (+2.736) | **67.217** (+11.720) |
| `P4_p05` | 0.05 | 56.340 | 57.764 (+1.424) | **57.744** (+1.404) | 67.446 (+11.105) |
| `P4_p10` | 0.10 | 56.932 | 58.050 (+1.118) | 57.900 (+0.967) | 68.397 (+11.465) |
| `P4_p20` | 0.20 | 57.209 | 57.978 (+0.768) | 58.563 (+1.353) | 68.632 (+11.422) |
| `P4_p35` | 0.35 | 58.330 | 58.940 (+0.610) | 59.060 (+0.730) | 69.197 (+10.867) |

---

## 2. Specific Strategic & Scientific Questions for ChatGPT `6.3 Astra Pro (max)`

Please perform a deep, adversarial *Nature*-referee-level analytical audit of the pushed code + results + `workflow/ROADMAP.md`, and give concrete, decisive guidance on 5 questions:

1. **Q3 Mechanism Diagnosis (Why did `multilayer_graph_prior` help reconstruction covariance on EPA & PeMS yet lose to independently calibrated `cov_only_prior` on Q3 curve RMSE?)**:
   - Notice `kappa_graph = 0.670 / 0.645` (graph-fused prior overestimates posterior variance, especially at higher budgets $b$ because graph regularization puts an irreducible floor on residual variance), whereas `cov_only_prior` preserves sharper budget decay!
   - Should our Q3 forecasting theorem/algorithm explicitly separate **regularized point reconstruction covariance** $\tilde\Sigma_{\mathrm{rec}}$ from **exact out-of-sample predictive risk forecasting** $\mathbb{E}[\|Y - W \tilde Y_S\|^2] = \mathrm{tr}((I - W_S)\hat\Sigma_{\mathrm{emp}}(I - W_S)^\top)$ (evaluating the *actual* deployed `D1` gain matrix $W_S$ against empirical covariance $\hat\Sigma_{\mathrm{lw}}$, rather than assuming the regularized prior covariance equals the data-generating covariance!!)? **Wait — check that mathematical formula!!** If you evaluate the *mismatched* risk $\mathrm{tr}(\Sigma_{\mathrm{data}} - 2 W_S \Sigma_{\mathrm{data}, S,:} + W_S \Sigma_{\mathrm{data}, SS} W_S^\top)$ instead of the idealized prior trace $\mathrm{tr}(\tilde\Sigma_{V\mid S})$, does that BOTH fix the Q3 discrepancy AND explain the exact mechanism theoretically?!
2. **Q4 Placement (`P2` vs `MI` on Sentinel vs Full-Network Views + `P2_std` vs `P2_phys`)**:
   - Why did `MI` slightly beat `P2` on `M25` (`54.21` vs `55.50`) and `EPA` (`3.898` vs `4.009`) on the fixed 10% sentinel view, while `P2` dominated TAMU (`0.936` vs `1.346`), PeMS (`31.25` vs `32.31`), and ALL full-network/unretained views (`35/35`)? Note also that on EPA, adding `precision(0.40)` slightly *hurt* `P2` validation RMSE (`3.839` before cycle 1 → `4.009` after cycle 1!) even though inner CV preferred it! Why did EPA `precision(0.40)` hurt outer validation while improving inner CV? (Suspect non-stationary 2021 inner holdout vs 2022 val or over-shrinking covariance diagonals via `_corr()`!)
3. **Q5 Geographic-Cluster Outages**:
   - Independent noise-inflated Schur (`P4`) cleanly creates a Pareto frontier on targeted high-leverage outages (`p=0.05`), but not yet on contiguous geographic-cluster outages (`p=0.0` still best at `67.22` vs `67.45`). Is there a mathematically principled **spatially correlated backup prior** (or cluster-aware min-max / expected block-dropout Schur surrogate) worth adding, or is the clean difference between targeted-hub resilience vs spatial-cluster vulnerability itself a strong *Nature* mechanism finding?
4. **Scientific Critique of the Upgraded Dataset Matrix (`workflow/ROADMAP.md` Phases 2–3)**:
   - Critique our finalized **2-Continent (US + EU) × 4-Domain (Traffic, Air, Power [Synthetic + UKPN/NGED Real Operational DSO], Hydrology [USGS NWIS+NHDPlus + EU LamaH-CE / Hub'Eau / EStreams]) × 3-Scale (L0→L1→L2)** design + **Two-Level Pre-Registered 3rd-Continent Blind Extrapolation Protocol (NOAA ISD co-located pressure/temp vs wind speed natural experiment + cross-scale power-law extrapolation)**. Are there any hidden methodological traps (e.g., training-cutoff-only station eligibility, PeMS `pct_observed=0` raw-observed filtering, comparability of hourly vs daily resolutions across domains)?
5. **Go / No-Go Verdict for Round 2 vs Immediate Phase 2 Scale-Out**:
   - Clearly label **`P0` / `P1` / `P2`** items and advise: should we run **one fast Round 2 local pilot refinement** (testing exact mismatched-risk Q3 formula, fixing EPA `precision(0.40)` inner-CV generalization, testing raw-observed-only PeMS sensitivity, and testing a minimal local GPU/CPU `CausalGraphTemporalTransformer` prototype) BEFORE scaling out via `scheduleurm` to all 24 US+EU scales?

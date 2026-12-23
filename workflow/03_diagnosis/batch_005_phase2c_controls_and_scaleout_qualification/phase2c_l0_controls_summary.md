# Phase 2C Real-Data Mechanistic Controls & Scale-Out Qualification Summary

- **Batch**: `batch_005_phase2c_controls_and_scaleout_qualification` (Round 5)
- **Codebase Commit (Pre-Pilot Verified & Synced)**: `031729b8` (`origin/main`; pre-pilot Codex re-audit `05_codex_prepilot_reaudit.md` CLOSED `9/10` findings, residual multi-gauge tar raw-line skip triaged to `P2` in `05_prepilot_triage.md`, effective `P0 = 0`; remote Linux `gpu2` `pytest` `42 passed, 0 skipped` with PyArrow + PyTorch `2.5.1+cu121`; local offline `pytest` `164 passed, 0 failed, 0 skipped`, `17` real-data tests deselected).
- **Remote Execution Provenance (`scheduleurm` MCP)**:
  - `t47213` (`gpu2:CPU`, `rc=0`): `usgs_det` (`usgs_huc05_L0_q`) and `lamah_qc` (`lamah_ce_L0_q_aspub`, `lamah_ce_L0_q_qc_strict`) deterministic re-materialization + 4-stage sealed control runner + cold-restart drift check.
  - `t47214` (`gpu2:CPU`, `rc=0`): `feederbw_4ch` (`feederbw_4ch_p_mean`, `feederbw_4ch_abs_p_mean`, `feederbw_4ch_mean_abs_p`, `feederbw_4ch_s_mean`) identical-mask 4-channel materialization + pre-origin inferred voltage grouping + strict origin-specific weather graphs + 4-stage sealed control runner + cold-restart drift check.
  - `t47223` (`gpu2:CPU`, `rc=0`): L2 memory & spectral scaling profiler for `N = 1,000, 2,000, 5,000, 10,000` (`--max-ram-gb 20` pre-execution workspace check, 2 threads); `t47221`, `t47222`, and `t47240` (`N = 1,000..17,000`) each terminated abruptly with `BrokenProcessPool` (`failure_category = UNKNOWN`).
  - `t47246` (`gpu2:CPU`, `rc=0`, 2 threads): 1-item full-window 3-seed 6-variant `D4` vs `D1`/`D3` canary on real `feederbw_L0_p` and `lamah_ce_L0_q` (`t47220` queued for CUDA timing).
- **Integrity & Sealing Receipts (`30/30` Locally Verifiable SHA-256 Digests Passed; `0` Mismatches)**:
  - `usgs_det`: `sealed_forecast_receipt.json` (`manifest_sha256=cff095f6...`, `config_sha256=25415887...`), `stage_b_scores_receipt.json` (`stage_b_scores.json=f5bfa473...`), `restart_check.json`: `changed_scientific_fields = 0`.
  - `lamah_qc`: `sealed_forecast_receipt.json` (`manifest_sha256=36bb0171...`, `config_sha256=66a93036...`), `stage_b_scores_receipt.json` (`stage_b_scores.json=b61f2aba...`), `restart_check.json`: `changed_scientific_fields = 0`.
  - `feederbw_4ch`: `sealed_forecast_receipt.json` (`manifest_sha256=98d17913...`, `config_sha256=f6bf58a7...`), `stage_b_scores_receipt.json` (`stage_b_scores.json=e03fd689...`), `restart_check.json`: `changed_scientific_fields = 0`.
- **Confirmation Eligibility Status**: All runs below evaluate **development/validation windows only** (`USGS 2018-2021 -> 2022`, `LamaH-CE 2011-2014 -> 2015`, `FeederBW Apr 2023-Jun 2024 -> Jul-Oct 2024`). Locked future confirmation windows (`USGS 2023-2024`, `LamaH-CE 2016-2017`, Phase 2A/2C future windows, and third-continent `NOAA GHCNh E1`) remain 100% untouched. `FeederBW Nov 2024 - Mar 2025` remains permanently `DEV_ONLY` per Round 4 Tier-W ruling.

---

## 1. Representation, Variance Concentration ($H_\sigma / C_\sigma$), & FeederBW 4-Channel Dimensionality Decomposition (`R4-P1-05`)

All 7 real L0 control panels show a clean separation between high-variance-concentration hydrological basins ($C_\sigma \in [0.593, 0.649]$, Gini $> 0.98$, top-10% variance share $> 99\%$, $p_{95}/p_{05} > 238\times$) and low-variance-concentration LV power feeders ($C_\sigma \in [0.044, 0.065]$, Gini $0.365$--$0.447$, $p_{95}/p_{05} = 2.56\times$--$3.66\times$):

| Panel | Domain / Unit | $N$ | $d_{\mathrm{eff}}$ | $d_{95}$ | $K_{\mathrm{raw}}$ | $K_{\mathrm{std}}$ | $K_{\mathrm{optw}}$ | $H_\sigma$ | $C_\sigma = 1-H_\sigma$ | Variance Gini | Top-10% Var Share | $\sigma_{p95}/\sigma_{p05}$ | Fit / Score Time (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `usgs_huc05_L0_q` | US Hydro (`m^3/s`) | 617 | 20.3966 | 94 | 507 | 306 | 249 | 0.3512 | 0.6488 | 0.9861 | 0.9941 | 403.04 | 22.00 / 21.04 |
| `lamah_ce_L0_q_aspub` | EU Hydro (`m^3/s`) | 874 | 18.9874 | 66 | 467 | 359 | 275 | 0.4067 | 0.5933 | 0.9827 | 0.9919 | 238.39 | 44.38 / 27.03 |
| `lamah_ce_L0_q_qc_strict` | EU Hydro (`m^3/s`) | 874 | 18.9782 | 66 | 469 | 360 | 277 | 0.4066 | 0.5934 | 0.9827 | 0.9919 | 243.87 | 51.58 / 22.72 |
| `feederbw_4ch_p_mean` | EU LV Power (`kW`, $\overline P$) | 200 | 12.4965 | 94 | 154 | 158 | 158 | 0.9345 | 0.0655 | 0.4472 | 0.3257 | 3.66 | 9.65 / 11.16 |
| `feederbw_4ch_abs_p_mean` | EU LV Power (`kW`, $\|\overline P\|$) | 200 | 21.7028 | 120 | 167 | 163 | 163 | 0.9564 | 0.0436 | 0.3649 | 0.2813 | 2.56 | 7.46 / 10.30 |
| `feederbw_4ch_mean_abs_p` | EU LV Power (`kW`, $\overline{\|P\|}$) | 200 | 20.9297 | 119 | 168 | 163 | 163 | 0.9557 | 0.0443 | 0.3667 | 0.2828 | 2.58 | 7.75 / 8.53 |
| `feederbw_4ch_s_mean` | EU LV Power (`kVA`, $\overline S$) | 200 | 20.9325 | 119 | 167 | 163 | 163 | 0.9515 | 0.0485 | 0.3788 | 0.2956 | 2.64 | 8.52 / 7.81 |

### Mechanistic Decomposition of the FeederBW Dimensionality Jump
Evaluated across all 4 hourly channels aggregated from strictly identical 1-minute valid observations (**`2,170,405` valid training feeder-hours per channel**):
1. **Hourly sign rectification ($\overline P \to |\overline P|$)** accounts for **`109.13%` of the net $d_{\mathrm{eff}}$ increase** from $\overline P$ to $\overline S$ (`+73.67%` sequential jump: `12.4965 -> 21.7028`, $d_{95}: 94 \to 120$, $C_\sigma: 0.0655 \to 0.0436$, Gini `0.4472 -> 0.3649`), consistent with folding bidirectional net flow onto positive magnitude breaking a shared signed mode across feeders (the underlying solar-export mechanism is physically plausible though not separately isolated by this transform sequence alone).
2. **Within-hour sign cancellation ($|\overline P| \to \overline{|P|}$)** partially offsets that increase with a **`-3.56%`** sequential contraction (`21.7028 -> 20.9297`, $d_{95}: 120 \to 119$).
3. **Reactive power / phase magnitude ($\overline{|P|} \to \overline S$)** contributes **`+0.01%`** (`20.9297 -> 20.9325`, $d_{95}: 119 \to 119$).

### Inferred Pre-Origin Voltage Grouping & Strict Origin-Specific Weather Replay
- Using only pre-origin 15-minute voltage trajectories (`< 2023-07-24T06:00:00` UTC; latest eligible sample `05:45:00`), the 200 GDPR-anonymized feeders cluster into **`121` inferred voltage groups (`50` multi-feeder groups, max group size `5`)**; actual substation identities remain unverified due to GDPR anonymization.
- Under grouped sentinel rotations (`group_column = voltage_group_ids`), `P2_phys` achieved-width RMSE is **`+5.20%` higher** than Round 4 ungrouped splits (`4.9567 -> 5.2143 kW`; `MI`: `4.9747 -> 5.2267 kW`). Because Phase 2C also updated placement covariance and changed sentinel rotation sizes (`20/20/20` -> `28/18/18`, sharing `2/3/2` sentinels per rotation), this `+5.20%` shift reflects the combined effect of inferred voltage grouping and rotation/covariance changes rather than pure substation leakage alone. Under this grouped protocol, intermediate $\alpha = 0.75$ (`5.2058 kW`) beats both endpoints and `P2_phys` retains the reverse-export lead (`7.9911` vs `8.4352 kW` at $\alpha=0$).
- All 4 FeederBW channels enforce `replay_graph_mode = "origin_specific_strict"` across all 8 replay weather stops (`[2742, 5484, 6267, 7050, 7834, 8617, 9401, 10184]`).

---

## 2. Flagship Continuous Objective Law: $R_\alpha(S)$ Interpolation Across $\alpha \in \{0, 0.25, 0.50, 0.75, 1.0\}$

The continuous objective $R_\alpha(S) = \operatorname{tr}\!\big[\operatorname{diag}((\sigma_i/\sigma_{\mathrm{ref}})^{2\alpha})\, C_{V\mid S}\big]$ yields a **variance-concentration-governed Pareto tradeoff** across both continents and domains (table reports achieved-width trapezoidal RMSE `aw`, 18-cell rotation-budget mean `eq_rmse`, `std_rmse`, `Jaccard` vs endpoints, and domain diagnostics):

| Panel ($C_\sigma$) | $\alpha$ | `aw` (phys) | `eq_rmse` (phys) | `std_rmse` | `Jaccard(0)` | `Jaccard(1)` | Domain Metric (`specQ` / `flood` / `area_rho` / `rev_exp`) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`usgs_huc05_L0_q`** (`0.6488`) | 0.00 | 101.1657 | 112.2629 | **0.3669** | 1.0000 | 0.2416 | `specQ=1.0018`, `flood=259.92`, `area_rho=-0.0579` |
| | 0.25 | 72.9021 | 77.7627 | **0.3669** | 0.3153 | 0.3942 | `specQ=1.0217`, `flood=186.59`, `area_rho=+0.4212` |
| | **0.50** | **70.7771** | 71.0883 | 0.3884 | 0.2556 | 0.5613 | `specQ=1.1133`, `flood=170.09`, `area_rho=+0.6156` |
| | 0.75 | 70.9412 | 71.1676 | 0.4034 | 0.2411 | 0.7137 | `specQ=1.1662`, `flood=170.62`, `area_rho=+0.6532` |
| | 1.00 | 70.8296 | **71.0195** | 0.4065 | 0.2416 | 1.0000 | `specQ=1.1691`, `flood=167.61`, `area_rho=+0.5755` |
| **`lamah_ce_L0_q_aspub`** (`0.5933`) | 0.00 | 8.7196 | 9.7674 | **0.3374** | 1.0000 | 0.2024 | `specQ=0.8067`, `flood=20.48`, `area_rho=-0.0109` |
| | 0.25 | 5.8273 | **5.9197** | 0.3671 | 0.2216 | 0.7373 | `specQ=0.8156`, `flood=12.85`, `area_rho=+0.6593` |
| | 0.50 | 5.7931 | 5.9319 | 0.3792 | 0.2059 | 0.8480 | `specQ=0.8405`, `flood=12.81`, `area_rho=+0.6645` |
| | **0.75** | **5.7418** | 5.9587 | 0.3823 | 0.2027 | 0.9133 | `specQ=0.8492`, `flood=12.85`, `area_rho=+0.6600` |
| | 1.00 | 5.8533 | 6.0691 | 0.3828 | 0.2024 | 1.0000 | `specQ=0.8588`, `flood=12.82`, `area_rho=+0.6366` |
| **`lamah_ce_L0_q_qc_strict`** (`0.5934`) | 0.00 | 8.2316 | 9.0980 | **0.3437** | 1.0000 | 0.2206 | `specQ=0.8284`, `flood=20.16`, `area_rho=+0.0156` |
| | 0.25 | 5.9349 | 6.0832 | 0.3695 | 0.2324 | 0.7260 | `specQ=0.8171`, `flood=13.16`, `area_rho=+0.6530` |
| | **0.50** | 5.9043 | **6.0577** | 0.3838 | 0.2172 | 0.8566 | `specQ=0.8437`, `flood=13.01`, `area_rho=+0.6633` |
| | 0.75 | 5.8786 | 6.0803 | 0.3890 | 0.2175 | 0.9128 | `specQ=0.8522`, `flood=13.21`, `area_rho=+0.6596` |
| | 1.00 | **5.8774** | 6.0804 | 0.3889 | 0.2206 | 1.0000 | `specQ=0.8660`, `flood=13.14`, `area_rho=+0.6410` |
| **`feederbw_4ch_p_mean`** (`0.0655`) | 0.00 | 5.3091 | 5.4164 | 0.4830 | 1.0000 | 0.3423 | `rev_exp=8.4352` |
| | 0.25 | 5.2912 | 5.4054 | 0.4820 | 0.6291 | 0.3904 | `rev_exp=8.3908` |
| | 0.50 | 5.2404 | 5.3578 | 0.4806 | 0.5126 | 0.4750 | `rev_exp=8.2273` |
| | **0.75** | **5.2058** | **5.3363** | **0.4799** | 0.3787 | 0.7345 | `rev_exp=8.0618` |
| | 1.00 | 5.2143 | 5.3406 | 0.4812 | 0.3423 | 1.0000 | **`rev_exp=7.9911`** |
| **`feederbw_4ch_abs_p_mean`** (`0.0436`) | 0.00 | 5.0268 | 5.1295 | 0.5609 | 1.0000 | 0.2814 | — |
| | **0.25** | **4.9865** | **5.0929** | **0.5596** | 0.5207 | 0.4222 | — |
| | 1.00 | 5.0105 | 5.1293 | 0.5627 | 0.2814 | 1.0000 | — |
| **`feederbw_4ch_mean_abs_p`** (`0.0443`) | 0.00 | 4.7557 | 4.8580 | 0.5463 | 1.0000 | 0.3016 | — |
| | **0.50** | **4.7381** | **4.8296** | **0.5444** | 0.4072 | 0.6620 | — |
| | 1.00 | 4.7771 | 4.8844 | 0.5499 | 0.3016 | 1.0000 | — |
| **`feederbw_4ch_s_mean`** (`0.0485`) | 0.00 | 4.4160 | 4.5172 | 0.5379 | 1.0000 | 0.3014 | — |
| | **0.25** | **4.3954** | **4.4950** | **0.5369** | 0.5593 | 0.4784 | — |
| | 1.00 | 4.4555 | 4.5408 | 0.5408 | 0.3014 | 1.0000 | — |

**Core Finding**:
- **Achieved-width physical RMSE (`6/7` panels)**: Intermediate $\alpha \in [0.25, 0.75]$ strictly beats both extreme endpoints on `6/7` panels (all 4 FeederBW channels, `usgs_huc05_L0_q`, and `lamah_ce_L0_q_aspub`); on `lamah_ce_L0_q_qc_strict`, $\alpha=1.00$ (`5.8774`) narrowly edges $\alpha=0.75$ (`5.8786`), while $\alpha=0.50$ wins 18-cell `eq_rmse` (`6.0577` vs `6.0804`).
- **Joint physical + standardized dominance (`4/7` panels: `4/4` FeederBW, `0/3` hydrology)**: At low $C_\sigma$ (`FeederBW`), intermediate $\alpha$ simultaneously beats BOTH $\alpha=0$ and $\alpha=1$ on physical AND standardized RMSE (`P`: $\alpha=0.75$; rectified $|\overline P|, \overline{|P|}, \overline S$: $\alpha \in \{0.25, 0.50\}$).
- **High-$C_\sigma$ hydrology Pareto knee**: On `USGS` and `LamaH`, $\alpha=0$ and $\alpha=1$ have Jaccard distance $1 - \mathrm{Jaccard}(0,1) = 0.758$--$0.798$ (average per-endpoint sensor set replacement `64.66%` USGS, `70.18%` LamaH `aspub`, `67.46%` LamaH `qc_strict`). Moving $\alpha$ from `0 -> 0.25` cuts achieved-width physical RMSE by **`-27.9%` (`USGS`)** and **`-33.2%` (`LamaH aspub`)** (`-30.7%` and `-39.4%` on `eq_rmse`) at `0.0%` standardized loss on USGS (`0.3669` vs `0.3669`) and moderate standardized tradeoffs on LamaH (`+8.79%` `aspub`, `+7.50%` `qc_strict`).

---

## 3. Matched 25-Seed 1-Layer Physical-Only Rewiring (`R4-P1-02`)

Using exact degree-, weight-, and connected-component-preserving 1-layer physical rewiring (25 seeds, empirical one-sided $p = (1 + \#\{\text{rewired} \ge \text{real}\})/26$), physical topology is cleanly isolated from multilayer signal fusion:

| Panel | $K_{\mathrm{optw}}$ | Real Physical-Only Retention | Rewired 1-Layer Mean $\pm$ SD | Rewired `[q05, q95]` | $\Delta_{\mathrm{mean}}$ ($z$-score) | Empirical $p$ | `@K_phys` $\Delta_{\mathrm{mean}}$ ($p$) | Interpretation |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: | :--- | :--- |
| `usgs_huc05_L0_q` | 249 | **0.79281** | 0.62064 $\pm$ 0.00623 | `[0.61214, 0.62896]` | **+0.17217 (+27.62 SD)** | **0.03846** (25/25) | +0.14812 (`0.03846`) | Strong physical river topology |
| `lamah_ce_L0_q_aspub` | 275 | **0.79009** | 0.52953 $\pm$ 0.00539 | `[0.52281, 0.53851]` | **+0.26056 (+48.33 SD)** | **0.03846** (25/25) | +0.22550 (`0.03846`) | Strong physical river topology |
| `lamah_ce_L0_q_qc_strict` | 277 | **0.79018** | 0.53055 $\pm$ 0.00556 | `[0.52360, 0.54001]` | **+0.25963 (+46.68 SD)** | **0.03846** (25/25) | +0.22452 (`0.03846`) | QC-invariant physical signal |
| `feederbw_4ch_p_mean` | 158 | 0.89249 | 0.88436 $\pm$ 0.00986 | `[0.87167, 0.89829]` | +0.00813 (+0.82 SD) | **0.19231** (null) | same (`K_phys=158`) | GDPR weather proxy = null |
| `feederbw_4ch_abs_p_mean` | 163 | 0.88187 | 0.86577 $\pm$ 0.01124 | `[0.84734, 0.87928]` | +0.01610 (+1.43 SD) | **0.07692** (null) | same (`K_phys=163`) | GDPR weather proxy = null |
| `feederbw_4ch_mean_abs_p` | 163 | 0.88502 | 0.86945 $\pm$ 0.01117 | `[0.85112, 0.88369]` | +0.01557 (+1.39 SD) | **0.07692** (null) | same (`K_phys=163`) | GDPR weather proxy = null |
| `feederbw_4ch_s_mean` | 163 | 0.88846 | 0.87280 $\pm$ 0.01049 | `[0.85726, 0.88826]` | +0.01567 (+1.49 SD) | **0.11538** (null) | same (`K_phys=163`) | GDPR weather proxy = null |

This directly resolves `R4-P1-02`: physical river-network topology beats 25/25 matched rewirings by **+27.62 to +48.33 SD** on both continents, whereas the anonymized German LV weather-proxy graph is **statistically indistinguishable from random rewiring ($p = 0.077$--$0.192$)** across all four electrical channels.

---

## 4. Downstream Directed River Operators (`R4-P1-03`)

Comparing static graph operators `symmetric`, `forward_directed` (downstream directed), `reversed_directed` (reversed upstream control), and `travel_time_weighted_directed` (distance-decay directed weighting; 18-cell rotation-budget means):

| Panel | Operator | Q1 Retention (`K_optw`) | Downstream `P2_phys` RMSE | Downstream `P2_phys` Std | Downstream `P2_std` RMSE | Downstream `P2_std` Std |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **`usgs_huc05_L0_q`** | `symmetric` | 0.7928 | 74.2085 | 0.4028 | 120.2599 | 0.3649 |
| | **`forward_directed`** | 0.7781 | **64.3443 (-13.3%)** | 0.4054 | **106.3741 (-11.5%)** | 0.3669 |
| | `reversed_directed` | 0.8251 | 74.9355 (worst) | 0.4093 | 116.2810 | 0.3709 |
| | **`travel_time_weighted_directed`** | **0.8382 (+0.0453)** | 72.8714 (-1.8%) | 0.4036 | 117.1147 | **0.3648** |
| **`lamah_ce_L0_q_aspub`** | `symmetric` | 0.7901 | **5.9468** | **0.3764** | 9.1843 | 0.3411 |
| | `forward_directed` | 0.7320 | 6.0093 | 0.3809 | **7.7299 (-15.8%)** | 0.3553 |
| | `reversed_directed` | 0.7887 | 6.1613 (worst) | 0.3821 | 12.2628 (worst) | 0.3599 |
| | **`travel_time_weighted_directed`** | **0.8309 (+0.0408)** | 6.0175 | 0.3797 | 9.9088 | **0.3406** |
| **`lamah_ce_L0_q_qc_strict`** | `symmetric` | 0.7902 | 6.0278 | 0.3834 | **8.1374** | 0.3445 |
| | **`forward_directed`** | 0.7314 | **5.9888 (best)** | 0.3864 | 9.6183 | **0.3431** |
| | `reversed_directed` | 0.7887 | 6.1245 (worst) | 0.3861 | 9.6515 (worst) | 0.3449 |
| | **`travel_time_weighted_directed`** | **0.8301 (+0.0399)** | 6.0377 | **0.3833** | 8.2197 | 0.3441 |

**Directional Operator Findings (Static Directed Graph Comparison)**:
1. **`travel_time_weighted_directed`** wins Q1 spectral retention on **all 3 hydrological panels** (`+0.0453` US, `+0.0408` / `+0.0399` EU).
2. **`reversed_directed`** is strictly the **worst** downstream `P2_phys` operator on all 3 hydrological panels (`74.9355`, `6.1613`, `6.1245`).
3. **`forward_directed`** delivers a **`-13.3%`** downstream physical RMSE reduction on the `617`-node US Ohio River directed DAG (`609` contracted directed edges, $\ge 8$ weakly connected components; `64.3443` vs `74.2085`, `-14.1%` vs reversed) AND wins EU `lamah_ce_L0_q_qc_strict` (`5.9888` vs `6.0278`).

---

## 5. Placement Fairness, Equal-Budget Independent Tuning & LamaH/USGS Data-Hygiene Controls (`R4-P1-02`, `R4-P1-05`)

All tuned covariance-based placements (`P2_phys`, `P2_phys__P2_phys_only_cv`, `P2_std`, `MI`, `MI_indep_phys`, `MI_indep_std`) share equal 6-candidate covariance CV search budgets, alongside untuned heuristics (`top_var`, `top_area`, 10-seed `random_repeated`) and explicitly labeled target-aware upper bounds (`P2_target_phys`, `MI_target_sentinel`). Achieved-width (`aw`) RMSE:

| Placement | `usgs_huc05_L0_q` (`aw` / `qc_clean`) | `lamah_aspub` (`aw` / `qc_clean`) | `lamah_qc_strict` (`aw`) | `feederbw_4ch_p_mean` (`aw`) | `feederbw_4ch_s_mean` (`aw`) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `P2_phys` (joint CV) | **70.8296** / **61.6053** | 5.8533 / 5.9025 | **5.8774** | 5.2143 | 4.4555 |
| `P2_phys__P2_phys_only_cv` | 70.8650 / **61.6053** | **5.8062** / **5.8524** | 5.9024 | 5.2143 | 4.4555 |
| `top_var` (untuned) | 71.7074 / 62.1234 | 5.9098 / 5.9541 | 5.9983 | 5.2994 | 4.4786 |
| `top_area` (untuned) | 71.7705 / 62.2868 | 6.0029 / 6.0540 | 6.1211 | — | — |
| `MI` (shared CV) | 90.6038 / 79.2705 | 8.2356 / 8.3107 | 7.8153 | 5.2267 | 4.4337 |
| `MI_indep_phys` (indep CV) | 94.1950 / 82.6617 | 7.6350 / 7.6986 | 7.8153 | 5.1842 | **4.3879** |
| `MI_indep_std` (indep CV) | 94.1950 / 82.6617 | 7.7866 / 7.8438 | 7.8153 | **5.1814** | **4.3879** |
| `P2_std` (joint CV) | 101.1657 / 89.4425 | 8.7196 / 8.7849 | 8.2316 | 5.3091 | 4.4160 |
| `random_repeated` (10 seeds mean `[min..max]`) | 99.9343 `[87.83..110.36]` | 8.6181 `[7.84..9.53]` | 8.7297 `[7.94..9.61]` | 5.3196 `[5.26..5.40]` | 4.5324 `[4.47..4.67]` |
| *`P2_target_phys` [TARGET-AWARE UB]* | *70.0173* / *60.8806* | *5.8204* / *5.8680* | *5.7961* | *5.0689* | *4.3175* |
| *`MI_target_sentinel` [TARGET-AWARE UB]* | *74.0582* / *64.1710* | *6.5070* / *6.5589* | *6.7009* | *5.0892* | *4.3299* |

- **High-$C_\sigma$ Hydrology**: `P2_phys` / `P2_phys__P2_phys_only_cv` beat **every** non-target-aware baseline (`top_var`, `top_area`, `MI_indep_phys`, `MI_indep_std`, `P2_std`, all 10 `random_repeated` seeds) AND even beat target-aware `MI_target_sentinel` (`70.83 vs 74.06` US; `5.81 vs 6.51` EU).
- **Low-$C_\sigma$ FeederBW**: Under grouped voltage-cohort holdout, independently tuned `MI_indep_std` (`5.1814`) / `MI_indep_phys` (`5.1842`, `4.3879`) edge `P2_phys` (`5.2143`, `4.4555`) by `0.6%`--`1.5%`, empirically validating the $C_\sigma$-governed objective boundary (while `P2_phys` retains the reverse-export lead).
- **LamaH-CE QC & Gap Audit**: `305` archive gap/appendix members inspected: `230` single-gauge dated files (all `230/230` explicitly recording `post_cutoff_payload_parsed = False`, with `91,901` train gap records across `35` gauges and `26,160` val gap records across `86` gauges) plus `75` inventory-only appendix entries (`0` `True` values). Quality flags (`qceq>0 | qcol>0`) occur `12,890` times in train (`12,852 qceq`, `38 qcol`) and `4,176` in val (`4,171 qceq`, `5 qcol`) across all 882 raw gauges (`9,552` train / `3,572` val across the 874 retained gauges, removing **`9,102` finite training observations**: `1,275,361 -> 1,266,259`). On matched QC-clean validation cells, `lamah_ce_L0_q_aspub` (`5.9025` `P2_phys`, `5.8524` `P2_phys_only_cv`) vs `lamah_ce_L0_q_qc_strict` (`5.8774` `P2_phys`) differs by **`-0.43%`** on `P2_phys` (while `P2_std` and `MI` shift by `-6.30%` and `-5.96%`, respectively, without altering the `P2_phys` ranking advantage). `degimpact` is permanently restricted to retrospective diagnostic stratification.
- **USGS Deterministic Duplicate Resolution**: Resolved `3,388` train (`34` value conflicts) and `730` val (`0` value conflicts) duplicate site-days deterministically (`usgs_validation_invalid.json`: `74` negatives, `0` nonfinite).

---

## 6. Q3 Three-Endpoint Decision Calibration (`R4-P1-04`)

Separating **(i) point forecast error**, **(ii) layout selection regret**, and **(iii) threshold-budget sufficiency** (`36` queries per panel for adaptive policies; `12` queries for fixed-layout comparators) shows that **Option B (`option_b_regime_envelope`)** eliminates hydrological false-feasible violations without the severe false-abstention penalty of Option A (`option_a_partial_pool`):

| Panel | Policy | Predictor | Declarations / Achievable | False-Feasible (FF) | FF Rate / Boundary FF | False-Abstain (FA Rate) | Avg Excess Sensors |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **`usgs_huc05_L0_q`** | `pooled_legacy` | `graph_posterior` | 30 / 30 | 5 | 0.167 / **0.833** | 0 (0.000) | 0.00 |
| | `pooled_legacy` | `oof_historical_d1_replay` | 32 / 30 | 7 | 0.219 / **0.833** | 0 (0.000) | 0.00 |
| | `option_a_partial_pool` | `graph_posterior` | 23 / 30 | **0** | 0.000 / — | 7 (0.233) | 21.52 |
| | `option_a_partial_pool` | `oof_historical_d1_replay` | 29 / 30 | **0** | 0.000 / 0.000 | 1 (0.033) | 30.86 |
| | **`option_b_regime_envelope`** | `graph_posterior` / `lw` / `mismatched` | **29 / 30** | **0** | **0.000 / 0.000** | **1 (0.033)** | 22.34 |
| | **`option_b_regime_envelope`** | **`oof_historical_d1_replay`** | **30 / 30** | **0** | **0.000 / 0.000** | **0 (0.000)** | **11.33** |
| **`lamah_ce_L0_q_aspub`** | `pooled_legacy` | `graph_posterior` / `lw` / `mismatched` | 30 / 33 | 1 | 0.033 / 0.167 | 3 (0.091) | 49.69 |
| | `option_a_partial_pool` | `graph_posterior` / `lw` / `mismatched` | 14 / 33 | **0** | 0.000 / — | 19 (0.576) | 115.57 |
| | `option_a_partial_pool` | `oof_historical_d1_replay` | 19 / 33 | **0** | 0.000 / 0.000 | 14 (0.424) | 119.63 |
| | **`option_b_regime_envelope`** | **ALL 5 predictors** | **31 / 33** | **0** | **0.000 / 0.000** | **2 (0.061)** | **35.26** |
| **`lamah_ce_L0_q_qc_strict`** | `pooled_legacy` | `graph_posterior` / `lw` / `mismatched` | 28 / 33 | 1 | 0.036 / 0.250 | 5 (0.152) | 27.48 |
| | **`option_b_regime_envelope`** | `graph_posterior` / `lw` / `mismatched` | **31 / 33** | **0** | **0.000 / 0.000** | **2 (0.061)** | **32.42** |
| **`feederbw_4ch_p_mean`** | `pooled_legacy` | `oof_historical_d1_replay` | 18 / 21 | **0** | 0.000 / 0.000 | 3 (0.143) | 6.67 |
| | `option_a_partial_pool` | `graph_posterior` | 15 / 21 | **0** | 0.000 / — | 6 (0.286) | 26.67 |
| | **`option_b_regime_envelope`** | **`oof_historical_d1_replay`** | **18 / 21** | **0** | **0.000 / 0.000** | **3 (0.143)** | **15.00** |
| **`feederbw_4ch_s_mean`** | `option_a_partial_pool` | `graph_posterior` | 6 / 14 | **0** | 0.000 / — | 8 (0.571) | 38.33 |
| | **`option_b_regime_envelope`** | **`oof_historical_d1_replay`** | **9 / 14** | **0** | **0.000 / —** | **5 (0.357)** | **21.11** |

- **Scientific Verdict on Calibration Policy**: On US Ohio (`USGS`), `option_b_regime_envelope` eliminates **100% of false-feasible violations** across all 5 predictors (`4--7 -> 0`, boundary FF `66.7%--83.3% -> 0.0%`), reaching `30/30` achievable served with `0` FF and `0` FA under `oof_historical_d1_replay` (`11.33` excess sensors). On EU Danube (`LamaH aspub`), `option_b_regime_envelope` beats `pooled_legacy` on FF (`1 -> 0`), FA (`3 -> 2`), and excess (`49.69 -> 35.26`) across all 4 covariance predictors while slashing Option A's false abstentions (`57.6% -> 6.1%`) and excess (`115.6 -> 35.3`), with modest excess-sensor tradeoffs vs `pooled_legacy` on LamaH `aspub` replay (`28.23 -> 35.26`) and LamaH `qc_strict` covariance predictors (`27.48 -> 32.42`). On `FeederBW`, `0` FF holds across all policies and predictors, and `option_b` outperforms `option_a` on achievable coverage for the covariance predictors (`17/21` vs `15/21` on `P` for `graph_posterior`/`mismatched`; `16/21` vs `15/21` for `lw`/`mask_averaged`; `9/14` vs `6/14` on `S`), with minor excess-sensor tradeoffs vs Option A on $|\overline P|$ replay (`30.00 -> 32.22`) and `S` graph posterior (`38.33 -> 44.44`). Point-forecast `wMAE` remains distinct (`mismatched_graph_under_lw` / `mask_averaged_mismatched_risk` lead USGS `wMAE = 2.12 m^3/s`, `wNRMSE = 0.004`), while `layout_selection` regret is `0.000` across all adaptive USGS policies (`31.8122` for fixed `MI`) and `0.003`--`0.0239` across FeederBW `S` adaptive policies (up to `0.0521` including fixed-layout comparators).

---

## 7. Empirical L2 Memory & Spectral Qualification (`R4-P1-06`, `t47223` & `t47221`/`t47222`/`t47240`)

Measured on `gpu2` CPU (`--max-ram-gb 20` pre-execution workspace check, 2 threads, isolated subprocess per size; artifact `results/benchmarks/l2_memory_benchmark.json`; RSS reported in MiB):

| $N$ | Graph NNZ | Total Wall (s) | Peak RSS (MiB) | `eigsh (k=512)` Wall (s) / Cumul. RSS (MiB) | Dense `eigh` Wall (s) / Cumul. RSS (MiB) | Cov + Chol Wall (s) / Cumul. RSS (MiB) | Schur (`0.2N` steps) Wall (s) / Cumul. RSS (MiB) | Max Abs Eigenvalue Error | Status |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| 1,000 | 8,962 | 2.51 | 156.5 | 2.01 / 138.2 | 0.24 / 138.2 | 0.06 / 150.7 | 0.20 / 156.5 | `3.66e-15` | `ok` |
| 2,000 | 17,960 | 11.46 | 272.3 | 7.89 / 151.0 | 1.47 / 189.3 | 0.22 / 218.8 | 1.88 / 272.3 | `3.22e-15` | `ok` |
| 5,000 | 44,964 | 71.72 | 899.1 | 25.15 / 186.6 | 16.67 / 464.3 | 1.19 / 579.2 | 28.70 / 899.1 | `5.50e-15` | `ok` |
| 10,000 | 89,960 | 450.81 | 3,203.6 | **72.08 / 246.9** | 126.39 / 1,401.7 | 6.48 / 1,800.0 | 245.84 / 3,203.6 | **`3.89e-15`** | `ok` |
| 17,000 | — | — | — | — | — | — | — | — | `BrokenProcessPool` (3× abrupt worker exit: `t47221`, `t47222`, `t47240`, `failure_category=UNKNOWN`) |

**Engineering Architecture Decision for Phase 2C Full L2 Scale-Out**:
- **Up to `N = 10,000`**: Full dense covariance + Cholesky + Schur placement completes cleanly in **`3,203.6 MiB` (`3.129 GiB` / `3.359 GB`) peak RSS and `7.5 min`** on 2 CPU threads (`< 1%` of `gpu2` 500 GB RAM or HPC 96-core nodes).
- **Above `N = 10,000`**: Including `N = 17,000` in the dense worker pool produced three replicated abrupt child-process terminations (`BrokenProcessPool`, `failure_category = UNKNOWN`; failing stage and kernel kill reason not logged). At `N = 10,000`, **sparse `eigsh (k=512)` achieves machine-precision eigenvalue agreement (`3.89e-15`) at `5.7×` lower cumulative high-water RSS (`246.9 MiB` vs `1,401.7 MiB`) and `1.75×` faster runtime (`72.08s` vs `126.39s`)**, motivating sparse truncated `eigsh` + low-rank/stratified placement as our engineering policy above the empirically verified `N = 10,000` dense envelope (while the exact dense failure threshold between `10,000` and `17,000` was not bisected).

---

## 8. 1-Item Full-Window 3-Seed `D4` Canary (`R4-P1-06`, `t47246` on `gpu2`)

Because cluster CUDA GPUs currently exceed `scheduleurm`'s `1/3` foreign-VRAM safety limit (`t47220` queued for RTX 3080 Ti CUDA timing), **`t47246` executed the mathematically identical float32 full-window 3-seed 6-variant `D4` canary on `gpu2` CPU (2 threads, `epochs=40`, `batch_size=64`, chronological early stopping)** (`results/benchmarks/d4_canary_cpu_feederbw_p.json` & `d4_canary_cpu_lamah.json`; `projected_gpu_hours = {"180": null, "540": null}`, with all `4/4` GPU projection values strictly `null`).

| Model / Variant | `feederbw_L0_p` (`N=200`, `T_tr=10,968`, `b=40`, `58,960` cells) RMSE (`kW`) | `feederbw` Train (s) / Best Ep / `allow_frac` | `lamah_ce_L0_q` (`N=874`, `T_tr=1,461`, `b=175`, `32,096` cells) RMSE (`m^3/s`) | `lamah` Train (s) / Best Ep / `allow_frac` |
| :--- | ---: | :--- | ---: | :--- |
| **`D1` (`graph_reg_lmmse`)** | 5.0560 | `score 0.0065s` | 5.3742 | `score 0.0117s` |
| **`D3` (`causal_st_graph_ridge`)** | **4.4718 (-11.6% vs D1)** | `score 0.0309s` | 5.5602 (+3.5% vs D1) | `score 0.0354s` |
| `D4_full` (additive bias + softmax) | 5.0826 $\pm$ 0.0169 | `14.23s` / `[24,16,12]` / `1.000` | 5.1015 $\pm$ 0.1375 (-5.1%) | `4.35s` / `[12,13,13]` / `1.000` |
| `D4_graph_free` (zero bias + softmax) | 5.0837 $\pm$ 0.0169 | `13.07s` / `[24,16,12]` / `1.000` | 5.1000 $\pm$ 0.1339 (-5.1%) | `4.00s` / `[12,13,13]` / `1.000` |
| `D4_shuffled_graph` (permuted bias) | 5.0837 $\pm$ 0.0163 | `13.24s` / `[24,16,12]` / `1.000` | 5.1011 $\pm$ 0.1340 (-5.1%) | `4.11s` / `[12,13,13]` / `1.000` |
| `D4_temporal_only` (linear spatial + hist) | **4.7614 $\pm$ 0.0104 (-5.8% vs D1)** | `9.25s` / `[12,11,10]` / `1.000` | 5.7177 $\pm$ 0.0565 (+6.4%) | `7.72s` / `[39,39,37]` / `1.000` |
| `D4_spatial_only_no_history` (softmax, no hist) | 5.0829 $\pm$ 0.0102 | `7.58s` / `[5,5,12]` / `1.000` | **4.9433 $\pm$ 0.0696 (-8.0% vs D1)** | `4.07s` / `[12,13,13]` / `1.000` |
| `D4_topology_constrained` ($k=2$ hard mask) | 6.5241 $\pm$ 0.0610 (+29.0% vs D1 / +28.36% vs D4\_full) | `9.37s` / `[25,5,3]` / `0.1205` (`constr=1.000`) | 9.2077 $\pm$ 0.1600 (+71.3% vs D1 / +80.49% vs D4\_full) | `6.52s` / `[12,38,13]` / `0.252` (`constr=0.761`) |

### Key Scientific & Resource Takeaways from the Full-Window 3-Seed `D4` Canary
1. **Domain-Asymmetric Readout Contrast (Softmax vs Signed Linear)**:
   - On **nonnegative skewed river discharge (`lamah_ce_L0_q`)**, `D4_spatial_only_no_history` (`4.9433 m^3/s`, which removes temporal history while retaining the learned token transformation, additive graph bias, and softmax spatial readout) beats linear `D1` (`5.3742`, **`-8.0%`**) and `D3` (`5.5602`, **`-11.1%`**). `D4_full`, `D4_graph_free`, and `D4_shuffled_graph` are nearly indistinguishable (`5.1000`--`5.1015`), whereas replacing softmax with an unconstrained linear readout (`D4_temporal_only`) degrades RMSE to `5.7177` — indicating that removing temporal history helps and that the nonlinear token + softmax spatial architecture outperforms unconstrained linear readout, while additive graph bias has negligible effect.
   - On **signed bidirectional LV power (`feederbw_L0_p`)**, the exact reverse occurs: linear spatio-temporal `D3` (`4.4718 kW`, `-11.6%` vs `D1`) and unconstrained linear-readout `D4_temporal_only` (`4.7614 kW`, `-5.8%` vs `D1`) outperform all softmax-spatial `D4` variants (`5.0826`--`5.0837 kW` unconstrained; `5.0826`--`6.5241 kW` including `D4_topology_constrained`), consistent with convex nonnegative spatial weights being unable to express negative-weight anti-correlated feeder contrasts.
2. **Falsification of Hard $k=2$ Topology Masking Under Sparse Retention**: `D4_topology_constrained` degrades RMSE by **`+29.0%` vs `D1` (`+28.36%` vs `D4_full`) on `FeederBW-P`** (`allow_frac = 0.1205`, `100%` targets constrained) and **`+71.3%` vs `D1` (`+80.49%` vs `D4_full`) on `LamaH-CE`** (`allow_frac = 0.252`, `76.1%` targets constrained), showing empirically that hard 2-hop masking severely degrades accuracy at 20% retention (consistent with reduced support coverage, though higher-hop masks $k>2$ were not tested in this canary).
3. **Measured 2-Thread CPU Compute Budget (CUDA Timing Pending `t47220`)**:
   - `feederbw_L0_p`: total wall `201.52s` (`d4_train=200.22s`, `d4_score=0.997s`), `peak_rss = 714.1 MiB`, projected Option A `180` fits = **`0.559` 2-core CPU-hours** (`540` fits = **`1.677` 2-core CPU-hours**).
   - `lamah_ce_L0_q`: total wall `93.61s` (`d4_train=92.37s`, `d4_score=0.668s`), `peak_rss = 705.8 MiB`, projected Option A `180` fits = **`0.258` 2-core CPU-hours** (`540` fits = **`0.775` 2-core CPU-hours**).
   - Full 4-domain totals (including `PeMS` and `EPA`) and CUDA GPU-hour measurements remain unmeasured projections until `t47220` completes on an available CUDA slot.

---

## 9. Master HPC Asset Inventory (`t47241`, `t47243`) & Preregistered 8-Family L0/L1 → L2 Scaling-Law Protocol (`R4-P1-01`)

### 9.1 Verified Remote Asset Inventory Across 8 Nominal Region–Domain Families (122 TB Free NFS on HPC + `gpu2` NVMe)

Read-only remote inventories (`t47241` & `t47243` on HPC `node003`; `t47211` on `gpu2`) confirm that **all 18 panels of the 6 existing US/EU families (L0–L2)** are already present on HPC NFS (`/home/zhengliang01/scheduleurm_work/`), alongside conda environments `scomp-py310`, `scomp-simbench-py310`, and `csbapr-gpu-py310`, while both Phase 2B/2C L0 hydrological networks and real German LV power (`FeederBW`) are materialized and verified on `gpu2`:

| Family ID | Continent & Domain | L0 Asset (Verified) | L1 Asset (Verified / Target) | L2 Asset (Verified / Target) | Cutoff-Only Audit Requirement | Projected L2 RAM / Time (from `t47223`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **F1** | US Traffic (`PeMS`) | `pems_d4_fwy101_L0` (`N=673`, HPC) | `pems_d4_all_mainline_L1` (`N=2,291`, **Phase 2A DONE**, `aspub` + `obs100`) | `pems_04050607_mainline` (`N=5,295`, HPC) | Re-materialize L0/L2 from raw 5-min files (`data/pems/`) using strict train-only eligibility | `~0.9 GiB` / `~1.3 min` (2t) |
| **F2** | EU Traffic (`WebTRIS UK`) | `webtris_m25_L0` (`N=743`, **Phase 2A DONE**) | `webtris_major_motorways_L1` (HPC) | `webtris_all_active_L2` (HPC) | Audit raw provenance & enforce train-only cutoff before L1/L2 validation | `~0.7–1.0 GiB` / `~1 min` |
| **F3** | US Air (`EPA AQS PM2.5`) | `epa_california_L0` (`2018–2024`, HPC) | `epa_west_us_L1` (`2018–2024`, HPC) | `epa_us_L2` (`N~1,160`, HPC; raw `data/epa/hourly_pm25_2018_2024`) | Re-materialize strictly from raw `<=2021` train cutoff (`2023–2024` sealed) | `~0.2 GiB` / `<10 s` |
| **F4** | EU Air (`EEA PM2.5`) | `eea_germany_L0` (`2018–2024`, HPC) | `eea_west_central_europe_L1` (HPC) | `eea_europe_L2` (HPC; raw `data/eea/{metadata,series}`) | Re-materialize strictly from raw `<=2021` train cutoff (`2023–2024` sealed) | `~0.3–0.5 GiB` / `<30 s` |
| **F5** | US Power (`TAMU ACTIVSg`, synth.) | `tamu_full2016_N1125` (`N=1,125`, HPC) | `tamu_voltage_full2016_N2000` (`N=2,000`, HPC) | `tamu_voltage_full2016_N10000` (`N=10,000`, HPC) | Separate bus counts vs eligible active load signals; chronological splits | `3.13 GiB` / `7.5 min` (2t) |
| **F6** | EU Power (`SimBench` + `FeederBW` transfer) | `simbench_L0` (`N=1,942`, HPC) + **`FeederBW`** (`N=200`, **Phase 2B/2C DONE**, transfer cohort, `DEV_ONLY` for `Nov 24–Mar 25`) | `simbench_L1` (`N=5,479`, HPC) | `simbench_L2` (`N=10,458`, HPC; `scomp-simbench-py310`) | Keep `SimBench` synthetic & `FeederBW` operational transfer cohort strictly separate | `~3.4 GiB` / `~8.2 min` (2t) |
| **F7** | US Hydrology (`USGS NWIS` + `NHDPlusV2`) | **`usgs_huc05_L0_q`** (`N=617`, **Phase 2B/2C DONE**) | Mississippi–Missouri–Ohio mega-basin (`N~2,000–3,000`, public USGS OGC API) | CONUS continuous gauges (`N~8,000–10,000`, public USGS OGC API) | Strict `<=2021` train cutoff (`2023–2024` unacquired); deterministic dup resolver; cross-scale overlap audit | `~3.13 GiB` / `~7.5 min` (2t) |
| **F8** | EU Hydrology (`LamaH-CE` / `Hub'Eau` / `EStreams`) | **`lamah_ce_L0_q`** (`N=874`, **Phase 2B/2C DONE**, gap-audited) | France `Hub'Eau` + UK `EA Hydrology` (deduplicated) | `EStreams` (*Sci. Data* 2024, `estreams_catchments_hierarchy.csv`, `N~8,000–10,000`) | Strict gauge deduplication across L0/L1/L2; `degimpact` diagnostic-only; `2016–2017` sealed | `~3.13 GiB` / `~7.5 min` (2t) |
| **E1** | **Third-Continent Blind Extrapolation (`NOAA GHCNh`)** | **STRICTLY SEALED** (East Asia or Australia ONLY — zero acquisition until Phase 2D SHA-freeze) | — | — | Level 2 pre-registration commit BEFORE acquisition; Level 1 single-shot evaluation | — |

- **Cluster Feasibility Verdict**: Every single L2 panel across all 8 families has **`N <= 10,458`** (`<= 10,000` for 7/8 families; `SimBench L2 = 10,458`), fitting cleanly within our empirically verified `N = 10,000` envelope (**`3,203.6 MiB` (`3.13 GiB`) RSS and `7.5 min` on 2 CPU threads** in `t47223` on `gpu2`), well inside our 6 × 96-core HPC CPU nodes (`node001`–`node006`). For any future super-L2 network above our empirically verified `N = 10,000` dense envelope, `t47223` motivates sparse `eigsh (k=512)` (`246.9 MiB` cumulative RSS at `N=10k`, machine-precision `3.89e-15` match) in place of dense `eigh`.

### 9.2 Preregistered 8-Family Scaling-Law Estimands (`R4-P1-01`, Frozen Before L2 Validation)

1. **Statistical Independence Structure**: The 24 panels (`8 families × 3 scales`) are treated strictly as **8 nominal region–domain families** with explicit `parent_network_id` and `provider_id` random/clustered structure (NEVER as 24 independent i.i.d. observations).
2. **Primary Structural Scaling Estimand (Service-Sufficiency Budget $b_\varepsilon^*$)**:
   $$\log b_\varepsilon^* = \alpha_d + \beta \log N + \gamma \log d_{\mathrm{eff}} + \delta C_\sigma + \eta M_{\mathrm{miss}} + u_{\mathrm{parent}} + e$$
   where $b_\varepsilon^*$ is the minimum retained sensor count achieving declared normalized validation error $\varepsilon \in \{0.25, 0.35, 0.50\}$ (normalized by training-climatology sentinel RMSE, evaluated separately for physical RMSE under `P2_phys` and equal-site standardized RMSE under `P2_std`), $d_{\mathrm{eff}}$ is training effective rank, $C_\sigma = 1 - H_\sigma$ is training variance concentration, and $M_{\mathrm{miss}}$ is training missingness rate.
3. **Explicit Right-Censoring Protocol**: Panel-threshold combinations that remain unachievable at the maximum operational budget ($70\%$ of supported candidates) are **never** dropped or imputed at $0.70N$; they are modeled as **right-censored observations** (`censored = True`, log-normal accelerated-failure-time / Tobit likelihood) alongside a separate binary achievability probability model $P(b_\varepsilon^* \le 0.70 N_{\mathrm{cand}})$.
4. **Fixed-Extent Thinning vs Expanding-Extent Disentanglement**:
   - **Fixed-extent density thinning** (nested subsampling of a common L2 network down to L1/L0 density at identical geographic footprint): preregistered directional hypothesis $\beta_{\mathrm{fixed}} \ll 1$ (sub-linear saturation once inter-sensor spacing drops below physical correlation length).
   - **Expanding-extent comparable density** (e.g., HUC-05 $\to$ Mississippi $\to$ CONUS; CA $\to$ West US $\to$ CONUS; Germany $\to$ West/Central EU $\to$ Europe): preregistered hypothesis $\beta_{\mathrm{expand}} > \beta_{\mathrm{fixed}}$, mediated by mode growth $\gamma \log d_{\mathrm{eff}}$ and heterogeneity $C_\sigma$.
5. **Mandatory Out-of-Sample Extrapolation Gates & Null Comparators**:
   - **(i) L0–L1 fitted $\to$ L2 predicted** prospective scale extrapolation across all 8 families;
   - **(ii) Leave-One-Parent-Network-Out (LOPO)** and **(iii) Leave-One-Domain-Out (LODO)** cross-validation;
   - **Required Null Comparators** (must beat on log-budget MAE/RMSE and censored log-likelihood): (a) constant-retention fraction ($\hat b_\varepsilon^* = c_0 N$, $\beta \equiv 1$); (b) constant-sensor-count ($\hat b_\varepsilon^* = k_0$, $\beta \equiv 0$); (c) size-only power law ($\log b_\varepsilon^* = a + \beta \log N$ without $d_{\mathrm{eff}}, C_\sigma, M_{\mathrm{miss}}$).
6. **Secondary Mechanistic Scaling Laws**: (a) $R_\alpha$ placement divergence $1 - \mathrm{Jaccard}(0,1)$ and optimal $\alpha^*(C_\sigma)$ as a function of $C_\sigma$ across all 8 families; (b) matched 25-seed 1-layer physical rewiring lift $\Delta_{\mathrm{rewire}}$ across scale and domain; (c) Option B Q3 false-feasible violation rate ($\le 5\%$ target, `0%` boundary target) across L0–L2.

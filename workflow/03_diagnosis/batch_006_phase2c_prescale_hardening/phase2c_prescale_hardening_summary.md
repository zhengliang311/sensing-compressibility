# Phase 2C Stage 2 (Round 6) Pre-Scale-Out Hardening & Qualification Summary (`batch_006_phase2c_prescale_hardening`)

- **Code Commit Certified Before Remote Execution**: `6eefc410` (differs from audited implementation commit `48ee1b08` only by two clearance reports; 270/270 local offline synthetic `pytest` passed; 98/98 remote Linux `pytest` passed on `gpu2` in `28.86s` per `t47571` remote log; Tier-L pre-execution final clearance `08_codex_final_clearance_report.md`: **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P1_COUNT: 0`**).
- **Remote Execution Provenance (100% Remote via `scheduleurm` — Zero Local Real-Data Compute)**:
  - **`t47571`** (`gpu2`, `csbapr-gpu-py310`, `1 CPU`, `peak_ram=344 MB`, `425s`, `exit_code=0`): Remote Linux `pytest` (`98 passed`) + all 5 real Phase 2C L0 panels in `scripts/v2/run_phase2c_prescale_diagnostics.py --mode mechanistic`.
  - **`t47572`** (`gpu2`, `csbapr-gpu-py310`, `1 CPU`, `peak_ram=646 MB`, `418s`, `exit_code=0`): Bounded 27-fit 80-epoch `D4` diagnostics (`FeederBW` grouped 28-sentinel shared layout `P` vs `|P|`, 12 fits; `LamaH-CE` 80-epoch convergence & matched-support random mask, 15 fits).
  - **`t47220`** (`gpu2` RTX 3080 Ti `gpu_idx=1`, `2 CPU`, `peak_vram=450 MB` scheduler / `max_cuda_peak_mb=107.01 MiB` PyTorch, `peak_ram=945 MB`, `351s`, `exit_code=0`): Full-window 3-seed 6-variant CUDA `D4` canary on `feederbw_L0_p` (`20` sentinels, `40` epochs) & `lamah_ce_L0_q` (`88` sentinels, `40` epochs).
  - **`t47573`** (`gpu2`, `csbapr-gpu-py310`, `2 CPU`, `peak_ram=8,839 MB` PSS / `9,048.71 MiB` RSS, `2,258s`, `exit_code=0`): End-to-end CSR `sparse-parity` (`N=200, 600, 1000`, including Q3 decisions) + full-horizon synthetic **`production-l2` qualification at actual maximum SimBench L2 dimensions (`N=10,458, T=35,136`)** with `--max-ram-gb 64 --require-all-ok` and cold-restart exact-match verification.
  - **`t47575`** (`node004`, `scomp-py310`, `1 CPU`, `peak_ram=960 MB`, `92s`, `exit_code=0`): Read-only selective buffer-skipping HPC metadata, physical-gauge alias crosswalk, harmonization guard, and real developmental PeMS 90%-coverage future-row invariance audit (`21/21` target paths found, `14/21` static registries resolved, `6` `unreadable_pandas_compat`, `1` `unresolved_requires_static_metadata`, `post_cutoff_values_read=False`).
- **Pulled Artifact Manifest**: `results/results_sha256_manifest.json` (`15` JSON files, `1,658,639` bytes total, `46,306` finite numeric values, `0` NaN/Inf). Zero locked confirmation payloads (`NOAA GHCNh E1`, `USGS 2023-2024`, `EPA 2023-2024`, `LamaH 2016-2017`) were scored or accessed.

---

## 1. Status Matrix Against Round 5 Tier-W Pre-Scale Action Items (`batch_005.../04_triage_decision.md`)

| Round 5 Item | Hardening Implemented (`6eefc410`) | Round 6 Empirical / Qualification Evidence & Explicit Boundaries | Round 6 Status |
| :--- | :--- | :--- | :--- |
| **`P1-01`** (Canonical Anchored Budget Grid & Nonmonotonicity) | `sensingcompress/v2/scaling_protocol.py`: `canonical_budget_grid(N_cand)` (`floor(frac * N_cand)` + absolute anchors `0, 5, 10, 20, 40`), zero-climatology separation, nonmonotone first-hit/sustained-hit extraction; wired into `run_phase2c_prescale_diagnostics.py` alongside legacy comparability curves. | On all 5 real L0 panels (`t47571`), canonical small anchors reduce first-positive-budget floor hits from **`30/45` (legacy) -> `16/45` (canonical)** (with `12/45` right-censored under both grids; all 9 USGS rotation-threshold pairs still pass at `b=5`). Synthetic constant-count slope artifact drops **`0.8691 -> 0.0202`**. Legacy `round5_legacy_ceil_total` is retained separately for Q3/D4/CV comparability. | **CODE + L0 VERIFIED** (residual USGS floor hits noted; L0–L2 panel evaluation pending scale-out) |
| **`P1-02`** (Censored Scaling Estimands: Path A Hazard & Path B AFT) | `sensingcompress/v2/scaling_protocol.py`: Path A `DiscreteFirstHitHazardModel` (last-intercept continuation + `unseen_hazard_steps`) & Path B `CensoredAFTScalingModel`, 3 outer-fold nulls (`const_frac`, `const_count`, `size_only`). | Verified across the 98-test three-file Round 6 synthetic suite (including all-censored folds, zero-climatology exclusion, unseen-step continuation, and synthetic sublinear beating of both fixed-slope nulls). Real multi-family scaling-law fits require L0–L2 panels. | **CODE VERIFIED** (awaiting Phase 2C L0–L2 panel matrix) |
| **`P1-03`** (Scaling Identifiability, Thinning Isolation & Sensitivity Guards) | `sensingcompress/v2/scaling_protocol.py` + `exposure_ledger.py`: outer-fold `is_l2_derived_thinning` isolation, physical-component/parent/evaluation-label leakage rejection across all 4 transfer schemes (`lopo`, `loprovider`, `lodomain`, `l0l1_to_l2`), strict confirmation embargo enforcement. | All 4 transfer schemes verified on synthetic leakage counterexamples (`0` accepted leaking folds). Full cross-family real-data sensitivity analysis (`N_supp^{-C_sigma}`, fixed-horizon, thinning vs expanding) awaits Phase 2C L0–L2 data. | **CODE VERIFIED** (awaiting Phase 2C L0–L2 panel matrix) |
| **`P1-04`** (Historical Exposure Ledger, Alias Crosswalk & Cutoff Invariance) | `sensingcompress/v2/exposure_ledger.py` + `scripts/v2/audit_hpc_aliases_and_exposure.py` (selective buffer-skipping `_StaticCache` unpickler, zero payload reads). | HPC audit (`t47575`, `node004`, `92s`, `post_cutoff_values_read=False`): `21/21` paths found, `14/21` static registries resolved; Round 2 `epa_us_cutoff2021_prospective` (`1,160` sites) intersects `23/67` L0, `108/152` L1, `402/460` L2 (`2023-2024` remains `SEALED_ELIGIBLE`); real PeMS raw 90%-coverage invariance (`21` files, `807,800` rows, `200` eligible) passed. **Open operational prerequisite**: `6` pandas-3.0.2 caches (`F1_pems_L0/L2`, `F5_tamu_L0/L1`, `F3_epa_hist_2024_N807`, `F3_epa_hist_ca_2024_N103`) returned `unreadable_pandas_compat` and `F3_epa_hist_multiyear_N689` returned `unresolved_requires_static_metadata`; empirical TAMU MW-vs-pu split remains to be verified under pandas 3.0.2 / raw rebuild. | **PARTIALLY VERIFIED** (`14/21` resolved + PeMS invariance passed; `7/21` legacy caches flagged for pandas-3.0.2 / raw cutoff rebuild before F1/F3/F5 scale-out) |
| **`P1-05`** (Q3 Recency Equivalence, Delete-One Fragility & Paired Excess) | `sensingcompress/v2/phase2c_controls.py` + `phase2a.py`: achieved-budget-aligned residuals & replay baseline, `latest_three_max`, `all_six_max`, `delete_one_block_sensitivity`, `paired_excess_vs_option_a` / `vs_pooled`, direct `recency_equivalence` equality counters. | Executed on all 5 real L0 panels (`t47571`): `option_b_regime_envelope` equals `latest_three_max` identically on `90/90` upper bounds (`max_diff=0.0`), `180/180` decisions, and `30/30` median layouts per predictor; `paired_excess_vs_option_a` is negative (Option B saves sensors) on all 10 panel-predictor pairs (`-6.67` to `-115.57` sensors); USGS origin-3 single-block fragility quantified (`max_delete_one_ff = 8` primary / `9` replay). | **CLOSED** |
| **`P1-06`** (`D4` Signed-Head Alignment, 80-Epoch Convergence, Matched-Support Mask & CUDA Timing) | `sensingcompress/v2/transformer_d4.py` + `run_phase2c_prescale_diagnostics.py`: `D4_signed_readout`, `D4_matched_random_mask`, sentinel support/fallback telemetry, grouped 28-sentinel FeederBW `P` vs `abs(P)` shared-layout diagnostic. | Executed on `gpu2` (`t47572`, 27 fits at 80ep, `0/27` hit cap + `t47220` CUDA canary, 36 fits at 40ep): **`D4_signed_readout` beats `D4_full` on `FeederBW-P` (`5.6650` vs `5.7878 kW`, `-2.12%`), `FeederBW-abs(P)` (`5.5061` vs `5.6936 kW`, `-3.29%`), and `LamaH` (`4.5734` vs `5.1015 m^3/s`, `-10.35%`, `-14.9%` vs `D1` `5.3742`)**; `D4_topology_constrained` (`9.2437`) beats exact-cardinality `D4_matched_random_mask` (`23.7693`) by `-61.1%`; RTX 3080 Ti CUDA matches CPU within `8.14e-7` (`max_cuda_peak_mb = 107.01 MiB`). **Open alignment note**: the archived CUDA canary (`t47220`) used the legacy 20-sentinel 40-epoch 6-variant protocol without `D4_signed_readout`, whereas the grouped 28-sentinel 80-epoch diagnostic (`t47572`) ran on CPU for 2 variants; full 7-variant grouped CUDA timing remains to be aligned when launching the Option A `D4` sweep. | **PARTIALLY VERIFIED** (27-fit grouped diagnostic + 36-fit legacy CUDA parity complete; grouped 28-sentinel 7-variant CUDA canary alignment pending Option A launch) |
| **`P1-07`** (Sparse 5-Layer CSR Production Path & Full-Horizon L2 Qualification) | `sensingcompress/v2/representation.py` + `placement.py` + `data_loading.py` + `benchmark_phase2c_d4_and_l2.py`: sparse CSR 5-layer builder, deterministic tie-breaking (discrete counts & Schur placement), native CSR `placement.fit_covariance`, chunked training prep, adaptive `eigsh` with dense fallback, `stage_progress.json`, `--require-all-ok`. | Executed on `gpu2` (`t47573`): **`sparse-parity` (`N=200, 600, 1000`) achieved `0` discrepancies, `lap <= 1.71e-14`, `cov <= 4.86e-17`, selected-weight `rmse_diff = 0.000e+00` (equal-weight `<= 3.331e-16`), `Jaccard = 1.0`, `144/144` selected-weight + `144/144` equal-weight Q3 decisions exact match**; **synthetic full-horizon `production-l2` (`N=10,458, T=35,136`, equal weights, fixed fusion, dense spectral fallback `used_sparse=false`) passed with `status="ok"`, `peak_rss_mb = 9,048.71 MiB (8.84 GiB)`, `wall = 2,055.13s (34.25 min)` on 2 threads, `7,321/7,321` Schur steps, `restart_exact_match = True`**. | **QUALIFIED FOR SINGLE-PASS SYNTHETIC L2** (multi-candidate CV & real L2 runtime scaling remain projections) |
| **`A1/A2`** (True-Std `P2_std` CV, Variance-Weight Permutation, 2×2 Directed River Factorial, Genuine `K_phys_only` & Rewiring Diagnostics) | `sensingcompress/v2/placement.py` + `phase2c_controls.py`: `_CVFold.losses(..., standardized=True)`, 10-perm variance-weight falsification, fixed-weight 2×2 crossed directed river factorial, genuine `K_phys_only`, rewiring swap/turnover/strength diagnostics. | Executed across all 5 real L0 panels (`t47571`): real variance weights beat shuffled weights on **`18/18` (`100%`)** cells in USGS (`-37.9%` at `b=124`) and LamaH (`-40.1%` pub / `-39.9%` strict at `b=175`); 2×2 river factorial shows decoder-only `sym × fwd` accounts for `93.33%` (USGS), `99.84%` (LamaH pub), and `100.95%` (LamaH strict) of the 20% `fwd` vs `sym` gain while `reversed` degrades `+19.9%` to `+24.5%`; genuine `K_phys_only` confirms `+0.0662` (USGS, `p=0.0385`) and `+0.1118/+0.1124` (LamaH, `p=0.0385`) physical-graph lift vs null (`-0.0025`/`-0.0035`, `p >= 0.69`) on FeederBW. | **CLOSED** |

---

## 2. Full-Horizon Synthetic Production L2 Qualification & CSR Parity (`t47573`, `gpu2`)

### 2.1 Full-Horizon Synthetic Production-Path Qualification (`N = 10,458`, `T = 35,136`, `--max-ram-gb 64 --threads 2 --require-all-ok`)

Evaluates synthetic signals at the maximum target dimensions across all 8 families (`SimBench L2`: `N = 10,458`, `T = 35,136`) through the sparse 5-layer `representation.py` -> adaptive spectral decomposition (escalating `[512, 768, 10,458]` to dense fallback, `used_sparse = false`, capturing `97.5543%` energy without truncation) -> Ledoit–Wolf -> CSR `placement.fit_covariance` (fixed `precision_raw`, `w=0.15, beta=0.01`, equal graph weights) -> `7,321`-step Schur A-optimal placement -> validation -> disk serialization (`878,843,318` bytes) -> cold-restart subprocess (`results/production_l2/production_l2_benchmark.json`):

| Stage | Wall Time (s) | Stage-End RSS (MiB) | Cumulative Peak RSS (MiB) | Key Telemetry |
| :--- | ---: | ---: | ---: | :--- |
| `training` (chunked prep) | 32.21 | 2,993.84 | 6,849.98 | `n_supported = 10,458` |
| `layers` (5 sparse CSR layers) | 403.17 | 5,885.68 | **9,048.71** | `layer_nnz = [31,372; 176,496; 173,014; 175,068; 824,548]` |
| `combine` | 0.02 | 5,885.69 | 9,048.71 | Sparse weighted combination |
| `spectral` (adaptive growth) | 433.38 | 6,728.80 | 9,048.71 | Requests `[512, 768, 10,458]`; `k_resolved = 10,457`; `97.55%` energy; `used_sparse = false`, `truncated = false` |
| `representation` (total) | 1,284.24 | 3,128.77 | 9,048.71 | Includes 5-layer representation & controls |
| `ledoit_wolf` | 30.56 | 4,797.62 | 9,048.71 | Dense shrinkage covariance |
| `fusion` (CSR `fit_covariance`) | 24.40 | 6,483.15 | 9,048.71 | `precision_raw (w=0.15, beta=0.01)` |
| `schur_placement` | 664.03 | 1,101.74 | 9,048.71 | **`7,321 / 7,321` steps (`0.70 N`), `capacity_capped = false`** |
| `validation` | 8.39 | 1,101.94 | 9,048.71 | `32,476` cells, `rmse = 0.2069`, `std_rmse = 0.1761` |
| `save_state` | 0.24 | 1,101.94 | 9,048.71 | `878,843,318` bytes |
| `cold_restart` | 10.84 | 1,027.51 | 9,048.71 | **`restart_exact_match = true`** |
| **TOTAL (`status = "ok"`, `exit_code = 0`)** | **2,055.13 (34.25 min)** | **1,027.51** | **9,048.71 (8.84 GiB)** | **`0` errors, `signal = null`** |

**Explicit Qualification Boundary**: This run qualifies a single synthetic full-horizon pass at equal graph weights and fixed `precision_raw` fusion (with dense spectral fallback `used_sparse = false`). Multi-candidate CV weight selection, multi-rotation schedules, and real L2 signal spectra remain unmeasured projections that must be budgeted conservatively on HPC compute nodes.

### 2.2 End-to-End Dense-vs-Sparse CSR Parity (`results/sparse_parity/sparse_parity_benchmark.json`)

| $N$ | Wall (s) | Peak RSS (MiB) | `K_raw / K_std / K_optw` (Dense = Sparse) | Max Abs Laplacian Diff | Max Abs Cov Diff | Terminal Retention Diff | Selected-Weight `P2_phys` & `P2_std` Order / Jaccard / RMSE Diff | Q3 Option A & B Decision Parity (Selected + Equal-Weight) | Discrepancies |
| ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- | :--- | ---: |
| 200 | 9.92 | 200.8 | `140 / 52 / 6` | `1.041e-15` | `4.163e-17` | `2.887e-15` | `True, True` / `(1.0, 1.0)` / `0.000e+00` | `48 / 48` + `48 / 48` exact | **0** |
| 600 | 49.51 | 317.4 | `506 / 324 / 20` | `1.710e-14` | `4.857e-17` | `7.772e-16` *(curve max `5.307e-14`)* | `True, True` / `(1.0, 1.0)` / `0.000e+00` | `48 / 48` + `48 / 48` exact | **0** |
| 1,000 | 134.32 | 515.3 | `855 / 819 / 18` | `1.700e-14` | `4.857e-17` | `1.132e-14` | `True, True` / `(1.0, 1.0)` / `0.000e+00` | `48 / 48` + `48 / 48` exact | **0** |

*(Equal-weight placement RMSE controls agree within `<= 3.331e-16` across all three sizes; total verified Q3 decisions: `144/144` selected-weight and `144/144` equal-weight.)*

---

## 3. Mechanistic Pre-Scale Diagnostics Across All 5 Real L0 Panels (`t47571`, `gpu2`)

### 3.1 True-Standardized CV, Variance-Weight Permutation Falsification, Matched Rewiring (`K_phys_only`) & Canonical Budget Anchors

| Panel (`n_supp`, Unit) | `joint_cv` vs `true_std_cv` | `P2_std__true_std_cv` @ `20%` (`rmse` / `std_rmse`) | Variance Permutation (`C_sigma`; Real < Perm @ $\alpha>0$; `b=20%` Real vs Perm at $\alpha=1.0$) | Matched Rewiring (`K_optw` $\Delta, p$ vs Genuine `K_phys_only` $\Delta, p$; `acc / turn`) | Canonical Rot-0 `P2_phys`: `b=0` Climatology & First 4 Positive Anchors (`RMSE`) vs Legacy Start |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`usgs_huc05_L0_q`** (`617`, `m^3/s`) | `lw` vs **`precision_raw (0.4)`** | **`121.0881` / `0.3557`** | `0.6488`; **`18/18` (`100%`)** all $\alpha>0$; `70.43` vs `113.37` (**`-37.9%`**) | `K_optw=249`: `+0.1728 (p=0.0385)` \| **`K_phys_only=495`: `+0.0662 (p=0.0385)`**; `0.495 / 0.990` | `b=0: 463.04`; `b=[5,10,20,27]`: **`107.41 -> 89.73 -> 84.86 -> 84.97`** (legacy `b=31: 85.42`) |
| **`lamah_ce_L0_q_aspub`** (`874`, `m^3/s`) | `precision_raw (0.4)` vs **`covariance (0.15)`** | **`9.2872` / `0.3347`** | `0.5933`; **`18/18` (`100%`)** all $\alpha>0$; `5.62` vs `9.38` (**`-40.1%`**, `-42.1%` at $\alpha=0.75$) | `K_optw=275`: `+0.2606 (p=0.0385)` \| **`K_phys_only=642`: `+0.1118 (p=0.0385)`**; `0.469 / 0.946` | `b=0: 37.74`; `b=[5,10,20,39]`: **`24.30 -> 16.17 -> 9.29 -> 6.68`** (legacy `b=44: 6.64`) |
| **`lamah_ce_L0_q_qc_strict`** (`874`, `m^3/s`) | `covariance (0.50)` vs **`covariance (0.40)`** | **`9.1213` / `0.3445`** | `0.5934`; **`18/18` (`100%`)** all $\alpha>0$; `5.81` vs `9.67` (**`-39.9%`**) | `K_optw=277`: `+0.2596 (p=0.0385)` \| **`K_phys_only=641`: `+0.1124 (p=0.0385)`**; `0.469 / 0.946` | `b=0: 38.25`; `b=[5,10,20,39]`: **`24.56 -> 16.40 -> 9.40 -> 6.88`** (legacy `b=44: 6.73`) |
| **`feederbw_4ch_p_mean`** (`200`, `kW`) | `lw` vs `lw` | **`5.4272` / `0.4826`** | `0.0655`; `13–16/18`; `5.32` vs `5.50` (`-3.3%`) | `K_optw=158`: `+0.0081 (p=0.1923)` \| **`K_phys_only=182`: `-0.0025 (p=0.7308)`**; `0.883 / 0.938` | `b=0: 14.55`; `b=[5,8,10,17]`: **`6.44 -> 6.05 -> 5.88 -> 5.61`** (legacy `b=10: 5.88`) |
| **`feederbw_4ch_s_mean`** (`200`, `kVA`) | `covariance (0.15)` vs **`covariance (0.50)`** | **`4.5161` / `0.5356`** | `0.0485`; `12–15/18`; `4.57` vs `4.64` (`-1.5%`) | `K_optw=163`: `+0.0157 (p=0.1154)` \| **`K_phys_only=185`: `-0.0035 (p=0.6923)`**; `0.883 / 0.938` | `b=0: 8.92`; `b=[5,8,10,17]`: **`6.02 -> 5.23 -> 5.15 -> 4.95`** (legacy `b=10: 5.15`) |

*(Note: Separate legacy `K_phys` values are `306`, `359`, `360`, `158`, and `163`, respectively. Across all 45 panel-rotation-threshold combinations at `{0.25, 0.35, 0.50} × baseline_scale`, canonical anchors reduce first-positive-budget floor hits from `30/45` to `16/45`, with `12/45` right-censored under both grids and all `9/9` USGS combinations still passing at `b=5`.)*

### 3.2 Crossed 2×2 Directed River Factorial (Fixed `fusion=covariance, w=0.25, beta=0.01`, `P2_phys`)

Decouples directed placement from directed decoding with fixed nonzero fusion (preventing CV `LW` weight collapse):

| Placement Operator × Decoder Operator | `usgs_huc05_L0_q` (`b=124` / all-$b$ mean, `m^3/s`) | `lamah_ce_L0_q_aspub` (`b=175` / all-$b$ mean, `m^3/s`) | `lamah_ce_L0_q_qc_strict` (`b=175` / all-$b$ mean, `m^3/s`) | Empirical Contrast Summary |
| :--- | ---: | ---: | ---: | :--- |
| `symmetric × symmetric` | 85.4618 / 86.8013 | 8.0281 / 8.3470 | 8.0888 / 8.3885 | Worst cell within the principal 2×2 crossing. |
| `forward_directed × symmetric` (placement only) | 79.2256 / 82.3803 | 7.6449 / 7.7846 | 7.7546 / 7.8039 | Modest placement-only gain (`-6.24` USGS, `-0.38` LamaH pub at 20%). |
| **`symmetric × forward_directed` (decoder only)** | **67.6920 / 68.3146** | **5.5326 / 5.8279** | **5.6166 / 5.8764** | **Accounts for `93.33%` (USGS), `99.84%` (LamaH pub), and `100.95%` (LamaH strict) of the 20% `fwd × fwd` vs `sym × sym` reduction.** |
| **`forward_directed × forward_directed`** | **66.4220 / 67.4543** | **5.5287 / 5.8213** | **5.6399 / 5.8853** | Slightly beats `graph_free` on both LamaH panels (`5.53/5.64` vs `5.66/5.67`). |
| `reversed_directed × reversed_directed` (falsification) | 79.6442 / 81.4147 | 6.8338 / 7.3192 | 7.0189 / 7.3918 | Reversing flow direction degrades 20% RMSE by **`+19.9%` (USGS), `+23.6%` (LamaH pub), and `+24.5%` (LamaH strict)** vs `fwd × fwd`. |
| `distance_weighted_directed × distance_weighted_directed` | 84.0132 / 86.1496 | 8.0500 / 8.3652 | 7.9862 / 8.3885 | Tracks `sym × sym` closely (and is slightly worse than `sym × sym` on LamaH pub: `8.0500` vs `8.0281`). |
| `graph_free × graph_free` (Ledoit–Wolf `w=0`) | **62.2291 / 63.1497** | 5.6562 / 5.8675 | 5.6654 / 6.0122 | Best overall on USGS (`62.23`), consistent with CV `LW` choice; slightly trails `fwd × fwd` on LamaH. |

*(Mechanistic scope note: the 2×2 crossing establishes empirically that the `forward_directed` vs `symmetric` gain is overwhelmingly decoder-side and orientation-sensitive rather than placement-side, consistent with avoiding undirected upstream smoothing across discharge gradients; exclusive causal attribution remains an open mechanistic hypothesis to test across L1/L2 basins.)*

### 3.3 Q3 Recency-Equivalence, Common-Success Paired Excess & Delete-One-Block Sensitivity (`t47571`)

| Panel | Predictor | `Option B` vs `latest_three_max` (Upper / Dec / Med) | `Option B` (`dec/36`, `ff`, `fa`, `exc`) | `Paired Excess vs Option A` (`mean`, `n_shared`, `+new`) | `max_delete_one_ff` (Critical Dropped Origin) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`usgs_huc05_L0_q`** | `mask_averaged_mismatched_risk` | `18/18 (0.0) / 36/36 / 6/6` | `29/36`, `ff=0`, `fa=1`, `exc=22.34` | **`-25.96`** (`n=25, +4`) | **8** (`origin 3`: `dec 29->34`) |
| **`usgs_huc05_L0_q`** | `oof_historical_d1_replay` | `18/18 (0.0) / 36/36 / 6/6` | `30/36`, `ff=0`, `fa=0`, `exc=11.33` | **`-19.14`** (`n=29, +1`) | **9** (`origin 3`: `dec 30->35`) |
| **`lamah_ce_L0_q_aspub`** | `mask_averaged_mismatched_risk` | `18/18 (0.0) / 36/36 / 6/6` | `31/36`, `ff=0`, `fa=2`, `exc=35.26` | **`-115.57`** (`n=14, +17`) | **0** (all 6 drops `ff=0`) |
| **`lamah_ce_L0_q_aspub`** | `oof_historical_d1_replay` | `18/18 (0.0) / 36/36 / 6/6` | `31/36`, `ff=0`, `fa=2`, `exc=35.26` | **`-110.37`** (`n=19, +12`) | **2** (`origin 4`: `dec 31->33`) |
| **`lamah_ce_L0_q_qc_strict`** | `mask_averaged_mismatched_risk` | `18/18 (0.0) / 36/36 / 6/6` | `31/36`, `ff=0`, `fa=2`, `exc=32.42` | **`-109.21`** (`n=14, +17`) | **1** (`origin 4`: `dec 31->32`) |
| **`lamah_ce_L0_q_qc_strict`** | `oof_historical_d1_replay` | `18/18 (0.0) / 36/36 / 6/6` | `31/36`, `ff=0`, `fa=2`, `exc=38.06` | **`-112.68`** (`n=19, +12`) | **1** (`origin 4`: `dec 31->32`) |
| **`feederbw_4ch_p_mean`** | `mask_averaged_mismatched_risk` | `18/18 (0.0) / 36/36 / 6/6` | `16/36`, `ff=0`, `fa=5`, `exc=18.12` | **`-19.33`** (`n=15, +1`) | **0** (all 6 drops `ff=0`) |
| **`feederbw_4ch_p_mean`** | `oof_historical_d1_replay` | `18/18 (0.0) / 36/36 / 6/6` | `18/36`, `ff=0`, `fa=3`, `exc=15.00` | **`-6.67`** (`n=18, +0`) | **0** (all 6 drops `ff=0`) |
| **`feederbw_4ch_s_mean`** | `mask_averaged_mismatched_risk` | `18/18 (0.0) / 36/36 / 6/6` | `9/36`, `ff=0`, `fa=5`, `exc=44.44` | **`-36.67`** (`n=6, +3`) | **0** (all 6 drops `ff=0`) |
| **`feederbw_4ch_s_mean`** | `oof_historical_d1_replay` | `18/18 (0.0) / 36/36 / 6/6` | `9/36`, `ff=0`, `fa=5`, `exc=21.11` | **`-14.44`** (`n=9, +0`) | **0** (all 6 drops `ff=0`) |

---

## 4. `D4` Signed-Head Diagnostic (`t47572`, 80ep) & RTX 3080 Ti CUDA Parity/Budget (`t47220`, 40ep)

### 4.1 Bounded 80-Epoch `D4` Diagnostics (`t47572`, `0/27` fits hit 80-epoch cap)

| Panel (Budget, Sentinels, Cells, Unit) | Model Variant | Mean RMSE $\pm$ SD | Epochs (3 Seeds) | Sentinel Support (`constr_frac / mean_allowed / fallback`) | Key Comparison |
| :--- | :--- | ---: | :--- | :--- | :--- |
| **`feederbw_4ch_p_mean`** (`b=40`, `28` grouped, `81,537`, `kW`) | `D4_full` | 5.7878 $\pm$ 0.0084 | `[16, 14, 18]` | `0.000 / 40.0 / 0` | Softmax baseline |
| | **`D4_signed_readout`** | **5.6650 $\pm$ 0.0338** | `[29, 39, 40]` | `0.000 / 40.0 / 0` | **`-2.12%` vs `D4_full`** on signed bidirectional power |
| **`feederbw_4ch_abs_p_mean`** (`b=40`, `28` grouped, `81,537`, shared layout, `kW`) | `D4_full` | 5.6936 $\pm$ 0.0199 | `[29, 23, 19]` | `0.000 / 40.0 / 0` | Softmax baseline |
| | **`D4_signed_readout`** | **5.5061 $\pm$ 0.0190** | `[21, 23, 19]` | `0.000 / 40.0 / 0` | **`-3.29%` vs `D4_full`** on rectified magnitude |
| **`lamah_ce_L0_q_aspub`** (`b=175`, `88`, `32,096`, `m^3/s`) | `D4_full` | 5.1015 $\pm$ 0.1375 | `[18, 19, 19]` | `0.000 / 175.0 / 0` | Softmax baseline |
| | `D4_temporal_only` | 5.3932 $\pm$ 0.2528 | `[57, 51, 79]` | `0.000 / 175.0 / 0` | Converged under 80ep (`5.7177 -> 5.3932`), still trails `D4_full` |
| | **`D4_signed_readout`** | **4.5734 $\pm$ 0.0785** | `[18, 35, 43]` | `0.000 / 175.0 / 0` | **`-10.35%` vs `D4_full`, `-14.9%` vs `D1 (5.3742)`, `-17.7%` vs `D3 (5.5602)`** |
| | `D4_topology_constrained` ($k=2$) | 9.2437 $\pm$ 0.1774 | `[18, 51, 19]` | `0.773 / 42.09 / 20` | **`-61.1%` better than matched random mask** at identical support cardinality (`3.0` mean accessible sites on the 68 constrained sentinels) |
| | `D4_matched_random_mask` | 23.7693 $\pm$ 0.6831 | `[40, 66, 62]` | `0.773 / 42.09 / 20` | Establishes topological signal at matched cardinality (without proving support starvation is the sole cause of the remaining gap to `D4_full`) |

### 4.2 RTX 3080 Ti CUDA vs CPU Full-Window 3-Seed `D4` Canary (`t47220` vs `t47246`, 40ep, 6 legacy variants — no `D4_signed_readout`)

Note: The FeederBW canary uses the Round 5 ungrouped 20-sentinel split (`58,960` cells, 40 epochs), distinct from the grouped 28-sentinel 80-epoch diagnostic above. Per `workflow/ROADMAP.md`, fit-count projections correspond to `180` (5 variants), `216` (6 variants), or `252` (7 variants including `D4_signed_readout`) fits per rotation (`540` / `648` / `756` per 3 rotations):

| Panel (Sentinels, Cells) | CUDA Total Wall (s) / Train (s) | CPU Total Wall (s) / Train (s) | Max CUDA Peak VRAM (MiB) | Max Abs CUDA-vs-CPU Mean RMSE Diff (All 6 Variants) | Projected RTX 3080 Ti GPU-Hours (`180` / `216` / `252` / `540` / `648` / `756` fits) |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **`feederbw_L0_p`** (`N=200, T=10,968`, `20`, `58,960`) | `294.10` / `293.46` | `201.52` / `200.22` | **107.01** (`107.0078`) | **`8.607e-08`** | `0.816` / `0.980` / `1.143` / `2.449` / `2.939` / `3.428` GPU-h *(CPU 2t faster at `N=200`)* |
| **`lamah_ce_L0_q`** (`N=874, T=1,461`, `88`, `32,096`) | **`50.33` / `49.50`** | `93.61` / `92.37` | **71.40** | **`8.135e-07`** | **`0.138` / `0.166` / `0.193` / `0.414` / `0.497` / `0.580` GPU-h** *(`1.86x` speedup over 2t CPU)* |

---

## 5. Read-Only Selective Buffer-Skipping HPC Alias, Harmonization & Cutoff Audit (`t47575`, `node004`)

- **Strict Isolation**: `post_cutoff_values_read = false`, `sealed_payload_untouched = true`, `peak_ram = 960 MB`, `wall = 92s`, SHA-256 `18f7cdc8c2b0b9d625b85156fb8dca3607ef3c1fd3f2d1970a4d6b2a09126bdd` (exact match with remote `.receipt.json`).
- **Inventory Resolution Status (`21/21` Paths Found)**:
  - **14/21 static registries resolved** (`F1_pems_L1`, `F2_webtris_L0/L1/L2`, `F3_epa_L0/L1/L2`, `F4_eea_L0/L1/L2`, `F5_tamu_L2`, `F6_simbench_L0/L1/L2`).
  - **6/21 flagged `unreadable_pandas_compat`** (`StringDtype.__init__()` pandas 3.0.2 mismatch under `scomp-py310` pandas 2.2.3): `F1_pems_L0`, `F1_pems_L2`, `F3_epa_hist_2024_N807`, `F3_epa_hist_ca_2024_N103`, `F5_tamu_L0`, `F5_tamu_L1`.
  - **1/21 flagged `unresolved_requires_static_metadata`**: `F3_epa_hist_multiyear_N689` (unsupported coords buffer type; all 3 historical EPA caches therefore have unresolved exposure dates).
- **Exact Round 2 EPA Prospective Cohort Overlap (`epa_us_cutoff2021_prospective/meta.npz`, `N = 1,160`)**:
  - Intersects **`23/67` (`34.3%`)** of `F3_epa_L0`, **`108/152` (`71.1%`)** of `F3_epa_L1`, and **`402/460` (`87.4%`)** of `F3_epa_L2`.
  - Cross-scale nesting verified (`L0 ∩ L1 = 67`, `L0 ∩ L2 = 67`, `L1 ∩ L2 = 152`). Full-horizon `2018-2024` caches flagged `requires_cutoff_rematerialization = true`; `2023-2024` explicitly remains **`SEALED_ELIGIBLE`**.
- **Cross-Scale Nesting & Harmonization Checks Across Resolved Caches**:
  - **F2 WebTRIS (`veh/interval`, `2024-01-01..2024-03-24`)**: `L0=735`, `L1=3,229`, `L2=6,521` (`L0 ∩ L1 = 733`, `L0 ∩ L2 = 735`, `L1 ∩ L2 = 3,229`; flagged `requires_cutoff_rematerialization = true`).
  - **F4 EEA (`ug/m3`, `2018-01-01..2024-12-31`)**: `L0=167`, `L1=359`, `L2=669` (`L0 ∩ L1 = 167`, `L0 ∩ L2 = 167`, `L1 ∩ L2 = 359`; flagged `requires_cutoff_rematerialization = true`; `2023-2024` sealed).
  - **F5 TAMU (`2016`)**: `F5_tamu_L2` verified readable (`N=10,000`, `unit=pu`). Because `F5_tamu_L0/L1` returned `unreadable_pandas_compat`, the automated harmonization check only saw `F5_tamu_L2` (`pu`), so the empirical MW-vs-pu split between `tamu_full2016_N1125` and `N2000/N10000` remains to be verified when reading/exporting those two caches under pandas 3.0.2.
  - **F6 SimBench (`pu`, `2016-01-01..2016-12-31`)**: `L0=1,942`, `L1=5,479`, `L2=10,458` (`L0 ∩ L1 = 786`, `L0 ∩ L2 = 517`, `L1 ∩ L2 = 1,951`); constructed SimBench-vs-FeederBW parent-family guard passed (`guard_triggered: "SimBench and FeederBW require separate parent families"`).
- **Real Raw PeMS Production Cutoff Invariance (`verify_future_row_invariance`)**:
  - Sampled `21` strictly developmental files (`2026-04-13`..`2026-05-03`, `807,800` rows: `806,400` train + `1,400` val, `4,032` training slots, inclusive cutoff `2026-04-26 23:55:00`, production `>= 90%` coverage + positive variance eligibility -> `200` eligible stations): **`status = "ok"`**, bit-for-bit identical SHA-256 digests after post-cutoff perturbation.

---

## 6. Staged Readiness Assessment for Phase 2C Full 8-Family Scale-Out

1. **Completed Round 6 Qualifications**:
   - All Round 6 implementation gates (`P1-01..P1-07`, `A1/A2`) passed offline synthetic regression (`270/270` local + `98/98` remote Linux) and Tier-L code clearance (`PASS_NO_P0`, `OPEN_P1_COUNT: 0`).
   - Empirical L0 mechanistic diagnostics (`t47571`), bounded 80-epoch `D4` diagnostics (`t47572`), RTX 3080 Ti CUDA canary parity (`t47220`, `max_cuda_peak_mb = 107.01 MiB`, `max_abs_diff = 8.607e-8` on FeederBW-P and `8.135e-7` on LamaH; CPU 2t faster at `N=200`, CUDA `1.86x` faster at `N=874`), CSR dense-vs-sparse parity (`t47573`, `0` discrepancies, `288/288` Q3 decisions matched), and single-pass synthetic full-horizon `N=10,458 × T=35,136` production-path qualification (`9,048.71 MiB` peak RSS, `34.25 min`, `restart_exact_match=True`) are complete.
2. **Concrete Operational Prerequisites Required During Phase 2C Execution (Before L2 Scientific Evaluation)**:
   - **Cutoff-only raw rebuilds on HPC** (with `verify_future_row_invariance` receipts): F1 PeMS (`data/pems/`), F3 EPA (`data/epa/hourly_pm25_2018_2024`, keeping `2022` `DEV_EXPOSED` and `2023-2024` `SEALED_ELIGIBLE`), F4 EEA (`data/eea/`, keeping `2023-2024` sealed), and F2 WebTRIS.
   - **Pandas 3.0.2 resolution for legacy caches**: Inspect/re-export `F5_tamu_L0/L1` (empirically enforcing MW-vs-pu split before F5 modeling), `F1_pems_L0/L2`, and the 3 historical EPA caches (`F3_epa_hist_*`).
   - **Remote keyless L1/L2 hydrology acquisition via `scheduleurm`**: F7 USGS Mississippi/CONUS (`<= 2022` dev only, `2023-2024` unacquired) and F8 EU Hub'Eau + UK EA + EStreams (`<= 2015` dev only, `2016-2017` sealed, deduplicated via `AliasCrosswalk`).
   - **Multi-candidate CV & real L2 compute monitoring**: Measure real CV+rotation wall-time on L1 panels before launching the largest real L2 (`N=10,458`) panels, budgeting conservatively per node.
   - **Strict Sealed-Window Protection**: Keep `NOAA GHCNh E1` completely untouched until Phase 2D SHA-freeze.

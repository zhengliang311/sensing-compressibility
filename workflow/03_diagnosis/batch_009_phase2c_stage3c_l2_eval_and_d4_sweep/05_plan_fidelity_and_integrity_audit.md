# Round 9 Plan-Fidelity, Forensic Integrity & Stage 3C Outcome Dossier (`batch_009_phase2c_stage3c_l2_eval_and_d4_sweep`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Stage 3B Frozen Scientific Baseline (Unchanged Since Round 8)**: `745e96dacd0778739291760e41f2fd0be4f14823`
- **Audited Stage 3C Receipts Commit (Tier-L Codex `gpt-6.3-astra @ ultra` `read-only`)**: `6576dd30f56816a1b4749f5f1e8f2b20720ddb76` (`AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 2` — BOTH `P1-01` and `P1-02` plus `P2-01` resolved below BEFORE this Tier-W submission without modifying any frozen prediction, outcome, score, or denominator!)
- **Offline Unit & Verification Suite**: `626 passed, 20 deselected (0 failed)` across all 15 `tests/test_v2_*.py` modules (PyArrow `23.0.1`, single-threaded BLAS); `Round8_TierW_Checks.py --synthetic-repo .` exited `0` (`PASS 14/14` pinned files, `PASS 1728/1728` rehearsal contrasts); remote `gpu2` host verification (`t48179`) exited `0` (`PASS 8/8` host byte hashes, `4/4` canonical objects, `24/24` slice hashes).
- **Phase 2D Blind Confirmation Gate**: **`STRICTLY_SEALED`** (`NOAA GHCNh E1` and all locked future windows 100% untouched; zero unauthorized reads).

---

## 1. Itemized Plan-vs-Implementation Audit (Round 8 Contract & `workflow/ROADMAP.md`)

| Contract Item | Status | Evidence & Exact Verification |
| :--- | :--- | :--- |
| **Frozen Scientific Code Immutability (`745e96da..HEAD`)** | **`EXACT`** | `git diff --exit-code 745e96da..HEAD -- sensingcompress/ scripts/v2/run_stage3b_blind_freeze.py scripts/v2/run_phase2c_prescale_diagnostics.py scripts/v2/build_stage3b_roster_and_crosswalk.py scripts/v2/export_stage3b_descriptors.py` = **`0` bytes across `48` files**. Only 3 whitelisted custody/audit files added (`scripts/v2/run_stage3c_single_shot.py`, `scripts/v2/audit_stage3b_historical_exposure.py`, `tests/test_v2_stage3c_single_shot.py`, `47/47` passing unit tests). |
| **`R8-P1-01` Outcome Custody & Host Ledger Verification** | **`EXACT`** | Host-side remote rehash on `gpu2` (`t48179`, `results/gpu2_remote_rehash_receipt.txt`, `results/ledger_verification_receipt.json`): `PASS 8/8` host byte hashes, `4/4` canonical objects (`roster=78f8e59c...`, `export=cf7c82fc...`, `primary=80baa188...`, `retro=82955a21...`), `24/24` slice hashes, `allowlist=3929cf38...`, `val_files_opened=0`. Committed at `f8946af2` (`2026-12-25T12:40:07Z`), preceding first L2 panel start (`13:36:17Z`). Single-shot `O_CREAT \| O_EXCL` locks, 6/6 generation-time `custody_*.json` hashes, and exact byte-for-byte SHA-256 verification of both scored reports (`primary_5l2`: `25359df3...`; `retro_epa`: `ac28022c...`) confirmed independently by Codex Tier-L (`PASS_6_OF_6`, `PASS_2_OF_2`). |
| **`R8-P1-02` Historical Exposure Reconciliation (v2 + Legacy v1 Correction Closing Codex `P1-01`)** | **`MODIFIED_OR_COMPROMISED` (Corrected Transparently — Zero Refit)** | **v2 Reconciliation (`380b1611`, `2026-12-25T13:28:47Z`, `val_files_opened=0`, `results/stage3b_historical_exposure_reconciliation.json`)**: `0` overlap across all `4,377` fixed frozen novel sentinels (`webtris` `1,824`, `eea` `219`, `usgs` `2,334`) vs every v2 cohort (`webtris_m25_L0` 735/743/728, `webtris_major_motorways_L1` 3,105, `eea` 146/368, `usgs` 617/2,508; `unrecoverable_sources=[]`).<br>**Codex Tier-L `P1-01` Catch & Full Closure (`results/stage3b_legacy_v1_historical_reconciliation.json`, `val_files_opened=0`)**: Our pre-access note mistakenly stated legacy v1 had zero EEA hits and labeled `eea_europe_L2 + usgs_conus_L2_q` as "zero-legacy-history". Codex identified `figures/revision/map_source/eea_hourly_pm25_europe_L2_coords.csv` (`669` legacy v1 EEA stations, `train=2018-2022; val=2023; test=2024`). Metadata-only intersection shows **`182 / 219` (`83.11%`: `62/73` r0, `60/73` r1, `60/73` r2)** of frozen `eea_europe_L2` sentinels appeared in legacy v1 EEA (where `2022` was in v1 `train_years`, not `val_year`, and zero v2 reads occurred). **Correction applied strictly at the reporting layer (zero edits to forecasts/scores/denominators)**: withdraw the "zero-legacy-history" label on `EEA + USGS`; classify `eea_europe_L2` and `webtris_all_active_L2` as `v2_novel_with_legacy_v1_overlap`; isolate **`usgs_conus_L2_q`** (`N=7,780`, `2,334` sentinels, new 4th domain introduced solely in v2) as **`strict_zero_v1_v2_novel`**; and quarantine legacy-v1-evaluated future windows (`EEA 2023–2024`, `EPA 2024`, `TAMU/SimBench Q4 2016`, `WebTRIS w11–12`) from Phase 2D zero-v1 blind claims! |
| **Stage 3C-1 Authorized Single-Shot Fresh L2 Evaluation & Zero-Refit Scoring (`P2-02` Isolation)** | **`EXACT`** | All 6 DEV L2 panels evaluated ONCE remotely via `scheduleurm` (`threads=1`, 10k grids strictly isolated one job per host per `P2-02`): `eea_europe_L2` (`411.9s`, `1.85 GiB`, `gpu1`), `webtris_all_active_L2` (`8.15h`, `5.61 GiB`, `gpu2`), `usgs_conus_L2_q` (`18.76h`, `9.59 GiB`, `gpu1`), `simbench_L2` (`34.04h`, `13.52 GiB`, `gpu2`), `tamu_voltage_N10000` (`36.65h`, `17.34 GiB`, `gpu1`), and separate `epa_us_L2` (`170.1s`, `1.06 GiB`, `gpu1`). Scored separately once under `80baa188...` (`180/180` targets, `0` EPA) and `82955a21...` (`36/36` targets, `epa` excluded from training folds). Zero truncation, zero refit, zero non-finite values. |
| **Stage 3C-2 Option A 7-Variant CUDA `D4` Sweep (Closing Codex `P1-02`)** | **`EXACT`** | Executed remotely on `gpu1` RTX 3080 Ti (`t48180` GPU 0 + `t48183` GPU 1) under L0-only staged root (zero L2 directories; `12/12` external SHA-256 digests + FeederBW `group_count=121` verified). Total `12` files, `756` D4 fits (`4` anchors × `3` rotations × `3` budgets × `7` variants × `3` seeds), `72` D1/D3 baseline scores, `36` subset-aligned groups × `23` scores, `0` non-finite, `4/4` disjoint rotations. **Codex `P1-02` closed (`results/stage3c2_option_a_d4_per_fit_provenance.json`)**: extracted all `756` individual fit `design_hash` records directly from the 12 sealed `gpu1` files (`756/756` unique hashes), proving **`84` exact design-hash matches** against Round 7 CUDA canaries (`42` FeederBW r0 + `42` LamaH r0, **`max_abs_rmse_diff = 0.0` bit-exact CUDA reproducibility!**) and **`672` novel Stage 3C-2 fits**. |
| **Prespecified Path I & Path II Reporting + Q3 L2 Full Denominators (`P2-04`, Codex `P2-01`)** | **`EXACT`** | All Path I strata, LOPO drops, hit/no-hit + conditional budget decompositions, Path II Power & Hydrology paired stress tests, TAMU `std` `0.25 -> 0.50` parameter audit, USGS fixed-sentinel physical-vs-standardized decomposition (`0.00`–`2.22e-16` match to official curves), and Q3 Option B vs Option A L2 full denominators computed and verified. Per Codex `P2-01`, all slice-win counts explicitly specify **Log-Loss Wins / 12**, **Brier Wins / 12**, and **Both-Metric Wins / 12**. |
| **Deferred Scope (Carried Explicitly from Round 7 Amendment)** | **`DROPPED_OR_DEFERRED`** | `F1 PeMS L2` (missing HPC D5–D7 partitions), `F8 UK EA` (`HTTP 429`), and `F8 EStreams L2` (`12.28 GB` range timeout) remain deferred as predeclared in Round 7 (`04_triage_decision.md`). |

---

## 2. Stage 3C-1 Primary 5-L2 Single-Shot Results (`80baa188...`, `180/180` Targets, Zero Refit)

All numbers below are independently verified by Codex Tier-L (`02_codex_audit.md`, `family_LOPO_macro_max_error = 1.15e-14`, `non-null deltas max_error = 0.0`, `0` zero-budget hits, `0` unestimable records, `98` right-censored + `82` positive hits). Registered primary model = **`path_a`**; registered sensitivity = `path_a_common_size_prior` (`CSP`).

### 2.1 Complete 10-Model Primary Suite Table (`all_5_primary`, `N = 180` across 12 Slices)

| Model | Overall Log Loss | Std Log Loss | Phys Log Loss | Hit/No-Hit Binary LL | Cond. Budget LL (on 82 Hits) | Binary Brier | Hit Log-Budget MAE | Slice Wins / 12 (LL / Brier / Both) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **`path_a` (Registered Primary)** | **0.7630** | **0.6175** | **0.9085** | **0.2497** | **1.1573** | **0.0864** | **0.8376** | **12 / 12 / 12** |
| `path_a_common_size_prior` (CSP) | 0.7073 | 0.5793 | 0.8353 | 0.2217 | 1.0838 | 0.0764 | 0.7676 | 12 / 12 / 12 |
| `path_b` | 0.7297 | 0.6156 | 0.8438 | 0.2238 | 1.1341 | 0.0742 | 0.7701 | 12 / 12 / 12 |
| `path_b_capacity_size` | 0.7297 | 0.6156 | 0.8438 | 0.2235 | 1.1347 | 0.0742 | 0.7705 | 12 / 12 / 12 |
| `null_const_frac` (Best Null Overall) | 1.9344 | 1.7912 | 2.0775 | 0.9299 | 2.2499 | 0.3247 | 3.1998 | — |
| `null_size_only_common_size_prior` | 2.1850 | 2.0089 | 2.3612 | 1.2977 | 1.9985 | 0.3967 | 2.6378 | — |
| `null_size_only_hazard` | 2.1850 | 2.0089 | 2.3612 | 1.2977 | 1.9985 | 0.3967 | 2.6378 | — |
| `null_const_count` | 2.3036 | 2.0703 | 2.5370 | 1.4288 | 1.9704 | 0.4019 | 2.6582 | — |
| `null_size_only_hazard_matched_reg` | 2.4769 | 2.3154 | 2.6384 | 1.7384 | 1.6622 | 0.4418 | 2.0070 | — |
| `null_size_only` | 2.7120 | 2.4797 | 2.9443 | 1.9700 | 1.6668 | 0.4439 | 2.0478 | — |

- **Headline Primary Gain (`path_a` vs Best Null on Every Metric)**:
  - Overall proper first-hit log loss: **`0.7630` vs `1.9344` (`-60.6%` vs `null_const_frac`; `-65.1%` vs `null_size_only_common_size_prior`; `-69.2%` vs `null_size_only_hazard_matched_reg`)**.
  - **Both decomposition components win decisively**: Hit/no-hit binary log loss **`0.2497` vs `0.9299` (`-73.1%`)** AND conditional budget-bin log loss on positive hits **`1.1573` vs `1.6622` (`-30.4%`)**, with conditional log-budget MAE **`0.8376` vs `2.0070` (`-58.3%`)** and Brier **`0.0864` vs `0.3247` (`-73.4%`)**.
  - **All 12 `(service × placement × tolerance)` slices** are won on BOTH proper log loss AND binary Brier by `path_a`, `CSP`, `path_b`, and `path_b_capacity_size` against ALL 6 nulls!

### 2.2 Path I Stratified Validation, Individual Panels, LOPO Drops & Separate Retrospective EPA Companion

| Stratum / Panel / LOPO | Exposure Class | N (Hits / Cens.) | `path_a` LL (Std / Phys) | `CSP` LL | Best Null LL (`const_frac` / `size_csp` / `haz_reg`) | `path_a` Brier (vs Best Null) | `path_a` Slice Wins / 12 (LL / Brier) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`all_5_primary`** | Mixed (3 real + 2 synth) | 180 (82 / 98) | **0.7630** (0.6175 / 0.9085) | 0.7073 | 1.9344 / 2.1850 / 2.4769 | **0.0864** (0.3247) | **12 / 12** |
| **`operational_3_real`** (`eea`, `webtris`, `usgs`) | 3 real continental | 108 (46 / 62) | **0.9043** (0.7641 / 1.0445) | 0.7568 | 1.6513 / 1.8530 / 2.1685 | **0.1127** (0.3221) | **12 / 12** |
| **`usgs_conus_L2_q` ONLY** *(True Zero v1+v2 Novel)* | **`strict_zero_v1_v2_novel`** | 36 (10 / 26) | **1.0373** (0.7550 / 1.3196) | 0.9006 | 1.2394 / 2.1959 / 3.3682 | **0.2261** (0.3095) | **8 / 6** *(CSP: 9 / 7)* |
| `eea + usgs` *(reclassified numerical pair — NOT zero-v1)* | 1 strict novel + 1 legacy-v1 | 72 (10 / 62) | **0.6784** (0.4156 / 0.9413) | 0.6087 | 1.3838 / 1.9600 / 2.5371 | **0.1691** (0.4230) | **12 / 12** |
| **`descriptive_2_synthetic_10k`** (`tamu`, `simbench`) | 2 synthetic 10k grids | 72 (36 / 36) | **0.5511** (0.3977 / 0.7046) | 0.6330 | 2.3589 / 2.6831 / 2.9394 | **0.0469** (0.3285) | **12 / 12** |
| `panel_eea_europe_L2` (`N=725`) | `v2_novel_with_legacy_v1_overlap` (182/219) | 36 (0 / 36) | **0.3196** (0.0762 / 0.5629) | 0.3168 | 1.5281 / 1.7240 / 1.7060 | **0.1121** (0.5365) | **12 / 12** |
| `panel_webtris_all_active_L2` (`N=6,080`) | `v2_novel_with_legacy_v1_overlap` | 36 (36 / 0) | **1.3560** (1.4611 / 1.2509) | 1.0531 | 2.1864 / 1.6389 / 1.4315 | **0.0000** (0.0013) | **7 / 12** *(CSP: 11 / 12)* |
| `panel_tamu_voltage_N10000` (`N=10,000`) | Synthetic 10k transmission | 36 (0 / 36) | **0.2418** (0.0030 / 0.4807) | 0.2369 | 1.5287 / 2.9323 / 4.3098 | **0.0938** (0.5366) | **12 / 12** |
| `panel_simbench_L2` (`N=10,458`) | Synthetic 10k distribution | 36 (36 / 0) | **0.8605** (0.7925 / 0.9285) | 1.0291 | 3.1891 / 2.4340 / 1.5691 | **0.0000** (0.0002) | **12 / 12** |
| **ALL 5 LOPO Drops** (`-eea`, `-webtris`, `-usgs`, `-tamu`, `-simbench`) | Leave-one-parent-out (144 each) | 144 each | **0.6148–0.8933** | 0.6208–0.8249 | 1.6207–2.1081 (best null) | **0.0515–0.1080** | **12 / 12 on ALL 5** |
| **Separate Companion: `epa_us_L2`** (`82955a21...`, omitting all `epa` training parents) | **`DEV_EXPOSED` (Retrospective Companion)** | 36 (0 / 36) | **0.2210** (0.0018 / 0.4403) | 0.2213 | 1.8595 / 2.0928 / 1.3152 | **0.0849** (0.4319) | **12 / 12** |

- **Zero Single-Parent Dominance**: Removing ANY of the 5 parents leaves `path_a` and `CSP` winning **`12/12`** slices on BOTH log loss and Brier (overall LL `0.615–0.893` vs best null `1.621–2.108`).
- **Strict Zero-v1/v2 Real Continental Novel Panel (`usgs_conus_L2_q`)**: Even restricted solely to the 100% zero-history continental US river network (`N=7,780`), `path_a` (`1.0373`, Brier `0.2261`) and `CSP` (`0.9006`, Brier `0.1789`) beat ALL 6 nulls (`null_const_frac = 1.2394 / 0.3095`, `size_csp = 2.1959 / 0.5382`, `haz_reg = 3.3682 / 0.6799`). The 4 USGS slices where `path_a` trails `null_const_frac` are specifically `physical | eps=0.25` (r0/r1 right-censored right on threshold `min_rel = 0.2553, 0.2822` while `path_a` predicted `p=0.923` — honest boundary calibration penalty!) vs `CSP` (`p=0.844`, `9/12` LL wins).

---

## 3. Path II Paired Mechanistic Stress Tests & L2 Q3 Budget Sufficiency

### 3.1 Power Grid Opposite Poles at Fixed `N ≈ 10,000` (`tamu_voltage_N10000` vs `simbench_L2`, `P2_phys`)
- **Ex-Ante Frozen Contrast**: At identical network scale (`N = 10,000` vs `10,458`), `null_size_only_common_size_prior` was completely blind to the regime polarity (`p = 0.914` vs `0.916`, predicted `b = 100.8` vs `103.1` at `phys | eps=0.25`). By contrast, our descriptor-conditioned model separated them cleanly BEFORE seeing validation outcomes:
  - **`tamu_voltage_N10000`** (`d_eff = 1,082.0`, explicitly labeled `14.7x` out-of-support extrapolation): frozen `path_a p = 0.00015` (`CSP 0.000065`) -> **Realized `0/36` hits (`right_censored`, `obs_min_rel = 0.823–0.836` phys, `0.904–0.913` std even at `b=6,300`)**!
  - **`simbench_L2`**: frozen `path_a p = 0.99987, b = 4.38` (`CSP p = 0.99975, b = 6.70`) -> **Realized `36/36` hits at `b = 5, 2, 2` (phys `0.25`), `2, 2, 2` (std `0.25`), and `1, 1, 1` (`0.50`)**!
- **Transparent Audit of TAMU `std` `eps=0.25 -> 0.50` Tail Non-Monotonicity (`results/stage3c_q3_and_tamu_audit.json`)**:
  - Frozen `path_a` (`CSP`) predicted `p = 0.00579` (`0.000435`) at `std | eps=0.25` dropping to `7.39e-7` (`6.97e-7`) at `std | eps=0.50`. Arithmetic decomposition proves this stems from fitting each `(metric, placement, eps)` AFT survival slice independently without a joint monotone-in-`eps` constraint: from `0.25` to `0.50`, `beta_log_d_eff` steepens (`+2.23 -> +3.00` for `path_a`; `+2.51 -> +3.00` for `CSP`) and residual scale shrinks by `41–49%` (`sigma: 0.772 -> 0.457` / `0.884 -> 0.455`). At TAMU's extreme `z_log_d_eff = +3.88`, `z_threshold` shifts from `-5.15` (`-7.74`) to `-14.12` (`-14.18`). Both predictions correctly assign `~0` probability to a `right_censored` target (`min_rel = 0.904–0.913`), and we explicitly note joint threshold-monotone survival modeling as an honest methodological limitation (frozen models unchanged).

### 3.2 Real UK Traffic (`webtris_all_active_L2`, `N=6,080`) & Real EU Air Quality (`eea_europe_L2`, `N=725`)
- **`webtris_all_active_L2` (`P2_phys`)**: Frozen `phys | eps=0.25` predicted `CSP b = 41.83` (`path_a b = 28.73`, `p = 0.997`) -> **Realized `3/3` hits at `b = 40, 40, 40`**! Frozen `phys | eps=0.50` predicted `b = 2.04` -> **Realized `3/3` hits at `b = 1, 1, 1`**!
- **`eea_europe_L2` (`P2_phys`)**: Frozen `phys | eps=0.25` predicted `p = 5e-6` (`std`: `2e-6`) vs `size_csp p = 0.718` (`0.455`) -> **Realized `0/36` hits (`right_censored`, `obs_min_rel = 0.596–1.271` phys, `0.760–4.263` std)**!

### 3.3 Continental US River Hydrology Service-Definition Divergence (`usgs_conus_L2_q`, `N=7,780`, `strict_zero_v1_v2_novel`)
- **Ex-Ante Frozen Contrast (`P2_phys`, IDENTICAL held gauges, masks, rotations, and sensor prefixes!)**:
  - Physical: frozen `eps=0.50` `p = 0.998 (b=96.5)` & `eps=0.25` `p = 0.923 / CSP 0.844 (b=674 / 1,005)` -> **Realized: `3/3` hits at `b=350, 350, 350` for `0.50`, and right on threshold for `0.25` (`min_rel = 0.2553, 0.2822, 0.2239`; rot 2 hits at `b=1,400`)!**
  - Equal-Site Standardized: frozen `eps=0.25` `p = 0.068 / CSP 0.00497` & `eps=0.50` `p = 0.359 / CSP 0.356` -> **Realized: `0/6` hits (`right_censored`, `min_rel = 0.659–1.207`)!**
- **Fixed-Sentinel Stratified Mechanism Decomposition (`t49771` on `gpu1`, `results/stage3c_usgs_conus_service_divergence_decomposition.json`, max abs diff vs official scored curves = `0.00`–`2.22e-16`)**:
  - Across all 3 rotations (`scale_cv = 6.328`; top-3 installed gauges are Mississippi at Vicksburg `07289000`, Mississippi at Hickman `07024175`, and Ohio at Olmsted `03612600`):
    - **By Training SD (`b=350`)**: The **top 5% highest-SD gauges (`39 / 772`)** account for **`89.3%–95.9%` of total baseline physical SSE and `91.7%–96.7%` of total physical SSE gain** (`Q4` top 25% = `99.7%–99.9%` of gain; bottom 75% `Q1–Q3` combined = `< 0.3%` of physical gain!), with **`84.6%–97.4%` of top-5% gauges hitting per-site std RMSE `<= 0.50`** (`100%` of top 1%, median `0.132–0.220`). Meanwhile, low-variance `Q1` headwaters sit at median site std RMSE **`0.593–0.613`** (`b=350`) and still **`0.538–0.556`** at `b=1,400`!
    - **By Drainage Area (`717–730` matched NHDPlus gauges)**: `Q4_large_da` (`> 1,632–1,813 km²`) carries **`98.3%–98.9%` of physical SSE gain** (median site std RMSE `0.352–0.380` at `b=350`, `0.257–0.273` at `b=1,400`), whereas `Q1_small_da` (`<= 88–109 km²`) carries **`0.00%–0.03%`** of physical gain (median site std RMSE `0.554–0.588` at `b=350`, `0.479–0.507` at `b=1,400`).
    - **By River Connected Component Size**: Monotonic accuracy gradient from `singleton_comp_1` (median std RMSE `0.569–0.640` at `b=350`; `0.491–0.562` at `b=1,400`) -> `small_basin_2_10` (`0.491–0.538`) -> `medium_basin_11_100` (`0.438–0.484`) -> `large_river_gt100` (**`0.416–0.453` at `b=350`, `0.328–0.363` at `b=1,400`**).
  - **Core Mechanism Principle**: On heteroskedastic continental infrastructure networks, *compressibility is jointly determined by physical-network coupling and the operational service loss* — volumetric mainstem discharge is compressible (`~93%` of SSE in 5% connected mainstems), whereas equal-site headwater equity is intrinsically incompressible under sparse budgets.

### 3.4 L2 Q3 Pre-Deployment Budget-Sufficiency Audit (`P2-04`, Full Denominators, `results/stage3c_q3_and_tamu_audit.json`)

| Suite & Method (`mask_averaged_mismatched_risk`, Registered Primary Predictor) | Declarations / Queries | Achievable | Successes | False Feasible (Rate) | False Abstain (Rate) | Boundary FF / Decl. |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Primary 5-L2 — `option_b_regime_envelope` (Registered Ref.)** | **87 / 180** | **96** | **87** | **0 (0.00%)** | **9 (9.38%)** | **0 / 4** |
| Primary 5-L2 — `option_a_partial_pool` | 81 / 180 | 96 | 81 | 0 (0.00%) | 15 (15.62%) | 0 / 3 |
| Primary 5-L2 — `latest_three_max` / `all_six_max` | 83 / 180 | 96 | 83 | 0 (0.00%) | 13 (13.54%) | 0 / 3 |
| Primary 5-L2 — `pooled_legacy` | 94 / 180 | 96 | 89 | **5 (5.32%)** | 6 (6.25%) | **1 / 7** |
| **Real 3-L2 — `option_b_regime_envelope` (Registered Ref.)** | **48 / 108** | **57** | **48** | **0 (0.00%)** | **9 (15.79%)** | **0 / 4** |
| Real 3-L2 — `option_a_partial_pool` | 42 / 108 | 57 | 42 | 0 (0.00%) | 15 (26.32%) | 0 / 3 |
| Real 3-L2 — `pooled_legacy` | 52 / 108 | 57 | 50 | **2 (3.85%)** | 6 (10.53%) | **1 / 7** |
| **Retrospective Companion `epa_us_L2` — `option_b` & `option_a`** | 0 / 36 | 9 | 0 | **0 (—)** | 9 (100%) | 0 / 0 |

*(Note: Identical `0/87` FF and `9/96` FA hold for `option_b_regime_envelope` under `oof_historical_d1_replay`, whereas `pooled_legacy` incurs `6/94` (`6.38%`) FF (`2/6` boundary FF). On `usgs_conus_L2_q`, `option_b_regime_envelope` strictly dominates `latest_three_max`/`all_six_max` (`+4` achievable declarations at `0` FF) and `option_a_partial_pool` (`+6` declarations at `0` FF), proving pre-origin activity stratification adds genuine non-recency value on continental L2!)*

---

## 4. Stage 3C-2 Option A 7-Variant CUDA `D4` Sweep (`756` Fits, `4` L0 Anchors, `0` Non-Finite)

- **Accounting & Provenance (`results/stage3c2_option_a_d4_compact_summary.json` + `results/stage3c2_option_a_d4_per_fit_provenance.json`)**: `12` remote files, **`756` D4 fits (`672` novel + `84` exact Round 7 canary design-hash repeats with `0.0` max RMSE difference!)**, `72` D1/D3 baseline scores, `36` subset-aligned groups (`23` scores/group), `0` non-finite, `12/12` external anchor hashes + FeederBW `121` voltage groups, `0` L2 contamination.

| L0 Anchor (Unit) | Budget (10% / 20% / 50%) | Best Linear (`D1`/`D3`) | `D4_full` (Unselected) | Best `D4` Variant | Best `D4` − Best Linear | Mechanism Takeaway |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`lamah_ce_L0_q_aspub`** (`m³/s`) | `88 / 175 / 437` | `D3: 6.754 / 6.141 / 5.947` | `6.855 / 5.884 / 6.049` | **`D4_signed_readout: 5.826 / 5.552 / 5.794`** | **`-0.929 / -0.589 / -0.154`** (**3/3 wins**) | Nonlinear signed-readout beats ALL linear baselines (`-13.7%` at 10%!) & beats `D4_full` 3/3; `D4_topology_constrained` collapses (`8.82–13.17`). |
| **`pems_d4_fwy101_L0`** (`veh/5m`) | `68 / 135 / 337` | `D1 39.34 / D3 34.31 / D1 30.44` | `43.24 / 37.46 / 32.32` | **`D4_signed_readout: 40.29 / 33.00 / 29.67`** | `+0.951 / -1.305 / -0.775` (**2/3 wins**) | `D4_signed_readout` beats `D4_full` 3/3 (`-2.65..-4.45`) and beats best linear at 20% (`-3.8%`) & 50% (`-2.5%`); linear `D1` leads ultra-sparse 10%. |
| **`epa_ca_L0`** (`µg/m³`) | `6 / 11 / 28` | **`D3: 6.042 / 5.832 / 5.275`** | `6.126 / 5.956 / 5.433` | `D4_temporal_only: 6.063 / 5.874 / 5.376` | `+0.022 / +0.042 / +0.101` (0/3) | Honest linear ceiling: causal ST linear graph ridge `D3` beats all 7 neural variants 3/3. |
| **`feederbw_4ch_p_mean`** (`kW`) | `20 / 40 / 100` | **`D3: 5.521 / 5.246 / 5.043`** | `6.123 / 5.815 / 5.576` | `D4_temp 5.932 / 5.639` \| `signed 5.425` | `+0.411 / +0.393 / +0.382` (0/3) | Honest linear ceiling on real LV power (`D3` wins 3/3 by `0.38–0.41 kW`). |

- **Honest Attribution (Codex Verified)**: Unselected `D4_full` beats best linear on only **`1/12`** comparisons (`lamah b=175`), whereas removing the clamping/bias via **`D4_signed_readout`** lifts nonlinear performance to **`5/12` wins** (`3/3` hydrology + `2/3` traffic) while establishing an honest linear dominance boundary on air quality (`0/3`) and real LV power (`0/3`).

---

## 5. Proposed Phase 2D Strictly Sealed Blind Confirmation Protocol (Requesting Tier-W GO & Pre-Registration Review)

Following our full 6-domain legacy v1 historical exposure audit (`results/stage3b_legacy_v1_historical_reconciliation.json`), we propose a **strictly tiered, zero-leakage Phase 2D release** with **ZERO legacy-v1 blind spots**:

1. **Tier 1 — Third-Continent Zero-History Blind Extrapolation (`E1: NOAA GHCNh`, `STRICT_BLIND_SEALED`, 0 v1 / 0 v2 History)**:
   - **Proposed Region**: **Australia** (single national authority BOM/NOAA GHCNh, clean continental coastal-to-interior gradient, zero cross-border station code fragmentation; alternative: East Asia — seeking Tier-W recommendation).
   - **Co-Located Multi-Variable Test on Identical Training-Selected Stations**: `2018–2021` train -> `2022–2024` single-shot blind test comparing **sea-level pressure / air temperature (smooth synoptic fields)** vs **wind speed (high-bandwidth localized field)** on identical stations + paired common-mask + native-mask + train-deseasonalized anomaly controls.
   - **Two-Level Protocol**:
     - **Level 2 FIRST (Before Downloading/Inspecting E1 Signal Histories)**: Commit frozen scaling prediction functions (from Stage 3B `80baa188...`) + directional physical hypotheses (`d_eff(wind) > d_eff(SLP/temp)`, physical-coupling gain ordering, Q3 `option_b_regime_envelope` `FF <= 5%`, `P2_phys`/`P2_std` superiority over `random`/`legacy_qr`).
     - **Level 1 NEXT**: Materialize E1 remotely via `scheduleurm`, fit frozen `v2` pipeline strictly on `2018–2021` train, SHA-freeze predictions/orders/masks before reading `2022–2024`, score ONCE with zero refit.
2. **Tier 2 — Zero-v1 / Zero-v2 Locked Future Windows in Hydrology (`SEALED_ELIGIBLE` & `CONDITIONAL_SEALED`)**:
   - **`USGS HUC-05 L0` (`2023–2024`)**, **`USGS Mississippi L1` (`2023–2024`)**, **`USGS CONUS L2` (`2023–2024`)**, and **`Hub'Eau France L1` (`2023–2024`)**: brand-new 4th domain in v2 with **0 legacy v1 history and 0 v2 reads**.
   - **`LamaH-CE L0` (`2016–2017`)**: `CONDITIONAL_SEALED` (`230/230` untouched verified in Round 5; `degimpact` strictly excluded prospectively).
3. **Tier 3 — Post-v1 Locked Future Windows in Traffic & Air (`SEALED_ELIGIBLE` ONLY Strictly Post-v1)**:
   - **`EPA US PM2.5` (`2023` ONLY — strictly pre-2024 because v1 touched `epa_us_2024_N807`)**, **`WebTRIS UK` (`>= 2024-04-01`, strictly AFTER v1's week-12 cutoff `2024-03-24`)**, and **`PeMS D4` (`>= 2026-05-04`)** (subject to remote availability).
4. **Explicitly Excluded from Zero-v1 Blind Claims (Reported Separately Only as Frozen Robustness Checks if Used)**:
   - `FeederBW` (`DEV_ONLY`), `EEA 2023–2024` (`V2_SEALED_WITH_LEGACY_V1_OVERLAP`), `EPA 2024` (`V2_SEALED_WITH_LEGACY_V1_OVERLAP`), `TAMU/SimBench Q4 2016` (`V2_SEALED_WITH_LEGACY_V1_OVERLAP`).

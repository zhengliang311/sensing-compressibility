# Phase 2B Real-Data Qualification Summary — Pre-2B Polish, Cross-Continent Directed Hydrology, and Real Signed LV Power Grid

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`; real-data execution commit `2c2b5d51`, Fix Cycle 1 code/test hardening commit `62ba3eb8` closing audit `P0-01`, `P1-01`, `P1-09` without altering any already-sealed results)
- **Batch**: `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology` (Round 4)
- **Compute Mandate Compliance**: 100% of real-data acquisition, provenance auditing, cutoff-only materialization, 4-stage cold-process fitting/scoring/aggregation, and restart verification executed exclusively on remote Linux node `gpu2` (Python 3.10.14 with PyArrow) via `scheduleurm` (`t47194`, `t47199`, `t47204`, `t47206`, `t47208`, `t47210`). Only small JSON/SHA-256 receipts (`51` files including `3` read-only `meta_provenance_summary.json` metadata extracts bound to `manifest_phase2b.json` `meta.npz` SHA-256 digests; `~2.3 MiB` total; zero `.pkl`, `.npz`, `.zip`, or `.parquet` files) were pulled locally.

---

## 0. Locked-Window Integrity & Audit Disclosure (`P0-01` Transparent Record)

1. **USGS HUC-05 (`usgs_huc05_L0_q`)**: Strictly zero locked access — `2023–2024` (`731` locked days) were never downloaded from the USGS API.
2. **LamaH-CE (`lamah_ce_L0_q`)**: The materializer stopped reading each daily gauge file strictly at the validation endpoint `2015-12-31` (inspecting at most one subsequent date prefix when `2015-12-31` was absent); the separate provenance auditor scanned archive date headers to determine archive max date (`2017-12-31`) without parsing post-`2015-12-31` discharge values. Negative sentinels (`-999` and `<0`) were restored to `NaN` in materialization; `qceq`/`qcol` quality flags (`166,459` / `416` rows across `1981–2015`) are audited in `raw_provenance_audit.json` and deferred to Phase 2C sensitivity checks.
3. **FeederBW (`feederbw_L0_p`, `feederbw_L0_s`) — Historical Exposure Disclosed & Code Fixed (`P0-01`)**:
   - **What happened in historical audit (`t47204`/`t47210`, commit `2c2b5d51`)**: Because upstream KIT Zenodo Parquet shards store all two years (`2023-04..2025-03`) inside a single Parquet row group per feeder, two exposures occurred at the provenance/I/O layer:
     1. The initial `acquire_phase2b_feederbw.py` provenance auditor computed aggregate sample fractions (`p_negative_fraction`, `p_zero_fraction`, `p_nan_fraction`) across `15` sampled Parquet files (`15,702,490` rows extending to `2025-03-31T21:59:00` UTC, past the `2024-11-01T00:00:00` UTC locked boundary). The historical `raw_provenance_audit.json` is preserved verbatim (never erased).
     2. In `materialize_phase2b_canaries.py --allow-straddling-row-groups`, Arrow streamed single-row-group batches and discarded all rows `>= 2024-11-01T00:00:00` UTC prior to cadence inference, hourly aggregation, or statistics, while the `2c2b5d51` metadata string inaccurately read `"Unknown, no locked observations decoded"`.
   - **Zero Model Contamination**: Independent Tier-L read-only Codex audit (`02_codex_audit.md`) verified that **zero locked FeederBW observations entered hourly aggregation, Stage A fitting, placement selection, Q3 forecasting, or Stage B validation scoring**.
   - **Fix Cycle 1 Code Hardening**: `acquire_phase2b_feederbw.py` now strictly enforces `--dev-cutoff-utc 2024-11-01T00:00:00` before computing any value or timestamp statistics; `materialize_phase2b_canaries.py` now writes `"Unknown; single-row-group Parquet batches stream-filtered at < locked UTC prior to aggregation"` when `--allow-straddling-row-groups` is active; and `tests/test_v2_phase2b_canaries.py` directly asserts `_parquet_window()` pre-aggregation timestamp bounds (`P1-09`).
   - **Holdout Eligibility Decision Flagged for Tier-W (`6.3 Astra Pro`)**: Because descriptive scalar fractions over 15/200 sampled files touched `2024-11..2025-03` during provenance audit (with zero model exposure), we explicitly request Tier-W adjudication on whether FeederBW `2024-11..2025-03` stays eligible for Phase 2D confirmation or should be designated dev/validation-only while 100%-unseen US/EU hydrology, Phase 2A/2C panels, and sealed third-continent NOAA GHCNh E1 serve as strict blind confirmation holdouts.
4. **NOAA GHCNh E1**: Strictly untouched and unacquired pending Phase 2D SHA-freeze.

---

## 1. Pre-2B Pipeline Polish (`P1-01`, `P1-02`, `P1-03` — Commit `e636d682`)

All three Round 3 P1 findings were resolved by Codex (`gpt-6.3-astra @ ultra`) and independently confirmed active in all four real Phase 2B fits (`02_codex_audit.md` §3):

| Item | Pre-Polish Behavior | Post-Polish Verified Behavior (`e636d682`) |
| :--- | :--- | :--- |
| **`P1-01` Fold-Support Alignment & Common-Target Placement CV** | Unsupported `5/101` site received inner-CV `P2_std` weight `1`. | Fold-specific `fit.support` weighting (`0` for unsupported sites), finite-mask intersection in `fit_window()`, and common-target placement CV active across all `56/56` recorded real CV folds. |
| **`P1-02` Strict Unit Invariance (`MW` vs `kW`)** | Numerical standardization fallback leaked into physical `target_var`; `MW` and `kW` selected different sensor orders. | Separated numerical standardization fallback from physical `target_var`; `MW` and `kW` rescalings produce identical placement orders. |
| **`P1-03` Temporal-Spread Support & Carry-Forward Cap** | Stale carry-forward spike inflated second moment to `94.1`. | Added `min_active_blocks=3` temporal-spread support check and `max_gap_steps=36` carry-forward cap; stale-spike second moment drops to `1.832` (and `0` after support exclusion). |
| **Phase 2B Protocol Extensions** | 4 Q3 thresholds; undirected `W_phys_sym` only; no grouped sentinel split. | Expanded Q3 boundary-crossing threshold grid from 4 to **12 ratios** (`0.10..1.00`); added explicit `directed_routing` control, `achieved_width_rmse`, `equal_site_standardized_rmse`, and grouped sentinel rotations (synthetically verified with `0` group overlap; real FeederBW lacks GDPR transformer group IDs so `max_shared_groups=null`). |

- **Synthetic Unit Tests (Post-Fix Cycle 1)**: Full synthetic `tests/test_v2*.py` suite (17 real-data tests deselected per remote-only compute mandate): **`122 passed, 0 failed`** with cached PyArrow (`117 passed, 5 PyArrow-dependent skipped` in base Windows Python 3.13 without PyArrow; `51 passed, 5 skipped` / `56 passed` on the 4 Phase 2A/2B suites alone). Prior to Fix Cycle 1, `28/28` Phase 2B tests passed with `0` skips on Linux `gpu2` Python 3.10.14 with PyArrow. Note: `skip_d4=true` on all four real Phase 2B panels (signed `D4` verification is synthetic; multi-seed CUDA `D4` runs in Phase 2C).

---

## 2. Real-Data Panel Provenance, Remote Execution & Integrity Ledger

### UK DSO Auth Boundary Disclosure & Substitution
Documented public endpoints for four UK DSO portals (`UKPN`, `NGED`, `SPEN`, `ENWL`) require free account API keys for half-hourly feeder power-flow downloads (never bypassed). To preserve 100% unauthenticated open reproducibility for real European operational power grids, Phase 2B executed the open German DSO dataset **`FeederBW`** (Netze BW + KIT, Zenodo `17831177`, CC BY 4.0, 200 real LV feeders at 1-min resolution with signed active `P`, reactive `Q`, apparent `S`, single-phase voltage, pre-cutoff `date <= 2024-06-30` DER metadata, and hourly DWD ICON-D2 weather).

### USGS Duplicate Site-Day Audit (`P1-01` Follow-Up)
Direct remote audit on `gpu2` of the `3,388` train + `730` val (`4,118` total) duplicate USGS site-days (`raw_provenance_audit.json`) revealed duplicates occur on only **`3 / 716`** gauges (dual sub-sensors, e.g., `USGS-03292555`), breaking down cleanly as **`4,068`** identical value+qualifier site-days + **`16`** identical value / qualifier-only difference site-days (`4,084` value-identical) + **`34`** value-conflict site-days (`34 / 1,182,489 = 0.0029%` of valid site-days, typically clean `Approved` vs `BACKWATER`/`ESTIMATED`). The `2c2b5d51` run resolved duplicates by last valid record; Fix Cycle 1 (`62ba3eb8`) adds an order-independent deterministic quality-priority + median resolver in `materialize_phase2b_canaries.py` for Phase 2C L0–L2 USGS.

| Panel | Domain / Continent | Source & Topology (Bound in `meta_provenance_summary.json`) | Train / Val Windows | Eligible / Raw Sites | Directed Edges (Raw -> Contracted) | `nonnegative` | Remote Job (`gpu2`) | Mat Wall / Fit Ops Sum / Score Ops Sum (Process Peak RSS) | Cold-Restart Drift |
| :--- | :--- | :--- | :--- |---:|---:|:---:|---|---|---:|
| **`usgs_huc05_L0_q`** | Hydrology (US) | USGS OGC HUC-05 Ohio + live NLDI (`709/716` indexed, `12` co-located cycles broken by area, `is_dag=True`, `EPSG:4326`, `exp(-km/50)`) | `2018-01-01..2021-12-31` (`1,461` d) / `2022` (`365` d); `2023–2024` (`731` d) unacquired | `617 / 716` (`617` sup) | `708 -> 609` (`0` missing dist) | `True` (`m^3/s`) | `t47199`, `t47208` | `27.36s` (`178.4 MiB`) / `9.32s` (`253.6 MiB`) / `1.54s` (`163.6 MiB`) | **`0`** |
| **`lamah_ce_L0_q`** | Hydrology (EU) | LamaH-CE daily (Zenodo `5153305`), `B_basins_intermediate_all/1_attributes/Gauge_hierarchy.csv` (`NEXTDOWNID`, `48` basins, `is_dag=True`, `EPSG:3035->EPSG:4326`, `exp(-km/50)`) | `2011-01-01..2014-12-31` (`1,461` d) / `2015` (`365` d); `2016–2017` unread by materializer | `874 / 882` (`874` sup) | `834 -> 827` (`0` missing dist) | `True` (`m^3/s`) | `t47194`, `t47206` | `66.93s` (`197.2 MiB`) / `21.25s` (`354.6 MiB`) / `4.02s` (`195.9 MiB`) | **`0`** |
| **`feederbw_L0_p`** | Real LV Power Grid (EU) | Netze BW / KIT `FeederBW` (Zenodo `17831177`, `7/7` MD5-verified); GDPR masks electrical topology -> standardized train-window `weather_data.parquet` Gaussian `k=8` proxy | `2023-04-01..2024-06-30` (`10,968` h) / `2024-07-01..2024-10-31` (`2,952` h); `2024-11..2025-03` stream-filtered pre-aggregation (see §0) | `200 / 200` (`200` sup) | `2,112` (proxy `nnz`) | **`False`** (`kW`, signed active) | `t47204`, `t47210` | `385.63s` (`851.6 MiB`, P+S) / `5.15s` (`292.2 MiB`) / `1.63s` (`141.5 MiB`) | **`0`** |
| **`feederbw_L0_s`** | Real LV Power Grid (EU) | Exact paired 200-feeder cohort & weather proxy graph of `feederbw_L0_p`, measuring apparent power `S` | Identical to `feederbw_L0_p` (`10,968` h train / `2,952` h val) | `200 / 200` (`200` sup) | `2,112` (proxy `nnz`) | `True` (`kVA`, `>=0`) | `t47204`, `t47210` | Paired with `feederbw_L0_p` / `3.90s` (`292.2 MiB`) / `1.32s` (`146.8 MiB`) | **`0`** |

- **Cryptographic Integrity (Independently Verified in `02_codex_audit.md`)**: **`30/30`** SHA-256 receipt & manifest digests matched (`0` mismatches); **`27,514/27,514`** Stage C fields reconstructed with `0` discrepancies under sequential float summation; **`0/93,317`** non-finite numeric scalars; **`3/3`** restart receipts = `0` drift; **`60/60`** placement orders & **`360/360`** prefixes verified with `0` sentinel overlaps and `0` capacity violations (`unique_missing_patterns`: `25` US, `27` EU, `460` P, `460` S).

---

## 3. Q1 Representation, Bandwidth Collapse & Multilayer Attribution

| Panel | `N` | `K_raw -> K_std -> K_optw` | `d_eff` (`d95`) | Learned Weights `w` | `R2_std_optw` | `best_single` | `R1_std_eq` | `physical_only` | `directed_routing` | `degree_rewired` (5-layer) | `random` | `train_pca` |
| :--- |---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`usgs_huc05_L0_q`** | `617` | `507 -> 306 -> 249` | `20.40` (`94`) | `[0.093, 0.322, 0.283, 0.090, 0.211]` | **`0.9431`** | `0.9401` | `0.9302` | `0.7928` | `0.7781` | `0.6728` | `0.4069` | `0.9567` |
| **`lamah_ce_L0_q`** | `874` | `467 -> 359 -> 275` | `18.99` (`66`) | `[0.100, 0.100, 0.100, 0.100, 0.600]` | **`0.9369`** | `0.9352` | `0.9229` | `0.7901` | `0.7320` | `0.5160` | `0.3143` | `0.9567` |
| **`feederbw_L0_p`** | `200` | `154 -> 158 -> 158` | **`12.50`** (`94`) | `[0.100, 0.600, 0.100, 0.100, 0.100]` | `0.9508` | `0.9461` | **`0.9509`** | `0.8925` | N/A | `0.8965` | `0.7900` | `0.9851` |
| **`feederbw_L0_s`** | `200` | `167 -> 163 -> 163` | **`20.93`** (`119`) | `[0.200, 0.200, 0.200, 0.200, 0.200]` | **`0.9465`** | `0.9301` | **`0.9465`** | `0.8885` | N/A | `0.8840` | `0.8124` | `0.9750` |

### Key Q1 Mechanistic Findings (With Rigorous Scope Boundaries)
1. **Cross-Continent Directed River Topology Replication (`1,491` eligible gauges, `1,436` contracted directed edges)**: Both US Ohio (`617` eligible gauges from `709`-gauge NLDI largest raw component after `12` cycle breaks) and EU LamaH-CE (`874` eligible gauges from `882` raw gauges spanning `48` raw network components) replicate the exact 7-way retention ordering (`R2_std_optw > best_single > R1_std_eq > physical_only > directed_routing > degree_rewired > random`) and sharp bandwidth collapse (`507 -> 249` US; `467 -> 275` EU). Single-layer `physical_only` exceeds the 5-layer `degree_rewired` multilayer null by **`+0.1200`** (US) and **`+0.2741`** (EU), while `R2_std_optw` adds another `+0.15` to approach `train_pca (0.9567)`. *(Scope note, `P1-02`: because `degree_rewired` rewires all five layers combined with learned weights `w` rather than rewiring only layer 0, isolating pure physical-edge advantage requires a matched 1-layer physical-only rewiring control in Phase 2C.)*
2. **GDPR Weather Proxy on Real LV Power Grid (`FeederBW`)**: Because Netze BW anonymizes electrical topology under GDPR, `W_phys` is a train-window DWD weather proxy. Single-layer `physical_only` (`0.8925` on `P`, `0.8885` on `S`) sits within `±0.0045` of the 5-layer `degree_rewired` null (`0.8965` on `P`, `0.8840` on `S`), whereas adaptive multilayer fusion (`R2_std_optw`, downweighting `W_phys` to `w_0 = 0.10` and upweighting correlation `w_1 = 0.60` on `P`) lifts retention by **`+0.0583`** (`0.8925 -> 0.9508`) on `P` and **`+0.0580`** (`0.8885 -> 0.9465`) on `S`.
3. **Effective-Rank Expansion on Apparent Power `S` vs Signed Active Power `P`**: On the exact same 200 feeders and hours, measured apparent power `S` exhibits **`+67.5%`** higher effective rank than measured signed active power `P` (`d_eff = 20.93` vs `12.50`; `d95 = 119` vs `94`). *(Scope note, `P1-03`: because `S` is a separately measured apparent-power channel combining reactive power `Q` and nonnegativity rather than computed as `|P|`, isolating sign rectification from reactive-power variation requires a matched `|P|` ablation in Phase 2C.)*

---

## 4. Q4 Placement vs. Decoder Disentanglement (3 Disjoint Sentinel Rotations × 6 Budgets)

### Decoupled Blocked-Time CV Selections
- **`usgs_huc05_L0_q`**: Placement = `lw`, Decoder = `covariance (weight=0.15, beta=0.01)` (**decoupled!**)
- **`lamah_ce_L0_q`**: Placement = `precision_raw (weight=0.40, beta=0.01)`, Decoder = `lw` (**decoupled!**)
- **`feederbw_L0_p`** & **`feederbw_L0_s`**: Placement = `covariance (weight=0.15, beta=0.01)` for both placement and decoder.

### 4A. Physical-Unit RMSE (Equal-Weight Mean Across 3 Rotations & Full-Interval Achieved-Width `aw`, Lower Is Better)

| Panel (Unit) | Arm | Achieved-Width `aw` (Full Span) | `5%` | `10%` | `20%` | `30%` | `50%` | `70%` |
| :--- | :--- |---:|---:|---:|---:|---:|---:|---:|
| **`usgs_huc05_L0_q`** (`m^3/s`) | **`P2_phys`** | **`70.902`** | **`72.426`** | **`70.380`** | **`70.429`** | **`70.261`** | **`71.249`** | **`71.657`** |
| (`b = 31, 62, 124, 186, 309, 432`) | `MI` | `90.675` | `149.137` | `134.919` | `97.587` | `84.248` | `76.787` | `72.966` |
| | `P2_std` | `101.284` | `168.477` | `118.939` | `111.284` | `107.669` | `86.087` | `81.707` |
| | `random` | `107.679` | `159.449` | `145.385` | `126.426` | `105.487` | `90.446` | `84.987` |
| | `legacy_qr` | `110.072` | `188.473` | `147.202` | `133.560` | `119.086` | `85.158` | `74.827` |
| **`lamah_ce_L0_q`** (`m^3/s`) | **`P2_phys`** | **`5.853`** | **`7.445`** | **`5.994`** | **`5.616`** | **`5.601`** | **`5.911`** | **`5.846`** |
| (`b = 44, 88, 175, 263, 437, 612`) | `MI` | `8.236` | `15.288` | `13.371` | `8.421` | `7.700` | `6.734` | `6.229` |
| | `random` | `8.425` | `13.697` | `10.634` | `8.851` | `8.608` | `7.619` | `6.356` |
| | `P2_std` | `8.720` | `14.220` | `12.453` | `9.232` | `8.480` | `7.602` | `6.618` |
| | `legacy_qr` | `11.128` | `20.948` | `17.322` | `12.617` | `10.937` | `9.517` | `6.028` |
| **`feederbw_L0_p`** (`kW`, signed) | **`P2_phys`** | **`4.9567`** | `6.2117` | `5.4608` | **`5.0640`** | **`4.9293`** | **`4.7259`** | **`4.6605`** |
| (`b = 10, 20, 40, 60, 100, 140`) | `MI` | `4.9747` | **`6.0473`** | **`5.3978`** | `5.0858` | `4.9422` | `4.7871` | `4.7018` |
| | `P2_std` | `5.0375` | `6.0893` | `5.4619` | `5.1587` | `4.9950` | `4.8852` | `4.7035` |
| | `random` | `5.1572` | `6.6520` | `6.1181` | `5.4344` | `5.0589` | `4.7863` | `4.6748` |
| | `legacy_qr` | `5.2139` | `6.8677` | `6.2617` | `5.4478` | `5.1521` | `4.8110` | `4.6790` |
| **`feederbw_L0_s`** (`kVA`, `>=0`) | **`MI`** | **`4.3483`** | **`4.9976`** | **`4.6824`** | **`4.4029`** | **`4.3196`** | **`4.2247`** | `4.1711` |
| (`b = 10, 20, 40, 60, 100, 140`) | `P2_std` | `4.3776` | `5.1325` | `4.7354` | `4.4732` | `4.3496` | `4.2345` | `4.1531` |
| | `P2_phys` | `4.3874` | `5.0945` | `4.8361` | `4.5021` | `4.3393` | `4.2325` | `4.1413` (`4.141282`) |
| | `random` | `4.5262` | `5.7468` | `5.3031` | `4.7119` | `4.4553` | `4.2351` | **`4.1413`** (`4.141255`) |
| | `legacy_qr` | `4.7117` | `6.7805` | `5.6529` | `4.8742` | `4.6051` | `4.3630` | `4.1836` |

### 4B. Equal-Site Standardized RMSE (Mean Across 3 Rotations × 6 Budgets, Lower Is Better)

| Panel | `P2_std` | `MI` | `P2_phys` | `random` | `legacy_qr` | Exact Per-Budget Winners |
| :--- |---:|---:|---:|---:|---:|---|
| **`usgs_huc05_L0_q`** | **`0.3671`** | `0.3713` | `0.4066` | `0.3918` | `0.4323` | **`P2_std` wins 5/6** (`MI` edges `b=124`: `0.3619` vs `0.3652`) |
| **`lamah_ce_L0_q`** | **`0.3374`** | `0.3467` | `0.3828` | `0.3645` | `0.3787` | **`P2_std` wins 6/6** (`0.3999..0.3027`) |
| **`feederbw_L0_p`** | `0.4842` | **`0.4824`** | `0.4858` | `0.5014` | `0.5124` | `MI` wins `b=10,20,40`; `P2_std` edges `b=60` (`0.466484` vs `MI 0.466504`); `P2_phys` `b=100`; `random` `b=140` |
| **`feederbw_L0_s`** | `0.5446` | **`0.5415`** | `0.5472` | `0.5716` | `0.6046` | `MI` wins `b=10..60`; `P2_std` `b=100`; `P2_phys` `b=140` (`0.5030`) |

### Key Q4 Scientific Findings
- **Cross-Continent Hydrology Dual-Objective Separation (`12/12` physical, `11/12` standardized)**: Across both US Ohio and EU LamaH-CE, **`P2_phys` wins all `12/12` same-budget physical-RMSE comparisons** and **`P2_std` wins `11/12` same-budget equal-site standardized comparisons**. On the 3-rotation mean, US `P2_phys` at `b=31` (`72.426 m^3/s`) outperforms `MI` at `b=432` (`72.966`, 14× fewer sensors), and EU `P2_phys` at `b=88` (`5.994 m^3/s`) outperforms `MI` at `b=612` (`6.229`, 7× fewer sensors). *(Heterogeneity disclosure, `P1-05`: those cross-budget headline ratios reflect rotation-averaged curves; per rotation, `P2_phys(b=31) < MI(b=432)` holds in `1/3` US rotations `[85.413 vs 91.078; 77.848 vs 75.581; 54.017 vs 52.239]`, and `P2_phys(b=88) < MI(b=612)` holds in `1/3` EU rotations `[5.473 vs 5.024; 7.645 vs 8.949; 4.865 vs 4.714]`, while same-budget `P2_phys` dominance holds cleanly across all 12 budgets.)*
- **Real LV Grid `P` vs `S` Separation**: On signed active power (`feederbw_L0_p`), **`P2_phys` wins full-interval achieved-width RMSE (`4.9567 kW`)** over all four baselines (`MI 4.9747`, `P2_std 5.0375`, `random 5.1572`, `legacy_qr 5.2139`) and wins `4/6` budgets (`b=40..140`). On apparent power (`feederbw_L0_s`), `MI` slightly edges `P2_phys` over the full `10..140` interval (`aw = 4.3483` vs `4.3874 kVA`, and `4.4152` vs `4.4765` restricted to `10..100`) — and Q3 prospective layout selection detects this switch on rotation 0 (`5/6` oracle picks on BOTH `P` and `S`, §6).

---

## 5. Domain-Specific Physical Diagnostics (Evaluated on Sentinel Rotation 0)

*(Scope note, `P1-04`: All domain diagnostics in §5 and Q3 decision evaluations in §6 operate on sentinel rotation 0, whereas Q4 tables in §4 average all 3 disjoint sentinel rotations.)*

### 5A. Real German DSO Signed Active Power (`feederbw_L0_p`, `nonnegative=False`, Train Range `-113.56 .. +135.22 kW`, `8.85%` Train Reverse Flow)
On sentinel rotation 0 (`58,960` observed validation cells; rotations 1 and 2 have `58,906` and `57,882` cells), **`10.86%`** (`6,402` cells) exhibit **reverse active-power export (`P < 0`)** (from distributed generation including PV systems, batteries, and CHP recorded in feeder metadata):

| Regime (Rotation 0 Cells) | Arm | Mean RMSE (`kW`) | Mean MAE (`kW`) | Mean Sign-Match Accuracy (`min..max` across `b`) | Min Predicted `P` (`kW`) | Reverse-Flow Budget Sweep (`b = 10..140` RMSE) |
| :--- | :--- |---:|---:|---:|---:|---|
| **`reverse_export_lt_0`** (`6,402` cells, `10.86%`) | **`P2_phys`** | **`7.3874`** | **`5.7177`** | **`0.8832`** (`0.8460..0.9039`) | `-66.72` | **`9.266, 8.154, 7.373, 6.719, 6.479, 6.334`** (**6/6 wins**) |
| | `MI` | `7.8961` | `6.1318` | `0.8722` (`0.8294..0.9014`) | `-66.04` | `9.773, 9.065, 7.850, 7.315, 6.796, 6.578` |
| | `P2_std` | `7.9958` | `6.1688` | `0.8773` (`0.8508..0.9003`) | `-66.83` | `9.711, 8.924, 7.819, 7.514, 7.471, 6.535` |
| | `random` | `8.4220` | `6.5620` | `0.8615` (`0.8211..0.9007`) | `-69.52` | `10.825, 10.351, 8.342, 7.835, 6.795, 6.384` |
| | `legacy_qr` | `8.4508` | `6.6163` | `0.8549` (`0.8132..0.9007`) | `-65.79` | `10.772, 10.204, 8.834, 7.761, 6.783, 6.351` |
| **`net_import_ge_0`** (`52,558` cells, `89.14%`) | `MI` | **`4.1710`** | **`2.9233`** | **`0.9871`** | `-31.41` | `4.691, 4.366, 4.182, 4.066, 3.922, 3.800` |
| | `P2_phys` | `4.2054` | `2.9741` | `0.9862` | `-30.73` | `4.847, 4.494, 4.111, 4.035, 3.910, 3.835` |
| | `P2_std` | `4.2289` | `2.9786` | `0.9841` | `-31.85` | `4.842, 4.368, 4.249, 4.121, 3.975, 3.818` |
| | `random` | `4.3251` | `3.0809` | `0.9830` | `-35.97` | `5.222, 4.651, 4.247, 4.117, 3.900, 3.812` |
| | `legacy_qr` | `4.5035` | `3.2666` | `0.9822` | `-37.35` | `5.830, 4.907, 4.365, 4.092, 3.959, 3.868` |

- **Physical Insight**: During **reverse active-power export (`P < 0`)**, **`P2_phys` wins all `6/6` budgets in RMSE and MAE** (`-6.4%` mean RMSE vs `MI`, `-12.3%` vs `random`; `-10.0%` vs `MI` at `b=20`), leads sign-match accuracy (`0.8832`, reaching `0.9039` at `b=140`), and preserves unconstrained negative predictions down to `-66.72 kW` (`-69.52 kW` across all arms).

### 5B. Cross-Continent Hydrology Diagnostics (Rotation 0, `usgs_huc05_L0_q` & `lamah_ce_L0_q`)
- **Flood (`>=q95`), High (`>=q90`), Mid (`q10–q90`), & Low-Flow (`<=q10`) Regimes (Mean RMSE across 6 budgets, `m^3/s`)**: `P2_phys` leads all four regimes on both continents:
  - **US Ohio**: Flood `182.123` (vs `MI 245.652`, `P2_std 248.013`, `random 273.524`); High `228.690` (vs `P2_std 313.127`, `MI 320.841`, `random 335.778`); Mid `62.949` (vs `MI 85.979`, `random 102.183`); Low `17.770` (vs `random 25.744`, `MI 26.609`).
  - **EU LamaH-CE**: Flood `12.597` (vs `MI 19.791`, `random 20.456`, `P2_std 20.766`); High `10.433` (vs `MI 17.132`, `random 18.318`); Mid `4.468` (vs `MI 6.184`, `random 7.057`); Low `3.960` (vs `MI 4.522`, `random 6.051`).
- **Specific Discharge (`mm/day`, area-normalized)**: On US Ohio (`62` qualifying rotation-0 sentinel sites; eligible cohort areas `2.49..525,767.59 km^2`, raw 711-gauge inventory `0.03..203,000 mi^2`), **`P2_std` wins (`1.0202 mm/day`)** over `MI (1.0364)`, `random (1.0634)`, `legacy_qr (1.1258)`, and `P2_phys (1.1779)`. On EU LamaH-CE (`87` qualifying rotation-0 sentinel sites; eligible cohort areas `3.972..131,247.215 km^2`), **`P2_phys` (`0.8978 mm/day`) and `P2_std` (`0.9002 mm/day`)** both beat `MI (0.9317)`, `random (0.9621)`, and `legacy_qr (0.9701)`.
- **`log1p` & `asinh` Transform Sensitivities**: On US Ohio, `P2_std` leads in transformed space (`0.2255` `log1p` / `0.2877` `asinh`), whereas **`P2_phys` dominates back-transformed physical `m^3/s` on both continents** (US `log1p`: `80.197` bias-corrected / `84.120` naive vs `MI 113.646 / 116.803`; EU `log1p`: `4.749` naive / `4.981` bias-corrected vs `MI 7.575 / 8.060`).
- **Quality Flags & Dam-Regulation Strata**: On US Ohio, flagged `ICE/ESTIMATED` days (`1,658` cells, `7.5%`) exhibit **`3.23x`** higher error (`P2_phys 204.087` vs clean `63.282`), with `P2_phys` leading both strata (`MI 275.407 / 89.771`, `random 312.163 / 97.533`). On EU LamaH-CE (`degimpact`), `P2_phys` wins `l` (`2.980` vs `MI 3.779`), `m` (`8.293` vs `MI 13.065`), `s` (`5.051` vs `P2_std 6.181`, `MI 6.996`), and `x` (`10.590` vs `legacy_qr 11.729`, `MI 11.828`), while `P2_std` edges uninfluenced headwaters `u` (`0.674` vs `P2_phys 0.720`, `MI 0.746`).

---

## 6. Q3 Prospective Risk Forecasting, 12-Threshold Decision Calibration & Layout Regret (Rotation 0, 3 Layouts: `P2_phys`, `MI`, `random`)

*(Metric definitions, `P2-02`: `wMAE` is the width-weighted trapezoidal mean absolute error between forecast and realized RMSE curves; `wNRMSE` is `width_weighted_abs_nrmse` = `wMAE` divided by training RMS. Historical OOF replay on FeederBW conditions on the fixed training-period weather proxy graph, `P1-06`.)*

| Panel | Predictor | `P2_phys` `wMAE` | `P2_phys` `wNRMSE` | `P2_phys` Decisions (`suc/feas`, `ca/inf`, `ff`, `fa`) | `MI` (`ff`, `fa`) | `random` (`ff`, `fa`) | Layout Selection (`exact/6`, `mean_regret`) |
| :--- | :--- |---:|---:|---|---|---|---|
| **`usgs_huc05_L0_q`** | `graph_posterior` | `118.729` | `0.2394` | `10/10`, `2/2`, **`0` ff**, `0` fa | `3` ff, `0` fa | `3` ff, `0` fa | **`6/6`, `0.0000`** |
| (`10` feas / `2` inf) | `lw_posterior` | `20.981` | `0.0423` | `10/10`, `1/2`, `1` ff, `0` fa | `3` ff, `0` fa | `4` ff, `0` fa | **`6/6`, `0.0000`** |
| | `mismatched_graph_under_lw` | `26.367` | `0.0532` | `10/10`, `1/2`, `1` ff, `0` fa | `3` ff, `0` fa | `4` ff, `0` fa | **`6/6`, `0.0000`** |
| | `oof_historical_d1_replay` | **`6.909`** | **`0.0139`** | `10/10`, `0/2`, `2` ff, `0` fa | `3` ff, `0` fa | `4` ff, `0` fa | **`6/6`, `0.0000`** |
| | `scale_baseline` | `304.406` | `0.6137` | `10/10`, `1/2`, `1` ff, `0` fa | `3` ff, `0` fa | `4` ff, `0` fa | `6/6`, `0.0000` |
| **`lamah_ce_L0_q`** | `graph_posterior` | `5.936` | `0.1415` | `11/11`, `1/1`, **`0` ff**, `0` fa | `2` ff, `0` fa | `3` ff, `0` fa | **`6/6`, `0.0000`** |
| (`11` feas / `1` inf) | `lw_posterior` | `5.936` | `0.1415` | `11/11`, `1/1`, **`0` ff**, `0` fa | `2` ff, `0` fa | `3` ff, `0` fa | **`6/6`, `0.0000`** |
| | `mismatched_graph_under_lw` | `5.934` | `0.1414` | `11/11`, `1/1`, **`0` ff**, `0` fa | `2` ff, `0` fa | `3` ff, `0` fa | **`6/6`, `0.0000`** |
| | `oof_historical_d1_replay` | **`3.094`** | **`0.0737`** | `10/11`, `1/1`, `1` ff, `0` fa | `1` ff, `0` fa | `1` ff, `0` fa | **`6/6`, `0.0000`** |
| | `scale_baseline` | `27.935` | `0.6659` | `11/11`, `1/1`, `0` ff, `0` fa | `1` ff, `0` fa | `3` ff, `0` fa | `6/6`, `0.0000` |
| **`feederbw_L0_p`** | `graph_posterior` | `2.053` | `0.1585` | `6/7`, `5/5`, **`0` ff**, `1` fa | `0` ff, `1` fa | `0` ff, `1` fa | `4/6`, `0.0060` |
| (`7` feas / `5` inf) | **`lw_posterior`** | **`0.258`** | **`0.0199`** | `6/7`, `5/5`, **`0` ff**, `1` fa | `0` ff, `1` fa | `0` ff, `1` fa | **`5/6`, `0.0018`** |
| | **`mismatched_graph_under_lw`** | **`0.360`** | **`0.0278`** | `6/7`, `5/5`, **`0` ff**, `1` fa | `0` ff, `1` fa | `0` ff, `1` fa | **`5/6`, `0.0018`** |
| | `oof_historical_d1_replay` | `1.364` | `0.1053` | `7/7`, `5/5`, **`0` ff**, `0` fa | `0` ff, `0` fa | `0` ff, `0` fa | `1/6`, `0.0654` |
| | `scale_baseline` | `5.628` | `0.4345` | `7/7`, `4/5`, `1` ff, `0` fa | `1` ff, `0` fa | `1` ff, `0` fa | `4/6`, `0.0060` |
| **`feederbw_L0_s`** | `graph_posterior` | `1.483` | `0.1593` | `4/6`, `6/6`, **`0` ff**, `2` fa | `0` ff, `2` fa | `0` ff, `2` fa | **`5/6`, `0.0013`** |
| (`6` feas / `6` inf) | **`lw_posterior`** | **`0.437`** | **`0.0470`** | `4/6`, `6/6`, **`0` ff**, `2` fa | `0` ff, `2` fa | `0` ff, `2` fa | **`5/6`, `0.0013`** |
| | **`mismatched_graph_under_lw`** | **`0.470`** | **`0.0505`** | `4/6`, `6/6`, **`0` ff**, `2` fa | `0` ff, `2` fa | `0` ff, `2` fa | **`5/6`, `0.0013`** |
| | `oof_historical_d1_replay` | `1.486` | `0.1597` | `5/6`, `6/6`, **`0` ff**, `1` fa | `0` ff, `1` fa | `0` ff, `1` fa | **`5/6`, `0.0013`** |
| | `scale_baseline` | `3.346` | `0.3596` | `6/6`, `5/6`, `1` ff, `0` fa | `1` ff, `0` fa | `1` ff, `0` fa | `1/6`, `0.0700` |

### Key Q3 Mechanistic Takeaways
1. **Zero False-Feasible Violations & Strong Layout Selection on Real LV Power Grid (`FeederBW`)**: Across all `72` threshold-layout calls per predictor on `feederbw_L0_p` + `feederbw_L0_s` (`360` pooled across all 5 model-based predictors: `graph_posterior`, `lw_posterior`, `mismatched_graph_under_lw`, `mask_averaged_mismatched_risk` [not listed separately in table above; identical decision counts to `mismatched_graph_under_lw`], and `oof_historical_d1_replay`; excluding `scale_baseline`, which incurs `6` false-feasible violations across the two power panels), every model-based predictor achieved **`0/72` false-feasible violations** and **`100%` correct abstention** (`33/33` genuinely infeasible calls across `P` and `S`), accompanied by conservative false-abstention counts of **`9/72`** per non-replay predictor (`3` on `P`, `6` on `S`) and **`3/72`** for `oof_historical_d1_replay` (`0` on `P`, `3` on `S`). Compared with `graph_posterior`, `mismatched_graph_under_lw` and `lw_posterior` cut `wMAE`/`wNRMSE` by **`5.70x`–`7.97x`** on `feederbw_L0_p` (`2.053 -> 0.360 / 0.258 kW`) and **`3.15x`–`3.39x`** on `feederbw_L0_s` (`1.483 -> 0.470 / 0.437 kVA`). On rotation-0 layout selection, `lw_posterior` and `mismatched_graph_under_lw` achieved **`5/6` oracle picks on BOTH panels** (`P`: switching from `MI` at `b=10` to `P2_phys` at `b=20..100`, missing only `b=140` `P2_phys` vs `random`, mean regret `0.0018 kW`; `S`: switching to `MI` at `b=10..60` and `P2_phys` at `b=140`, missing only `b=100` `P2_phys` vs `MI`, mean regret `0.0013 kVA`, **`52.66x`** lower than `scale_baseline`).
2. **Honest Nonstationarity Boundary on Cross-Continent Hydrology**: On `P2_phys`, `graph_posterior` achieved **`0/24` false-feasible violations** (`21/21` success, `3/3` correct abstention) and `mismatched_graph_under_lw` achieved **`1/24` (`0/12` EU, `1/12` US)** with **`0.0000` layout regret (`12/12` oracle picks)** across both continents. On inferior layouts (`MI`, `random`), tight thresholds exposed `2–4` false-feasible calls under hydroclimatic regime shifts (e.g., Central European 2013 flood training -> 2015 drought validation), directly illustrating when historical covariance transfer demands conservative abstention.

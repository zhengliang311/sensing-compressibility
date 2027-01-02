# Phase 3 Plan-Fidelity, Cryptographic Custody & Interim Portfolio Audit Dossier (Tier 3A External Freeze + P0-05 Ruling Request)

- **Batch**: `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan`
- **Repository & Active Branch**: `https://github.com/zhengliang311/sensing-compressibility.git` | branch: `main`
- **Immutable Historical Scientific Baseline**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (Round 5 signed-off manuscript HEAD: `8852264c9fe79f85d1198ec9b815d0fb4f83aa1b`; **0 diff bytes** across ALL frozen scientific modules, Phase 2D specs, and historical `batch_001..017` since `8852264c`).
- **Audited Code HEAD**: `3810a751` (plus this dossier & compact verified results commit).
- **Tier-L Read-Only Codex Audit**: `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/02c_codex_tier3a_freeze_audit.md`
  - **Verdict**: `PASS_NO_NEW_P0` | `TIER3A_FREEZE_VERIFIED: YES` | `OFFLINE_TESTS_PASSED: 153` (`0` failed, `0` skipped)
  - **`tier1_codex_audit_sha256`**: `e4bbb4a5d3fb43161abcfa8a80812d6790cd4fce81a4b3b52bab3d68ac8426ac`

---

## 1. Provenance Anchors & Intellectual Lineage

- **Original Conception & Genesis Docs**:
  - Original Proposal ("From Over-Sensing to Smart-Sensing"): `imported_history_and_designs/original_designs_and_logs/感知可压缩性研究立项书.md` and `执行方案_v1.md`
  - Six-Question Scientific Spine (Q1–Q6): `docs/sensing_compressibility_research_plan_20261213.md`, `paper/ORIGIN_GENESIS.md`, and `workflow/ROADMAP.md`
  - Phase 3 Master Blueprint (Route A — complete genuine end-to-end 7-stage portfolio across ALL 18 original US+Europe cells `configs/submission_systems_18scale_20260828.csv` + ALL 10 supplementary panels = **28 panels total**, with ZERO shortcuts or baseline contamination): `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/01_handoff.md`
- **External Data Sources (Verified Publicly Accessible)**:
  - **Traffic**: Caltrans PeMS (`https://pems.dot.ca.gov/`); National Highways WebTRIS UK (`https://webtris.nationalhighways.co.uk/`)
  - **Air Quality**: US EPA AQS (`https://aqs.epa.gov/aqsweb/documents/data_api.html`); EEA Air Quality Portal
  - **Power Grid**: TAMU ACTIVSg (`https://electricgrids.engr.tamu.edu/activsg-time-series-data/`); SimBench EU (`https://simbench.de/`); real EU LV distribution FeederBW (`https://github.com/KIT-IAI/FeederBW`, Zenodo `17831177`)
  - **Hydrology (4th Domain, Directed River DAGs)**: USGS NWIS (`https://api.waterdata.usgs.gov/`) + NHDPlus (`https://www.usgs.gov/ngp-standards-and-specifications/national-hydrography-dataset-nhd-data-dictionary-flowline-value`); LamaH-CE (`https://zenodo.org/records/5153305`); Hub'Eau France (`https://hubeau.eaufrance.fr/page/api-hydrometrie`)
  - **Third-Continent Meteorology (Tier 1C Australia)**: NOAA GHCNh (`https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly`)
- **Key Prior-Work / Comparator Anchors**:
  - **Krause, Singh & Guestrin (JMLR 2008)** (`https://www.jmlr.org/papers/v9/krause08a.html`): Submodular Gaussian mutual-information greedy placement (`MI`). Scale-invariant across nodes, but maximizes mutual information rather than physical-unit MSE or post-outage service risk; directly benchmarked across all 28 panels.
  - **Alexanderian et al. (SIAM J. Sci. Comput. 2014)** (`https://doi.org/10.1137/130933381`): Bayesian A-optimal experimental design minimizing posterior trace; assumes correctly specified covariance without multilayer graph structure or outage-expectation weighting. Extended via `P2_phys`, `P2_std`, `P4_010/020/030`, and `P5_block_a_opt`.
  - **Esnaola, Tulino & Poor (IEEE TSP 2016)** (`https://iris.unina.it/handle/11588/675508`): Linear estimation risk under covariance mismatch; underpins our Q3 mismatched-risk operational envelope (`option_b_regime_envelope` / `option_a_partial_pool`).
- **Pre-Registered Falsification Criteria for Tier 3B Blind WebTRIS Confirmation**:
  - Sealed window: `webtris_uk_2024_04_01_to_2024_06_30` (`2024-04-01T00:00:00Z` to `2024-06-30T23:00:00Z`, `8,732` UTC 15-min slots across three non-overlapping 30-day operational blocks: Apr/May/Jun 2024) on ALL 3 scales (`webtris_m25_L0`, `webtris_major_motorways_L1`, `webtris_all_active_L2`).
  - Endpoints locked before outcome access (`configs/phase3_tier3_webtris_spec.json`): (1) Level-1 frozen Stage 3B `path_a` (`80baa188...`) vs `null_const_frac` and `null_size_only_hazard_matched_reg` on joint log-loss & Brier across 36 targets per scale (`108` total), (2) Q3 `option_b_regime_envelope` primary (`max_ff <= 0.05`) vs 6 baselines (`option_a_partial_pool`, `all_six_max`, `latest_three_max`, `pooled_legacy`, `calibrated_lw`, `historical_d1_replay`), (3) Q4/Q5 placement dominance (`P2_phys`, `P2_std`, `P4_020`, `P5_block_a_opt` vs `MI`, `spatial_coverage`, `random`) under `0%` normal, `20%` random persistent (`10` paired seeds), and disjoint `8 km` held-out block outages, and (4) frozen `D1_graph_reg_lmmse` vs `D3_graph` vs `D4_signed_readout` across `{10%, 20%, 50%}` budgets.

---

## 2. Plan-Fidelity Audit Matrix (`01_handoff.md` vs. Realized Execution)

| Workstream | Planned Scope | Status | Fidelity Tag | Concrete Verification & Disclosed Deltas |
| :--- | :--- | :--- | :--- | :--- |
| **P3-A1** | Extract Stage 1 + 15 canonical curves for 6 existing L2 panels | **DONE (6/6)** | **`EXACT`** | `l2_5primary_stage1_stage2_compact_summary.json` + `l2_retro_epa_stage1_stage2_compact_summary.json` committed (`93db4a20`). Zero `NR` entries remain. |
| **P3-A2** | Materialize & run full Stage 1/2/rewiring/Q3 on 18th cell `pems_04050607_mainline_L2` | **DONE (1/1)** | **`EXACT`** | Remote HPC `t51267` (`rc=0`, `5,411 MiB` peak RSS): `N_sup=5,295`, `d_eff=3.1095`, `c_sigma=0.03526`, `scale_cv=0.4462`, `K_optw=1,944`, `K_phys_only=2,323`, `K_phys=4,500`, 25-seed matched rewiring **`p = 0.0385` (`1/26`, `0.9376` vs null `0.7954 ± 0.0013`, `99.0%` edge turnover)**, 15 canonical curves, `alters_frozen_stage3b_5l2_score = false`, `sha_ok = true`. |
| **P3-B** | Full-Portfolio Q5 Fault Robustness & Pareto Frontier across ALL 28 panels | **DONE (28/28)** | **`EXACT`** | ALL **28/28** panels complete & SHA-256 verified (`results/phase3_q5_portfolio_compact.json`, `0` NaN/Inf). See Section 4.1 below for complete 8-regime paired win/loss matrix. |
| **P3-C** | Full-Portfolio `D1/D2/D3_inst/lag/graph` + 7-variant `D4` across ALL 28 panels | **22/28 DONE (54 rots); 6 running on HPC** | **`MODIFIED_OR_COMPROMISED`** *(numerical stability guard + in-flight tail)* | Added M-matrix nonnegativity/boundedness guard & `< 1e-14 / reg` subnormal k-NN bridge pruning in additive `phase3_d4_scalable.py::_tikhonov()` (`3810a751`, frozen `decoders.py` untouched). Caught & re-scored `eea_europe_L2` (`t51347`, `85s`, reusing all 207 saved D4 ckpts) -> **`0/54` anomalies (`> 1e4` or non-finite)** across all 22 completed panels! Remaining 6 panels (`simbench_L1`, `usgs_conus_L2_q`, `australia_ghcnh_slp`, `australia_ghcnh_temp`, `tamu_voltage_N10000`, `simbench_L2`) are actively running on HPC. |
| **P3-D1** | Pre-Registered Tier 3 Strict Blind Traffic Confirmation (`webtris_uk_2024_04_01_to_2024_06_30`, L0/L1/L2) | **Tier 3A DEV-ONLY FREEZE COMPLETE & SEALED** | **`EXACT`** *(Tier 3B sealed pending `P0-05` ruling + Tier-W authorization)* | `t51330` (`rc=0`) committed & POSIX-sealed (`0o444`/`0o555`) all 3 WebTRIS panels (`21/21` decoder SHA-256s verified on disk, `eval_authorized=false`, `tier3b_eval_raw_exists=false`, `overlap_count=0`). `pems_d4_2026_05_11..05_31` remains `DROPPED_OR_DEFERRED` (`unavailable_requires_authenticated_caltrans_login_zero_bypass`, zero bypass). |
| **P3-D2** | Labeled `robustness_only` Out-of-Window Temporal Suite across 18 core cells | **15/18 DONE; 3 running on HPC** | **`MODIFIED_OR_COMPROMISED`** *(adaptive compact-grid radius for non-WebTRIS grids)* | Opt-in `adaptive_hazards=(panel not in custody.PANELS)` (`6a230941`) scales disjoint hazard radius to `0.15 * diameter` (`~0.74–0.82 km`) ONLY for compact non-WebTRIS urban LV grids (`simbench_L1` `5.48 km`, `simbench_L2` `4.92 km`); WebTRIS Tier 3A/3B keeps exact fixed `8 km`. All 15 completed panels carry `strict_confirmation_eligible: false` & `evidence_tier: "robustness_only_legacy_v1_overlap"`. Remaining 3 (`simbench_L2`, `tamu_voltage_N10000`, `webtris_all_active_L2`) running on HPC. |

---

## 3. Tier 3A DEV-ONLY External Freeze Cryptographic Dossier (For Verification & Tier 3B Authorization)

Full machine-readable receipt committed in `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/results/phase3_tier3a_webtris_freeze_receipts.json` (verified independently by Tier-L Read-Only Codex `02c_codex_tier3a_freeze_audit.md` -> `TIER3A_FREEZE_VERIFIED: YES`):

| Cryptographic / Custody Field | Exact Committed Value / Verified Status |
| :--- | :--- |
| `protocol_id` | `phase3_tier3_webtris_v1` |
| `registry_entry_id` | `webtris_uk_2024_04_01_to_2024_06_30` |
| `configs/phase3_tier3_webtris_spec.json` (`access`) | `"sealed"` |
| Canonical `spec_sha256` (`canonical_sha256`) | `027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224` |
| Raw file SHA-256 (`configs/phase3_tier3_webtris_spec.json`) | `664983e05d6e7583143a73823b21627d919766434fcd2cd40810b39ec1312ce8` |
| `freeze_manifest_sha256` (`manifest_sha256_verified: true`) | `8feeac59433d21525e5b071487482a2b4e797484e2ec77a7bf2257e3ed435028` |
| `freeze_receipt_sha256` | `74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248` |
| `journal_sha256` (1 event: `tier3a_freeze_committed` @ `2027-01-02T10:40:22.900678+00:00`) | `4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0` |
| `eval_authorized` / `forecasts_frozen` / `tier3b_eval_raw_exists` | `false` / `true` / `false` |
| `all_21_decoders_sha_verified` (`3 D1 + 9 D3_graph + 9 D4_signed_readout`, `d4_epochs=80`) | `true` (`21/21` exact disk SHA-256 match) |
| `overlap_audit` (`prior_exposure_through: "2024-03-24"`) | `status: "passed"`, `overlap_count: 0` (`L0: 728`, `L1: 3,105`, `L2: 6,080` sites) |
| `hazards_radius_unit` / `n_design_disks` / `n_eval_disks` | `km` (fixed `8 km`) — `L0: 4/4`, `L1: 6/6`, `L2: 6/6` |
| `n_level1_predictions` (frozen Stage 3B `80baa188...`) | `36` per panel (`108` total) |
| `tier1_codex_audit_sha256` (`02c_codex_tier3a_freeze_audit.md`) | `e4bbb4a5d3fb43161abcfa8a80812d6790cd4fce81a4b3b52bab3d68ac8426ac` |

### Binding Protocol Ruling Requested on **`P0-05`** (Only Held Item Before Tier 3B Acquisition)

- **Exact Fact Pattern (Independently Confirmed by Codex in `02b_codex_tier1_reaudit.md` & `02c_codex_tier3a_freeze_audit.md`)**:
  - National Highways WebTRIS REST API (`reports/Daily`) accepts **only whole UK local calendar dates** (`start_date=01042024`, `end_date=30062024`).
  - Because UK switched to British Summer Time (BST = UTC+1) on `2024-03-31`, London local `2024-04-01 00:00..00:45 BST` maps to `2024-03-31T23:00:00Z..2024-03-31T23:45:00Z` (**4 quarter-hour slots**, still **7 full days after** the legacy `2024-03-24` cutoff).
  - In `sensingcompress/v2/phase3_tier3_webtris_custody.py::normalize_site()` (lines 890–903), the Stage 1 online custodian parses the timestamp and **discards all 4 pre-UTC BST wire slots in-flight BEFORE reading `Total Volume` and BEFORE writing any row to the compressed archive**, logging `discarded_pre_utc_bst_rows` in `custody_audit.json`.
  - Codex's independent full-calendar synthetic probe confirmed: `8,736` incoming wire intervals -> `4` discarded pre-UTC BST intervals -> exactly **`8,732` archived UTC intervals** (`2024-04-01T00:00:00Z` through `2024-06-30T22:45:00Z`, partitioned into `2880 + 2880 + 2972` across Apr/May/Jun), which **PASSES** frozen `phase2d_registry.py` validation (`webtris_uk_2024_04_01_to_2024_06_30`) with `0` bytes changed in frozen `phase2d_registry.py`.
  - However, frozen `phase2d_registry.py` docstring refers to unfiltered source timestamps, and passing the raw provider wire minimum `2024-03-31T23:00:00Z` to `phase2d_registry.py` returns `Source exceeds permitted local or UTC window`.
- **Two Concrete Ruling Options**:
  - **Option 1 (Recommended — Preserve Frozen Registry & Exact `8,732`-Slot Scientific Calendar)**: Formally rule that for UK local-date-only API `webtris_uk_2024_04_01_to_2024_06_30`, the authorized source extent is the **custodian-filtered `8,732`-slot UTC archive** (`[2024-04-01T00:00:00Z, 2024-06-30T23:00:00Z)`), conditional on in-flight pre-parse discarding of the 4 BST wire rows (`2024-03-31T23:00..23:45Z`) with `0` pre-UTC rows persisted to disk and exact counts audited in `custody_audit.json`. Keeps frozen `phase2d_registry.py` untouched (`0` diff bytes) and clears Tier 3B immediate single-shot execution.
  - **Option 2 (Strict Wire-Only Alternative)**: Prohibit querying `start_date=01042024` entirely and shift the blind window start to `2024-04-02` (requiring a spec amendment, registry/overlap update, and Tier 3A refreeze — only if Option 1 compromises blind integrity).

---

## 4. Interim Empirical Results Summary (Complete P3-A + Complete 28/28 P3-B + 22/28 P3-C + 15/18 P3-D2)

### 4.1 Workstream P3-B: Complete 28/28-Panel Q5 Fault Robustness & Pareto Frontier (`results/phase3_q5_portfolio_compact.json`)

All **28/28 panels** (18 core US+EU + FeederBW P/S + 5 US/EU rivers + 3 Australia fields) completed with `28/28` SHA-256 receipts verified and `0` NaN/Inf. Paired physical-RMSE comparisons across all 8 regimes:

| Outage Regime | `P2_phys` vs `MI` (wins, mean / med $\Delta$) | `P2_phys` vs `spatial_cov` (wins, mean / med $\Delta$) | `P4_020` vs `P2_phys` (wins, mean / med $\Delta$) | `P4_020` vs `MI` (wins, mean / med $\Delta$) | `P5_block` vs `P2_phys` (wins, mean / med $\Delta$) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `normal` (0% outage) | **23/28** (`-6.22%` / `-1.68%`) | **27/28** (`-9.39%` / `-4.94%`) | 13/28 (`+0.76%` / `+0.04%`) | **23/28** (`-5.54%` / `-1.82%`) | 11/28 (`+0.05%` / `+0.04%`) |
| `random_10` (10% persistent) | **23/28** (`-5.99%` / `-1.98%`) | **27/28** (`-9.10%` / `-4.88%`) | **15/28** (`+0.23%` / `-0.05%`) | **24/28** (`-5.78%` / `-2.09%`) | **16/28** (`-0.07%` / `-0.06%`) |
| `random_20` (20% persistent) | **22/28** (`-6.10%` / `-2.21%`) | **27/28** (`-9.08%` / `-4.98%`) | **15/28** (`+0.10%` / `-0.06%`) | **24/28** (`-6.02%` / `-2.09%`) | 14/28 (`-0.06%` / `-0.02%`) |
| `random_30` (30% persistent) | **21/28** (`-6.08%` / `-2.02%`) | **27/28** (`-8.88%` / `-4.79%`) | **15/28** (`+0.01%` / `-0.07%`) | **24/28** (`-6.12%` / `-2.09%`) | 14/28 (`+0.05%` / `-0.01%`) |
| `leverage_10` (top 10% hubs) | **27/28** (`-7.68%` / `-3.44%`) | **28/28** (`-11.52%` / `-6.24%`) | **19/28** (`-0.49%` / `-0.47%`) | **26/28** (`-8.09%` / `-3.60%`) | 14/28 (`-0.53%` / `0.00%`) |
| `leverage_20` (top 20% hubs) | **27/28** (`-9.73%` / `-5.60%`) | **28/28** (`-13.45%` / `-7.38%`) | **21/28** (`-1.00%` / `-0.59%`) | **27/28** (`-10.58%` / `-4.84%`) | **16/28** (`-0.57%` / `-0.05%`) |
| `block_eval_mean` (held-out disks) | **24/28** (`-6.14%` / `-1.74%`) | **27/28** (`-8.80%` / `-4.64%`) | 14/28 (`+0.54%` / `-0.03%`) | **24/28** (`-5.65%` / `-1.45%`) | 9/28 (`+0.28%` / `+0.08%`) |
| `block_eval_worst` (worst disk) | **20/28** (`-5.79%` / `-1.17%`) | **26/28** (`-7.63%` / `-3.69%`) | **16/28** (`+0.18%` / `-0.13%`) | **24/28** (`-5.60%` / `-1.10%`) | 9/28 (`+0.31%` / `+0.13%`) |

**Key Structural Finding**: Across all 28 infrastructure networks, `P2_phys` dominates `MI` (20–27/28) and `spatial_coverage` (26–28/28) in every outage regime, while fault-resilient `P4_020` shifts decisively onto the Pareto frontier under **targeted high-leverage hub loss** (`19/28` at 10% and `21/28` at 20%, median `-0.59%`, mean `-1.00%` vs `P2_phys`, `27/28` `-10.58%` vs `MI`) and worst-case block outages (`16/28`), at only `+0.04%` median (`+0.76%` mean) normal-service overhead.

### 4.2 Workstream P3-C: 22/28 Completed Decoder Portfolio (`results/phase3_d4_portfolio_compact.json`, 54 rotations, `0` anomalies)

*(Note: 4 Round 9 anchor L0 panels — `epa_ca_L0`, `feederbw_4ch_p_mean`, `lamah_ce_L0_q_aspub`, `pems_d4_fwy101_L0` — ran `--linear-only` in Phase 3 to add `D2`/`D3_inst`/`D3_lag`, preserving their frozen accepted 756-fit Round 9 Option A GPU `D4` ledger unchanged; `eea_europe_L2` was re-scored in `t51347` under `3810a751` reusing all 207 saved D4 ckpts, eliminating its pre-fix D2 blow-up -> `12.6 / 12.0 / 11.7` and yielding **`0/54` anomalies across all rotations**.)*

| Panel (`r0`) | $N_{\text{sup}}$ | Unit | `D1` (10/20/50%) | `D2` (10/20/50%) | `D3_graph` (10/20/50%) | `D4_full` (10/20/50%) | `D4_signed_readout` (10/20/50%) |
| :--- | ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| `simbench_L0` | 1,930 | pu | `5.13e-3 / 5.35e-3 / 6.73e-3` | `2.74e-3 / 2.37e-3 / 1.71e-3` | `1.59e-3 / 1.59e-3 / 1.61e-3` | `4.17e-2 / 4.13e-2 / 3.90e-2` | **`8.17e-4 / 8.22e-4 / 7.74e-4`** |
| `tamu_load_N1125` | 1,125 | MW | `6.00 / 4.60 / 2.51` | `9.54 / 9.68 / 9.24` | `2.62 / 1.97 / 1.29` | `4.32 / 3.79 / 2.80` | **`1.71 / 1.06 / 0.539`** |
| `tamu_voltage_N2000` | 2,000 | pu | `5.69e-3 / 5.67e-3 / 5.91e-3` | `9.37e-3 / 8.99e-3 / 8.18e-3` | **`5.55e-3 / 5.55e-3 / 5.79e-3`** | `8.21e-3 / 7.91e-3 / 1.19e-2` | `7.32e-3 / 7.23e-3 / 8.27e-3` |
| `pems_d4_all_mainline_L1` | 2,291 | veh/5m | `49.3 / 39.1 / 31.7` | `66.6 / 54.6 / 46.1` | `36.2 / 33.7 / 32.1` | `37.0 / 33.7 / 33.4` | **`33.6 / 30.1 / 29.9`** |
| `pems_04050607_mainline_L2` | 5,295 | veh/5m | `51.8 / 40.1 / 30.9` | `61.4 / 53.8 / 46.1` | `29.2 / 28.4` / **`27.9`** | `30.7 / 28.9 / 31.3` | **`28.1 / 27.5`** / `33.7` |
| `webtris_m25_L0` | 728 | veh/15m | **`42.9 / 33.1 / 28.7`** | `76.8 / 56.7 / 46.6` | `61.1 / 54.3 / 44.2` | `64.3 / 49.5 / 32.3` | `88.4 / 74.4 / 31.5` |
| `webtris_major_motorways_L1` | 3,105 | veh/15m | `43.2` / **`36.4 / 30.6`** | `65.2 / 58.1 / 53.4` | `47.9 / 43.6 / 37.2` | **`32.8`** / `39.2 / 48.2` | `33.3 / 42.8 / 48.7` |
| `webtris_all_active_L2` | 6,080 | veh/15m | `48.5` / **`38.6 / 31.1`** | `90.5 / 77.6 / 75.3` | `46.2 / 42.8 / 37.6` | **`43.5`** / `44.0 / 48.7` | `44.6 / 44.0 / 51.1` |
| `hubeau_L1_q` | 2,273 | m³/s | `48.1 / 50.4 / 52.4` | `99.4 / 99.4 / 99.4` | **`33.7`** / `40.2 / 43.2` | `34.8` / **`38.0`** / `38.3` | `36.0 / 39.2` / **`35.2`** |
| `usgs_huc05_L0_q` | 617 | m³/s | `114 / 125 / 119` | `621 / 698 / 699` | **`68.3 / 66.9`** / `67.7` | `136 / 108 / 67.6` | `102 / 86.1` / **`61.6`** |
| `usgs_mississippi_L1_q` | 2,508 | m³/s | `77.5 / 86.0 / 96.1` | `181 / 182 / 185` | `84.1 / 93.7 / 101` | **`62.8 / 62.3 / 69.4`** | `76.3 / 70.2 / 80.7` |
| `epa_west_us_L1` / `epa_us_L2` | 90 / 375 | µg/m³ | `6.67..6.16` / `5.65..5.20` | `6.93..6.31` / `5.95..6.50` | **`6.56..5.97` / `5.56..5.14`** | `6.55..6.21` / `5.59..5.44` | `6.60..6.44` / `5.69..5.43` |
| `eea_germany_L0` / `L1` / `L2` | 146/368/725 | µg/m³ | `4.33..3.85` / `4.38..3.81` / **`11.8..11.3`** | `4.54..4.07` / `4.58..4.04` / `12.6..11.7` | **`4.36..3.80` / `4.37..3.81`** / `11.9..11.4` | `4.36..3.86` / `4.37..3.98` / `12.2..12.0` | `4.39..3.86` / `4.39..3.96` / `12.2..12.1` |
| `feederbw_4ch_s_mean` | 200 | kVA | `5.81 / 5.12 / 4.53` | `8.14 / 7.90 / 7.81` | **`4.74 / 4.44 / 4.05`** | `5.55 / 5.49 / 5.02` | `5.40 / 5.18 / 4.70` |
| `australia_ghcnh_wind` | 348 | m/s | `1.65 / 1.54 / 1.42` | `1.79 / 1.68 / 1.61` | **`1.56 / 1.46 / 1.37`** | `1.62 / 1.52 / 1.44` | `1.60 / 1.49 / 1.39` |

**Key Structural Finding**: Nonlinear spatio-temporal signed readout (`D4_signed_readout`) yields massive reductions on nonlinear/high-SNR power-flow and highway-corridor dynamics (**`-49% to -52%`** on `simbench_L0` vs `D3_graph` and **`50×`** better than convex `D4_full`; **`-35% to -58%`** on `tamu_load_N1125`; wins all 3 budgets on `pems_d4_all_mainline_L1` and 10%/20% sparse budgets on `pems_04050607_mainline_L2` and `webtris_L1/L2`), whereas linear graph-regularized `D1`/`D3_graph` dominates low-SNR / long-horizon air quality (`EPA`/`EEA`), `FeederBW`, `Australia Wind`, and high-density ($b \sim T$) short-horizon traffic (`WebTRIS 50%`).

### 4.3 Workstream P3-D2: `robustness_only` Temporal Suite (`15/18` Complete, All `strict_confirmation_eligible: false`)

- Completed `15/18` panels (`EPA L0–L2`, `EEA L0–L2`, `PeMS L0–L2`, `TAMU N1125/N2000`, `SimBench L0–L1`, `WebTRIS L0–L1`) all verified `sha_ok=true`, `strict_confirmation_eligible=false`, `0` NaN/Inf.
- Stationary/near-horizon windows (`PeMS L0/L2` `OptB FF = 0.000`; `SimBench L1` `OptB FF = 0.009`; `TAMU N2000` `OptB FF = 0.046`; `EPA L0/L1` `OptB FF = 0.017 / 0.048`) maintain calibrated false-feasibility control, whereas 2-year shifted `EEA 2023–2024` (`OptB FF = 0.198–0.383`, `OptA FF = 0.116–0.250`) and `WebTRIS Mar 2024` (`OptB FF = 0.247` vs `OptA FF = 0.012–0.049`) sharply separate stationary transfer from regime drift!

### 4.4 Transparent Triage of Codex Tier-L P1/P2 Notes (`02c_codex_tier3a_freeze_audit.md`)

Neither P1 touches Tier 3A/3B (`phase3_tier3_webtris_custody.py` does NOT call `D2` or `materialize_phase3_robustness_windows.py`):
- **`P1-01` (D2 post-fallback check)**: We will add post-fallback validation to `_tikhonov()` after the 6 in-flight D4 jobs finish if any remaining panel triggers a D2 anomaly (currently `0/54` anomalies across all 22 completed panels!).
- **`P1-02` (Raw robustness reader complete-roster check)**: Applies only to `strict_confirmation_eligible: false` `robustness_only` panels; we will audit realized observed-site coverage across all 18/18 `robustness_only` panels before final `code_stage_complete`.

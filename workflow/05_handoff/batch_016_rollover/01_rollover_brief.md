# Context-Carryover Rollover Brief — `sensing-compressibility` (Rounds 1–16)

> **Rollover Reason**: The prior canonical `sensing-compressibility-code-gpt` thread (`https://chatgpt.com/c/6b2a209d-203c-83ee-9fcf-c29c440df41d`, Rounds 1–15) stalled twice after clicking Send (`No response started within 90s` even after fresh tab reload) after 15 consecutive heavyweight Pro turns. Per `research-relay-workflow` §3 / §5, the old thread is archived under `previous_threads`, and this self-contained carryover brief restores complete verbatim project provenance, settled immutable commitments, and the exact Round 16 Tier 2A verification request.

---

## 1. Repository, Pinned Commits & Reusable Code Inventory

- **Repository & Active Branch**: `https://github.com/zhengliang311/sensing-compressibility.git` | Branch: `main`
- **Pinned Scientific & Execution Commit (Immutable Through Tier 2A Freeze & Tier 2B Eval)**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (tree `fb98738e37b98941a7dddc12c5b03bfe2d7236ac`; modifies strictly 8 whitelisted Round 15/16 files vs `8a5ee384`, with **0 diff bytes** in all protected historical baselines).
- **Receipts & Rollover Archive Commit**: `HEAD` on `origin main` (adds ONLY compact Round 16 receipts/audits under `workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/`, `workflow/05_handoff/batch_016_rollover/01_rollover_brief.md`, and `workflow/ROADMAP.md`; **0 diff bytes** in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, `tests/`, and `batch_001`–`batch_015` vs `5d82fe94`).
- **Core Reusable Code & Contract Inventory (`sensingcompress/v2/`, `scripts/v2/`, `configs/`, `docs/`, `tests/`)**:
  - `configs/phase2d_exposure_registry.json` (`cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977`, immutable from Round 12) & `sensingcompress/v2/phase2d_registry.py` — positive date-specific exposure registry across 15 confirmation/robustness entries.
  - `sensingcompress/v2/phase2d_adapter.py` (`80c9343b`, blob `21026b2790010fc5e914cf48ba677c23fb31437d`, immutable) — prediction-only frozen Stage 3B transfer adapter (`STAGE3B_FREEZE_SHA256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`, `STAGE3B_ARCHIVE_SHA256 = 26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2`, `0.0` max abs error across 1,800 pairs).
  - `configs/phase2d_tier2_hydrology_spec.json` (`76ce96a8e1fd190cbb8244fe0e11a1cd62778e528c4eac98a5fce8a2061690d1`, `access: "sealed"`) & `docs/phase2d_tier2_hydrology_preregistration_v1.md` (`e84d1a098d10554566c79336d9b5d84a3ace412e2d6f3c8c7b07e4dc89445f3a`, pure LF).
  - `sensingcompress/v2/phase2d_tier2_hydrology_{spec,custody,harness,runner}.py`, `scripts/v2/verify_phase2d_tier2_hydrology.py`, `scripts/v2/run_phase2d_tier2_hydrology_runner.py`, and `tests/test_v2_phase2d_tier2_hydrology.py` (`149/149` passing on non-root Linux Python 3.10.14 with `0 skipped`).

---

## 2. Original Vision, Core Thesis & Prior-Work Contrasts

- **Genesis & Original Conception Docs**: `imported_history_and_designs/original_designs_and_logs/感知可压缩性研究立项书.md`, `执行方案_v1.md`, `docs/sensing_compressibility_research_plan_20261213.md`, `docs/sensing_v3_bandwidth_identifiability_20261213.md`, `imported_history_and_designs/INDEX.md` (2,017 historical turns + 17 phase logs).
- **Target Venue & Core Scientific Spine (*Nature Communications*, Method + Mechanism)**:
  > *"Spatial structure can order reconstruction difficulty while leaving both the required monitoring density and short-horizon service reliability substantially miscalibrated."*
  > Disentangles four quantities that diverge in real infrastructure networks: **(1) signal compressibility**, **(2) sensor observability**, **(3) reconstruction accuracy**, and **(4) prospective decision risk under realistic availability and failure processes**.
- **Prior-Work / Baseline Anchors**:
  - **Krause, Singh & Guestrin (JMLR 2008)** (`https://www.jmlr.org/papers/v9/krause08a.html`): Submodular Gaussian mutual-information greedy placement (`MI`). Scale-invariant across nodes, but maximizes mutual information between selected and remaining candidate sites rather than physical-unit MSE or target-weighted/fault-resilient service risk; implemented as `mi_greedy`.
  - **Alexanderian et al. (SIAM J. Sci. Comput. 2014)** (`https://doi.org/10.1137/130933381`): A-optimal Bayesian experimental design minimizing posterior covariance trace. Assumes correctly specified noise/covariance without multilayer graph structure, missing-data mask adaptation, or prospective covariance-mismatch risk calibration; extended via `P2_phys`, `P2_std`, `P4`, and `P5_block_a_opt`.
  - **Esnaola, Tulino & Poor (IEEE TSP 2016)** (`https://iris.unina.it/handle/11588/675508`): Linear estimation risk under covariance mismatch. Provides the analytical basis for our Q3 mismatched-risk decomposition $R_M(B_A) = R_M(B_M) + \|Q^{1/2}(B_A - B_M)(H_S M H_S^\top)^{1/2}\|_F^2$, extended operationally to incomplete masks, nonnegativity clipping, and prospective abstention/escalation decisions (`option_b_regime_envelope`).
  - **Legacy v1 Pipeline (`ba1be7db`)**: Supra-Laplacian $1 - 1/L$ layer-division floor (`F-01`), unstandardized bandwidth (`F-02`), unweighted pivoted QR (`F-03`), unbounded `log1p/expm1` LMMSE (`F-04`), and rank-saturated 3-family V3 ridge (`F-05`); archived strictly as falsified baselines alongside `F-06` (SLEPc/micro-dispatch), `F-07` (causal interpretation of lag-0/lag-1 river reconstruction), and `F-08` (5-bin distance-constrained and global-proposal tree rewiring).

---

## 3. External Data Sources (Verbatim URLs & Counts)

- **Tier 2 Hydrology (Active Phase 2D Confirmation Domain — Currently STRICTLY SEALED for 2023–2024 / 2016–2017)**:
  - **US USGS NWIS Daily Discharge (`00060/00003`) + NHDPlus Directed Routing**: `https://api.waterdata.usgs.gov/` and `https://www.usgs.gov/ngp-standards-and-specifications/national-hydrography-dataset-nhd-data-dictionary-flowline-value` — `usgs_conus_L2_q` (PRIMARY, `N=7,780` gauges, `6,653` contracted DAG edges, 18 HUC-2 regions; DEV `2018–2021`, EVAL `2023–2024`), plus nested sensitivities `usgs_mississippi_L1_q` (`N=2,508`) and `usgs_huc05_L0_q` (`N=617`).
  - **France Hub'Eau Hydrométrie (`QmnJ`)**: `https://hubeau.eaufrance.fr/page/api-hydrometrie` — `hubeau_L1_q` (PRIMARY, `N=2,273` gauges, unrouted; DEV `2012–2014`, EVAL `2023–2024`, 8-year lead gap).
  - **EU LamaH-CE (Zenodo 5153305)**: `https://zenodo.org/records/5153305` — `lamah_ce_L0_q` (CONDITIONAL SECONDARY, `N=874` gauges, contracted `NEXTDOWNID` DAG, `degimpact` strictly excluded; DEV `2011–2014`, EVAL `2016–2017`).
- **Completed Immutable Historical Domains**:
  - **Australia E1 (NOAA GHCNh v1.1.0)**: `https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly` (`348` common stations across `2018–2021` train / `2022–2024` blind eval, Round 13–14 ACCEPTED).
  - **DEV / Stage 3A–3C Multi-Domain Corpus**: Caltrans PeMS (`https://pems.dot.ca.gov/`), UK National Highways WebTRIS (`https://webtris.nationalhighways.co.uk/`), US EPA AQS (`https://aqs.epa.gov/aqsweb/documents/data_api.html`), TAMU ACTIVSg (`https://electricgrids.engr.tamu.edu/activsg-time-series-data/`), SimBench (`https://simbench.de/`), FeederBW (`https://github.com/KIT-IAI/FeederBW`).

---

## 4. Settled Immutable Milestones (Rounds 1–15) & Pre-Committed Stopping Rule

1. **Rounds 1–9 (Stage 3B Freeze `745e96da` & Stage 3C Fresh DEV L2 + CUDA D4 Sweep `6576dd30`, ACCEPTED)**: Registered `path_a` (`80baa188...`) won `12/12` slices on both log loss (`0.763021` vs `null_const_frac` `1.9344`, `-60.6%`) and Brier (`0.0864` vs `0.3247`) across `180` L2 targets, including zero-v1/v2 `usgs_conus_L2_q` (`1.0373`).
2. **Rounds 10–14 (Australia E1 `47bedea2` Tier 1A -> 1B -> 1C Blind Eval `217f2b88` / `589d2a71`, ACCEPTED)**: Deseasonalized directional physics passed `6/6` (`4/4` outcome-dependent contrasts); Level-1 `path_a` beat nulls on wind (`0.7374` vs `1.5283`/`1.2202`) & temperature (`2.5487` vs `2.8395`/`2.7742`) while failing macro due to `sea_level_pressure` (`4.1723` vs `2.8009`/`3.1318`); G1–G4 failed strict cutoffs (G3 Option B halved FF vs replay `10.55%` vs `20.04%` and raised coverage `+9.01 pp` to `86.12%`, yet breached 5% FF by Jan 2023).
3. **Pre-Committed Stopping Rule (Frozen in Round 14)**: After a valid, custodian-verified **Tier 2 Hydrology** confirmation readout (regardless of positive, mixed, or negative sign), transition directly to **`paper-writing-relay`** — **NO post-hoc rescue escalation to Tier 3 Traffic** (`WebTRIS >= 2024-04-01` and `PeMS >= 2026-05-11` remain deferred & sealed).
4. **Round 15 Binding Tier-W Ruling (`Round15_TierW_Ruling.md`, `8a5ee384`)**:
   - `VERDICT: needs_revision` (`P0=1, P1=4, P2=1`)
   - Adopted **`OPTION_M2_PREDICTIVE_ONLY`** (`directed_spatial_prior_predictive_advantage`, `causal_propagation = "not_identified"`, all 6 comparators incl. `symmetrized` & `installed_physical_mean`, descriptive lag `<= t` & `<= t-1` with `installed_lag1_mean`), **`OPTION_R1_PER_COMPONENT_DEGREE_80PCT`** (`40*m_c` per multi-edge component, `>= 80%` over all original edges, Prüfer tree benchmark, 300 pairwise overlaps, descriptive 2-bin sensitivity), and **`LAMAH_CE_CLEARANCE: CLEARED_CONDITIONAL`** (requiring independent original-to-staged DEV projection proof on `49843743...`).
   - Authorized DEV-only **Tier 2A Joint Freeze** (`TIER2_HYDROLOGY_FREEZE_ACCESS: AUTHORIZED_AFTER_P0_P1_CLOSURE`) upon meeting all 6 objective §6 closure conditions, while keeping **`TIER2_HYDROLOGY_EVAL_ACCESS: SEALED`** until independent Tier-W verification of the completed external freeze.

---

## 5. Falsification Criteria & Current Round 16 Review Target

In **Round 16**, we closed all 6 Round 15 findings in `5d82fe94`, passed clean-commit Tier-L protocol-closure audit (`02_codex_audit_final_5d82fe94.md`: `OPEN_P0=0, OPEN_P1=0, OPEN_P2=0`), passed full non-root Linux Py3.10 qualification on `gpu2` (`t51192`: `149/149` pytest `0 skipped`, `7,780/7,780` HUC-2 crosswalk `b33fb8e8...`, `100/100` R1 >= 80% + Prüfer agreement `<= 6.3e-4` + `100/100` fresh-process matches, real DEV LamaH `49843743...` -> `ff7a41c4...` projection proof), staged isolated `0555`/`0444` freeze-only custody (`t51196`, `eval: null`, pre-flight `--role eval` denied), and completed the production DEV-only **Tier 2A Hydrology Joint Freeze** (`t51197`, `rc=0`, `no_auto_requeue=true`, `freeze_manifest_sha256 = 2cb47b7c...`, `freeze_receipt_sha256 = 531da2d3...`, `freeze_journal_sha256 = 68ee1592...`, `all_frozen_parents_present: true`, `180` Level-1 predictions, `3,780` G3 actions, `100/100` bit-for-bit R1 hash match with `t51192`). Independent read-only Tier-L Codex audit (`02_codex_audit_tier2a_freeze.md`) returned `PASS_ZERO_P0_ZERO_P1` (`OPEN_P0=0, OPEN_P1=0`; cosmetic `P2-01` closed via read-only sidecar `panel_level1_freeze_sha256.json`).

**Falsification Criteria Carried Into Tier 2B (Zero Retuning)**:
- **Level-1 Scaling Transfer (72 Primary Targets: `usgs_conus_L2_q` + `hubeau_L1_q`)**: Both primary parents adequate (`>= 2/3` rotations with `>= 90%` held gauges `>= 366` valid days) AND lower equal-parent macro log loss AND `<= 1e-12` Brier difference against BOTH `null_const_frac` and `null_size_only_hazard_matched_reg`.
- **Directed Spatial Prior Predictive Advantage (`usgs_conus_L2_q`, M2 + R1)**: `topology_retention_passed` (all 25 R1 draws `>= 80%`, `Q1_topology_empirical_p <= 0.05`, `symmetrized_Q1_spatial_nontrivial > mean(R1)`) AND `predictive_advantage_passed` (`>= 1%` relative D1 NRMSE gain over all 6 comparators on one common service with `<= 1%` deterioration on the other).
- **G3 Decision Sufficiency (`option_b_regime_envelope` vs `calibrated_lw` & `historical_d1_replay`)**: `FF <= 0.05`, `FA <= 0.20`, `delete_one_origin_max_ff <= 0.05`, `>= +0.02` success coverage gain over both feasible comparators on both primary parents at `rot0`. **Honest Pre-Discovery Finding**: On `hubeau_L1_q rot0`, `option_b_regime_envelope` and `calibrated_lw` have identical 36-query effective budget vectors (`0/36` diffs -> `positive_success_gain_structurally_impossible: true`), so the conjunctive primary G3 success gate is structurally guaranteed to fail before any `2023–2024` discovery; preserved intact without retuning.

See attached `01_handoff.md`, `05_plan_fidelity_and_integrity_audit.md`, and `round16_tier2a_hydrology_freeze_receipts.zip` for full SHA-256 receipts, audits, and specific Tier-W questions.

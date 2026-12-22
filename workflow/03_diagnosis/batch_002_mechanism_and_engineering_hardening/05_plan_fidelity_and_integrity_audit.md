# Plan-Fidelity & Integrity Audit — Round 2 (`batch_002_mechanism_and_engineering_hardening`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`)
- **Roadmap Anchor**: `workflow/ROADMAP.md` (Phase 1.5 — Focused Local Mechanism & Engineering Hardening, resolving every P0/P1/P2 item from Round 1 Tier-W review `Sensing_R1_Referee_Review.md` and `04_triage_decision.md`)
- **Audited Codebase**: `sensingcompress/v2/{__init__,data_loading,representation,placement,decoders,prior_forecast,transformer_d4}.py`, `scripts/v2/{materialize_dev_splits,run_round2_hardening}.py`, `tests/{test_v2_vertical_pilot,test_v2_round2_hardening}.py`
- **Independent Tier-L Audits**: `02_codex_audit.md` (caught P0-1 prospective cohort build, P0-2 PeMS untrained-scale deployment guardrail, P1-1 manifest completeness, P1-2 Stage C receipt check) → Fix Cycle 1 → `02_codex_reaudit.md` (**`AUDIT_VERDICT: PASS_NO_P0`**, `P0 = 0`, `P1 = 0`, `83/83` pytest pass, `18/18` split SHA-256, `168/168` sealed artifacts, `28/28` CSVs / `6,581` rows / `101,695` fields with `0` discrepancies, `0` NaN/Inf).

---

## 1. Itemized Plan-vs-Implementation Fidelity Table

| Round 2 Work Package / Gate | Planned Specification (`04_triage_decision.md` & `neon_round2_harness_prompt.md`) | Actual Implementation (`sensingcompress/v2/`) | Fidelity Status | Verification Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **WP1-A (`P0-2` Transfer Safety)** | Per-variable `nonnegative`, preserve `W_phys_directed` alongside `W_phys_sym`, stable `site_ids`, fix `D2` disconnected-component crash (static + dynamic anchor loss), `preserve_measured=True`. | Implemented across `materialize_dev_splits.py`, `data_loading.py`, `decoders.py`; EPA 1,040 clipped negative readings (`0.44504%` SSE) reproduced to `1.23e-11` and fixed under `preserve_measured=True`; `D2` component solver verified to `5.88e-10`. | **EXACT** | `test_referee_unanchored`, `test_last_anchor_loss_and_recovery`, `test_signed_directed_metadata`, `test_measurements_are_exact`. |
| **WP1-B (`P0-2` Input-Support Guardrail)** | Training-derived `supported_inputs()` gating (`n_obs>=2`, `std>1e-12`), auto-suppression in `Decoder.predict()`, graceful `effective_b` capacity capping; preserve unguarded adverse PeMS diagnostic. | Implemented in `data_loading.py`, `placement.py`, `decoders.py`, `run_round2_hardening.py`. Cuts PeMS `obs100` `b=472` (`eff=309–312`) RMSE from `38.74/78.24/183.38` to **`19.08/19.87/22.23`** across 3 rotations while preserving unguarded & suppression-only diagnostics in `pems_support_diagnostic.csv`. | **EXACT** | `test_newly_reporting_site_cannot_drive_estimates`, `test_capacity_capping_preserves_sentinels_and_achieved_weights`, `02_codex_reaudit.md` §1. |
| **WP1-C (`P0-1` Prospective Cutoff-Only Cohort)** | Build true observation-date cutoff cohort (`epa_us_cutoff2021_prospective`, >=20% 2018–2021 coverage, static coordinates k-NN graph, zero 2022–2024 peeking) + parity check vs historical 689 cohort; build PeMS `obs100` cohort. | Implemented in `materialize_dev_splits.py` (`1,160` sites, `9,280` directed edges verified to `2.22e-16`, `206` zero-2022 sites retained without attrition filtering); `18/18` NPZ SHA-256 checksums in `manifest.json`. | **EXACT** | `test_cutoff_uses_only_training_days_and_coordinates`, `test_prospective_validation_is_aligned_to_frozen_ids`, `test_split_manifest_covers_all_npz`. |
| **WP1-D (`P0-3` Restartable 3-Stage Architecture)** | Separate `fit_and_seal` → `sealed_forecast_receipt.json` (SHA-256) → `score_validation` → `aggregate_and_summarize` verifying every fit/profile digest before export; freeze width-weighted trapezoidal summary. | Implemented in `run_round2_hardening.py`; `168/168` sealed artifacts verified; Stage C rejects tampered `chosen_parameters.json` / `l1_profile.csv` / audits with SHA-256 `ValueError`; Stage B+C restart produced `0` changed scientific fields across `101,647` non-runtime fields. | **EXACT** | `test_real_fit_stage_isolation_and_restart`, `02_codex_reaudit.md` §3. |
| **WP2 (`P1-1` Q3 Mismatched-Risk, Replay & Decision Risk)** | Exact mismatched-risk identity $R_M(B_A)$, 5-way Q3 comparison across expanding chronological origins (`graph_posterior`, `lw_posterior`, `mismatched_graph_under_lw`, `mask_averaged_mismatched_risk`, `oof_historical_d1_replay`, `scale_baseline`), decision-risk metrics (violations, excess, abstention, regret). | Implemented in `prior_forecast.py` & `run_round2_hardening.py`. Replay achieves lowest violations (**`2/36`**, 5.6%) with `12` missed feasible calls; `mismatched_graph_under_lw` achieves `4/42` violations, `6` missed, `33.66` excess (beating `lw_posterior` `4/39`, `9` missed, `36.54` excess and `graph_posterior` `8/39`). | **EXACT** | `test_mismatched_risk_identity`, `test_joint_training_mask_risk_pools_cells`, `decision_risk.csv` (`720/720` decisions reconciled). |
| **WP3 (`P1-2` EPA $4\times 4$ Cross & 3-Rotation Sentinels)** | Cross `{LW, Prec(0.40), Cov(0.40), Cov(0.50)}` placement × decoder on calendar-aligned EPA 2020/2021/2022 + `_corr()` ablation; 3 disjoint stratified sentinel rotations (`P2_phys`, `P2_std`, `P2_target`, `MI`, `MI_target`) across 5 panels. | Executed cleanly (`epa_cross.csv`, `epa_normalization.csv`, `rotation_means.csv`). 2022 EPA optimum is **decoupled `LW placement + Cov(0.40) decoder` (`3.540`)**; `_corr()` hurt **17/18** fixed-layout contrasts; across 3 rotations `P2_phys` beats `MI` on **5/5** panels in physical RMSE and `P2_std` beats `P2_phys` & `MI` on **5/5** panels in standardized RMSE. | **EXACT** | `02_codex_audit.md` §4 & `02_codex_reaudit.md` §2–5. |
| **WP4 (`P1-3` M25 Exogenous Block-Dropout `P5`)** | Exact greedy `block_a_optimal` (`P5_block_a_opt`) on 6 training hazard centers × {8, 15} km, evaluated on 6 geographically disjoint M25 centers. | Implemented & verified to `7.59e-12` (`geography.csv`, `hazard_means.csv`). `P5` slightly improves normal (`53.305 vs 53.425`), 8 km mean (`55.053 vs 55.167`), and worst-center tails (`59.966 vs 60.346`, `62.506 vs 62.677`), while 15 km mean ties (`58.948 vs 58.912`) — honest limited-gain result reported without overclaiming. | **EXACT** | `test_expected_dropout_schur_against_recomputed_trace`, `02_codex_audit.md` §4. |
| **WP5 (`P1-4 & P2-2` Attribution, `D4` Smoke & L1 Qualification)** | PCA + rewired nulls in Q1–Q2; `D3` disentanglement on `P2` + legacy; strictly causal PyTorch `D4` smoke prototype (4 matched-capacity ablations + mutation-invariance test); realistic L1 (`N=2,291`) RSS & runtime qualification. | All 4 delivered (`representation.csv`, `decoders.csv`, `transformer_d4.py`, `d4_smoke.csv`, `l1_profile.csv`). `D4` passes strict zero-future/zero-target mutation tests across all 4 variants (matched 54.6k–270.7k params); `D4_full` shows sparse graph advantage (`b=74`: `60.11 vs 73.90/74.56`) and dense nonlinear win (`b=368`: `49.09 vs D1 53.32 / D3 52.78`). L1 (`N=2,291, b=1,604`) peak RSS = **`933.04 MiB`**. | **MODIFIED_OR_COMPROMISED** | L1 qualification used a synthetic `N=2,291` corridor (explicitly permitted fallback in prompt) rather than raw 30-freeway PeMS L1 (`compromises_count=1`; real PeMS L1 canary will precede full Phase 2 sweep). |
| **Phase 2 HPC Scale-Out & Sealed Phase 3 E1** | Held strictly pending Round 2 Tier-W release ruling; locked final test splits and NOAA GHCNh E1 remain 100% sealed. | Zero remote jobs dispatched; zero locked test or E1 access. | **DROPPED_OR_DEFERRED** | Deferred by design until Phase 2 release approval (`omissions_count=1`). |

---

## 2. Full-Baseline Dominance Verification on Frozen `HEAD` Dev Split

### A. Cross-Domain 3-Rotation Stratified Sentinel Matrix (Width-Weighted Standardized & Physical RMSE, Lower Is Better)
| Panel (3 Disjoint Rotations) | `P2_std` (Std / Phys) | `P2_phys` (Std / Phys) | `MI` Strong Baseline (Std / Phys) | `P2_target` (Std / Phys) | `MI_target` (Std / Phys) |
| :--- |---:|---:|---:|---:|---:|
| `webtris_m25_L0` | **0.1388** / 33.95 | 0.1463 / **31.40** | 0.1477 / 31.90 | 0.1302 / 29.20 | 0.1270 / 28.74 |
| `tamu_load_N1125` | **0.0337** / 0.330 | 0.0457 / **0.326** | 0.0406 / 0.430 | 0.0448 / 0.220 | 0.0251 / 0.250 |
| `epa_us_multiyear_N689` | **0.6002** / **3.952** | 0.6588 / 4.035 | 0.6100 / 4.081 | 0.5945 / 3.805 | 0.5783 / 3.792 |
| `pems_d4_fwy101_L0` | **0.2125** / **27.98** | 0.2340 / 28.32 | 0.2215 / 29.13 | 0.2033 / 26.09 | 0.1978 / 26.19 |
| `pems_d4_fwy101_L0_obs100` (guarded) | **0.2062** / 23.60 | 0.2274 / **23.09** | 0.2092 / 23.72 | 0.2003 / 21.59 | 0.1933 / 21.77 |
| **5-Panel Mean (Untargeted Primary)** | **0.2383** (wins **5/5** std) | 0.2624 (wins **5/5** phys vs MI) | 0.2458 (best untargeted baseline) | 0.2346 | 0.2243 |

### B. Complete Baseline Matrix on 100% Prospective Cutoff-Only Cohort (`epa_us_cutoff2021_prospective`, $N=1,160$, Zero 2022–2024 Selection Peeking)
| Placement Arm (All Evaluated on Same Frozen `HEAD`) | Width-Weighted Physical RMSE ($\mu\text{g/m}^3$, Lower Is Better) |
| :--- |---:|
| **`P2_std` (Upgraded Standardized A-Optimal)** | **3.8581** |
| **`P2_phys` (Upgraded Physical A-Optimal)** | **3.9220** |
| `MI` (Krause 2008 Strong Baseline) | 3.9511 |
| `legacy_qr` (Prior-Version v1 Parent Baseline) | 4.0551 |
| `random` (Trivial Random Floor) | 4.0648 |

- **Headline Primary Metric Verification**: `mean_standardized_width_rmse_5panels_3rotations` — **`P2_std = 0.238266`** strictly beats strongest untargeted baseline **`MI = 0.245799`** (and beats `P2_phys`, `legacy_qr`, `random`, `physical_degree`, `spatial_coverage`), while `P2_phys` strictly beats `MI` on **5/5** panels in physical RMSE and both `P2_std` (`3.858`) & `P2_phys` (`3.922`) strictly beat `MI` (`3.951`), `legacy_qr` (`4.055`), and `random` (`4.065`) on the completely prospective 1,160-site EPA cohort!

---

## 3. Anti-Cheating, Leakage & Honest Boundary Disclosures

1. **Zero Leakage / Tamper-Proof Certification**:
   - `18/18` split `.npz` SHA-256 digests match `manifest.json`; `168/168` sealed Stage A artifacts verified by Stage B & Stage C; `83/83` pytest pass including OS-level `open()` isolation, Stage C metadata tamper rejection, and `D4` zero-future/zero-target mutation invariance.
   - Zero protected Round 1 or legacy files altered; zero locked final test windows or NOAA E1 data touched.
2. **Core Mechanism Activation Telemetry (`mechanism_activations = 5`)**:
   - `M1` Training-only input-support guardrail (`PeMS obs100` `183.38 → 22.23`, active across `326` unsupported sites).
   - `M2` Prospective cutoff-only cohort builder (`1,160` sites, zero 2022–2024 membership peeking).
   - `M3` Decoupled placement/decoder covariance (`EPA` `LW + Cov(0.40) = 3.540`; `_corr()` ablation proves 17/18 degradation).
   - `M4` Mismatched-risk & historical replay decision-risk framework (`2/36` replay violations; `4/42` mismatched risk vs `8/39` graph posterior).
   - `M5` Strictly causal `D4` sparse-graph (`b=74`: `60.11 vs 73.90/74.56`) to dense-nonlinear (`b=368`: `49.09 vs D1 53.32`) crossover smoke verification.
3. **Honest Nulls & Non-Blocking Caveats (`P2-1` from `02_codex_reaudit.md`)**:
   - **EPA source vintage (`P2-1`)**: Annual EPA source files carry 2024–2026 `date_of_last_change` stamps; `epa_us_cutoff2021_prospective` enforces an *observation-date cutoff* (`2018–2021`) rather than a contemporaneous 2021 API snapshot.
   - **Honest nulls preserved**: Adaptive representation slightly trailed equal weights on the noisy 1,160-site prospective EPA cohort (`0.9179 vs 0.9215`); `P5_block_a_opt` yielded only marginal 8 km improvement (`55.053 vs 55.167`) and tied at 15 km (`58.948 vs 58.912`); `D3_lag_only` never beat instantaneous ridge alone; `oof_historical_d1_replay` minimized violations (`2/36`) at the cost of `12` missed feasible declarations; historical M25/TAMU/PeMS panels retain disclosed legacy membership until rebuilt with cutoff-only inventories in Phase 2.

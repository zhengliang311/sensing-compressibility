# Round 18 — Phase 3 Master Blueprint (Route A: Complete 18+10 End-to-End Portfolio)

- **Batch**: `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan`
- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`, immutable historical scientific baseline `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`, Round 5 signed-off manuscript HEAD `8852264c9fe79f85d1198ec9b815d0fb4f83aa1b`)
- **Non-Contamination Invariant**: **ZERO bytes modified** in any historical frozen scientific file (`sensingcompress/v2/{representation,placement,decoders,prior_forecast,phase2a,phase2b,phase2c_controls,transformer_d4,scaling_protocol,exposure_ledger,phase2d_*}.py`, `configs/phase2d_*.json`, `workflow/03_diagnosis/batch_001..017/`). All Phase 3 functionality is **100% additive** (`sensingcompress/v2/phase3_*.py`, `scripts/v2/run_phase3_*.py`, `configs/phase3_*.json`, `tests/test_phase3_*.py`).

## 1. Objective & Forensic Gap Closure Matrix

Close every remaining empirical coverage gap across all **18 original US + Europe cells** (`configs/submission_systems_18scale_20260828.csv`) plus all **10 supplementary operational/confirmation panels** (**28 panels total**) without shortcuts, approximation-by-omission, or data leakage:

| Workstream | Exact Gap Addressed | Scope (Panels) | Remote Cluster Mapping (`scheduleurm`) |
| :--- | :--- | :--- | :--- |
| **P3-A1** | Eliminate `NR` entries in Table S1 & unlock full L0→L1→L2 scaling trajectories | 6 existing L2 panels (`webtris_all_active_L2`, `epa_us_L2`, `eea_europe_L2`, `tamu_voltage_N10000`, `simbench_L2`, `usgs_conus_L2_q`) | Read-only extraction from already-computed SHA-256-verified `mechanistic_*.json` + `stage3b_l2_descriptors.json` on `gpu2` |
| **P3-A2** | Complete the 18th original cell (`pems_04050607_mainline_L2`, $N \approx 5{,}295$) | Raw Caltrans PeMS D4–D7 21 dev days (`2026-04-13..05-03`) + static metadata (strictly excluding `05-04..05-10`) | Stage D5–D7 dev files to HPC -> materialize via cutoff-only `materialize_stage3a_hpc.py` (`verify_future_row_invariance`) -> full Stage 1 + Stage 2a/2b + Q3 on `node002/003/004` (tagged post-Stage-3B extension; never alters frozen 5-L2 `0.7630`) |
| **P3-B** | Full-Portfolio **Q5 Fault Robustness & Accuracy–Redundancy Pareto Frontier** | **ALL 28/28 panels** (18 original + FeederBW P/S + 5 US/EU rivers + 3 Australia fields) | Parallel CPU dispatch across `node001–006` (12 HPC panels + PeMS L2) & `gpu2` (15 non-HPC panels) |
| **P3-C** | Full-Portfolio **Stage 2-Guided State Reconstruction (`D1`, `D2`, `D3_inst/lag/graph` + GPU `D4` 7-variant ablation)** | **ALL 28/28 panels** (L0, L1, AND L2 up to $N=10{,}458$) | Exact streaming-window GPU `D4` + exact Woodbury/CG `D3` on **`node007` (3× 10.8 GB GPUs)** for HPC panels & **`gpu2` (CUDA)** for non-HPC panels |
| **P3-D1** | **Pre-Registered Tier 3 Strict Blind Confirmation** on Clean Sealed Future Traffic | `webtris_uk_2024_04_01_to_2024_06_30` across ALL 3 scales (`M25 L0`, `Major Motorways L1`, `All Active L2`, 3× 30-day operational blocks, Europe/London BST→UTC) | Strict external SHA-256 DEV freeze (`Tier 3A`) -> Codex + Web Pro verification -> single-shot Custodian crawl + Offline Scorer (`Tier 3B`) on `gpu2`. (`pems_d4_2026_05_11..05_31` documented as unavailable without Caltrans login; zero auth bypass.) |
| **P3-D2** | **Labeled `robustness_only` Out-of-Window Temporal Suite** | All `V2_SEALED_WITH_LEGACY_V1_OVERLAP` windows: `EPA 2023–2024` (L0–L2), `EEA 2023–2024` (L0–L2), `TAMU Q4 2016` (L0–L2), `SimBench Q4 2016` (L0–L2), `PeMS 2026-05-04..10` (L0–L2), `WebTRIS 2024-03-04..24` (L0–L2) | Strictly segregated from `strict_confirmation` in schemas, outputs, and manuscript tables; evaluated on `node001–006` & `gpu2` |

## 2. Exact Mathematical & Engineering Specifications

### 2.1 Workstream P3-B: `phase3_fault_robustness.py` + `run_phase3_fault_robustness.py`
- **Strict Train-Only Fit**: Load `train.npz` and `meta.npz` first; fit standardization `(mu, sd, support)`, multilayer adaptive graph Laplacian $\bar L_w$, and decoupled covariance parameters (`fit_covariance`) strictly on training data before opening `val.npz`. Preserve sentinel splits identically (`sentinel_rotations`, grouped for FeederBW).
- **Competing Placements** (at budgets `fractions = (0.05, 0.10, 0.20, 0.30, 0.50)` capped at `effective_b <= capacity`, plus `b = 0` climatology):
  1. `P2_phys`: `a_optimal(cov_std, candidates, p_fail=0.0, target_weights=target_var)`
  2. `P2_std`: `a_optimal(cov_std, candidates, p_fail=0.0, target_weights=support.astype(float))`
  3. `P4_010`: `a_optimal(cov_std, candidates, p_fail=0.10, target_weights=target_var)`
  4. `P4_020`: `a_optimal(cov_std, candidates, p_fail=0.20, target_weights=target_var)`
  5. `P4_030`: `a_optimal(cov_std, candidates, p_fail=0.30, target_weights=target_var)`
  6. `P5_block_a_opt`: `block_a_optimal(cov_std, candidates, [[]] + design_footprints, [0.5] + [0.5/len(design_footprints)]*len(design_footprints), target_weights=target_var)`
  7. `MI`: `mi_greedy(cov_std, candidates)`
  8. `spatial_coverage`: greedy maximin coverage on training distances/hops
  9. `P1_weighted_qr`: pivoted QR on energy-weighted adaptive spectral modes (plus `legacy_qr` where raw basis available)
  10. `random_5seed`: mean over 5 fixed deterministic permutations (`20261223 + s`)
- **Generalized Disjoint Block-Outage Hazards (`disjoint_panel_hazards`)**:
  - For panels with finite lat/lon coordinates (`coords is not None`): compute pairwise great-circle distances on training sites; calibrate target footprint radius `r_km` strictly from training median k-NN distance so median disk covers ~8–12% of sites (`min_sites >= 3`, capped at `<= 25%`), and construct up to 12 maximally separated centers alternating strictly into **6 design footprints** (`design[::2]`) and **6 disjoint held-out evaluation footprints** (`eval[1::2]`, verifying zero overlap in disk membership where network diameter permits, logging overlap fraction transparently when diameter is tight).
  - For non-coordinate electrical graphs (`TAMU`, `SimBench`): use exact unweighted physical graph hop distances (`shortest_path`), selecting hop radius `h_hops` strictly on training topology so median neighborhood covers ~8–12% of buses, split cleanly into alternating design vs held-out evaluation neighborhoods.
- **4 Outage Regimes Evaluated on Validation Sentinels (Identical Fixed `D1` Decoder + Physical Nonnegativity)**:
  1. `normal`: 0% outage.
  2. `random_persistent`: `p_out in (0.10, 0.20, 0.30)` × `10` deterministic paired failure seeds (`20261231 + 1009 * s + round(100 * p_out)` so each outage rate draws independent paired masks shared identically across all methods at each `(b, p_out, s)`, removing `round(p_out * b)` retained sensors per seed).
  3. `targeted_leverage`: drop top `10%` and `20%` highest-leverage retained sensors ranked strictly by **training-only** single-sensor posterior trace contribution $\Delta \mathrm{tr}(\tilde\Sigma_{V\mid S\setminus\{j\}})$ (measuring vulnerability to hub failure / adversarial loss!).
  4. `block_eval`: evaluate every held-out evaluation footprint (`6` disks/hop-neighborhoods) individually, reporting mean RMSE, worst-case footprint RMSE, mean degradation vs normal, and mean fraction of retained sensors lost.
- **Outputs**: Compact per-panel JSON + SHA-256 receipt containing both physical RMSE and equal-site standardized RMSE, normal-vs-outage Pareto points, and paired win matrices across all 28 panels.

### 2.2 Workstream P3-C: `phase3_d4_scalable.py` + `run_phase3_decoders_d4.py`
- **Zero-Approximation Scalable GPU `D4`**:
  - Build `ScalableCausalGraphTemporalTransformer` in additive `sensingcompress/v2/phase3_d4_scalable.py` that preserves the **EXACT** parameterization, initialization RNG sequence, architecture, loss, early stopping, and output semantics of frozen `transformer_d4.py`:
    1. **Sparse CSR Graph Bias & Exact $k$-Hop Mask**: When `L` is `scipy.sparse`, compute `adjacency = (-L).maximum(0)` in CSR, slice `edges = adjacency[:, S].toarray()` (`N × b`, NOT `N × N`), and compute `k_hops` reachability via exact sparse-matrix × bool-matrix iteration (`step @ mask_s`), eliminating dense `N × N` GPU/CPU allocations.
    2. **On-the-Fly Mini-Batch Trailing Window Extraction**: Keep raw `(T, b)` tensors `z_s` and `m_s` on GPU (or CPU with per-batch transfer when `T * b > 6e7`), and extract `(B, b, h+1, 3)` windows inside each mini-batch `rows` (`< 25 MB` batch window VRAM, keeping whole-model peak VRAM `< 3.0 GiB` — analytical lower bound `1.63 GiB` across 8 live float32 spatial tensors at `N=10,458, b=5,229` — well inside an 11 GB CUDA GPU!).
    3. **Mandatory Equivalence Unit Test**: Assert `max_abs_diff <= 1e-6` in forward outputs, gradients, trained weights, and validation RMSE against frozen `sensingcompress.v2.transformer_d4.fit_d4` / `score_d4` across all 7 Option A variants on synthetic dense and sparse graphs!
- **Exact Scalable `D1`, `D2`, `D3_inst`, `D3_lag`, `D3_graph`**:
  - Retain exact `D1`, `D2` (`tikhonov`), and `D3` causal ridge (`D3_inst`, `D3_lag`, `D3_graph`). Automatically select exact direct primal Cholesky when `p <= T_eff` and `min(T_eff, p) <= 12,000`, exact Woodbury dual Cholesky when `T_eff < p` and `min(T_eff, p) <= 12,000`, and exact Jacobi-preconditioned matrix-free Conjugate Gradient (`rtol=1e-8`) when `min(T_eff, p) > 12,000` (all verified `<= 7.6e-8` parity vs `decoders.py`)!
- **Coverage & Schedule**:
  - Budgets: `{0.10, 0.20, 0.50}` (same Option A canonical fractions!).
  - Variants: All 7 Option A variants (`D4_full`, `D4_signed_readout`, `D4_temporal_only`, `D4_graph_free`, `D4_topology_constrained`, `D4_spatial_only_no_history`, `D4_shuffled_graph`) + linear controls (`D1`, `D2`, `D3_inst`, `D3_lag`, `D3_graph`).
  - Rotations & Seeds: Reuse the already-verified Round 9 Option A results for the 4 L0 anchor panels (`pems_d4_fwy101_L0`, `epa_ca_L0`, `feederbw_4ch_p_mean`, `lamah_ce_L0_q_aspub`, `756` fits — adding `D2`/`D3_inst`/`D3_lag` where absent); run 3 seeds × 3 rotations on all remaining L0 panels (`6` panels), 3 seeds × 1 rotation (rot 0; or 3 rotations on fast panels) on all L1 panels (`8` panels) & L2 panels (`7` panels) + 3 Australia fields (`3` panels), verifying 1-item L2 canary timing & VRAM on `node007` first!

### 2.3 Workstream P3-D1: Pre-Registered Tier 3 Blind WebTRIS Confirmation (`2024-04-01..2024-06-30`)
- **Zero-Peeking Custody Protocol (Exact Parity with Rounds 13–17)**:
  - `configs/phase3_tier3_webtris_spec.json` (`access: "sealed"` until Tier 3A freeze is externally verified by Tier-L Codex + Tier-W `6.3 Astra Pro`).
  - **Window**: `2024-04-01T00:00:00Z` to `2024-06-30T23:00:00Z` (`8,732` 15-min UTC slots; Europe/London BST handled cleanly per `phase2d_exposure_registry.json`, rejecting nonexistent/ambiguous wall times; split into **three non-overlapping 30-day operational blocks**: Apr, May, Jun 2024).
  - **Panels**: ALL 3 WebTRIS scales (`webtris_m25_L0`, `webtris_major_motorways_L1`, `webtris_all_active_L2`) using exact frozen training site IDs, frozen graphs, frozen Stage 3B `path_a` Level-1 forecasts (`80baa188`), frozen Q3 `Option B` / `Option A` / `all_six_max` / `calibrated_lw` / `historical_replay` actions, frozen Q5 fault-resilient orders (`P2_phys`, `P4(0.20)`, `P5_block_a_opt`, `MI`), and frozen `D1`/`D3`/`D4_signed_readout` checkpoints!
  - **Gate**: Tier 3B evaluation runs ONLY AFTER external SHA-256 freeze commitment + Tier-L & Tier-W sign-off, via isolated Stage 1 online Custodian + Stage 2 offline Scorer (`no_auto_requeue=true`, `0o444`/`0o555`, 5-event `release_journal.json`).

### 2.4 Workstream P3-D2: Labeled `robustness_only` Out-of-Window Temporal Suite
- Clearly segregated directory `output/phase3_robustness_only/` and schema field `"evidence_tier": "robustness_only_legacy_v1_overlap"`, `"strict_confirmation_eligible": false`.
- Evaluates frozen training policies (Q3 operational reliability across 30-day / 7-day blocks + Q5 fault resilience + D1/D3 reconstruction) on:
  - `EPA 2023–2024` (L0/L1/L2), `EEA 2023–2024` (L0/L1/L2), `TAMU Q4 2016` (L0/L1/L2), `SimBench Q4 2016` (L0/L1/L2), `WebTRIS 2024-03-04..2024-03-24` (L0/L1/L2), `PeMS 2026-05-04..2026-05-10` (L0/L1/L2).

## 3. Execution Order & Verification Gates
1. **Immediate Data & Inventory Closure**: Finish `t51253` L2 extraction on `gpu2` + upload PeMS D5–D7 21 dev days (`2026-04-13..05-03`) to HPC + materialize `pems_04050607_mainline_L2` remotely via `scheduleurm`.
2. **Parallel Codex Implementation (Scheme A — Isolated Worktrees, `gpt-6.3-astra @ ultra`)**:
   - Worktree 1: **P3-A/B** (`phase3_fault_robustness.py` + `run_phase3_fault_robustness.py` + `extract_phase3_l2_summary.py` + `test_phase3_fault_robustness.py`).
   - Worktree 2: **P3-C** (`phase3_d4_scalable.py` + `run_phase3_decoders_d4.py` + `test_phase3_d4_scalable.py`).
   - Worktree 3: **P3-D** (`phase3_tier3_webtris_spec.json`, `phase3_tier3_webtris_custody.py`, `run_phase3_tier3_webtris.py`, `run_phase3_robustness_temporal.py`, `test_phase3_tier3_webtris.py`).
3. **Merge, Pytest & Pre-Launch Audits**: Merge all 3 worktrees cleanly (`0` diff in frozen historical baselines), run full offline `pytest`, pass **Tier-L Read-Only Codex audit (`PASS_NO_P0`)**, sync code to HPC & `gpu2`, run **1-item L0 + L2 canaries** via `scheduleurm`, and pass **Tier-W ChatGPT Web `6.3 Astra Pro` review** before Tier 3B blind unsealing!
4. **Full Remote Cluster Sweep (`scheduleurm`)**:
   - HPC `node001–006`: `PeMS L2` Stage 1+2 + Q5 fault robustness (`13` HPC panels) + `robustness_only` temporal suite (`EPA/EEA/TAMU/PeMS`).
   - HPC `node007` (`3×` 10.8 GB GPUs): Full GPU `D4` + `D1/D2/D3` sweep across all 13 HPC panels (`PeMS/EPA/EEA/TAMU L0–L2`).
   - `gpu2` (`CUDA` + `491 GB` RAM): Q5 fault robustness (`15` non-HPC panels) + GPU `D4`/`D1–D3` (`WebTRIS/SimBench/FeederBW/USGS/Hub'Eau/LamaH-CE/Australia`) + Tier 3A Freeze -> (after sign-off) Tier 3B WebTRIS `2024-04-01..06-30` blind confirmation!
5. **Milestone Sign-Off & *Nature* Paper Reconstruction**: Verify full 28×7 ledger via Tier-L Codex + Tier-W `6.3 Astra Pro` (`code_stage_complete`), then re-enter `paper-writing-relay` to craft the *Nature*-caliber manuscript and vector figures anchored strictly to Gao et al. (*Nature* 2016), De Domenico/Zhang et al. (*Nat. Commun.* 2015/2025), and Zhai/Krabbenhoft (*Nat. Commun.*/*Nat. Sustain.* 2022/2025).

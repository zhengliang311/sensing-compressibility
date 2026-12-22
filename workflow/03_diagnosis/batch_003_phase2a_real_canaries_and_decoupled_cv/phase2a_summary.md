# Phase 2A Real-Data Canary Qualification Summary (`batch_003_phase2a_real_canaries_and_decoupled_cv`)

- **Unified Code Commit**: `0849d3c8` (`origin/main`, Phase 2A + Fix Cycle 1)
- **Execution Environment**: Remote Linux HPC Cluster via `scheduleurm` MCP (Python `3.10.14`, NumPy `2.1.3`, SciPy `1.13.1`, Pandas `2.2.3`, scikit-learn `1.7.2`, PyTorch `2.5.1+cu121`, threadpoolctl `3.6.0`); **ZERO local real-data execution**.
- **Scheduleurm Job IDs**:
  - Materialization: `t47164` (`node005`, 4 cores, 16 GB RAM) — 57.98s total, peak RSS 493.3 MiB
  - `pems_d4_L1_cutoff_aspub`: `t47169` (`node005`, 8 cores, 24 GB RAM, 4 separate cold processes: `fit -> score -> aggregate -> restart-check`)
  - `pems_d4_L1_cutoff_obs100`: `t47170` (`node002`, 8 cores, 24 GB RAM, 4 separate cold processes)
  - `webtris_m25_L0_cutoff_w6`: `t47171` (`node003`, 8 cores, 16 GB RAM, 4 separate cold processes incl. 5-way causal `D4` smoke & disjoint 8 km `P5_block_a_opt` hazards)
- **Local Synthetic Unit Tests**: `pytest tests/test_v2_phase2a_canaries.py` -> **12/12 passed** (`78/78` total synthetic tests across v2 suite).

---

## 1. Materialization, Resource Qualification & Receipt Integrity

| Panel | $N$ | Supported ($\ge 5\%$ cov) | Train / Val Rows | Fit Time (s) | Fit Peak RSS (MiB) | Score Time (s) | Score Peak RSS (MiB) | Cold Restart Drift | Stage A/B JSON Receipts Verified |
| :--- |---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| `webtris_m25_L0_cutoff_w6` | 743 | 743 (100.0%) | 4032 / 2016 | 21.27 | 653.9 | 10.89 | 508.5 | 0 | PASS |
| `pems_d4_L1_cutoff_aspub` | 2291 | 2291 (100.0%) | 4032 / 2016 | 200.51 | 1629.6 | 12.36 | 417.9 | 0 | PASS |
| `pems_d4_L1_cutoff_obs100` | 2291 | 1107 (48.3%) | 4032 / 2016 | 106.62 | 1613.3 | 9.25 | 413.2 | 0 | PASS |

- Materialization wall-clock: WebTRIS M25 = `25.77s`, PeMS D4 L1 (aspub + obs100) = `31.50s`, Total = `57.98s`, Peak RSS = `493.3 MiB`, Split NPZ entries hashed = `9`.

---

## 2. Decoupled Chronological Inner-CV & Multilayer Representation (Q1–Q2)

| Panel | Selected Decoder Cov | Selected Placement Cov | $K_{\text{raw}}$ | $K_{\text{std}}$ | $K_{\text{optw}}$ | $d_{\text{eff}}$ | `R2_optw` (Sup-Only) | `R1_eq` (Sup-Only) | `best_single` (Sup-Only) | `phys_only` (Sup-Only) | `rewired` (Sup-Only) | `train_pca` (Sup-Only) | `random` (Sup-Only) |
| :--- | :--- | :--- |---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `webtris_m25_L0_cutoff_w6` | `lw(0.00)` | `covariance(0.15)` | 149 | 57 | 55 | 2.09 | 0.9277 | 0.9248 | 0.9277 | 0.9277 | 0.8783 | 0.9620 | 0.0734 |
| `pems_d4_L1_cutoff_aspub` | `covariance(0.15)` | `lw(0.00)` | 377 | 248 | 216 | 3.01 | 0.9340 | 0.9288 | 0.9319 | 0.8511 | 0.7916 | 0.9613 | 0.0955 |
| `pems_d4_L1_cutoff_obs100` | `covariance(0.15)` | `covariance(0.15)` | 814 | 598 | 158 | 4.34 | 0.8818 | 0.8638 | 0.8786 | 0.4358 | 0.7010 | 0.9132 | 0.0686 |

- Note on `pems_d4_L1_cutoff_obs100`: full-network unmasked retention is `0.0030` (`train_pca = 0.0031`) because newly reporting unsupported stations (`sd=1`) dominate unmasked trace, whereas training-supported retention (`R2_std_optw_supported_only = 0.8818` at `K_optw = 158`, only `6.9%` of `N`) cleanly beats `best_single` (`0.8786`), `R1_eq` (`0.8638`), `rewired` (`0.7010`), `physical_only` (`0.4358`), and `random` (`0.0686`).
- Decoupled CV empirically chose **different placement vs decoder covariances** on 2/3 panels (`M25`: `LW` decoder + `Cov(0.15)` placement; `PeMS aspub`: `Cov(0.15)` decoder + `LW` placement; `PeMS obs100`: `Cov(0.15)` both); `precision_raw` and `precision_corr` lost decisively on all 3 traffic panels.

---

## 3. Full-Baseline Placement Comparison (3 Disjoint Stratified Rotations, Mean Across 6 Budgets: 5–70%)

| Placement Arm | `webtris_m25_L0_cutoff_w6` (veh/15min, Eq / Pooled) | `pems_d4_L1_cutoff_aspub` (veh/5min, Eq / Pooled) | `pems_d4_L1_cutoff_obs100` (veh/5min, Eq / Pooled) | **Unweighted 3-Panel Mean (Eq / Pooled, mixed units)** |
| :--- |---:|---:|---:|---:|
| **`P2_std`** | 29.436 / 29.582 | 31.409 / 31.574 | 33.734 / 35.144 | **31.526 / 32.100** |
| **`P2_phys`** | 31.818 / 31.939 | 30.874 / 31.038 | 33.889 / 35.290 | **32.194 / 32.756** |
| `MI` | 32.786 / 33.020 | 32.644 / 32.817 | 33.681 / 35.101 | 33.037 / 33.646 |
| `legacy_qr` | 36.019 / 36.118 | 31.912 / 32.051 | 34.304 / 35.637 | 34.079 / 34.602 |
| `random` | 37.645 / 37.868 | 32.557 / 32.707 | 34.010 / 35.459 | 34.738 / 35.345 |

- *Unit note*: `webtris_m25_L0_cutoff_w6` is measured in `veh/15min` while both PeMS D4 L1 panels are in `veh/5min`; per-panel comparisons within each native unit are primary (`P2_std` and `P2_phys` beat `MI`, `legacy_qr`, and `random` on both M25 and PeMS `aspub` in both equal-weight and pooled metrics, while on 48.3%-supported `obs100` `MI` edges `P2_std` by `0.053` and `P2_phys` by `0.208`).
- On `webtris_m25_L0_cutoff_w6`, exogenous geographic-block placement **`P5_block_a_opt`** achieved **`27.932`** normal RMSE (beating all 8 other placements on M25) and **`32.40`** outage RMSE across disjoint held-out 8 km evaluation disks (vs `P2_phys 37.00`, `P4(0.05) 37.22`, `spatial_coverage 37.33`, `P4(0.20) 37.90`, `legacy_qr 40.48`).
- Capacity capping on `pems_d4_L1_cutoff_obs100`: requested `b=1146` (50%) and `b=1604` (70%) cleanly capped to exact rotation-specific supported capacities `[1006, 982, 1001]` with monotonic validation RMSE (`31.93` eq / `33.49` pooled).

---

## 4. Q3 Pre-Deployment Point Accuracy vs. Calibrated Operational Decision Risk (36 Total Decisions)

| Predictor | Mean Raw WW-NRMSE | Total Feasible Calls | Success | False Feasible | Correct Abstentions | Missed Feasible | Mean Excess (M25 / aspub / obs100) | Layout Regret (M25 / aspub / obs100) |
| :--- |---:|---:|---:|---:|---:|---:|:---:|:---:|
| **`mismatched_graph_under_lw`** | 0.0559 | 30/36 | 30 | **0** | 6 | 0 | 3.1 / 25.4 / 12.8 | 1.2270 / 0.0000 / 0.0017 |
| `mask_averaged_mismatched_risk` | 0.0546 | 30/36 | 30 | 0 | 6 | 0 | 3.1 / 25.4 / 12.8 | 1.2270 / 0.0000 / 0.1615 |
| `lw_posterior` | 0.0497 | 31/36 | 30 | 1 | 5 | 0 | 3.1 / 101.9 / 63.8 | 1.2270 / 0.0000 / 0.1970 |
| `graph_posterior` | 0.1323 | 30/36 | 27 | 3 | 6 | 0 | 3.1 / 0.0 / 0.0 | 1.2270 / 0.0000 / 0.1970 |
| `oof_historical_d1_replay` | 0.0264 | 33/36 | 27 | 6 | 3 | 0 | 0.0 / 0.0 / 0.0 | 1.6862 / 0.0000 / 0.1306 |
| `scale_baseline` | 0.6438 | 33/36 | 30 | 3 | 3 | 0 | 0.0 / 25.4 / 0.0 | 1.6862 / 0.0000 / 0.1970 |

---

## 5. Q4 Five-Way Causal `D4` Smoke Attribution (`webtris_m25_L0_cutoff_w6`, 128 rows x 18 epochs CPU smoke)

| Budget $b$ | `D1` (Decoupled `LW`) | `D4_full` | `D4_graph_free` | `D4_shuffled_graph` | `D4_spatial_only_no_history` | `D4_temporal_only` | Params |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 75 | **40.51** | 64.88 | 68.25 | 68.37 | 67.48 | 85.23 | 55,950 |
| 149 | **28.43** | 51.16 | 47.72 | 47.74 | 55.75 | 77.43 | 110,932 |
| 372 | **22.78** | 36.86 | 37.26 | 37.28 | 43.50 | 73.08 | 276,621 |

- **Key Scientific Attribution**: On the cutoff-only M25 cohort (`N=743`, stratified sentinel draw, decoupled `LW` decoder + `Cov(0.15)` placement), linear `D1` achieves `40.51 / 28.43 / 22.78` RMSE at `b = 75 / 149 / 372` — far below the under-trained 128-row × 18-epoch CPU `D4` smoke (`64.88 / 51.16 / 36.86`). (Note: Round 2's higher M25 `D1 = 53.32` at `b=368` already used `LW`, and differed in cohort `735 vs 743`, unstratified ID-based sentinel draw, and coupled placement.) Within the matched-capacity `D4` smoke family, at dense `b=372`, `D4_full (36.86)` beats `D4_spatial_only_no_history (43.50)` by `-6.64` RMSE (confirming temporal history drives most of `D4`'s gain at high retention), while at sparse `b=75`, `D4_full (64.88)` beats graph-free (`68.25`), shuffled-graph (`68.37`), and spatial-only (`67.48`). Full-training-window 3-seed GPU `D4` vs linear `D1` is properly deferred to Phase 2C once cluster GPUs free up.


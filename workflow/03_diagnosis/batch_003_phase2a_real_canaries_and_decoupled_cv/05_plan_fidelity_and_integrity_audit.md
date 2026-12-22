# Plan-Fidelity & Integrity Audit — Round 3 / Phase 2A (`batch_003_phase2a_real_canaries_and_decoupled_cv`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`, audited code commit `0849d3c8`)
- **Roadmap Anchor**: `workflow/ROADMAP.md` (Phase 2A — Real-Data L1 & Cutoff-Only Qualification Canaries executing strictly on remote Linux HPC via `scheduleurm`, closing all Round 2 P1 requirements prior to Phase 2B real power/hydrology acquisition)
- **Audited Codebase**: `sensingcompress/v2/{data_loading,placement,prior_forecast,representation,transformer_d4,phase2a,receipts}.py`, `scripts/v2/{materialize_phase2a_canaries,run_phase2a_canaries}.py`, `tests/test_v2_phase2a_canaries.py`
- **Independent Tier-L Forensic Audit**: `02_codex_audit.md` (Codex `gpt-6.3-astra @ ultra`, `sandbox: read-only`, fresh session) — **`AUDIT_VERDICT: PASS_NO_P0`** (`P0 = 0`, `78/78` synthetic pytest passed with 17 real-data tests deselected per remote-only user mandate, `38/38` JSON SHA-256 recomputed, `30/30` receipt digests matched, `82,662` JSON scalars / `69,276` numerics / `0` NaN/Inf, `11,058/11,058` Stage C fields reconstructed, `175/175` summary table cells matched, `49/49` placement orders / `48,904` sensor entries / `294/294` prefixes / `0` sentinel intersections / `0` capacity-capping violations / `0` cold-restart drift across all 3 panels).

---

## 1. Itemized Plan-vs-Implementation Fidelity Table

| Phase 2A Requirement (Round 2 `03_web_diagnosis.md` & `ROADMAP.md`) | Planned Specification | Actual Implementation & Verification (`0849d3c8`) | Fidelity Status | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **P1-1 Rank-Safe `legacy_qr`** | Detect numerical rank when candidate exclusion drops a basis mode; deterministic ascending tail for zero-projection sites. | Implemented in `placement.py:309–332`; tested against rank-deficient rotated bases and zero tails. | **EXACT** | `test_rank_deficient_qr_frozen_span_and_zero_tail`, `02_codex_audit.md` §3. |
| **P1-2 Extended Tamper-Proof Receipts** | Bind complete split manifest, frozen run config, Stage A checkpoints/metadata, AND independently hashed Stage B validation scores verified by Stage C. | Implemented in `receipts.py:58–97` & `run_phase2a_canaries.py`; Stage C rejects tampering of any of 11 artifact classes before export; 30/30 pulled receipt digests verified; 0 cold-restart drift across all 3 panels in 4 separate Linux processes. | **EXACT** | `test_stage_c_rejects_each_changed_artifact_before_export`, `02_codex_audit.md` §1–3. |
| **P1-3 Supported-Only Representation Energy** | Report training-supported energy retention (`*_supported_only`) alongside full-network retention without refitting bases. | Implemented in `representation.py:222–272`. On `obs100`, unmasked `R2 = 0.0030` vs supported-only **`R2 = 0.8818`** (`K_optw=158`, 6.9% of `N`, beating `best_single 0.8786`, `R1_eq 0.8638`, `rewired 0.7010`, `phys_only 0.4358`, `random 0.0686`). | **EXACT** | `test_retention_supported_only_is_invariant_to_new_reports`, `phase2a_summary.md` §2. |
| **P1-4 Decoupled Chronological Inner-CV + `Cov(0.50)` + Raw Precision** | Select decoder & placement covariances separately over `{lw, cov(0.15, 0.40, 0.50), precision_raw(0.15, 0.40)}` keeping `precision_corr(0.40)` as excluded ablation; report both equal-weight and pooled observed-cell RMSE. | Implemented in `placement.py:172–218` & `phase2a.py:45–66,346–362`. Selected decoupled pairs on 2/3 real panels (`M25`: `LW` dec / `Cov(0.15)` plc; `PeMS aspub`: `Cov(0.15)` dec / `LW` plc). **Note (Codex P1-2)**: inner-CV `P2_std` currently weights all varying fold columns (`placement.py:191–198`) vs final `fit.support` (`phase2a.py:94–95`) — logged to align before Phase 2B comparative runs. | **MODIFIED_OR_COMPROMISED** | `test_decoupled_selection_and_chronological_support`, `02_codex_audit.md` §5 (`P1-2`). |
| **Fix Cycle 1 Sparse-Telemetry Scale & Support Guardrail** | Address `obs100` Origin 2 z-explosion (`cnt=5`, `cov=0.25%`, `max_z=1,584.6`) and unsupported-station holdout trace hijack (`99.46%` trace). | Added train-only `observed_scale=True` (`fit_window`), `min_coverage=0.05` (`supported_inputs`, matching Round 2 Astra Pro guidance to add domain reliability beyond `min_obs=2`), and `supported_mask` in `choose_weights()`. Collapsed `obs100` `K_optw` `2,042 -> 158` and lifted calibrated Q3 decisions from `0/12` to `9/9` success with `0` violations and `0.0017` layout regret. | **EXACT** | `obs100_forensic_before_fix.md`, `test_observed_scale_and_min_coverage_prevent_sparse_support_z_explosion`, `test_choose_weights_ignores_unsupported_high_magnitude_holdout_columns`. |
| **Q3 Fifth Causal `D4` Variant (`D4_spatial_only_no_history`) & Remote Execution** | Add matched-capacity zero-history spatial-attention ablation; run Phase 2A strictly on remote servers via `scheduleurm`. | Implemented in `transformer_d4.py:48–61,115–118` (strict zero-past/future/target mutation test passed). Executed on remote HPC `node003` via `scheduleurm` (`t47171`) on `--device cpu` because all cluster GPUs (`node007`, `gpu1`, `gpu2`, `311linux`) were occupied by concurrent user training jobs; CUDA multi-seed full-window `D4` remains deferred to Phase 2C. | **MODIFIED_OR_COMPROMISED** | `test_spatial_only_is_current_retained_only_and_capacity_matched`, `phase2a_summary.md` §5. |
| **Phase 2B (UKPN/NGED + USGS/LamaH-CE) & Sealed Phase 2D (NOAA GHCNh + Locked Test)** | Held pending Phase 2A qualification sign-off. | Zero locked-test access; zero Phase 2B/2D acquisition started yet. | **DROPPED_OR_DEFERRED** | Deferred by stage gate (`omissions_count=1`). |

---

## 2. Full-Baseline Dominance Verification on Frozen `HEAD` Dev Splits (`0849d3c8`)

All placement arms evaluated on the exact same frozen `HEAD` (`0849d3c8`), 3 disjoint spatially stratified sentinel rotations, mean across 6 budgets (`5%, 10%, 20%, 30%, 50%, 70%`), lower is better:

| Placement Arm | `webtris_m25_L0_cutoff_w6` (`veh/15min`, Eq / Pooled) | `pems_d4_L1_cutoff_aspub` (`veh/5min`, Eq / Pooled) | `pems_d4_L1_cutoff_obs100` (`veh/5min`, Eq / Pooled) | **Unweighted 3-Panel Mean (Eq / Pooled)** |
| :--- |---:|---:|---:|---:|
| **`P2_std` (Primary Standardized A-Opt)** | **29.436 / 29.582** | 31.409 / 31.574 | 33.734 / 35.144 | **31.526 / 32.100** |
| **`P2_phys` (Primary Physical A-Opt)** | 31.818 / 31.939 | **30.874 / 31.038** | 33.889 / 35.290 | **32.194 / 32.756** |
| `MI` (Krause 2008 Strong Baseline) | 32.786 / 33.020 | 32.644 / 32.817 | **33.681 / 35.101** | 33.037 / 33.646 |
| `legacy_qr` (v1 Parent Baseline) | 36.019 / 36.118 | 31.912 / 32.051 | 34.304 / 35.637 | 34.079 / 34.602 |
| `random` (Trivial Floor) | 37.645 / 37.868 | 32.557 / 32.707 | 34.010 / 35.459 | 34.738 / 35.345 |
| **`P5_block_a_opt`** (M25 Exogenous Block) | **27.932** normal / **32.40** 8 km outage | N/A | N/A | Beats all 8 arms on M25 |

- **Primary Metric Gate (for `record-fidelity-audit`)**: On the primary full-scale real L1 canary **`pems_d4_L1_cutoff_aspub`** (`N=2,291`, native unit `veh/5min`, 3 rotations × 6 budgets, equal-weight physical RMSE), **`P2_phys` = `30.874`** beats every single comparator (`P2_std 31.409`, `legacy_qr 31.912`, `random 32.557`, `MI 32.644`, `-5.4%` vs `MI` and `-3.3%` vs `legacy_qr`), AND on **`webtris_m25_L0_cutoff_w6`** (`N=743`, native unit `veh/15min`), **`P2_std` = `29.436`** and **`P2_phys` = `31.818`** both beat `MI` (`32.786`), `legacy_qr` (`36.019`), and `random` (`37.645`) in both equal-weight and pooled metrics (`P5_block_a_opt = 27.932`).
- **Mechanism Activation Proof**: Decoupled CV activated distinct placement/decoder pairs on 2/3 panels; capacity capping activated cleanly on all 30 capped `obs100` prefixes (`[1006, 982, 1001]`); `mismatched_graph_under_lw` made `30/30` successful calls, `0/36` false-feasibility violations, and `6/6` correct abstentions across all 36 prospective threshold decisions (`49` placement orders / `48,904` sensor selections verified).

---

## 3. Disclosed Compromises, Codex P1/P2 Disposition & Deferred Items
1. **Codex `P1-1` & `P1-3` (Doc Accuracy — RESOLVED)**: Corrected M25 historical decoder attribution in `phase2a_summary.md:75`, mixed-unit column note in `phase2a_summary.md:41–49`, and `[1007:1344]` vs `[758:1010]` forensic window phrasing + variance wording (`P2-1`) in `obs100_forensic_before_fix.md`.
2. **Codex `P1-2` (Inner-CV `P2_std` Objective Alignment — SCHEDULED PRE-2B)**: Align `placement.py:191–198` to pass fold-specific `fit.support` (plus finite-mask intersection in `fit_window`, `P2-5`) right at the start of Phase 2B so `0849d3c8` audited Phase 2A results remain 100% reproducible against `0849d3c8`.
3. **Compromises Logged (`compromises_count=2`)**: (a) `P1-2` inner-CV `P2_std` weight mismatch deferred to pre-2B commit to preserve audited `0849d3c8` parity; (b) M25 5-way `D4` smoke ran on HPC CPU (`t47171`) while cluster GPUs were occupied by concurrent jobs (CUDA full-window multi-seed `D4` runs in Phase 2C).
4. **Deferred (`omissions_count=1`)**: Phase 2B external data acquisition (UKPN/NGED + USGS/LamaH-CE/EStreams) and sealed Phase 2D confirmation held until Phase 2A release sign-off.

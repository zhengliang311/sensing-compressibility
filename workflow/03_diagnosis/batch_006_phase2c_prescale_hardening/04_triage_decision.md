# Round 6 Triage Decision — Phase 2C Stage 2 (`batch_006_phase2c_prescale_hardening`)

- **Reviewed Commit**: `c1039520` (code build `6eefc410`, implementation commit `48ee1b08`)
- **Tier-L Verdicts**:
  - Pre-Execution Code Clearance (`08_codex_final_clearance_report.md`): **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P1_COUNT: 0`**
  - Post-Execution Results Audit & Re-Audit (`09_codex_results_audit.md` + `10_codex_results_reaudit.md`): **`AUDIT_VERDICT: PASS_NO_P0`**, `15/15` SHA-256 receipts, `46,306` finite values / `0` NaN/Inf, `288/288` Q3 CSR parity, `27/27` D4 fits, `0` locked-window leaks (final 1-digit rounding + status narrowing applied before Web send).
- **Tier-W Verdict (`6.3 Astra Pro` max, `03_web_diagnosis.md` + `web_attachments/Round6_PathA_Review.md` + `Round6_PathA_Probes.py`, reproduced locally `exit 0`)**: **`VERDICT: targeted_fixes_recommended`** (`P0 = 0`, `P1 = 5`, `P2 = 3`).

---

## 1. Accepted Evidence & Frozen Architectural Decisions (NO Repeat of Stage 2!)

1. **Preserve All 5 Round 6 Remote Qualification Runs (`t47571`, `t47572`, `t47220`, `t47573`, `t47575`)**: Accepted by both Tier-L and Tier-W with zero P0 breaches; zero repeat of Phase 2C Stage 2 warranted.
2. **Global Budget Grid Frozen (Q3.2 Ruling)**:
   $$\mathcal{B}(C) = \{0, 1, 2, 5, 10, 20, 40\} \cup \{\lfloor f C \rfloor : f \in \{0.05, 0.10, 0.20, 0.30, 0.50, 0.70\}\}$$
   with duplicate removal, **strict operational 70% ceiling enforced on ALL positive anchors too** (fixing `40 > 35` at `C = 50`), zero climatology kept strictly separate, and `floor_hit` defined as `positive_hit_index == 0` (`b = 3` optional predeclared sensitivity).
3. **Option A `D4` Lineup Frozen (Q3.1 Ruling)**:
   - Promote **`D4_signed_readout`** ($\lambda = 0.25$) as primary nonlinear challenger and retain all 6 original variants in an explicit 7-variant manifest (`D4_OPTION_A_7_NAMES`: `D4_full`, `D4_graph_free`, `D4_shuffled_graph`, `D4_temporal_only`, `D4_spatial_only_no_history`, `D4_topology_constrained`, `D4_signed_readout`) -> **`252` fits/rotation (`756` across 3 rotations)**.
   - Keep `D4_matched_random_mask` as a separately budgeted diagnostic, report constrained-only scores separately from fallback sentinels (`20/88` on LamaH), and elevate the general subtractive-mixing hypothesis (signed readout beats softmax on rectified power & nonnegative rivers even more strongly than on signed power).
   - If hardware limits cap at `216` fits/rot, `D4_shuffled_graph` is the predeclared drop via dated amendment.
4. **EPA F3 Prospective Eligibility Bound Frozen**: Of `460` historical EPA L2 IDs, `402` overlap Round 2 and `44` more lie in L1, leaving at most **`14`** outside both sets before resolving historical exposure dates -> keep EPA 2022 `DEV_EXPOSED`, keep `2023–2024` `SEALED_ELIGIBLE`, and report an **8-family development table + separately enumerated eligible prospective subset** (never advertising 8 fresh L2 blind tests).
5. **Scientific Narrative Refinements (`P2-01..P2-03`)**:
   - Report both decoder-first (`93.33%` / `99.84%` / `100.95%`) and order-averaged (`80.29%` / `92.25%` / `93.65%`) directed-river factorial contributions; retain `graph_free` Ledoit–Wolf as mandatory comparator (`62.23` best on USGS).
   - Report Q3 boundary service coverage alongside false-feasibility (`0/5` boundary declarations on FeederBW primary predictor), keeping `latest_three_max`, `all_six_max`, and USGS block-3 delete-one sensitivity transparent.
   - Scope `post_cutoff_values_read=False` strictly to protected measurement payloads (distinguishing the deliberate `1,400` developmental PeMS validation rows in the cutoff-invariance check).

---

## 2. Parallel Round 7 Execution Plan (`batch_007_phase2c_stage3a_and_r61_hardening`)

Authorized autonomously by user ("后续应该你自己推进，不用我干预了把") and staged strictly per Astra Pro's release table:

1. **GO Immediately — Stage 3A Bounded Materialization & Exposure Completion (Remote via `scheduleurm`)**:
   - Rebuild cutoff-only F1 PeMS (`L0/L1/L2` from raw `data/pems/`, full-pipeline `verify_future_row_invariance`), F2 WebTRIS (verify physical volumes vs `log1p(total_volume)`), F3 EPA (`<= 2021` train / `2022` `DEV_EXPOSED`, `2023–2024` untouched), F4 EEA (`<= 2021` train / `2022` dev, `2023–2024` untouched), F5 TAMU (selective metadata export in pandas 3.0.2; separate `MW` load vs `pu` voltage ladders), F6 SimBench (`pu` chronological splits).
   - Acquire keyless remote F7 USGS (`<= 2022-12-31`, Mississippi L1 + CONUS L2, date filters preserved across pagination) and F8 EU hydrology (`<= 2015-12-31`, **Hub'Eau `L/s -> m³/s` explicit `/ 1000.0` unit conversion** + UK EA `m³/s` + EStreams, deduplicated with canonical source-qualified IDs separate from geographic spatial-block proximity).
2. **GO Immediately — Narrow Round 6.1 Corrective Code Cycle (`P1-01..P1-05` before Stage 3B definitive scaling fit & Stage 3C L2)**:
   - **`R6.1-P1-01` (`scaling_protocol.py`)**: Replace ordinal-step-only discrete hazard with count- & interval-width-aware regularized first-hit hazard (`log(b)`, interval width, historical predictors; no algebraically redundant terms), record per-step at-risk counts + supported continuation rule (eliminating unsupported `0.0 -> 0.5` intercepts), add architecture-matched size-only hazard null, pass synthetic recovery tests for constant-count (`b=20` across heterogeneous `60..786 -> 9,000` grids), constant-fraction, and sublinear laws, freeze explicit Path B AFT primary features (distinct from `size_only`), and apply global `[0, 1, 2, 5, 10, 20, 40]` + capped `<= floor(0.70*C)` grid + `floor_hit = (positive_hit_index == 0)`.
   - **`R6.1-P1-02` (`exposure_ledger.py` + `scaling_protocol.py`)**: Split **within-parent scale extrapolation** (disjoint `alias × variable × time` evaluation keys) from **independent transfer** (`lopo`/`loprovider`/`lodomain`), enforce positive stage-specific eligibility under `strict_confirmation` (quarantining `UNREGISTERED` & `CONDITIONAL_SEALED`), prohibit mixed `MW`/`pu` under the same `ladder_id` regardless of split flag, separate canonical physical identity from geographic proximity blocks, and split prospective scaling into **`export_frozen_predictions` (L0/L1 outcomes + L2 descriptors only)** and **`score_frozen_predictions` (SHA-verified scoring only)** with hidden-label byte-invariance test.
   - **`R6.1-P1-03` (`phase2c_controls.py` + `representation.py` + `transformer_d4.py`)**: Export BOTH physical and equal-site standardized canonical service curves (including `b=0` with dimensionally matched baselines); fix spectral degenerate-eigenvalue `K95` boundary in `representation.py` to include complete tied eigenspaces (tested on 4 disconnected 400-node cycles `N = 1,600` & near-degenerate graphs `N > 1,536`); define explicit `D4_OPTION_A_7_NAMES` + constrained-only sentinel scoring.
   - **`R6.1-P1-04` (`phase2c_controls.py` / `placement.py` / `phase2a.py`)**: Propagate `sparse_graph_layers` backend cleanly through CV, final representation, MI, Q3, and controls, recording realized backend.
3. **GO Immediately After Round 6.1 Sync — Stage 3B Bounded Rehearsals & Grouped 7-Variant CUDA `D4` Canary (Remote via `scheduleurm`)**:
   - Execute representative real **L1 full-horizon rehearsal** (`t_wall`, peak RSS, missingness, rotations, concurrency, restart) using the actual scientific runner + sparse backend.
   - Execute **grouped 28-sentinel 80-epoch 7-variant CUDA + CPU paired `D4` canary** (including `D4_signed_readout` and up to 50% retention).
4. **HOLD Until Delta Review & Verified Freeze**:
   - Definitive Stage 3B L0–L1 scaling-law fit + SHA-freeze of L2 predictive distributions (`export_frozen_predictions`), followed by Stage 3C fresh L2 evaluation & Option A `D4` sweep.
   - **Phase 2D (`NOAA GHCNh E1` & locked confirmation windows)** remains **STRICTLY SEALED** until final SHA-freeze.

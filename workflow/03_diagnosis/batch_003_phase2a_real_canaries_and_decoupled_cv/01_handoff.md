# Phase 2A Milestone Handoff — Real-Data L1 & Cutoff-Only Qualification (`batch_003_phase2a_real_canaries_and_decoupled_cv`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`, audited code commit `0849d3c8`, results & audit docs commit pushed at `HEAD`)
- **Thread Continuity**: Reusing canonical thread `sensing-compressibility-code-gpt` (continuing directly from Round 2 `milestone_passed` release of Phase 2A).
- **Compute Policy**: **100% remote HPC execution via `scheduleurm` MCP** (`t47164`, `t47169`, `t47170`, `t47171`; Python 3.10.14 / NumPy 2.1.3 / SciPy 1.13.1 / PyTorch 2.5.1+cu121). Zero local real-data execution; only small JSON/SHA-256 summaries & receipts (41 files, 1.45 MB total) were pulled locally; `.pkl` checkpoints and `.npz` splits remain on HPC NFS.
- **Tier-L Read-Only Codex Forensic Audit (`02_codex_audit.md`)**: **`AUDIT_VERDICT: PASS_NO_P0`** (`P0=0`, `78/78` synthetic pytest passed, `30/30` receipt digests verified, `11,058/11,058` Stage C scientific fields reconstructed, `175/175` summary cells reconciled, `49/49` placement orders / `0` sentinel overlaps / `0` NaN/Inf / `0` cold-restart drift across all 3 panels). Doc P1s (`P1-1`, `P1-3`) and P2 wording (`P2-1`, `P2-3`) fixed before push; code P1-2 (`placement.py:191–198` inner-CV `P2_std` target-weight mask alignment) scheduled as first commit of Phase 2B.

---

## 1. Key Phase 2A Real-Data Outcomes (See `phase2a_summary.md` & `05_plan_fidelity_and_integrity_audit.md`)

1. **Real L1 Scale & Engineering Qualification (PASS)**:
   - `pems_d4_L1_cutoff_aspub` (`N=2,291`, 7,861 directed edges): Fit `200.5s` (`1,629.6 MiB`), Score `12.4s` (`417.9 MiB`), Cold Restart Drift = `0`.
   - `pems_d4_L1_cutoff_obs100` (`N=2,291`, only `1,107` / `48.3%` training-supported!): Fit `106.6s` (`1,613.3 MiB`), Score `9.3s` (`413.2 MiB`), Cold Restart Drift = `0`.
   - `webtris_m25_L0_cutoff_w6` (`N=743`, `+8` vs legacy `735`, 740 directed edges): Fit `21.3s` (`653.9 MiB`), Score `10.9s` (`508.5 MiB`), Cold Restart Drift = `0`.
2. **Real Sparse-Telemetry Discovery & Principled Train-Only Fix Cycle 1 (`obs100_forensic_before_fix.md`)**:
   - Real `obs100` exposed 4 stations with only `5/2021` (`0.25%`) observations passing `min_obs=2`, whose carry-forward-deflated `filled.std()` caused `max_z = 1,584.6` in Origin 2 (`17.79 -> 215.48`, `kappa = 7.78`, `0/12` calls), plus unsupported newly-reporting sites (`sd=1`) hijacking `choose_weights()` (`K_optw = 2,042`).
   - Adding train-only `observed_scale=True`, `min_coverage=0.05` (directly fulfilling Round 2's reliability guidance), and `supported_mask` in `choose_weights()` collapsed `K_optw` from `2,042 -> 158` (`6.9%` of `N`, `R2_supported_only = 0.8818 > best_single 0.8786 > R1_eq 0.8638 > rewired 0.7010 > phys_only 0.4358 > random 0.0686`) and restored `obs100` Q3 decisions from `0/12` to **`9/9` success, `0` false-feasible violations, `3/3` correct abstentions, and `0.0017` layout regret**!
3. **Decoupled Chronological Inner-CV & Full-Baseline Placement**:
   - Decoupled CV selected distinct placement vs decoder covariances on 2/3 panels (`M25`: `LW` dec + `Cov(0.15)` plc; `PeMS aspub`: `Cov(0.15)` dec + `LW` plc; `PeMS obs100`: `Cov(0.15)` both); `precision_raw` & `precision_corr` lost cleanly on all 3 traffic panels.
   - **`P2_phys`** won `pems_d4_L1_cutoff_aspub` across all 6 budgets (**`30.874` eq / `31.038` pooled** vs `P2_std 31.409`, `legacy_qr 31.912`, `random 32.557`, `MI 32.644`).
   - **`P2_std` (`29.436 / 29.582`)**, **`P2_phys` (`31.818 / 31.939`)**, and **`P5_block_a_opt` (`27.932` normal / `32.40` disjoint 8 km outage)** beat `MI` (`32.786 / 33.020`), `legacy_qr` (`36.019`), and `random` (`37.645`) on `webtris_m25_L0_cutoff_w6` in both equal-weight and pooled metrics.
   - Honest mechanism boundary on 48.3%-supported `obs100`: `MI` (`33.681 / 35.101`) edged `P2_std` (`33.734 / 35.144`) and `P2_phys` (`33.889 / 35.290`) by `0.05–0.21` veh/5min while all three beat `random` (`34.010`) and `legacy_qr` (`34.304`).
4. **Q3 Decision-Risk Scorecard Across All 36 Real Prospective Decisions**:
   - **`mismatched_graph_under_lw`**: **`30/30` feasible calls succeeded, `0/36` false-feasibility violations, `6/6` correct abstentions, `0` missed feasible calls**, low excess (`3.1 / 25.4 / 12.8` vs `lw_posterior 3.1 / 101.9 / 63.8`), and minimal layout regret (`1.2270 / 0.0000 / 0.0017` vs `oof_historical_d1_replay` `6` false-feasible violations and `1.6862 / 0.0000 / 0.1306` regret).
5. **Q4 Five-Way Causal `D4` Smoke Attribution (`webtris_m25_L0_cutoff_w6`)**:
   - Adding `D4_spatial_only_no_history` cleanly isolated temporal history as the dominant driver of `D4`'s gain at dense `b=372` (`D4_full 36.86` vs `D4_spatial_only_no_history 43.50`, `-6.64` RMSE), while sparse `b=75` showed both graph and temporal lift (`64.88` vs `67.48–68.37`); all 128-row smoke `D4` models still trailed linear `D1` (`40.51 / 28.43 / 22.78`), setting a clear bar for full-window 3-seed GPU `D4` in Phase 2C.

---

## 2. Specific Decisions Requested for Phase 2B Release

Please answer concisely and rigorously in **English**:
1. **Q1 (Phase 2B Release Gate)**: Do the Phase 2A real-data canaries (`t47164`–`t47171`, `0` P0, `0` restart drift, `<1.7 GB` peak RSS at real `N=2,291`) earn **GO for Phase 2B** (remote acquisition & cutoff-only qualification of **UKPN + NGED** real operational power grids kept separate, followed by **US USGS NWIS+NHDPlus** and **EU LamaH-CE / Hub'Eau / EStreams** directed hydrological river networks)?
2. **Q2 (Pre-2B Pipeline Polish)**: Beyond aligning `P1-2` (`placement.py:191–198` inner-CV `P2_std` target-weight mask to `fit.support`) and `P2-5` (`fit_window` finite-mask intersection), do you see any remaining statistical or engineering risk in our Fix Cycle 1 rule (`observed_scale=True` + `min_coverage=0.05` + supported-only `choose_weights`) when transferring to **signed power flow (MW/MVA, `nonnegative=False`)** and **heavy-tailed directed river discharge ($m^3/s$, `nonnegative=True`)**?
3. **Q3 (Phase 2B Domain-Specific Traps)**: What are the top 2–3 concrete preprocessing / provenance / evaluation pitfalls we must lock down BEFORE running **UKPN/NGED** (e.g., signed import/export convention, transformer parallel grouping, zero/constant feeders, half-hourly vs hourly) and **USGS/LamaH-CE** (e.g., tidal/regulated gauges, directed reach cycles, log-flow vs raw discharge scale heteroskedasticity across 4 orders of magnitude in drainage area)?

Please conclude with an explicit verdict tag: `VERDICT: milestone_passed` / `targeted_round4_recommended` / `fix_required`.

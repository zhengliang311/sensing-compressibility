# Round 4 / Phase 2B Handoff — Pre-2B Polish, Cross-Continent Directed Hydrology, and Real Signed LV Power Grid

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`, code commits `e636d682..62ba3eb8`, pushed with all small JSON/SHA-256 receipts under `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/`)
- **Previous Approved Milestone**: Round 3 / Phase 2A (`7f393d9c`, `milestone_passed`, `P0=0`)
- **Tier-L Read-Only Codex Audit Status**: **`AUDIT_VERDICT: PASS_NO_P0`** (`02_codex_audit.md` + Fix Cycle 1 `62ba3eb8` + re-audit `04_codex_reaudit.md`; `P0=0`, `30/30` SHA-256 receipts + `4/4` metadata manifest matches, `27,514/27,514` Stage C fields reconstructed with `0` discrepancies, `0/93,317` non-finite scalars, `3/3` zero cold-restart drift, `386/386` summary numerical cells reconciled, `122/122` synthetic tests passing with PyArrow / `117/117` + 5 PyArrow skips in base Python, `17` real-data tests deselected).
- **Compute Discipline**: 100% of real-data downloads, auditing, materialization, fitting, scoring, and restart checks executed remotely on Linux `gpu2` via `scheduleurm` (`t47194`, `t47199`, `t47204`, `t47206`, `t47208`, `t47210`). Locked test windows (`USGS 2023–2024`, `LamaH 2016–2017`, `Phase 2A`) and **NOAA GHCNh E1** remain strictly untouched (with transparent historical FeederBW provenance-audit disclosure below).

---

## 1. Concise Delta Since Round 3 (`7f393d9c`)

1. **Pre-2B Polish Closed (`e636d682`)**:
   - `P1-01` fold-specific `fit.support` alignment + finite-mask intersection + common-target placement CV (verified active across `56/56` real CV folds; decoupled placement/decoder covariances chosen on both hydrology panels).
   - `P1-02` strict physical unit invariance (`MW` vs `kW` identical placement orders).
   - `P1-03` temporal-spread support (`min_active_blocks=3`) + `max_gap_steps=36` carry-forward cap (stale-spike second moment `94.1 -> 1.832 -> 0`).
   - Expanded Q3 boundary-crossing threshold grid (`4 -> 12` ratios `0.10..1.00`), explicit `directed_routing` control, achieved-width RMSE, equal-site standardized RMSE, and grouped sentinel rotations.
2. **Cross-Continent Directed Hydrological River Networks (1,491 Eligible Gauges, 1,436 Contracted Directed Edges)**:
   - **US Ohio (`usgs_huc05_L0_q`, `N=617`)** & **EU Alpine/Central Europe (`lamah_ce_L0_q`, `N=874`)**:
     - **Q1**: 100% replicated 7-way retention ordering (`R2_std_optw` `0.9431 / 0.9369` > `best_single` > `R1_std_eq` > `physical_only` `0.7928 / 0.7901` > `directed_routing` `0.7781 / 0.7320` > `degree_rewired` `0.6728 / 0.5160` > `random` `0.4069 / 0.3143`) and sharp bandwidth collapse (`507 -> 249` US; `467 -> 275` EU).
     - **Q4**: **`P2_phys` wins `12/12` physical-unit (`m^3/s`) budgets** (`aw`: US `70.902` vs `MI 90.675`, `random 107.679`, `legacy_qr 110.072`; EU `5.853` vs `MI 8.236`, `random 8.425`, `legacy_qr 11.128`) and sweeps all 4 flow regimes (flood `>=q95`, high, mid, low), `log1p`/`asinh` back-transformed RMSE, US flagged/clean strata, and EU dam-regulation strata `l/m/s/x`; **`P2_std` wins `11/12` equal-site standardized budgets** (`0.3671` vs `MI 0.3713` US; `0.3374` vs `MI 0.3467` EU) and US area-normalized specific discharge (`1.0202` vs `MI 1.0364 mm/day`).
     - **Q3**: **`0.0000` layout regret (`12/12` oracle picks)**; on `P2_phys`, `graph_posterior` gets `0/24` false-feasible violations (`21/21` success, `3/3` correct abstention) and `mismatched_graph_under_lw` gets `1/24`, while inferior layouts (`MI`/`random`) expose `2–4` false-feasible calls under hydroclimatic regime shifts (e.g., 2013 Danube flood -> 2015 drought).
3. **Real Operational European LV Power Grid (`FeederBW`, Zenodo `17831177`, 200 Real Feeders, Paired `P` vs `S`)**:
   - **UK DSO Auth Boundary**: UKPN/NGED/SPEN/ENWL all require account API keys for half-hourly power-flow APIs (never bypassed); replaced with open CC BY 4.0 Netze BW / KIT `FeederBW` (1-min signed `P`, `Q`, `S`, voltage, pre-cutoff DER metadata `date <= 2024-06-30`, hourly DWD weather proxy under GDPR anonymization).
   - **Q1**: Single-layer weather-proxy `physical_only` (`0.8925` P / `0.8885` S) sits near 5-layer `degree_rewired` (`0.8965` / `0.8840`), whereas adaptive multilayer fusion `R2_std_optw` downweights `W_phys` (`0.10`) and lifts retention `+0.058` (`0.9508` P / `0.9465` S). Measured apparent power `S` exhibits `+67.5%` higher effective rank (`d_eff = 20.93` vs `12.50` on signed `P`).
   - **Q4**: On signed active power `feederbw_L0_p` (`nonnegative=False`), **`P2_phys` wins full-interval achieved-width RMSE (`4.9567 kW`)** over every baseline (`MI 4.9747`, `P2_std 5.0375`, `random 5.1572`, `legacy_qr 5.2139`) and **wins `6/6` budgets in reverse active-power export (`P < 0`, `10.86%` of rotation-0 cells: mean `7.3874` vs `MI 7.8961`, `random 8.4220`; sign-match `0.8832`, up to `0.9039`, `pred_min = -66.72 kW`)**. On apparent power `feederbw_L0_s` (`>=0`), `MI` edges `P2_phys` (`4.3483` vs `4.3874 kVA`).
   - **Q3**: **`0/360` pooled false-feasible violations** across all 5 model-based predictors (`0/72` each, `33/33` correct abstentions, `9/72` conservative false abstentions for non-replay and `3/72` for replay, vs `6` false-feasible violations for `scale_baseline`). `mismatched_graph_under_lw` / `lw_posterior` cut `wMAE`/`wNRMSE` **`5.70x`–`7.97x`** on `P` (`2.053 -> 0.360 / 0.258 kW`) and **`3.15x`–`3.39x`** on `S` (`1.483 -> 0.470 / 0.437 kVA`) vs `graph_posterior`, AND prospectively pick **`5/6` oracle layouts on BOTH `P` and `S`** (mean regret `0.0018 kW` / `0.0013 kVA`, `52.66x` lower than `scale_baseline`).

---

## 2. Explicit Questions for Tier-W (`6.3 Astra Pro` Max)

1. **Adjudication on FeederBW `2024-11..2025-03` Holdout Eligibility (`P0-01` Historical Disclosure)**:
   - Our historical `acquire_phase2b_feederbw.py` audit (`2c2b5d51`) computed aggregate sample fractions (`p_negative_fraction`, `p_zero_fraction`, `p_nan_fraction`) across 15/200 Parquet files spanning `2023-04..2025-03` (zero locked rows ever entered hourly aggregation, Stage A fit, placement, or Stage B scoring; code fixed in `62ba3eb8` with strict `--dev-cutoff-utc`).
   - **Question**: Should FeederBW `2024-11..2025-03` be classified strictly as **dev/validation-only** (keeping Phase 2D blind confirmation strictly on 100%-unseen US/EU hydrology, Phase 2A/2C panels, and sealed NOAA GHCNh E1), OR does zero model/parameter exposure permit single-shot Phase 2D reporting with an explicit provenance footnote?
2. **Phase 2C Targeted Mechanistic Controls & Full 8-Family Scale-Out Architecture**:
   - Please evaluate our planned Phase 2C controls to close Codex's deferred items cleanly: **(a)** matched 1-layer physical-only rewiring null (`P1-02`), **(b)** matched `|P|` rectification ablation alongside `P` and `S` on FeederBW (`P1-03`), **(c)** LamaH `qceq`/`qcol` quality-flag masking sensitivity (`P1-08`), and **(d)** deterministic USGS duplicate tie-breaker (`62ba3eb8`, `P1-01`) across L0 -> L1 (Mississippi mega-basin, ~2,000–3,000) -> L2 (CONUS) + EU LamaH/EStreams.
   - Please propose **>= 2 concrete methodological/experimental options** for the **Phase 2C Scaling-Law & Nonstationarity Calibration Suite** (specifically: how to handle hydroclimatic regime shifts where `MI`/`random` incur `2–4` false-feasible calls while keeping `P2_phys` sharp without excessive false abstentions, AND how to budget the curated 3-seed CUDA `D4` suite across the 4 domains on our remote HPC/GPU cluster).
3. **Phase 2B Release Verdict**:
   - Please issue a clear milestone verdict (**`milestone_passed`** with Phase 2C GO conditions, OR **`targeted_round5_recommended`** if any concrete Phase 2B blocker remains).

Attached/pushed documents: `phase2b_summary.md`, `05_plan_fidelity_and_integrity_audit.md`, `04_codex_reaudit.md`.

# Round 9 Handoff Brief — Stage 3C Single-Shot L2 Scoring, 756-Fit CUDA D4 Sweep & Phase 2D Release Proposal

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Stage 3B Frozen Scientific Baseline**: `745e96da` (ZERO bytes changed in `sensingcompress/` or any frozen Stage 3B scientific script)
- **Tier-L Codex `gpt-6.3-astra @ ultra` (`read-only`) Verdict (`02_codex_audit.md`)**: **`AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`** (two provenance P1s + one labeling P2 identified by Codex were immediately resolved via metadata-only receipts `stage3b_legacy_v1_historical_reconciliation.json` and `stage3c2_option_a_d4_per_fit_provenance.json` BEFORE this handoff, with zero edits to any frozen prediction, outcome, score, or denominator!)

---

## Executive Delta Summary (Since Accepted Round 8 Freeze)

1. **Pre-Access Controls Closed Before First L2 Read**:
   - `R8-P1-01` (`f8946af2`, `2026-12-25T12:40Z`): `gpu2` remote rehash `PASS 8/8` byte hashes, `4/4` canonical objects, `24/24` slice hashes, `allowlist=3929cf38...`; thin single-shot `O_EXCL` custody wrapper `scripts/v2/run_stage3c_single_shot.py` (`47/47` tests) enforced separate `primary_5l2` and `retrospective_epa_l2` releases with generation-time custody hashes (`6/6` match) and verified scored-report SHA-256 (`primary`: `25359df3...`; `retro_epa`: `ac28022c...`).
   - `R8-P1-02` (`380b1611`, `2026-12-25T13:28Z`, plus Codex `P1-01` closure): `0/4,377` v2 overlap across all v2 cohorts (`val_files_opened=0`). Legacy v1 reconciliation (`stage3b_legacy_v1_historical_reconciliation.json`) confirmed `182/219` (`83.11%`) of frozen `eea_europe_L2` sentinels appeared in legacy v1 669-station hourly EEA (`train=2018-2022; val=2023; test=2024`). Accordingly, the inaccurate "zero-legacy-history" label on `EEA + USGS` is **withdrawn**, `eea_europe_L2` and `webtris_all_active_L2` are labeled `v2_novel_with_legacy_v1_overlap`, and **`usgs_conus_L2_q` (`N=7,780`, `2,334` sentinels)** is isolated as **`strict_zero_v1_v2_novel`**.
2. **Stage 3C-1 Single-Shot Zero-Refit Fresh L2 Scoring — `12/12` Clean Sweep**:
   - **Primary 5-L2 Suite (`80baa188...`, `180/180` targets = `98` right-censored + `82` hits, `0` zero-hits)**: Registered **`path_a` achieves `0.7630` overall proper log loss** (`std 0.6175`, `phys 0.9085`, binary `0.2497`, cond. budget `1.1573`, Brier `0.0864`, hit MAE `0.8376`) vs best null `null_const_frac = 1.9344` (`-60.6%`), `null_size_only_common_size_prior = 2.1850` (`-65.1%`), and `null_size_only_hazard_matched_reg = 2.4769` (`-69.2%`), winning **`12/12` slices on BOTH proper log loss AND Brier**! (`CSP = 0.7073`, `path_b = 0.7297`.)
   - **Every Prespecified Stratum & All 5 LOPO Drops Win `12/12` on Both Metrics**: `operational_3_real` (`0.9043` vs `1.6513`), `descriptive_2_synthetic_10k` (`0.5511` vs `2.3589`), ALL 5 LOPO drops (`0.6148–0.8933` vs `1.6207–2.1081`).
   - **Strict Zero-v1/v2 Real Continental Novel Panel (`usgs_conus_L2_q` alone, `36` targets)**: `path_a = 1.0373` (`B=0.2261`, `8/12` LL / `6/12` Brier wins) and `CSP = 0.9006` (`B=0.1789`, `9/12` LL / `7/12` Brier wins) beat ALL 6 nulls (`const_frac = 1.2394 / 0.3095`, `size_csp = 2.1959 / 0.5382`, `haz_reg = 3.3682 / 0.6799`).
   - **Separate Retrospective Companion (`epa_us_L2`, `82955a21...`, `36/36` targets, `epa` excluded from training folds)**: `path_a = 0.2210` (`B=0.0849`) beats ALL 6 nulls (`12/12` LL & Brier; `-83.2%` vs `haz_reg 1.3152`, `-88.1%` vs `const_frac 1.8595`).
3. **Path II Mechanistic Stress Tests & Q3 L2 Budget Sufficiency**:
   - **Power Opposite Poles (`N ≈ 10k`)**: `tamu_voltage_N10000` (`p=0.00015`) -> `0/36` hits (`min_rel = 0.823–0.913`); `simbench_L2` (`p=0.9999, b=4.38/6.70`) -> `36/36` hits at `b = 5, 2, 2` / `2, 2, 2` / `1, 1, 1`! TAMU `std` `0.25 -> 0.50` tail dip (`0.0058 -> 7.4e-7`) audited to independent slice-wise AFT slope/sigma shift (`sigma: 0.772 -> 0.457`).
   - **Hydrology Service-Definition Divergence (`usgs_conus_L2_q`, `scale_cv=6.328`)**: Ex-ante predicted physical compressible vs equal-site standardized incompressible -> realized `3/3` phys hits at `b=350` (`0.50`) & `1/3` at `b=1,400` (`0.25`, `min_rel = 0.224–0.282`) vs `0/6` std hits (`min_rel = 0.659–1.207`). Fixed-sentinel decomposition (`0.00`–`2.22e-16` match): **top 5% training-SD mainstem gauges carry `91.7%–96.7%` of physical SSE gain** (`Q4_large_da` = `98.3–98.9%`), whereas low-SD `Q1` & singleton catchments stay at median site std RMSE `0.491–0.640`!
   - **Q3 L2 (`mask_averaged_mismatched_risk`)**: Registered **`option_b_regime_envelope` achieves `0/87` (`0.0%`) false-feasible**, `0/4` boundary FF, and `9/96` (`9.38%`) false abstention — strictly beating `option_a_partial_pool` (`0/81` FF, `15/96` FA), `latest_three_max`/`all_six_max` (`0/83` FF, `13/96` FA), and `pooled_legacy` (`5/94` = `5.32%` FF, `1/7` boundary FF)!
4. **Stage 3C-2 Option A 7-Variant CUDA `D4` Sweep (`756` Fits, `672` Novel + `84` Exact Repeats with `0.0` Diff)**:
   - Establishes a crisp nonlinear-vs-linear mechanism boundary: unselected `D4_full` wins only `1/12` natural-RMSE contrasts vs best linear, whereas **`D4_signed_readout` wins `5/12`** (**`3/3` LamaH-CE hydrology `-13.7%` at 10%**, **`2/3` PeMS traffic `-3.8%` at 20% & `-2.5%` at 50%**), while causal linear graph ridge **`D3` wins `6/6`** on EPA air quality (`3/3`) and FeederBW real LV power (`3/3`).

---

## Specific Decisions Requested From ChatGPT Web (`6.3 Astra Pro` max)

1. **Stage 3C-1 & Stage 3C-2 Acceptance Verdict**: Do you accept the immutable Stage 3C-1 scored L2 results (`25359df3...`, `ac28022c...`), Stage 3C-2 756-fit CUDA `D4` results, and our Codex `P1-01`/`P1-02`/`P2-01` closures with **`P0 = 0`** (zero refit / zero rerun)?
2. **Phase 2D Strictly Sealed Blind Confirmation Authorization (`PHASE2D_GO`)**:
   - Please review and authorize our tiered Phase 2D pre-registration plan (Section 5 of `05_plan_fidelity_and_integrity_audit.md`):
     - **Tier 1 (`E1: NOAA GHCNh`, `2018–2021 -> 2022–2024`, co-located SLP/temp vs wind speed)**: Recommend **Australia** vs **East Asia**, and confirm our exact Level-2-before-data pre-registration gates (G1–G4) and any guardrails we should lock before acquiring a single byte!
     - **Tier 2 (Zero-v1/v2 Hydrology Locked Future Windows)**: Confirm `USGS HUC-05/Mississippi/CONUS 2023–2024`, `Hub'Eau 2023–2024`, and `LamaH-CE 2016–2017` (without `degimpact`).
     - **Tier 3 (Strictly Post-v1 Traffic/Air)**: Confirm whether to include `EPA 2023` (pre-2024) and `WebTRIS >= 2024-04-01` / `PeMS >= 2026-05-04`, while keeping `EEA 2023–2024`, `EPA 2024`, `TAMU/SimBench Q4 2016`, and `FeederBW` strictly out of zero-v1 blind claims.
3. **Manuscript Framing Check (Looking Ahead to Phase 4 `paper-writing-relay`)**: Any specific caveats, statistical framing adjustments, or figure priorities needed so our dual Method + Mechanism narrative (including the service-definition compressibility boundary and linear-vs-nonlinear decoder boundary) is bulletproof for *Nature Communications* referees?

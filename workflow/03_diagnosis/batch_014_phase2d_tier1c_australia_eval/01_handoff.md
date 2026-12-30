# Round 14 Handoff — Phase 2D E1 Australia Tier 1C Single-Shot Blind Evaluation Outcomes & Next-Tier Routing

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Immutable Executed Production Revision (`gpu2` `t50273`, `t50283`, `t50297`)**: `47bedea2c0919fc038a555c153782bf8a5ce7a74` (`0` code/config/doc/test diff bytes!)
- **Round 13 Accepted Baseline**: `14d5d3a4d8c99c68617f93874e5db85bd78e8279` (`TIER1B_EXTERNAL_FREEZE_VERIFIED: YES`, `PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: AUTHORIZED`)
- **Tier-L Independent Read-Only Codex Audit (`02_codex_audit.md`)**: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 3` (all three compact-archive reporting items `P2-01/02/03` now resolved with dedicated receipts attached!), `TIER1C_CUSTODY_AND_SINGLE_SHOT: VERIFIED`, `OTHER_LOCKED_PANELS_SEALED: YES`.

---

## 1. Executive Summary

Following your Round 13 binding authorization (`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: AUTHORIZED`), we executed the **single-shot, zero-refit, zero-refreeze blind evaluation of Australia `2022–2024` (`NOAA GHCNh v1.1.0`)** on `gpu2` via `scheduleurm` with `--no-auto-requeue`, exclusive release lock `.release.lock`, custodian-separated Stage 1 (`t50283`, `rc=0`) and offline Stage 2 (`t50297`, `rc=0`, `884s`, `1,388 MB` peak RAM), strictly pinned to immutable revision `47bedea2`.

**Headline Blind Scientific Findings (All Adverse & Positive Results Preserved Unmodified)**:
1. **Directional Physics (`DIRECTIONS`)**: **Deseasonalized anomalies PASSED `6/6` (`passed = true`)** (`d_eff_std`: `6.10 < 33.44 << 116.99`; 20% NRMSE: `0.174 < 0.546 << 0.830`; `spatial_coherence_excess`: `+0.370` & `+0.448 > +0.302`). **Raw passed `5/6`** (sole reversal: raw temperature `spatial_coherence_excess` `+0.153 < +0.257` because continental diurnal/seasonal synchrony inflates the *non-spatial rewired null* to `0.706`, collapsing to `0.280` once deseasonalized!).
2. **Level-1 Zero-Refit Scaling Transfer (`108/108` scored, `adequate = true`, `passed = false`)**:
   - **`path_a` WINS `2/3` fields on log loss** against BOTH nulls:
     - **`sustained_wind_speed` (`0/36` hits, all censored)**: `path_a = 0.7374 / Brier 0.2234` vs `null_size_only_hazard_matched_reg = 1.2202 / 0.4160` (`-39.6%`) vs `null_const_frac = 1.5283 / 0.5365` (`-51.7%`; `91.7%` coverage). Sharpest prospective test at `eps=0.50`: standardized predicted `1.52%` -> realized `0/9` (nailed!), whereas physical predicted `94.50%` -> realized `0/9` (accounting for nearly all wind Brier!).
     - **`air_temperature` (`36/36` hits)**: `path_a = 2.5487` vs `2.7742` / `2.8395` (`91.7%` coverage; Brier `0.3390` vs `0.2705` / `0.1204`).
   - **`sea_level_pressure` (`36/36` hits) reverses the equal-field macro average**: Planetary-scale synoptic smoothness (`d_eff = 3.96`) achieves `eps=0.25` in just `10–15` of `313` stations (`3.2–4.8%`) and `eps=0.50` in `2–5` stations — far more compressible than any infrastructure network in Stage 3B training, yielding `path_a = 4.1723 / 0.3655` vs `null_const_frac = 2.8009 / 0.1204` (`null_size_only = 3.1318 / 0.2705`). Equal-field macro: `path_a = 2.4861 / 0.3093` vs `null_size_only = 2.3754 / 0.3190` vs `null_const_frac = 2.3896 / 0.2591` (1,000-draw bootstrap 90% CI on `path_a - null_const_frac`: `[+0.0718, +0.1677]`, consistent across `41/41` effective 5°-cell spatial deletions).
3. **G1–G4 Engineering Gates (`0/4` passed under strict preregistered thresholds, with clean mechanistic contrasts)**:
   - **G2 Placement**: `P2_std` ranks **`#1` overall** (`0.359522` < `LW_only_P2 0.360643` < `spatial_coverage 0.360755` < `MI 0.381943 [-5.9%]` < `random 0.397547 [-9.6%]` < `legacy_qr 0.402138 [-10.6%]`), but margin over strongest comparator (`LW_only_P2`) is `0.31% < 5%` (`P2_phys 0.349123` vs `LW_only_P2 0.348407`, `MI 0.365220`) — directly contrasting non-conduit isotropic meteorological fields against directed conduit networks (`-22% to -29%` vs `MI`).
   - **G3 Service Decisions** *(note: live gate after pre-discovery correction of Round 13's escalated-declaration compact-count bug — `63/63` declaration counts reconciled)*: Primary `option_b_regime_envelope` nearly halves FF vs `historical_d1_replay` (`10.55%` vs `20.04%`) & `pooled_legacy` (`19.20%`) and raises `success_coverage` `+9.0 pp` (`86.12%` vs `77.11%`, `fa = 5.19%`), tying `calibrated_lw` (`graph_weight = 0.0`); `all_six_max` reaches `7.29%` FF / `89.28%` coverage; full 3-year `shift` block achieves **`0.0% / 2.78% / 0.0%` FF (`97.2–100.0%` success)**. All 7 methods fail the `<= 5%` monthly-block FF cap across all 3 rotations (`2022–2023` already slightly `> 5%`: `5.1–7.1%` temp/pressure, compounded by a real-world **Oct–Dec 2024 feed availability collapse from `97.9%` down to `13.6%`**, driving `2024` FF to `19.5–22.0%` and `partial` Dec 16–31 FF to `88.9–97.2%`!).
   - **G4 Resilience**: Wind (`redundancy = 0.20`) yields positive gains across all 3 outage families (`+0.00274`, `+0.00284`, `+0.00215`) AND improves normal NRMSE (`-0.00262`), while pressure & temperature selected `0.0` (`mixed_gain = 0.000859 < 0.02`).
   - **G1 Representation**: Physical 8-NN beats rewired null by `+0.199/+0.329/+0.316`; only temperature earned fusion credit (`+0.000724`, `mean_gain = 0.000241 < 0.02`); PCA leads by `0.0085–0.0408`.

---

## 2. Custody Chain, Single-Shot Verification & Resolution of All Tier-L P2 Findings

- **Single-Shot 5-Transition Release Journal (`release_journal_post_tier1c.json`, independently verified by Tier-L Codex)**:
  - `0`: Train `ready` (`942f25c6...`) -> `1`: Train `completed` (`0d3701e3...`) -> `2`: Eval `ready` (`dad744dc...`, `first_outcome_access_at = 14:13:23Z`, no `score_start`) -> `3`: Eval `ready` durable `score_start` (`593b5fe1...`, `14:24:36Z`) -> `4`: Eval `completed` (`465ae5cc...`, `14:28:03Z`, `evaluation_sha256 = a98a5e5090a94209f939cd474d419728ca87e0302c3b7e295c3984a0eabc1f87`, `8,654,702` bytes locked `0o444` on `gpu2`).
  - Strictly increasing UTC timestamps from `freeze_committed_at (10:23:53Z)` -> `first_custodian_eval_access_at (12:02:19Z)` -> `attested_at (13:59:16Z)` -> `first_outcome_access_at (14:13:23Z)` -> `score_start (14:24:36Z)` -> `ended_at (14:28:03Z)` -> `grant.expires_at (2026-12-30 13:59:16Z)`.
  - Tier 1A authority (`0cc8ba8a...`) untouched; separate Tier 1C eval-only authority (`97efa9b5...`), grant (`d8b24d6c...`, all 5 Tier 1B bindings exact), attestation (`837b5c26...`), and invocation (`343c8373...`).
- **Frozen-Roster-Only Acquisition (`t50283`)**: `1,037/1,044` downloaded + `7` genuine HTTP `404` (`ASU095296-1` 2022–2024, `ASU095641-1` 2022–2024, `ASN00014508` 2024), `0` transport failures, `0` empty files, `6/6` NCEI mirror SHA-256 matches, `0` schema/format/epoch errors across `9,119,229` rows (`345/348` sites `>= 50%` eval ticks; `1,000/1,000` bootstrap draws usable).
- **All Three Tier-L Codex Compact-Archive P2 Findings Closed Without Re-Scoring**:
  1. **`P2-01` (CLOSED — `tier1c_p2_01_order_reconciliation.json`)**: Verified directly against immutable `freeze_manifest.json` on `gpu2` that ALL **`27/27`** `(variable, rotation, placement)` installation orders match BOTH Round 13's `json.dumps` digest AND Round 14's `canonical_sha256` eval-curve digest!
  2. **`P2-02` (CLOSED — `tier1a_p2_02_exact_354_vs_348_membership.json`)**: Exact training-only `2018–2021` set difference (`in_final_not_prelim = 0`, `in_prelim_not_final = 6`, `348 + 6 = 354`): **`ASI0000YBLN` (Busselton), `ASI0000YCFS` (Coffs Harbour), `ASI0000YCIN` (Curtin), `ASI0000YGLA` (Gladstone), `ASI0000YMLT` (Launceston), `ASI0000YPKU` (Kununurra)** — all 6 are ICAO airport stations (`99.4%–99.98%` temp/wind validity) whose higher-priority aviation `METAR`/`SPECI` (`FM15`/`FM16`) reports omit `sea_level_pressure` and supersede `Source_Code 401` `OTHER` rows under preregistered pre-completeness report selection (`prod_slp_valid = 0.57%–1.49%`, `YBLN 2021 = 0.65%`)!
  3. **`P2-03` (CLOSED)**: Fixed line `424` -> `419` in `t50283_t50297_scheduleurm_summary.json` and preserved full audit transparency.
- **Post-Hoc Availability Forensic Diagnostic (`tier1c_monthly_availability_diagnostic.json`, read-only from locked `evaluation.json`)**: Availability remained **`95.1%–98.7%`** for 33 consecutive months (`2022-01..2024-09`), then collapsed to **`38.6%–39.2%`** (`2024-10`) and **`13.6%–13.8%`** (`2024-11..2024-12`) when `Source_Code 401` stopped ingesting into GHCNh v1.1.0, leaving only ~46 WMO/ICAO sites (`~13.2%`).

---

## 3. Strategic Next-Step Decision Requested (Two Competing Routes)

All other locked confirmation panels remain **100% SEALED** (`OTHER_LOCKED_PANELS_SEALED: YES`). With Australia Tier 1C cleanly completed and exposing a sharp, publishable **out-of-domain non-conduit extrapolation boundary**, please advise and issue binding guidance on the best route to *Nature Communications* readiness:

- **Route A (Recommended — Execute Tier 2 Zero-v1/v2 Locked Hydrology Confirmation Next, Then Decide on Tier 3 Traffic vs Paper Handoff)**:
  - Unseal and run single-shot, zero-refit confirmation on our **brand-new zero-v1/v2 directed conduit hydrology panels** (`USGS 2023–2024` [CONUS L2 primary + HUC-05/Mississippi nested sensitivities as one parent] + `Hub'Eau France L1 2023–2024` [+ conditional `LamaH-CE 2016–2017` with `degimpact` excluded]) under the exact same Stage 3B freeze (`80baa188...`) and external custodian discipline.
  - **Scientific value**: Directly tests the sharpest contrast in our entire paper — **in-domain directed conduit networks on locked future years (US + EU rivers, zero legacy v1/v2 leakage)** vs **out-of-domain third-continent non-conduit meteorology (Australia, where physics `6/6` and wind/temp log-loss hold, while planetary-scale pressure `d_eff = 3.96` & Oct–Dec 2024 feed collapse define the exact operational failure boundaries!)**.
- **Route B (Bounded Alternative — Also Run Tier 3 Post-v1 Traffic [`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`] After Overlap Audit, OR Freeze Empirical Work & Transition Directly to Manuscript Writing `paper-writing-relay`)**:
  - Assess whether Tier 2 Hydrology alone suffices alongside Stage 3C + Australia E1 for a rock-solid *Nature Communications* package (deferring Tier 3 Traffic or keeping it as a targeted follow-up), OR whether Tier 3 Traffic is also essential before `code_stage_complete`.

Please include this exact machine-readable verdict block:
```text
VERDICT: milestone_passed | needs_revision
P0_COUNT: <int>
P1_COUNT: <int>
P2_COUNT: <int>
TIER1C_AUSTRALIA_EVAL_ACCEPTED: YES | NO
RECOMMENDED_NEXT_ROUTE: ROUTE_A_TIER2_HYDROLOGY | ROUTE_B_TIER2_AND_TIER3 | ROUTE_C_PAPER_HANDOFF
PHASE2D_TIER2_HYDROLOGY_PROTOCOL_GO: AUTHORIZED | HOLD
```

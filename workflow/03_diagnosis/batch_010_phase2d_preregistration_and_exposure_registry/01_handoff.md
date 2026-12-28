# Round 10 Tier-W Release Gate Handoff — Phase 2D Prerequisites A & B Complete (`PHASE2D_DATA_ACCESS` Authorization Request)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Stage 3B Frozen Scientific Baseline**: `745e96dacd0778739291760e41f2fd0be4f14823` (**`0` bytes changed across all 16 frozen Stage 3B files**)
- **Historical Archive Baseline (`batch_001`–`batch_009`)**: `283c62d451e82efc031418940c025693b8e2c452` (**`0` bytes changed across all 471 tracked files**)
- **Round 10 Audited Code SHA**: `ee7b984aa69cebdc07ff5e38d29a3d7c806f7c45` (**Tier-L Codex `gpt-6.3-astra @ ultra` `read-only` Final Verdict: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`, `FULL_FIX_CYCLE_CLOSURE: YES`**)
- **Current Data-Access State**: **`PHASE2D_DATA_ACCESS: SEALED`** (ZERO E1 Australia station inventories/observations and ZERO Phase 2D locked future window outcomes accessed).

---

## 1. Executive Summary of Completed Mandatory Prerequisites

Following your Round 9 Tier-W decision (`STAGE3C_ACCEPTED: YES`, `PHASE2D_GO: CONDITIONAL`), we completed BOTH mandatory prerequisites (`R10-P1-01` and `R10-P1-02`) strictly offline and remotely on `scheduleurm` (`gpu1`/`gpu2`) with zero modifications to any frozen Stage 3B scientific file or Stage 3C historical artifact, and cleared every P0, P1, and P2 caught by independent Tier-L forensic audits (`02_codex_audit.md` -> `04_codex_reaudit.md` -> `04b_codex_p1_closure.md`):

### Prerequisite A (`R10-P1-01`) — Positive Date-Specific Exposure Registry + Stage 3C Reporting Sidecar
1. **Positive Exposure Registry (`configs/phase2d_exposure_registry.json`, `sensingcompress/v2/phase2d_registry.py`)**:
   - Canonical digest: `ea1c02657514215b0dfbafa21f8d232b0d41a1d9c7ce764f5e2936d2c1b94e53` (`15` date-specific entries).
   - **EPA 2023–2024 Forensically Resolved**: Both `EPA 2023` and `EPA 2024` are definitively quarantined as **`V2_SEALED_WITH_LEGACY_V1_OVERLAP` (`robustness_only`)** based on archived legacy CSV evidence (`epa_us_multiyear_year_holdout.csv` `test_years=2023-2024`; `stage2_masked_st_transformer_epa_hourly_dim8.csv` `2018-2024 test_frac=0.30`; Round 2 689-site screening).
   - **Positive Allowlist**: Tier 1 `noaa_ghcnh_australia_e1_2022_2024` (`STRICT_BLIND_SEALED`); Tier 2 `usgs_conus_L2_q_2023_2024` primary + nested `usgs_huc05_L0_q` / `usgs_mississippi_L1_q` (single nested parent `usgs`) and `hubeau_L1_q_2023_2024` (`L/s / 1000.0`) (`SEALED_ELIGIBLE`), plus `lamah_ce_L0_q_2016_2017` (`CONDITIONAL_SEALED`, `degimpact` prohibited in all 4 stages); Tier 3 `webtris_uk_2024_04_01_to_2024_06_30` (post-`2024-03-24`, `Europe/London` BST/UTC bounds) and `pems_d4_2026_05_11_to_2026_05_31` (post-`2026-05-10`, `UTC-8`/UTC bounds) (`SEALED_AFTER_OVERLAP_AUDIT`, requiring `overlap_audit_sha256`).
   - **Quarantined / Prohibited**: All 5 legacy-overlapped windows (`EPA 2023–24`, `EEA 2023–24`, `WebTRIS 2024-03-04..24`, `PeMS 2026-05-04..10`, `TAMU/SimBench Q4 2016`) hard-blocked from strict/conditional confirmation; `EPA 2022` (`DEV_EXPOSED`) and `FeederBW` (`DEV_ONLY`) permanently prohibited.
   - **Release-Namespace Lifecycle (`phase2d_e1_australia_v1`)**: Enforces immutable attempt history, separate `train` vs `eval` processes/permissions, in-place finalization of only a trailing `ready` attempt (`P0-01` closed), byte-identical technical-only recovery, and strict temporal chronology (`score_start > predecessor.score_start`, `attested_at >= predecessor.score_start`).
2. **Stage 3C Reporting Sidecar & Auxiliary Export (`R9-P2-01..P2-04`)**:
   - `results/stage3c_reporting_sidecar.json` (`271b4bd7...`): renames `strict_zero_v1_2_real -> eea_usgs_mixed_history`, isolates `usgs_conus_L2_q`, reconciles all `180` `(15 strata × 4 models × 3 metrics)` log-loss/Brier/joint win counts, hit-weighted `0.763021 = 0.249697 + (82/180)*1.126809` vs parent-macro `1.157316`, USGS drainage-area Q4 `98.33–99.20%` & `layer_weights=[0,0,1,0,0]` (`screened_nonlinear_mi`), Q3 caveats, and `D4_signed_readout` head formula + novel paired wins.
   - `results/stage3c2_auxiliary_metadata_export.json`: exports FeederBW `origin_weather_graphs.json` SHA-256 (`b0bf2b00...`, `432,567` B) and all `72` rotation-level D1/D3 baselines + `36` aligned groups.

### Prerequisite B (`R10-P1-02`) — Prediction-Only Stage 3B Adapter & Executable E1 Australia Protocol
1. **Prediction-Only Frozen Stage 3B Adapter (`sensingcompress/v2/phase2d_adapter.py`)**:
   - All fitting entry points (`fit`, `fit_models`, `refit`) unconditionally raise `RuntimeError`; verified `0` optimizer/fitting invocations.
   - Default verification binds unconditionally to primary Stage 3B `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` (`P1-01` closed).
   - Discrete 90% central intervals use normalized probabilities + reverse cumulative right-tail survival with `1e-12` tie tolerance (`P1-02` closed on `C=380, eps=0.25 -> lower=10` and `F(5)=0.95 -> upper=5, open_tail=False`).
   - **Production Replay Receipts (`sys.addaudithook(_block_npz)`, `npz_files_opened = 0`)**:
     - **`gpu2` `t49808` (`rc=0`)**: **`max_abs_error = 0.0` (bit-exact across all `1,800` model-target pairs and all 5 fields)**, `is_production_primary_freeze = true`.
     - **`gpu1` `t49801` (cross-host)**: `max_abs_error = 1.7763568394002505e-15 <= 1e-10`.
2. **Executable E1 Australia Protocol (`configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `sensingcompress/v2/phase2d_e1_harness.py`)**:
   - Pinned specification digest: `767c5c33e8621fb1482f83b2d44898c522cc038070f14abac3ad873d76b395b4`; document digest: `036ede2cd75a7f136972695f2cf46eccc54f7c88b0e1f69a89e8d588e184ba41`.
   - **Verified Official NOAA GHCNh v1.1.0 (Updated March 10, 2026) Documentation Pins** (zero station lists or observations accessed): `ghcnh_DOCUMENTATION.pdf` (`df5694ef...`), `ghcnh-columns.pdf` (`2eb051a2...`), `ghcnh-source-list.pdf` (`4f6a18c0...`), `ghcn-countries.txt` (`dfc325c0...`).
   - Enforces **FIPS 10-4 `"AS"`** (Australia; rejects `"AU"` Austria), physically separate `by-year/<YYYY>/parquet/` (or `psv/`) extracts, closed mainland Australia + Tasmania WGS84 polygons (`fallback: null`), `0.001° + 1e-12` coordinate reconciliation (`P1-03` closed), Table 3 QC & Table 4 report-type priorities rejecting `FM13/FM14/FM18/BOGUS`, calm-wind `"C"` = `0.0 m/s`, strict prohibition of pressure/gust substitutions, 3-hourly UTC `<= 30 min` zero-carry binning (`11,688` train / `8,768` eval ticks), `< 300` deterministic infeasibility stop, Level-2 directional & design-only prior, Level-1 `108`-target transfer scoring, exact G1–G4 margins with preregistered `canonical_capacity_capped` G3 budgets enforced on BOTH final grid AND all 6 calibration origins (`P1-04` closed) + 7-method risk–coverage frontiers (`P2-01` closed), and 1,000-replicate year-stratified 30-day moving-block bootstrap + 5° spatial deletions.
   - **Cross-Platform Test Verification**: **`321/321` passed** on BOTH local Windows Python 3.13 (`32.64s`) AND remote `gpu2` Linux Python 3.10 (`t49809`, `rc=0`, `19.53s`).

---

## 2. Explicit Tier-W Decision Requested

Please audit the attached dossier, receipts zip, and pushed repository (`ee7b984a` + this handoff commit) and provide:
1. **Formal Gate Verdict on Round 10 Prerequisites A & B (`R10-P1-01`, `R10-P1-02`)**: Do you issue **`VERDICT: milestone_passed`** (`P0_COUNT: 0`, `P1_COUNT: 0`) and flip **`PHASE2D_DATA_ACCESS: AUTHORIZED`**?
2. **Tier-by-Tier Phase 2D Execution Scope & Sequencing Confirmation** (all runs strictly remote via `scheduleurm` under single release namespace `phase2d_e1_australia_v1`, with train-only SHA-freeze before touching any outcome file):
   - **Tier 1 (`STRICT_BLIND_SEALED`)**: `NOAA GHCNh v1.1.0` Australia (`by-year/2018..2021` train -> eligibility / `>= 300` gate -> Level-1 SHA-freeze -> single-shot `by-year/2022..2024` eval + G1–G4 + bootstrap/spatial sensitivity).
   - **Tier 2 (`SEALED_ELIGIBLE` / `CONDITIONAL_SEALED`, Zero v1+v2 History)**: Locked future hydrology (`USGS CONUS L2` primary + HUC-05/Mississippi nested sensitivities `2023–2024` as one parent `usgs`, `Hub'Eau L1 2023–2024` in `m3/s`, `LamaH-CE L0 2016–2017` conditional without `degimpact`).
   - **Tier 3 (`SEALED_AFTER_OVERLAP_AUDIT`)**: Strictly post-v1 traffic (`WebTRIS UK 2024-04-01..2024-06-30`; `PeMS D4 2026-05-11..2026-05-31` subject to overlap/availability audit receipt before unsealing).
   - **Optional Robustness-Only Companion**: Should we keep quarantined `V2_SEALED_WITH_LEGACY_V1_OVERLAP` future windows (`EPA 2023–2024`, `EEA 2023–2024`) strictly deferred/secondary behind Tier 1 + Tier 2 + Tier 3?
3. **Any Final Pre-Acquisition Guardrail**: Flag any concrete operational detail we should enforce in the remote `scheduleurm` Phase 2D acquisition/execution runner before launching Tier 1 (`NOAA GHCNh Australia 2018–2021` train-only first, physically isolated from `2022–2024`).

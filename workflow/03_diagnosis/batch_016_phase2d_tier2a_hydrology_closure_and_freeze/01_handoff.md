# Round 16 Handoff — Phase 2D Tier 2A Hydrology Protocol Closure, Qualification, and Completed External Joint Freeze (`phase2d_tier2_hydrology_v1`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Pinned Scientific & Execution Commit (Immutable Through Tier 2A Freeze & Tier 2B Eval)**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (tree `fb98738e37b98941a7dddc12c5b03bfe2d7236ac`; Round 16 audit/receipt commit adds ONLY compact receipts & audit markdown under `workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/` and `workflow/ROADMAP.md`, with **0 diff bytes** in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, `tests/`, and all historical `batch_001`–`batch_015`).
- **Scope Boundary & Strict Blind Discipline**: **STOPPED IMMEDIATELY AT COMPLETED EXTERNAL DEV-ONLY JOINT FREEZE.** `configs/phase2d_tier2_hydrology_spec.json` remains `access = "sealed"`. External `authority.json` strictly sets `"authorized_grants": {"freeze": "3be3a0be...", "eval": null}`. Production `--role eval` was verified denied pre-flight before journal creation. **ZERO Tier 2 (`USGS 2023–2024`, `Hub'Eau 2023–2024`, `LamaH-CE 2016–2017`) or Tier 3 (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) discovery, listing, download, mount, observation access, or scoring has occurred.**
- **Pre-Committed Stopping Rule (Immutable from Round 14)**: After a valid, custodian-verified Tier 2 Hydrology evaluation readout (regardless of positive, mixed, or negative sign), transition directly to manuscript writing (`paper-writing-relay`) — zero post-hoc rescue escalation to Tier 3 Traffic.

---

## 1. Executive Summary of Round 16 Closure & Execution

Following your binding Round 15 Tier-W ruling (`Round15_TierW_Ruling.md`: `VERDICT: needs_revision`, `OPTION_M2_PREDICTIVE_ONLY`, `OPTION_R1_PER_COMPONENT_DEGREE_80PCT`, `LAMAH_CE_CLEARANCE: CLEARED_CONDITIONAL`, `TIER2_HYDROLOGY_FREEZE_ACCESS: AUTHORIZED_AFTER_P0_P1_CLOSURE`, `TIER2_HYDROLOGY_EVAL_ACCESS: SEALED`), we completed all six objective §6 conditions, passed two independent read-only Tier-L Codex audits at exact commit `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (`OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`), and executed the production DEV-only **Tier 2A Hydrology Joint Freeze** on `gpu2` via `scheduleurm --no-auto-requeue`:

| Milestone / Gate | Job / Artifact | Verified Outcome |
| :--- | :--- | :--- |
| **Protocol & Code Closure (8 whitelisted Round 15 files)** | `5d82fe94` (`0` diff in all protected baselines) | All 6 Round 15 findings (`P0-01`, `W-P1-09`, `P1-03`, `P1-08`, `W-P1-10`, `W-P2-01`) + G3 action-vector diagnostic closed; `access: "sealed"` retained. |
| **Tier-L Protocol-Closure Audit** | `02_codex_audit_final_5d82fe94.md` | `PASS_ZERO_P0_ZERO_P1` (`OPEN_P0: 0`, `OPEN_P1: 0`, `OPEN_P2: 0`, `7/7` closure flags `CLOSED`). |
| **DEV CONUS HUC-2 Crosswalk** | `gpu1 t51187` (`rc=0`), `conus_huc2_crosswalk_dev.json` | **`7,780/7,780`** CONUS gauges mapped (`0` missing, `0` ambiguous) strictly from Batch 008 DEV `huc_{01..18}/monitoring_locations.json.gz`; `huc2_crosswalk_sha256 = b33fb8e8007f46899b07dc7482d6a2c7ef3098946d7694fc90edbb040bd1f1a3`; reconciles HUC-05 (`617`) and Mississippi (`2,508`). |
| **Final Non-Root Linux Qualification (`gpu2`, Py3.10.14)** | `gpu2 t51192` (`rc=0`, `euid=1000`, `6,814.3s`) | **`149/149` pytest (`0 skipped`)**; `check-spec`/`check-registry-bindings`/`check-lamah-clearance`/`run-synthetic-rehearsal` all `rc=0`; **R1 `25/25 >= 80%`** on all 4 real routed DEV geometries + **`100/100` fresh-process exact `adjacency_sha256` match**; real DEV LamaH `49843743...` projection verified (`18` byte-identical members, only `degimpact`/`degimpact_policy` removed, `ff7a41c4...`); synthetic freeze headroom `N=617` (`52.4s`, `284.6 MB`) & `N=2,508` (`1,427.0s`, `1,092.8 MB`); `val_npz_opened = 0`, `tier2_or_3_data_accessed = false`. |
| **External `0555`/`0444` Freeze-Only Staging** | `gpu2 t51196` (`rc=0`, `no_auto_requeue=true`) | Staged ONLY `stage3b.json` (`26388a28...`) + 5 DEV `{meta.npz, train.npz}` (redacted LamaH `ff7a41c4...`); `authority.json` has `eval: null`; pre-flight `--role eval` denial verified (`eval_role_strictly_denied_verified: true`). |
| **Production DEV-Only Tier 2A Joint Freeze** | `gpu2 t51197` (`rc=0`, `no_auto_requeue=true`, `11h 02m 07s`, peak RAM `5,232 MB`) | Single attempt `tier2a_freeze_attempt_001` (`ready -> completed`, `can_read_outcomes: false`, `all_frozen_parents_present: true`, `excluded: {}`). Committed all 5 panels (`180` Level-1 forecasts, `3,780` G3 actions, `100/100` R1 graphs, `1,522,877,367` bytes across 5 read-only `.npz` archives). |
| **Read-Only Cryptographic Verification & Extraction** | `gpu2 t51208` (`rc=0`) + `panel_level1_freeze_sha256.json` | Independently re-verified all file modes (`0555`/`0444`), SHA-256 links, `Tier2ReleaseJournal` chain, `sc._verify_freeze_digest` on all 5 panels, and `100/100` bit-for-bit R1 `adjacency_sha256` match between `t51192` and `t51197`. |
| **Tier-L Completed-Freeze Forensic Audit** | `02_codex_audit_tier2a_freeze.md` | `PASS_ZERO_P0_ZERO_P1` (`OPEN_P0: 0`, `OPEN_P1: 0`; 1 cosmetic `P2-01` missing per-panel `freeze_sha256` in compact summary header, resolved transparently via read-only sidecar `panel_level1_freeze_sha256.json` without modifying Codex-certified summaries or refreezing). |

---

## 2. Cryptographic Custody Chain & Exact Immutable Commitments

All external freeze artifacts remain read-only (`0444` files, `0555` stage directories) on `gpu2` under `/home/erzhu419/scheduleurm_work/sensing-compressibility-v2/tier2a_hydrology_release/`; only compact JSON receipts (`< 2.5 MB` total, zero `.npz` files) were pulled into the repository:

| Artifact / Commitment | Verified SHA-256 | Notes |
| :--- | :--- | :--- |
| `code_ref` (`HEAD`) | `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` | Clean checkout (`0` dirty files); `python=3.10.14,numpy=2.1.3,scipy=1.13.1,networkx=3.4.2` |
| `configs/phase2d_tier2_hydrology_spec.json` | `76ce96a8e1fd190cbb8244fe0e11a1cd62778e528c4eac98a5fce8a2061690d1` | `access: "sealed"` |
| `docs/phase2d_tier2_hydrology_preregistration_v1.md` | `e84d1a098d10554566c79336d9b5d84a3ace412e2d6f3c8c7b07e4dc89445f3a` | Pure LF |
| `configs/phase2d_exposure_registry.json` | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` | Immutable from Round 12 (`0` diff bytes) |
| Stage 3B Scientific Freeze / Archive | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` / `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` | Immutable from Batch 008 |
| `authority.json` (`0444`, `eval: null`) | `5a2876fb1d6f3218820d1f0ae05c3a61eba3048322ceaef7bd24be2098bcd680` | `authorized_grants.eval = null` |
| `tier2a_freeze_grant.json` (`0444`, 48h window) | `3be3a0bea4780247345a76b427560767fcce9f1288434679449e8d329b2893fa` | `2026-12-31T04:48:07Z` to `2027-01-02T04:48:07Z`; `requeues_disabled: true` |
| `inputs_ref` (`freeze_inputs_manifest.json`, `0444`) | `a922a6c31bd28843a9fcaec3ee0d0241b9eedbae83766eec5d59e5994a78f1f9` | 5 DEV panels + `stage3b.json` + CONUS HUC-2 crosswalk + LamaH redaction receipt |
| `physical_isolation_receipt.json` (`0444`) | `f736b9b48b76ca07fd9771745caf64cb2cf897b2f2c6698c2cb76579616eca9e` | `euid=1000`, `strict_posix_isolation=true`, 11 authorized files, `0` `val.npz` |
| `freeze_manifest.json` (`0444`, 33,791,012 B, external) | `2cb47b7c98051a9bdd7f160056577d943576eb98c844f2032f9c0508397a2521` | `all_frozen_parents_present: true`, `excluded: {}` |
| `freeze_receipt.json` (`0444`) | `531da2d384f94838d5ccdb7ad462a839d6931b00e02b435002a6bbeca02e422b` | Binds manifest, isolation receipt, `inputs_ref` |
| `release_journal.json` head (`ready` -> `completed`) | `68ee15925d0c45cc8a8bd848d7a6f45b05eb2963a144a08898911bbb06efb60c` | `started_at: 04:56:20Z`, `freeze_committed_at: 2026-12-31T15:58:27.587657+00:00` |
| `lamah_redaction_receipt.json` (`0444`) | `cebe3588e7b4c1151d01c12762e689d8ef2fa8eef8df028d90836454ae093933` | Original `49843743...` -> redacted `ff7a41c4...`; `18` byte-identical members |

---

## 3. Frozen Scientific Payload Highlights (Pre-Discovery, Pure DEV Data)

### 3.1 Five Frozen Panels, Binary Archives & Individual Level-1 Freeze Commitments

| Panel (`analysis_role`) | $N$ (`C`/`H`) | Decoder / Placement Selection | Binary `.npz` Size & SHA-256 | Level-1 `freeze_sha256` (`36` targets) | Path A `no_hit` Range |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **`usgs_conus_L2_q`** (`primary`) | 7,780 (7,002/778) | `cov(0.50)` / `cov(0.50)` | 1,315.66 MB (`0c442b0b...`) | `106e1debfecd6f732a6a6a1ef5f979a54267a6481ca46fea087c1b6009cdfe68` | `0.0018–0.9451` |
| **`hubeau_L1_q`** (`primary`) | 2,273 (2,045/228) | `prec_raw(0.15)` / `cov(0.50)` | 41.63 MB (`5d8d4656...`) | `eb51139bef539e5704b642040bf4bcec3d1072dbe273cfd61a261660bb812fdd` | `0.0001–0.9742` |
| `usgs_mississippi_L1_q` (`nested_sensitivity`) | 2,508 (2,257/251) | `prec_raw(0.15)` / `cov(0.40)` | 138.61 MB (`f9047221...`) | `ea753268b48dbff97135c30126258dc89671de9cd3e0d4358bcecf972224569e` | `0.0017–0.9776` |
| `usgs_huc05_L0_q` (`nested_sensitivity`) | 617 (555/62) | `cov(0.15)` / `lw(0.00)` | 9.48 MB (`c7f352f6...`) | `31d9f1a524fc2ebb46ceb4d8057fb9eca0ce6b2b628f6431bff6099b0a337725` | `0.0004–0.9813` |
| `lamah_ce_L0_q` (`conditional_secondary`) | 874 (786/88) | `lw(0.00)` / `prec_raw(0.40)` | 17.50 MB (`ca3d0fb0...`) | `07e88cabaccb5c28ca39327ee16f41c14408f7ce0dd95e6a6fc664bf2c9a5a1a` | `0.0002–0.8859` |

- **Exact Nested USGS Roster Reconciliation (`nested_roster`)**: `unique_gauges = 7,780`, `unique_gauge_dates = primary_gauge_dates = 5,687,180` (`7,780 × 731`), `nominal_gauge_dates = 7,971,555`, `duplicate_gauge_dates = 2,284,375` (`HUC-05` `617` gauges / `451,027` gauge-dates and `Mississippi` `2,508` gauges / `1,833,348` gauge-dates are 100% subsets of `CONUS` with `unique_contribution = 0`).
- **Sharp Pre-Committed Level-1 Discrimination (72 Primary Targets)**: `path_a` sharply separates `equal_site_standardized` `eps=0.25` (predicting `93.2%–94.5%` no-hit on CONUS and `95.4%–97.4%` on Hub'Eau, vs `null_size_only_hazard_matched_reg` predicting `4.6%–5.3%` and `22.3%–23.9%`) from `hubeau_L1_q` `equal_site_standardized` `eps=0.50` (`0.01%–0.19%` no-hit vs `null_const_frac` `15.5%–20.9%`), and separates placements on CONUS `physical` `eps=0.25` (`7.7%` to `53.8%` no-hit).

### 3.2 Option R1 Per-Component Rewiring & Exact Prüfer Tree Benchmark (`100/100` Qualified)

| Routed Panel | R1 `>= 80%` | Turnover `[min, median, mean, max]` | Prüfer Expected vs Empirical Tree Turnover | Between-Seed Mean Overlap (300 pairs) | 2-Bin Descriptive Sensitivity (`>= 50%`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`usgs_conus_L2_q`** | **25/25** | `[0.876146, 0.883662, 0.883090, 0.887119]` | `0.883102` vs `0.883090` (`Δ = -1.2e-5`) | `0.11689` (`[0.1109, 0.1245]`) | `0/25` (`unresolved`) |
| `usgs_mississippi_L1_q` | **25/25** | `[0.974063, 0.976534, 0.976501, 0.979415]` | `0.976979` vs `0.976501` (`Δ = -4.8e-4`) | `0.02309` (`[0.0185, 0.0292]`) | `0/25` (`unresolved`) |
| `usgs_huc05_L0_q` | **25/25** | `[0.983580, 0.991790, 0.990345, 0.995074]` | `0.990439` vs `0.990345` (`Δ = -9.5e-5`) | `0.00966` (`[0.0000, 0.0197]`) | `25/25` (25 companion graphs stored) |
| `lamah_ce_L0_q` | **25/25** | `[0.931076, 0.945586, 0.945683, 0.964933]` | `0.946314` vs `0.945683` (`Δ = -6.3e-4`) | `0.05292` (`[0.0314, 0.0762]`) | `0/25` (`unresolved`) |

- `hubeau_L1_q` properly records `status = "unavailable_no_routing"`, `routed = false`.
- All 100 R1 `adjacency_sha256` digests in the production freeze `t51197` match the independent qualification `t51192` **100/100 bit-for-bit**.

### 3.3 CRITICAL PRE-DISCOVERY G3 DIAGNOSTIC (Disclosed Upfront — ZERO Retuning!)

Exactly as required by the Round 15 binding spec (`g3.action_vector_comparison`), we audited all `3,780` frozen G3 actions (`5` panels × `3` rotations × `7` methods × `36` queries) **prior to any evaluation outcome discovery**:

| Panel | Rot 0 (`PRIMARY`): Opt B vs `calibrated_lw` / `historical_d1_replay` | Rot 1: Opt B vs `lw` / `replay` | Rot 2: Opt B vs `lw` / `replay` | Pre-Discovery Structural Implication |
| :--- | :---: | :---: | :---: | :--- |
| **`usgs_conus_L2_q`** (`primary`) | **`2/36`** (`MI@0.25: 700 vs Abstain`; `random@0.35: 700 vs 350`) / **`9/36`** | `0/36` / `12/36` | `1/36` / `6/36` | Live contrast on `rot0` (narrow 2-query margin vs `lw`; 9-query contrast vs `replay`) |
| **`hubeau_L1_q`** (`primary`) | **`0/36` IDENTICAL** (`7` escalated decl., `29` abstained) / **`3/36`** | `5/36` / `15/36` | `3/36` / `19/36` | **`positive_success_gain_structurally_impossible: true` vs `calibrated_lw` on `rot0`!** |
| `usgs_mississippi_L1_q` | `3/36` / `13/36` | `2/36` / `13/36` | `1/36` / `9/36` | Live secondary contrast |
| `usgs_huc05_L0_q` | `0/36` / `11/36` | `0/36` / `9/36` | `1/36` / `7/36` | Identical vs `lw` on `rot0`/`rot1` |
| `lamah_ce_L0_q` (`w=0.0`) | `0/36` / `29/36` | `1/36` / `27/36` | `0/36` / `21/36` | Expected near-identity vs `lw` at `w=0.0`; massive 29-query contrast vs `replay` |

**Honest Pre-Discovery Finding**: Because `hubeau_L1_q` `rot0` produces the exact same 36-query effective budget vector for `option_b_regime_envelope` and `calibrated_lw` (`0/36` differing queries), the conjunctive primary G3 success gate (requiring BOTH `usgs_conus_L2_q rot0` AND `hubeau_L1_q rot0` to achieve `>= +0.02` success gain over `calibrated_lw`) is **structurally guaranteed to fail (`0.00` gain on Hub'Eau `rot0`) before seeing any `2023–2024` data**. Per the binding spec, we **DO NOT retune, swap rotations, or relax gates**; we carry this pre-discovery structural negative intact into evaluation alongside live contrasts on **Level-1** (72 primary targets), **Directed Spatial Prior Predictive Advantage** (CONUS 7,780 sites, 6 comparators, 25 R1 draws), and **G3** (`option_b_regime_envelope` vs `historical_d1_replay` across all 5 panels + `calibrated_lw` on CONUS `rot0`, Hub'Eau `rot1/2`, and Mississippi).

---

## 4. Specific Questions for Tier-W (`6.3 Astra Pro` Max)

Please independently verify the completed Tier 2A Joint Freeze against all Round 15 §6 requirements and issue an explicit, machine-readable ruling covering:
1. **`TIER2A_JOINT_FREEZE_VERIFIED`**: Do the code/spec/document closure at `5d82fe94`, the non-root Linux qualification (`t51192`), the `0555`/`0444` freeze-only staging (`t51196`, `eval: null`), the completed production Tier 2A Joint Freeze (`t51197`, `freeze_manifest_sha256 = 2cb47b7c...`, `freeze_journal_sha256 = 68ee1592...`), the read-only verification (`t51208` + `panel_level1_freeze_sha256.json`), and both Tier-L Codex audits satisfy all Round 15 §6 conditions with zero P0/P1 defects?
2. **`TIER2B_EVAL_RELEASE_AUTHORIZATION`**: Do you issue affirmative authorization to unlock **Tier 2B Single-Shot Custodian Acquisition & Offline Scoring** (`USGS 2023–2024`, `Hub'Eau 2023–2024`, `LamaH-CE 2016–2017`) against this exact immutable external freeze (`freeze_manifest_sha256 = 2cb47b7c...`, `freeze_journal_sha256 = 68ee1592...`, `code_ref = 5d82fe94...`), while keeping **Tier 3 Traffic** strictly deferred & sealed under the Round 14 stopping rule?
3. **Operational Custody Guardrails for Tier 2B**: Please confirm any specific custodian acquisition / chronology / provider-API edge-case safeguards we should enforce when executing the two-stage Tier 2B flow (`Stage 1: Online Custodian Acquisition -> read-only 0555/0444 eval stage + custodian_acquisition_receipt.json + eval_grant + pre_score_attestation` -> `Stage 2: Offline Single-Shot Scorer on gpu2 with --no-auto-requeue`), specifically:
   - Recording one explicit `snapshot_utc` per provider (`usgs`, `hubeau`, `lamah`) strictly `<= acquisition_completed_at`, with USGS extracted once over the exact frozen `7,780`-station canonical union and projected deterministically onto `usgs_conus_L2_q`, `usgs_mississippi_L1_q`, and `usgs_huc05_L0_q` (`broad_inventory_discovery_performed: false`, `replacement_stations_added: 0`),
   - Extracting LamaH-CE `2016–2017` `qobs`/`qceq`/`qcol` strictly for the exact 874 frozen gauges from the existing Zenodo `5153305` archive without touching `degimpact`,
   - Sizing the Tier 2B offline scorer grant window (noting CONUS `7,780` sites × `25` R1 eigensystems + `3` rotations × `12` budgets + `1,000` synchronized block bootstraps on `gpu2` will likely need `48`–`72` hours and `64 GB` RAM!).
4. **Pre-Discovery G3 Structural Negative**: Confirm that carrying the observed `hubeau_L1_q rot0` `0/36` differing-query structural negative transparently into evaluation with **zero retuning** is the exact required scientific disposition.

Please end your review with an explicit machine-readable verdict block including `VERDICT`, `P0_COUNT`, `P1_COUNT`, `P2_COUNT`, `TIER2A_JOINT_FREEZE_VERIFIED`, `TIER2B_EVAL_RELEASE_AUTHORIZATION`, and `LAMAH_CE_INCLUDED_IN_TIER2B`.

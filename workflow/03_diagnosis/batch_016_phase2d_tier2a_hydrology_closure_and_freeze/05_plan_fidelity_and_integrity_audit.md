# Round 16 Plan-Fidelity, Anti-Cheating & Custody Integrity Audit (`batch_016_phase2d_tier2a_hydrology_closure_and_freeze`)

- **Repository & Branch**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Pinned Scientific & Execution Commit**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (tree `fb98738e37b98941a7dddc12c5b03bfe2d7236ac`)
- **Scope**: Closure of all 6 Round 15 Tier-W findings (`Round15_TierW_Ruling.md`), full non-root Linux Python 3.10.14 qualification on `gpu2` (`t51192`), external `0555`/`0444` freeze-only staging (`t51196`, `eval: null`), production DEV-only **Tier 2A Hydrology Joint Freeze** (`t51197`, `rc=0`, `freeze_manifest_sha256 = 2cb47b7c98051a9bdd7f160056577d943576eb98c844f2032f9c0508397a2521`), and independent read-only verification (`t51208` + `02_codex_audit_final_5d82fe94.md` + `02_codex_audit_tier2a_freeze.md`).
- **Sealed Boundary Status**: `configs/phase2d_tier2_hydrology_spec.json` retains `access = "sealed"`; `authority.json` has `authorized_grants.eval = null`; `val_npz_staged_or_opened = 0`; `tier2_or_3_data_accessed = false`. **ZERO Tier 2 or Tier 3 outcome access has occurred.**

---

## 1. Plan-vs-Execution Fidelity Table (Against Round 15 Tier-W Ruling & `workflow/ROADMAP.md`)

| Planned Requirement / Round 15 Finding | Status | Concrete Evidence & Exact Verification |
| :--- | :---: | :--- |
| **`P0-01` — Option M2 (`directed_spatial_prior_predictive_advantage`, `causal_propagation = "not_identified"`, 6 comparators incl. `symmetrized` & `installed_physical_mean`, fail-closed zero-error, descriptive lag `<= t` / `<= t-1` with `installed_lag1_mean`)** | `EXACT` | Closed in `5d82fe94` (`configs/phase2d_tier2_hydrology_spec.json`, `docs/phase2d_tier2_hydrology_preregistration_v1.md`, `phase2d_tier2_hydrology_harness.py`, `tests/test_v2_phase2d_tier2_hydrology.py`); certified `CLOSED` in `02_codex_audit_final_5d82fe94.md` and `149/149` Linux pytest (`t51192`). |
| **`W-P1-09` — Option R1 (`per_component_degree_rewire`, `40*m_c` per multi-edge component, `>= 80%` over all original edges, recomputed invariants, `adjacency_sha256`, 300 pairwise overlaps, Prüfer tree benchmark, descriptive 2-bin Q1 sensitivity)** | `EXACT` | Closed in `5d82fe94`; qualified **`25/25 >= 80%`** across all 4 routed DEV geometries in `t51192` (`CONUS 0.876–0.887`, `Mississippi 0.974–0.979`, `HUC05 0.984–0.995`, `LamaH 0.931–0.965`) with Prüfer theoretical vs empirical agreement to `<= 6.3e-4`, `100/100` fresh-process exact hash matches, AND **`100/100` bit-for-bit hash match** between `t51192` and production freeze `t51197` (`02_codex_audit_tier2a_freeze.md` §5.2). |
| **`P1-03` — Single portable Python-version-independent revision & UTC snapshot parser + strict duplicate-key JSON rejection** | `EXACT` | `_parse_revision_label`, `_snapshot_moment`, and `loads_strict_json` verified on both Linux Python 3.10.14 (`t51192`, `149/149`) and Windows Python 3.13.12 (`02_codex_audit_final_5d82fe94.md`). |
| **`P1-08` — Durable journal & publication recovery (propagate genuine dir-sync `EIO`/`ENOSPC`, idempotent journal + output dir sync, durable `_replay_attempt` guard, separate `clear_stale_journal_lock`)** | `EXACT` | Closed in Fix Cycle 1 (`5d82fe94`) after first Round 16 Tier-L audit caught `EIO` swallowing; verified via unit tests and certified `CLOSED` in `02_codex_audit_final_5d82fe94.md`. |
| **`W-P1-10` — Canonical USGS union extraction & nested shared-value + full-calendar original QC consistency before `score_start`** | `EXACT` | `project_canonical_usgs_panels` + `verify_usgs_nested_consistency` (including `returned_qc_id` on null/invalid rows across all 731 days) run strictly before `job.score_start(journal)`; certified `CLOSED` in `02_codex_audit_final_5d82fe94.md`. |
| **`W-P2-01` & G3 pre-discovery `action_vector_comparison` + `7,780/7,780` DEV CONUS HUC-2 crosswalk** | `EXACT` | `conus_huc2_crosswalk_dev.json` (`t51187`, `7,780/7,780`, `b33fb8e8...`); G3 `action_vector_comparison` computed across all 5 panels × 3 rotations (`3,780` actions) and independently reconstructed `30/30` by Codex (`02_codex_audit_tier2a_freeze.md` §6.3). |
| **Real DEV LamaH-CE `49843743...` projection proof & `degimpact` exclusion** | `EXACT` | Verified on real DEV `lamah_ce_L0_q_aspub/meta.npz` (`t51192`, `t51196`, `t51197`, `t51208`): `18` non-metadata members byte-for-byte identical, ONLY `["degimpact", "degimpact_policy"]` removed (`redacted_meta_sha256 = ff7a41c4...`), `874` gauges, DAG preserved, `0` residual `"degimpact"` strings anywhere in freeze payload. |
| **External `0555`/`0444` freeze-only custody & STOP before Tier 2B discovery** | `EXACT` | `t51196` (`eval: null`, pre-flight `--role eval` denied), `t51197` (`no_auto_requeue=true`, `euid=1000`, `can_read_outcomes=false`, `ready -> completed` 2-event journal `68ee1592...`, `all_frozen_parents_present=true`), ZERO Tier 2/3 access. |
| **Compact summary panel Level-1 `freeze_sha256` header (`P2-01` in `02_codex_audit_tier2a_freeze.md`)** | `MODIFIED_OR_COMPROMISED` (cosmetic extractor key only; zero scientific/freeze impact) | Scratch extractor queried `level1.get("freeze_digest")` instead of `level1["freeze_sha256"]`, printing `null` in the summary header even though `sc._verify_freeze_digest` passed on all 5 panels. Resolved cleanly via read-only sidecar `results/tier2a_freeze/panel_level1_freeze_sha256.json` exposing all 5 committed `freeze_sha256` values while preserving byte-identity of the Codex-certified summary JSONs (`44b8ea06...`, `91eae623...`). Zero refreeze warranted or performed. |
| **Pre-committed stopping rule (Tier 3 Traffic deferred & sealed)** | `EXACT` | `WebTRIS >= 2024-04-01` and `PeMS >= 2026-05-11` remain deferred & sealed; zero Tier 3 access. |

- **Omissions Count**: `0` (all 6 Round 15 §6 conditions + all 5 hydrology panels included and verified).
- **Compromises Count**: `1` (minor cosmetic extractor key `P2-01`, closed via read-only sidecar with zero scientific or custody impact).

---

## 2. Anti-Cheating, Leakage & Pre-Discovery Negative Disclosure Audit

1. **Zero Outcome Leakage & Strict Sealed Boundary**:
   - `configs/phase2d_tier2_hydrology_spec.json` (`76ce96a8...`): `"access": "sealed"`.
   - `authority.json` (`5a2876fb...`): `{"eval": null, "freeze": "3be3a0be..."}`.
   - `physical_isolation_receipt.json` (`f736b9b4...`): `role: "freeze"`, `can_read_outcomes: false`, `strict_posix_isolation: true`, `euid: 1000`, `11` authorized files (`stage3b.json` + 5 DEV `{meta.npz, train.npz}`), **`0` `val.npz` files**, **`0` evaluation observations**.
   - `release_journal.json` (`68ee1592...`): `1` attempt (`tier2a_freeze_attempt_001`), `2` transitions (`ready`, `completed`), `0` scoring transitions, `0` retries.
2. **Immutable Historical Baselines (`0` Diff Bytes Verified Independently by Codex)**:
   - Australia E1 `47bedea2` (`2,845` files): `0` diff bytes.
   - Stage 3B `745e96da` (`2,830` files): `0` diff bytes; `phase2d_adapter.py` (`80c9343b`, blob `21026b27...`): `0` diff bytes; `configs/phase2d_exposure_registry.json` (`cd94ff8c...`): `0` diff bytes; `batch_001`–`batch_015` (`614` files): `0` diff bytes.
   - Only the 8 whitelisted Round 15 protocol/code/doc/test files changed between `8a5ee384` and `5d82fe94`.
3. **Honest Pre-Discovery Negative Preserved Without Retuning (Anti-P-Hacking Proof)**:
   - On primary parent `hubeau_L1_q`, primary rotation `rot0`, `option_b_regime_envelope` and `calibrated_lw` produce the **exact same 36-query effective budget vector** (`7` escalated declarations, `29` abstentions, `n_differing_queries = 0`, `positive_success_gain_structurally_impossible = true`).
   - Consequently, the conjunctive primary G3 success gate requiring `>= +0.02` success-coverage gain over `calibrated_lw` on BOTH primary parents at `rot0` is **already structurally impossible before opening any `2023–2024` data**.
   - Per the binding preregistration (`docs/phase2d_tier2_hydrology_preregistration_v1.md` & `configs/phase2d_tier2_hydrology_spec.json`), **zero retuning, rotation swapping, or threshold relaxation was performed**. The adverse diagnostic is transparently reported and carried forward verbatim into Tier 2B evaluation alongside the live primary tests (Level-1 `72` primary targets, Directed Spatial Prior Predictive Advantage on CONUS `7,780` gauges, and G3 contrasts vs `historical_d1_replay` across all 5 panels and vs `calibrated_lw` on CONUS `rot0`, Hub'Eau `rot1/2`, and Mississippi).
4. **Descriptive 2-Bin Sensitivity Negative Preserved**:
   - Real DEV geometries confirm 2-bin distance-constrained rewiring jams on `CONUS` (`0/25`), `Mississippi` (`0/25`), and `LamaH-CE` (`0/25`), passing only on `HUC-05` (`25/25`, 25 companion graphs stored). This empirically validates Tier-W's Round 15 binding adoption of Option R1 (`100/100 >= 80%`, exact Prüfer agreement to 4 decimals).
5. **Independent Two-Stage Tier-L Verification (`P0 = 0`, `P1 = 0`)**:
   - Protocol closure certified at `5d82fe94` (`02_codex_audit_final_5d82fe94.md`: `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`).
   - Completed Tier 2A Joint Freeze certified at `5d82fe94` (`02_codex_audit_tier2a_freeze.md`: `TIER1_FREEZE_VERDICT: PASS_ZERO_P0_ZERO_P1`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 1` cosmetic header key now closed via read-only sidecar `panel_level1_freeze_sha256.json`).
6. **Active Core Mechanism Evidence (DEV Frozen Baseline Reference)**:
   - Because Round 16 is strictly a **pre-evaluation freeze milestone** (zero Tier 2 evaluation outcomes opened), the underlying frozen Stage 3B Level-1 transfer model (`80baa188...`) continues to rest on its verified Stage 3C DEV L2 full-baseline dominance (`path_a` `0.763021` vs best null `1.9344` across 180 targets, `12/12` slices won, `0` refit), and all 180 newly frozen hydrology transfer predictions + 3,780 G3 actions + 100 R1 rewiring draws are non-degenerate, finite, and cryptographically anchored for single-shot Tier 2B scoring upon Tier-W authorization.

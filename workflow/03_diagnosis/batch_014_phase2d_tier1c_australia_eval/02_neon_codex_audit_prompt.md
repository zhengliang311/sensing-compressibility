# Independent Tier-L Forensic Audit Prompt — Round 14 (`batch_014_phase2d_tier1c_australia_eval`)

You are an independent **read-only** forensic auditor (`--sandbox read-only`, fresh clean session). Reply strictly in **English**. Do NOT modify any repository file, do NOT download external data, do NOT submit remote jobs, and do NOT open any real `val.npz` or other locked Phase 2D confirmation panels (USGS, Hub'Eau, LamaH-CE, WebTRIS, PeMS).

## Audit Scope & Ground-Truth Commits
- **Repository Root**: `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`
- **Immutable Production Code Revision (executed on `gpu2` `t50273`, `t50283`, `t50297`)**: `47bedea2c0919fc038a555c153782bf8a5ce7a74`
- **Round 13 Accepted Baseline**: `14d5d3a4d8c99c68617f93874e5db85bd78e8279`
- **Current Archived Tier 1C Receipts Revision (`HEAD`)**: `217f2b887666331e055a35f4a0cb8eee5b27e5f1`
- **Stage 3B Immutable Freeze Baseline**: `745e96da` (`STAGE3B_FREEZE_SHA256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`)

## Required Forensic Checks (Verify Directly From Repo & Receipts — Do NOT Trust Claims Without Checking)

### 1. Code, Config & Protected-Scope Immutability (`0` Diff Bytes)
1. Verify **`0` tracked diff bytes** across ALL code, config, doc, script, and test trees between `47bedea2` and `HEAD` (`217f2b88`):
   - `git diff 47bedea2..217f2b88 -- sensingcompress scripts configs docs tests` must be completely empty!
2. Verify **`0` tracked diff bytes** in `workflow/03_diagnosis/batch_001_*` through `batch_013_*` vs `14d5d3a4`, and `0` tracked diff bytes in all `16/16` frozen Stage 3B files vs `745e96da`.
3. Verify `SPEC["access"] == "sealed"` remains permanently immutable and `check-registry` + `check-e1-spec` still exit `0` matching the pinned digests (`REGISTRY = cd94ff8c...`, `SPEC = d70706bf...`, `DOCUMENT = 6a5bf9ab...`).

### 2. Tier 1C Custody, Single-Shot Discipline & 5-Transition Release Journal Verification
Inspect ALL 15 archived files under `workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/`:
1. **Stage 1 Pre-Discovery Rehash & Roster-Only Acquisition (`t50283`, `no_auto_requeue: true`)**:
   - Inspect `stage1_custodian/receipts/tier1c_pre_discovery_rehash.json` & `.txt`, `tier1a_354_to_348_reconciliation.json`, `tier1c_2022_2024_roster_acquisition_receipt.json`, `approved_eval_invocation.json`, and `t50283_t50297_scheduleurm_summary.json`.
   - Verify the two reconciled compact-extractor differences documented after `t50282` (`G3` escalated declarations `36/27/6` vs non-escalated `31/16/3` against `_sufficiency` in `sensingcompress/v2/phase2c_controls.py:567`, and `json.dumps(sites)` vs canonical whitespace in `eligible_sites_sha256`), confirming zero corruption of any frozen Tier 1A artifact and zero `2022–2024` access during `t50282`.
   - Verify `1,037` downloaded + `7` `absent_404` = `1,044` (`348 × 3`), `0` transport failures, `0` empty files, `0` format/schema/epoch audit errors across `9,119,229` rows, `6/6` cross-year NCEI mirror SHA-256 exact matches, `broad_inventory_discovery_performed == false`, `replacement_stations_added == 0`.
   - Verify `stage1_custodian/custodian/authority.json` (`authorized_grants.train is None`, SHA == `97efa9b5...`), `tier1c_eval_grant.json` (SHA == `d8b24d6c...`, `allowed_role == "eval"`, `stage == "tier1c_eval_only"`, `source_years == [2022, 2023, 2024]`, all 5 exact Tier 1B bindings: `train_attempt_id`, `train_journal_sha256 = 0d3701e3...`, `forecast_sha256 = 2ec312fa...`, `freeze_receipt_sha256 = 97b5a2f6...`, `stage3b_freeze_sha256 = 80baa188...`, `expected_prior_journal_sha256 = 0d3701e3...`, `authorized_inputs_ref = b3305822...`), `tier1c_pre_score_attestation.json` (SHA == `837b5c26...`), and Tier 1A authority untouched (`0cc8ba8a...`).
2. **Stage 2 Single-Shot Scorer & 5-Transition Journal Verification (`t50297`, `no_auto_requeue: true`)**:
   - Independently validate `stage2_eval/release_journal_post_tier1c.json` using BOTH `CrossHostReleaseJournal.snapshot()` and raw canonical SHA-256 event hashing across ALL 5 transitions:
     - `0`: `train` `ready` (`942f25c6...`)
     - `1`: `train` `completed` (`0d3701e3...`)
     - `2`: `eval` `ready` pre-score (`dad744dc...`, `first_outcome_access_at`, `score_start` absent)
     - `3`: `eval` `ready` durable scoring start (`593b5fe1...`, `score_start` present)
     - `4`: `eval` `completed` (`465ae5cc...`, `evaluation_sha256 = a98a5e5090a94209f939cd474d419728ca87e0302c3b7e295c3984a0eabc1f87`)
   - Verify exact chronological monotonicity: `freeze_committed_at <= first_custodian_eval_access_at <= attested_at < first_outcome_access_at <= score_start <= ended_at <= grant.expires_at`.
   - Verify exact single-shot execution: only `1` train attempt and `1` eval attempt exist in the entire journal; zero retries, zero refreezes, zero refits; `tier1c_eval_stdout.json` matches `evaluation_sha256`, `transfer_passed == false`, `nominal == 108`.

### 3. Quantitative Verification & Honest Attribution of All Blind Outcomes
Independently inspect `stage2_eval/tier1c_eval_results_summary.json` and `stage2_eval/tier1c_eval_curves_compact.json`:
1. Verify all primary and secondary metrics directly from the archived JSONs (recomputing cross-checks from `tier1c_eval_curves_compact.json` where possible!):
   - **Native availability**: `345/348` sites `>= 50%` of `8,768` eval ticks; `2` zero-obs sites; `1,000/1,000` bootstrap draws usable; `41/42` 5°-cell spatial deletions effective.
   - **Directions**: Anomalies **`6/6` passed** (`passed = true`); Raw **`5/6` passed** (only raw `spatial_coherence_excess_wind_vs_air_temperature` reversed because continental seasonal/diurnal cycle inflates raw temperature rewired null to `0.706` vs `0.280` in anomalies).
   - **Level-1 Zero-Refit Scaling Transfer (`108/108` scored, `adequate = true`, `passed = false`)**:
     - Verify per-variable log loss & Brier: `sustained_wind_speed` (`path_a = 0.7374` vs `null_size_only_hazard_matched_reg = 1.2202`, `null_const_frac = 1.5283`; Brier `0.2234` vs `0.4160` / `0.5365`; `0/36` hit), `air_temperature` (`path_a = 2.5487` vs `2.7742` / `2.8395`; Brier `0.3390` vs `0.2705` / `0.1204`; `36/36` hit), `sea_level_pressure` (`path_a = 4.1723` vs `3.1318` / `2.8009`; Brier `0.3655` vs `0.2705` / `0.1204`; `36/36` hit, hitting `eps=0.25` in only `10–15` sensors and `eps=0.50` in `2–5` sensors!).
     - Verify macro averages (`path_a = 2.4861` vs `2.3754` / `2.3896`) and 1,000-draw bootstrap 90% CIs (`path_a - null_const_frac` `[+0.072, +0.168]`), plus check how realized wind `0/9` hits at `physical × 0.50` compares to `path_a`'s `94.5%` prospective prediction!
     - Also check `tier1c_eval_curves_compact.json` vs `level1` `positive_hits` counts (note earlier `air_temperature` `equal_site_standardized` `0.25` had `5/9` hits against realized `errors[0]`, whereas `level1` uses **frozen training `baseline_scale`** where `36/36` hit — verify that exact distinction so there is zero confusion in reporting!).
   - **G1, G2, G3, G4**: Verify exact reported numbers, why each gate failed (`G1`: single-layer selection on 2/3 fields + PCA frontier; `G2`: `P2_std` ranks #1 overall `0.3595` vs `LW_only_P2 0.3606` & `spatial_coverage 0.3608` & `MI 0.3819`, `< 5%` margin over strongest comparator on isotropic non-conduit network; `G3`: `option_b_regime_envelope` cuts FF nearly in half vs replay `10.55%` vs `20.04%` & raises success coverage `86.1%` vs `77.1%`, but all 7 methods breach `5%` FF cap due largely to the `2024` jump `5–6% -> 19.5–22.0%` coinciding with `2024` row volume drop `2.61M` vs `3.28M` — verify exact numbers!; `G4`: wind `redundancy = 0.20` achieves positive gains on all 3 outage families `+0.0021..+0.0028` and `-0.0026` normal penalty, while pressure/temp chose `0.0`).
2. Verify **ZERO access to any OTHER locked confirmation panels** (`USGS 2023–2024`, `Hub'Eau 2023–2024`, `LamaH-CE 2016–2017`, `WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) anywhere in the workspace or Git history.

## Required Output Format
Write a concise, rigorous, evidence-grounded forensic report with exact verified hashes/metrics and verification boundaries, ending with this exact machine-readable block:

```text
AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
OPEN_P2_COUNT: <int>
TIER1C_CUSTODY_AND_SINGLE_SHOT: VERIFIED | BROKEN
OTHER_LOCKED_PANELS_SEALED: YES | NO
```

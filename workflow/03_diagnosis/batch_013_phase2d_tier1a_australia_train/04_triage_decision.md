# Round 13 Triage Decision & Dated Reporting Sidecar (`batch_013_phase2d_tier1a_australia_train`)

- **Date**: 2026-12-28
- **Executed Production Revision (Immutable Across Tier 1A -> 1B -> 1C)**: `47bedea2c0919fc038a555c153782bf8a5ce7a74`
- **Audited Handoff Revision**: `c7dbe0fd1c59ee15e7f0d2c5633db4dfcfbff862`
- **Tier-L Independent Read-Only Codex Audit (`02_codex_audit.md`)**: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 2` (`P2-02`, `P2-03`), `V11_SYNTACTIC_AMENDMENT: ACCEPTED`, `R13_P2_01: CLOSED`, `TIER1A_CUSTODY_CHAIN: VERIFIED`, `PHASE2D_TIER1C_EVAL_ACCESS: SEALED`.
- **Tier-W ChatGPT Web `6.3 Astra Pro` (max) Ruling (`03_web_diagnosis.md`, `Round13_Tier1B_Review.md`, `Round13_Tier1B_Checks.py` reproduced locally `exit 0` `COMPACT_AUDIT: PASS`)**:
  - `VERDICT: milestone_passed`
  - `P0_COUNT: 0`, `P1_COUNT: 0`, `P2_COUNT: 3` (all reporting sidecar clarifications, zero code/freeze changes)
  - `V11_SYNTACTIC_AMENDMENT: ACCEPTED`
  - `R13_P2_01: CLOSED`
  - `TIER1B_EXTERNAL_FREEZE_VERIFIED: YES`
  - **`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: AUTHORIZED`** (single-shot, zero-refit, zero-refreeze on `47bedea2`, subject to mandatory pre-discovery on-host rehash and 6 binding operational conditions).

---

## 1. Dated Reporting Sidecar (Closes Tier-W `P2-01`, `P2-02`, `P2-03` & Tier-L `P2-02`, `P2-03` Without Touching Any Frozen Artifact)

All frozen scientific artifacts (`47bedea2`, `SPEC_SHA256 = d70706bf...`, `DOCUMENT_SHA256 = 6a5bf9ab...`, `REGISTRY_SHA256 = cd94ff8c...`, `STAGE3B_FREEZE_SHA256 = 80baa188...`, `forecast_sha256 = 2ec312fa...`, `freeze_receipt_sha256 = 97b5a2f6...`, `journal_sha256 = 0d3701e3...`) remain **100% byte-immutable**. This dated sidecar formally records the three reporting corrections requested by Tier-W:

1. **`P2-01` — Characterization of Amendment `v1.1`, `Source_Code 401` Plausibility & `354 -> 348` Accounting**:
   - We formally classify Amendment `v1.1` as a **training-informed, pre-evaluation admissibility amendment** (not merely "strictly syntactic"): while eligibility thresholds, QC rules, polygons, estimators, and scoring formulas were unchanged, admitting `Source_Code = "401"` blank-`Report_Type` records as `OTHER` materially expanded the admissible observation population (census projections: `8` sites under strict registered-type screening vs `354` under blank-inclusive screening, with **`348`** frozen by the production runner).
   - The `97.6387%` (`4,627,720 / 4,739,637`) figure is explicitly defined as the preliminary raw joint-valid report count share across the 354 preliminary stations (exceeding the `354 × 11,688 = 4,137,552` aligned site-tick ceiling due to sub-3-hourly/multi-source reports prior to alignment).
   - The 46-station 2018 overlap check (`04` vs `05` UTC peak, `20` vs `19` UTC trough; comparator pressure quantiles all `1,018.8 hPa`) is classified strictly as a **physical plausibility check**, not a proof of exact phase identity, paired pressure equivalence, or zero source bias.
   - During Tier 1C pre-discovery verification on `gpu2`, we will also log the exact training-only reason for each of the net `6`-site difference (`354 -> 348`) directly from existing `2018–2021` metadata without inferring exclusions from aggregates.
2. **`P2-02` — Level-1 Unseen Hazard Step Count**:
   - Corrected from `10/12` to **`11/12` cells (`99/108` targets)** with zero unseen hazard steps. All `9` non-zero cases (`unseen_hazard_steps == 2`) occur in `physical × P2_phys × eps_ratio = 0.50` across all 3 fields × 3 rotations; their descriptive influence will be reported separately.
3. **`P2-03` — Stage 3C Historical Baseline Correction**:
   - Re-verified directly from `workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_primary_5l2_scored_report.json` (`sha256 = 25359df3...`): across the 12 equal-weighted slices, **`path_a = 0.763021`**, best null **`null_const_frac = 1.934364`** (`-60.6%` log-loss reduction), and `null_size_only_hazard_matched_reg = 2.476905`. The erroneous `1.5419` macro-comparator string in Round 13 `05_plan_fidelity_and_integrity_audit.md` is formally retracted and replaced with `1.934364` (best null `null_const_frac`).

---

## 2. Pre-Evaluation Scientific Disposition (Frozen Before Any `2022–2024` Outcome Access)

Independently proved by `Round13_Tier1B_Checks.py` strictly from `2018–2021` frozen training artifacts:
- **Live Confirmatory Tests**:
  1. **Level-1 Zero-Refit Scaling Transfer (`108` targets)** — including the sharpest prospective test of service-definition dependence on **sustained wind speed** at `eps = 0.50` (`path_a` predicts **`94.50%`** physical achievability vs **`1.52%`** equal-site standardized achievability, while pressure & temperature are `99.95%–100.0%` on both).
  2. **Directional Physical Contrasts** (`6` raw + `6` anomaly strict inequalities: `d_eff`, fixed-budget NRMSE, and `spatial_coherence_excess`).
  3. **G2 Placement Contrast** (`P2_phys` / `P2_std` vs `MI`, `LW_only_P2`, `legacy_qr`, `spatial_coverage`, `100` random seeds across 6 fractions × 3 rotations).
- **Structurally Unattainable Gates (Preserved Unmodified — Zero Refreezing / Zero Threshold Relaxation)**:
  - **G1**: Only `air_temperature` selected multi-layer weights (`+0.000771` over stability); pressure & wind earn zero fusion credit -> `>= 2` fields unreachable. All spatial/single-layer/PCA metrics will still be scored and reported.
  - **G3**: Mathematically proven unattainable for the joint registered criterion (`ceil(0.95 R) <= A <= floor(B / 0.80)` fails on temperature `[924, 720]` & wind `[206, 135]` in rot 0; Option B max successes `<` feasible replay min successes in all 3 primary fields; `graph_weight == 0.0` rules out decoder graph attribution). All 7 risk–coverage frontiers, origin deletions, partial block, and shift stress diagnostics will be scored and reported in full.
  - **G4**: Pressure & temperature selected `redundancy = 0.0` across all 3 rotations while wind selected `0.20` -> all-field positive redundancy unreachable; paired outage contrasts on wind vs pressure/temp will still be scored and reported in full.

---

## 3. Binding Round 14 (`batch_014_phase2d_tier1c_australia_eval`) Execution Contract

Execute **TWO cleanly separated stages** on `gpu2` via `scheduleurm` with **`--no-auto-requeue`** (ZERO automatic retries!), pinned strictly to **`47bedea2c0919fc038a555c153782bf8a5ce7a74`** (`python=3.10.14,numpy=2.1.3,scipy=1.13.1,pyarrow=17.0.0`, `OMP/OPENBLAS/MKL=1`), inside a brand-new isolated workspace `/home/erzhu419/scheduleurm_work/sensing-compressibility-v2/phase2d_tier1c_australia/` guarded by an exclusive lockfile (`.release.lock`):

1. **Stage 1 — Custodian Pre-Discovery Rehash, Frozen-Roster-Only `2022–2024` Acquisition, Audit & Eval Staging (`--no-auto-requeue`)**:
   - Acquire exclusive lock `.release.lock` and verify clean `r11_git` `HEAD == 47bedea2` and `SPEC["access"] == "sealed"`.
   - Run `Round13_Tier1B_Checks.py round13_tier1b_australia_freeze_receipts.zip --training-root .../phase2d_tier1a_australia` FIRST (`ON_HOST_TRAINING_ARTIFACTS: MATCH`, `COMPACT_AUDIT: PASS`). **HARD STOP on any discrepancy BEFORE any network call!**
   - Archive an immutable read-only backup of `release_journal.json` (`pre_tier1c_journal_backup.json`) while keeping `phase2d_tier1a_australia/` completely untouched.
   - Log the exact `354 -> 348` training-only eligibility difference from existing `2018–2021` metadata (`tier1a_354_to_348_reconciliation.json`).
   - Record `first_custodian_eval_access_at` UTC timestamp, then fetch **EXCLUSIVELY** the `348 × 3 = 1,044` registered `(station_id, year)` annual Parquet objects (`2022`, `2023`, `2024`) from official NOAA NODD S3 (`hourly/access/by-year/<YYYY>/parquet/GHCNh_<station_id>_<YYYY>.parquet`, NO broad listing, NO period-of-record files, NO substitution/re-screening) + 6 cross-year NCEI HTTPS mirror SHA-256 spot-checks; distinguish HTTP 404 genuine absence from transport error (HARD STOP on any transport failure).
   - Audit every downloaded `2022–2024` file (`R13-P2-01` Arrow binary/nested guard, DATE format, Report_Type/Source_Code, coordinate tolerance `<= 0.001°`, calm wind, zero prohibited report types — HARD STOP on any unexplained format/epoch violation).
   - Stage downloaded non-empty regular files into flat read-only `eval_2022_2024/` (`0o444` files inside `0o555` dir), emit canonical `manifests/tier1c_eval_inputs_manifest.json` (no `"catalog"` key), issue separate external `custodian/tier1c_eval_grant.json` (binding all 5 exact Tier 1B digests + `authorized_inputs_ref` + `expected_prior_journal_sha256 = 0d3701e3...`) & eval-only `custodian/authority.json` (`train = null`, `eval = <grant_sha>`), lock `0o444`/`0o555`, and emit fresh timestamped `attestation/tier1c_pre_score_attestation.json` and `approved_eval_invocation.json`.
   - **Inspect Stage 1 compact receipts before launching Stage 2!**
2. **Stage 2 — Isolated Single-Shot Scorer (`run_phase2d_e1_runner.py --role eval`, `--no-auto-requeue`)**:
   - Offline execution (no archive network access), non-root `uid=1000`, fresh output directory `tier1c_eval_out/`, intact `release_journal.json` lineage (`prior_journal_sha256 = 0d3701e3...`), verifying durable pre-scoring `score_start` transition and bound `evaluation_sha256` on completion.
   - Pull ONLY compact summary/custody receipts (`< 10 MB`, never raw Parquet or multi-MB full evaluation arrays if large — extract compact scored tables & retain full `evaluation.json` locked `0o444` on `gpu2`), run independent **Tier-L Read-Only Codex (`gpt-6.3-astra @ ultra`)** audit, then submit full blind E1 Australia results to **ChatGPT Web `6.3 Astra Pro` (max)**!
   - All other locked confirmation panels (USGS/Hub'Eau/LamaH-CE/WebTRIS/PeMS) remain **STRICTLY SEALED** pending separate authorization.

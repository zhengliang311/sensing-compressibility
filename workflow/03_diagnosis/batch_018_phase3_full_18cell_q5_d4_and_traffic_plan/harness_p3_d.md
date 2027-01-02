# Neon Surgical Harness Prompt — Workstream P3-D (Pre-Registered Tier 3 Blind WebTRIS Confirmation & Labeled `robustness_only` Temporal Suite)

Reply strictly in **English**.

## 1. Strict File Whitelist & Non-Contamination Contract
- You are working inside an isolated git worktree (`work/phase3-tier3-temporal`) of `sensing-compressibility`.
- **ZERO modifications allowed** to any existing file in `sensingcompress/v2/`, `scripts/v2/`, `configs/`, `tests/`, `paper/`, or `workflow/03_diagnosis/batch_001..017/`. Every file you create MUST be strictly new (100% additive):
  1. `configs/phase3_tier3_webtris_spec.json`
  2. `sensingcompress/v2/phase3_tier3_webtris_custody.py`
  3. `scripts/v2/run_phase3_tier3_webtris.py`
  4. `scripts/v2/run_phase3_robustness_temporal.py`
  5. `tests/test_phase3_tier3_webtris.py`
- Do NOT make any live HTTP calls or touch any real data locally! All tests MUST be 100% offline synthetic/mocked.

## 2. Exact Technical Specifications

Inspect `configs/phase2d_exposure_registry.json`, `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`, `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`, `sensingcompress/v2/phase2d_adapter.py`, `scripts/v2/acquire_stage3a_webtris_dev.py`, and `sensingcompress/v2/phase2c_controls.py` thoroughly first so your custody architecture mirrors the battle-tested Rounds 13–17 standard!

### A. `configs/phase3_tier3_webtris_spec.json`
Immutable pre-registration protocol for **Tier 3 Strict Blind Future Traffic Confirmation** on `webtris_uk_2024_04_01_to_2024_06_30` (matching `configs/phase2d_exposure_registry.json` entry `webtris_uk_2024_04_01_to_2024_06_30` verbatim!):
- `"protocol_id": "phase3_tier3_webtris_v1"`
- `"registry_entry_id": "webtris_uk_2024_04_01_to_2024_06_30"`
- `"access": "sealed"` (immutable in spec; evaluation requires explicit external `--release-authorization-json` with matching freeze SHA-256!)
- `"panels"`: `["webtris_m25_L0", "webtris_major_motorways_L1", "webtris_all_active_L2"]`
- `"dev_train_window"`: `["2024-01-01", "2024-02-11"]`
- `"dev_val_window"`: `["2024-02-12", "2024-03-03"]`
- `"eval_window"`:
  - `"inclusive_date_start": "2024-04-01"`
  - `"inclusive_date_end": "2024-06-30"`
  - `"utc_half_open_window": ["2024-04-01T00:00:00Z", "2024-06-30T23:00:00Z"]`
  - `"cadence_minutes": 15`
  - `"max_complete_slots_per_site": 8732`
  - `"time_convention": "UK_Europe_London_to_UTC"`
  - `"operational_blocks"`: 3 non-overlapping 30-day UTC blocks:
    - `block_1_apr`: `["2024-04-01T00:00:00Z", "2024-05-01T00:00:00Z"]` (2,880 slots)
    - `block_2_may`: `["2024-05-01T00:00:00Z", "2024-05-31T00:00:00Z"]` (2,880 slots)
    - `block_3_jun`: `["2024-05-31T00:00:00Z", "2024-06-30T23:00:00Z"]` (2,972 slots; sum = `8,732` exact!)
- `"stage3b_primary_freeze_sha256"`: `"80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"`
- `"pems_future_status"`: `"unavailable_requires_authenticated_caltrans_login_zero_bypass"`
- `"primary_endpoints"`:
  1. **Level-1 Probabilistic Scaling Forecast (`path_a` vs `null_const_frac` & `null_size_only_hazard_matched_reg`)**: evaluate frozen Stage 3B `path_a` forecasts (`80baa188`) across all 3 WebTRIS scales (`L0/L1/L2`) on the 2024 Q2 blind window (`physical` and `equal_site_standardized`, `P2_phys`, `P2_std`, `MI`, `eps in {0.25, 0.50}`), scoring joint log loss (JLL), event log loss, conditional budget contribution, and Brier score.
  2. **Q3 Repeated-Block Operational Reliability (`Option B`, `Option A`, `all_six_max`, `latest_three_max`, `pooled_legacy`, `calibrated_lw`, `historical_d1_replay`)**: evaluate frozen training-calibrated budget declarations across the 3 independent 30-day blocks (`block_1_apr`, `block_2_may`, `block_3_jun`), reporting false feasibility (`FF`), false abstention (`FA`), excess sensors, and block-level availability shifts (primary cutoff `FF <= 0.05` on `Option B`).
  3. **Q4/Q5 Placement & Fault-Resilience Confirmation (`P2_phys`, `P2_std`, `P4_020`, `P5_block_a_opt`, `MI`, `spatial_coverage`, `random`)**: evaluate frozen training-derived orders on Q2 2024 under `0%` normal service, `20%` random persistent outages (10 paired seeds), and held-out disjoint geographic block outages!

### B. `sensingcompress/v2/phase3_tier3_webtris_custody.py` & `scripts/v2/run_phase3_tier3_webtris.py`
Mirror the exact Rounds 13–17 zero-peeking custody pattern:
1. **Strict Role Separation (3 subcommands in `run_phase3_tier3_webtris.py`)**:
   - `freeze` (Tier 3A — **DEV-ONLY**, ZERO network access, ZERO `>= 2024-04-01` access! Install `sys.addaudithook` blocking socket connects AND blocking reads of any path containing `20240401`/`2024_04`/`tier3_eval`!):
     - Reads ONLY `train.npz` and `meta.npz` of `webtris_m25_L0`, `webtris_major_motorways_L1`, `webtris_all_active_L2` (plus optional frozen Stage 3B predictions JSON for Level-1 forecasts via `phase2d_adapter.py`!).
     - Freezes: site rosters, training standardization `(mu, sd, support)`, graphs, covariance matrices, sentinel rotations, Q3 policies (`Option B`, `Option A`, `all_six_max`, `latest_three_max`, `pooled_legacy`, `calibrated_lw`, `historical_d1_replay`), Q5 placement orders (`P2_phys`, `P2_std`, `P4_020`, `P5_block_a_opt`, `MI`, `spatial_coverage`, `random`), disjoint evaluation hazard disks, and Level-1 predictions.
     - Writes `tier3a_freeze_manifest.json`, `tier3a_freeze_receipt.json` (with canonical SHA-256 `freeze_receipt_sha256`), and initializes `release_journal.json` (`event 1: tier3a_freeze_committed`, `eval_authorized: false`). Sets `0o444` read-only permissions on POSIX!
   - `acquire` (Tier 3B Stage 1 — Online Custodian ONLY, ZERO scoring!):
     - **Fail-closed gate**: Requires `--release-authorization-json` whose `expected_freeze_receipt_sha256` and `spec_sha256` match the frozen artifacts on disk AND `authorized == true`! Refuses to start if `release_journal.json` already shows a completed acquisition or if `tier3b_eval_raw/` already has `acquisition_completed.json` (`O_EXCL` write-once!).
     - Crawls ONLY the exact frozen site IDs from `webtris_all_active_L2` (note: `M25 L0` and `Major Motorways L1` are strict subsets of the UK WebTRIS inventory — crawl each unique frozen site ID ONCE and slice cleanly into `L0/L1/L2`!) for `start_date=01042024&end_date=30062024` via the public unauthenticated National Highways WebTRIS API (reusing the exact redirect-refusal, pagination verification, and backoff discipline of `acquire_stage3a_webtris_dev.py`!).
     - **Strict UK Europe/London BST -> UTC Conversion**: Every `(Report Date, Time Period Ending / Time Interval)` is converted using `zoneinfo.ZoneInfo("Europe/London")` -> UTC! Reject nonexistent or ambiguous wall times cleanly (logging exact counts in `custody_audit.json`), assert every retained timestamp lies strictly inside `[2024-04-01T00:00:00Z, 2024-06-30T23:00:00Z)` (`8,732` slots!), assert zero negative volumes, and build materialized `eval_webtris_<panel>.npz` + `custody_manifest.json` (with per-site raw `.csv.gz` SHA-256s and `eval_npz_sha256`) + append `release_journal.json` events (`custodian_acquire_started`, `custodian_acquire_completed`)!
   - `score` (Tier 3B Stage 2 — Offline Single-Shot Scorer ONLY, ZERO network!):
     - Install `sys.addaudithook` forbidding ALL network socket operations!
     - Verify `spec_sha256`, `freeze_receipt_sha256`, `release_authorization_json`, `custody_manifest.json` SHA-256s, and write-once `O_EXCL` lock (`score_attempt.lock`, refusing any second scoring attempt!).
     - Score ALL 3 endpoints (Level-1 scaling, Q3 3×30-day operational blocks, Q4/Q5 normal + 20% random outage + disjoint block outages) across `M25 L0`, `Major Motorways L1`, and `All Active L2`.
     - Write `0o444` `tier3b_evaluation.json` + `tier3b_summary.json` + finalize 5-event `release_journal.json` (`scorer_started`, `scorer_completed`, canonical journal SHA-256)!

### C. `scripts/v2/run_phase3_robustness_temporal.py`
Clean, strictly segregated evaluator for the **`V2_SEALED_WITH_LEGACY_V1_OVERLAP` (`robustness_only`)** future windows listed in `configs/phase2d_exposure_registry.json`:
- **HARD PROVENANCE GUARD**: Every output JSON MUST stamp:
  ```json
  "evidence_tier": "robustness_only_legacy_v1_overlap",
  "strict_confirmation_eligible": false,
  "registry_exposure_role": "V2_SEALED_WITH_LEGACY_V1_OVERLAP"
  ```
  and verify via `configs/phase2d_exposure_registry.json` that the requested `--registry-entry-id` has `exposure_role == "V2_SEALED_WITH_LEGACY_V1_OVERLAP"` and `approved_purpose == "robustness_only"` — **FAIL CLOSED** if someone accidentally passes a `STRICT_BLIND_SEALED`, `SEALED_AFTER_OVERLAP_AUDIT`, or `DEV_ONLY` entry!!
- Supports evaluating frozen training policies (fitted strictly on Stage 3A `train.npz` + `meta.npz`) on a supplied later-window `.npz` (or building a clean later-window `.npz` strictly from a supplied raw cache/directory for the authorized date window only: e.g. `EPA 2023–2024`, `EEA 2023–2024`, `TAMU Q4 2016`, `SimBench Q4 2016`, `WebTRIS 2024-03-04..2024-03-24`, `PeMS 2026-05-04..2026-05-10`) across repeated operational blocks (`30-day` for air/power, `7-day` for traffic):
  - Evaluates Q3 operational reliability (`Option B`, `Option A`, `all_six_max`, `calibrated_lw`, `historical_d1_replay`), Q4 placement curves (`P2_phys`, `P2_std`, `MI`, `random`), and Q5 fault resilience (`P4_020`, `P5_block_a_opt` under 20% random + block outages).
  - Writes atomic `robustness_<panel>_<registry_entry_id>.json` + `.sha256` receipt!

### D. `tests/test_phase3_tier3_webtris.py`
Fast offline synthetic pytest covering:
1. `configs/phase3_tier3_webtris_spec.json` validity, `access == "sealed"`, exact `8,732` slot partition across the 3 blocks (`2880 + 2880 + 2972 == 8732`), and alignment with `configs/phase2d_exposure_registry.json`.
2. UK `Europe/London` BST -> UTC conversion test (including normal BST timestamps in Apr–Jun 2024, out-of-window rejection for `2024-03-31` or `2024-07-01`, negative volume rejection, and DST edge handling).
3. Full offline custody lifecycle test (`freeze` -> unauthorized `acquire` MUST fail closed -> authorized mocked `acquire` -> unauthorized/repeat `score` MUST fail closed -> valid offline `score` -> exact 5-event `release_journal.json` verification & `0o444` check on POSIX).
4. `run_phase3_robustness_temporal.py` registry guard test (MUST fail closed on `webtris_uk_2024_04_01_to_2024_06_30`, `noaa_ghcnh_australia_e1_2022_2024`, and `feederbw_2024_11_to_2025_03`; MUST succeed on synthetic `tamu_and_simbench_q4_2016` and stamp `strict_confirmation_eligible: false`).

## 3. Acceptance & Reporting
Run `pytest tests/test_phase3_tier3_webtris.py -q` and `git status -s` + `git diff --stat` (verifying ZERO modified tracked files, ONLY the 5 new whitelisted files). Return a concise English engineering report with exact test counts and verified custody invariants.

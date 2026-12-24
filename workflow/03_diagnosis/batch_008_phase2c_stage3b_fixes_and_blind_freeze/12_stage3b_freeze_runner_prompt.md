# Stage 3B Blinded Rehearsal, Definitive L2 SHA-Freeze & Stage 3C Scoring CLI (`scripts/v2/run_stage3b_blind_freeze.py`)

You are implementing ONE standalone, reproducible, zero-leakage Stage 3B/3C orchestration CLI (`scripts/v2/run_stage3b_blind_freeze.py`) + comprehensive offline synthetic tests (`tests/test_v2_stage3b_freeze_runner.py`) built strictly on top of the cleared `e222ba1d` APIs (`build_stage3b_roster_and_crosswalk.py`, `export_stage3b_descriptors.py`, `scaling_protocol.py`, `exposure_ledger.py`, `run_phase2c_prescale_diagnostics.py`).

Reply strictly in **English**. Do NOT modify ANY existing file (`sensingcompress/*`, existing `scripts/v2/*`, existing `tests/*`) — ONLY create the two new files below. Do NOT make real network requests or touch real data. Do NOT leave temp files in the repo. Commit your two new files cleanly to the worktree branch when tests pass.

---

## Authorized File Whitelist
- `scripts/v2/run_stage3b_blind_freeze.py` (NEW)
- `tests/test_v2_stage3b_freeze_runner.py` (NEW)

---

## Exact CLI Contract (`scripts/v2/run_stage3b_blind_freeze.py`)

Provide 3 subcommands: `rehearsal`, `freeze`, and `score`.

### Subcommand 1: `rehearsal` (Real-Cohort Blinded End-to-End Prediction Rehearsal)
- Purpose: Satisfies Astra Pro's mandatory Stage 3B entry gate by hiding a real lower-scale L1 cohort's response partition as a concealed pseudo-target, fitting strictly on L0 panels, freezing blind predictions, proving hidden-response byte-invariance & adversarial tamper rejection, and scoring ONCE without refitting!
- Arguments:
  - `--manifest <Path>` (repeatable), `--splits-root <Path>` (repeatable)
  - `--train-mech-json <Path>` (repeatable; strictly L0 mechanistic JSONs from `run_phase2c_prescale_diagnostics.py --mode mechanistic`)
  - `--target-mech-json <Path>` (repeatable; real L1 mechanistic JSONs withheld until Phase B reveal)
  - `--train-panels <csv>` (L0 panel names), `--target-panels <csv>` (L1 panel names treated as concealed pseudo-L2 targets)
  - `--eps-ratios` (default `"0.25,0.50"`), `--placements` (default `"P2_phys,P2_std,MI"`), `--sparse-layers`, `--threads` (default `1`), `--out-dir <Path>` (required)
- Exact behavior:
  1. **Phase A (Strictly Blind — install a Python `sys.addaudithook` asserting ZERO `val.npz` file opens!)**:
     - Call `build_stage3b_roster_and_crosswalk.build_roster()` on `lower=train_panels`, `targets=target_panels` (verify `val_files_opened == 0`).
     - Call `export_stage3b_descriptors.export_panel()` on each `target_panel` using that roster (verify `val_files_opened == 0`).
     - Prepare training rows from `--train-mech-json` via `split_canonical_service_curves()`, enriching each row with canonical panel metadata (`level`, `parent_group`, `provider`, `domain`, `unit`, `variable`, `window_start`, `window_end`, `is_l2_derived_thinning=False`, `physical_station_ids` = all L0 `site_ids` from `load_panel()` so `AliasCrosswalk` verifies exact physical separation!).
     - For rehearsal targets, map their descriptor `level` to `"L2"` ONLY inside an isolated rehearsal copy (`rehearsal_original_level="L1"`, `level="L2"`) so `export_frozen_predictions_suite(..., split="l0l1_to_l2")` exercises the EXACT Stage 3B L0/L1->L2 production codepath! (Handle both novel-target and descriptive/disjoint L1 pseudo-targets cleanly; if a rehearsal L1 target shares physical sites with an L0 panel in an overlapping window, use `novel_sentinel_rotations` from `build_roster()` or record `rehearsal_mode` cleanly so zero overlap exists between train `site_ids` and target `held_site_ids`!).
     - Call `export_frozen_predictions_suite()` across `metrics=("physical", "equal_site_standardized")`, requested `placements`, and requested `eps_ratios`.
     - Verify **adversarial rejections** on copies of the frozen payload (mismatched `expected_freeze_sha256`, tampered `role`, tampered `metric`, cross-service physical-as-standardized reprojection) and record `adversarial_checks` (all `passed: True`).
     - Verify **hidden-response invariance**: confirm that the blind Phase A exported descriptors and frozen payload had `val_files_opened == 0` under `sys.addaudithook`!
     - Write `rehearsal_roster.json`, `rehearsal_descriptors.json`, `rehearsal_frozen_predictions.json`, and `rehearsal_freeze_sha256.txt`.
  2. **Phase B (Single-Shot Scoring, ZERO Refitting)**:
     - Load `--target-mech-json` outcomes (matching the exact committed rotations/metadata!), build single-service outcome records via `build_outcome_records()`, and score ONCE via `score_frozen_predictions_suite(frozen_suite, outcomes, expected_freeze_sha256=freeze_sha256)`.
     - Write `rehearsal_scored_report.json` containing the full scored suite report, `freeze_sha256`, `roster_sha256`, `val_files_opened_in_blind_phase == 0`, and `adversarial_checks`!

### Subcommand 2: `freeze` (Definitive Stage 3B L0–L1 Scaling Fit & External L2 SHA-Freeze)
- Arguments:
  - `--manifest <Path>` (repeatable), `--splits-root <Path>` (repeatable)
  - `--roster-json <Path>` (committed Stage 3B roster JSON from `build_stage3b_roster_and_crosswalk.py`, verified against `roster_sha256`)
  - `--descriptors-json <Path>` (blind Stage 3B L2 descriptor JSON from `export_stage3b_descriptors.py`, verified against `export_sha256` and `val_files_opened == 0`)
  - `--mech-json <Path>` (repeatable; strictly L0/L1 mechanistic JSONs — FAIL CLOSED with `ValueError` if ANY L2 panel appears in `--mech-json`!)
  - `--eps-ratios` (default `"0.25,0.50"`), `--placements` (default `"P2_phys,P2_std,MI"`), `--out-dir <Path>` (required)
- Exact behavior:
  1. Install a `sys.addaudithook` guaranteeing ZERO `val.npz` files are opened anywhere during `freeze`!
  2. Verify `roster_sha256` and `export_sha256`, and verify `descriptors["val_files_opened"] == 0` and `roster["val_files_opened"] == 0`.
  3. Load all `--mech-json` files; reject immediately if ANY panel has `"L2"` level (using `_panel_levels`) or is listed in `roster["prior_use_crosswalk"]` target panels!
  4. Enrich every L0/L1 training canonical curve with its exact manifest/roster metadata (`level`, `parent_group`, `provider`, `domain`, `unit`, `variable`, `window_start`, `window_end`, `raw_roster_count`, `is_l2_derived_thinning=False`, `physical_station_ids` = L0/L1 `site_ids` from `roster["lower_panel_rosters"][panel]["site_ids"]`) and split into dual single-service training records via `split_canonical_service_curves()`.
  5. Expand blind L2 descriptors via `expand_descriptor_targets(descriptors, metrics=("physical", "equal_site_standardized"), placements=..., eps_ratios=...)`.
     - Note on target separation for `export_frozen_predictions_suite(..., split="l0l1_to_l2")`: verify EVERY target panel's `held_site_ids` is disjoint from lower-panel `site_ids` when windows overlap; if a descriptive/retrospective L2 panel (e.g., `epa_us_L2` retrospective `DEV_EXPOSED`, or a nested descriptive panel whose ordinary rotations overlap L0/L1 sites on the exact same window) cannot legally pass `within_parent_extrapolation` disjoint-gauge checks alongside its own parent L0/L1 panel, handle it cleanly and transparently:
       - Specifically, separate targets into **primary disjoint/fresh targets** (passing strict `within_parent_extrapolation` against ALL L0/L1 panels, e.g., novel-sentinel `eea_europe_L2`, novel-sentinel `usgs_conus_L2_q`, disjoint `tamu_voltage_N10000`, disjoint `simbench_L2`, novel-sentinel `webtris_all_active_L2`) AND optional **retrospective/descriptive overlapping targets** (e.g., `epa_us_L2` 2022 `DEV_EXPOSED` if its ordinary rotations include `epa_ca_L0`/`epa_west_us_L1` stations — OR check whether `build_stage3b_roster_and_crosswalk.py` already gives `epa_us_L2` ordinary rotations!). Support `--include-descriptive-separate` or freeze primary targets in `stage3b_frozen_l2_predictions.json` (and if any overlapping retrospective target exists, freeze it in a clearly labeled companion `stage3b_frozen_retrospective_predictions.json` fitting on non-overlapping parent groups so ZERO silent leakage or crash occurs!).
  6. Generate `stage3c_dev_allowlist.json` from `roster["prior_use_crosswalk"]` (ONLY including panels whose exposure status passes `exposure_ledger.check_stage3c_dev_eligibility()`, strictly excluding ANY sealed status!).
  7. Write `stage3b_frozen_l2_predictions.json`, `stage3b_freeze_sha256.txt`, `stage3c_dev_allowlist.json`, and compact `stage3b_freeze_summary.json` (model counts, slice counts, training/target rosters, training denominators, L2 achievability/budget summary per target & model, `roster_sha256`, `export_sha256`, `freeze_sha256`, `val_files_opened: 0`).

### Subcommand 3: `score` (Stage 3C Frozen L2 Scoring, ZERO Refitting)
- Arguments:
  - `--frozen-predictions-json <Path>` (required)
  - `--expected-freeze-sha256 <str>` (required)
  - `--roster-json <Path>` (required)
  - `--manifest <Path>` (repeatable), `--splits-root <Path>` (repeatable)
  - `--mech-json <Path>` (repeatable; authorized Stage 3C L2 mechanistic JSONs)
  - `--out-json <Path>` (required)
- Exact behavior:
  - Verifies `roster_sha256`, reads L2 mechanistic JSONs, constructs matching outcome records via `build_outcome_records()` (using committed manifest `partition_commitment_sha256`, `roster`, and canonical metadata), and calls `score_frozen_predictions_suite(frozen_payload, outcomes, expected_freeze_sha256=args.expected_freeze_sha256)` ONCE with ZERO refitting!
  - Writes scored report JSON!

---

## Required Tests (`tests/test_v2_stage3b_freeze_runner.py`)
1. End-to-end synthetic test of `rehearsal` subcommand on nested synthetic L0 + L1 panels (verifying `val_files_opened_in_blind_phase == 0`, all adversarial checks passed, hidden L1 `val.npz` perturbation yields byte-identical `rehearsal_freeze_sha256.txt`, and Phase B scores all 12 slices × 10 models without refitting).
2. End-to-end synthetic test of `freeze` -> authorized L2 `mechanistic()` -> `score` on nested L0 + L1 + novel-sentinel L2 + retrospective `DEV_EXPOSED` L2 + `STRICT_BLIND_SEALED` L2 (verifying `freeze` opens `0` `val.npz`, rejects passing any L2 JSON in `--mech-json`, excludes `STRICT_BLIND_SEALED` from `stage3c_dev_allowlist.json`, and `score` succeeds with `expected_freeze_sha256` and rejects wrong digest).
3. Run `pytest` on `tests/test_v2_stage3b_freeze_runner.py` and `tests/test_v2_stage3b_roster_and_freeze.py` (`PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF"`, `-p no:cacheprovider -q -rs -k "not real"`, single-threaded BLAS) and verify `0 failed, 0 skipped` and `git diff --check` exit 0. Commit the 2 new files cleanly on the worktree branch.

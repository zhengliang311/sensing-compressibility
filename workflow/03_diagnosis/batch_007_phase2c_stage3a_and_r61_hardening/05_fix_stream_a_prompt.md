# Round 7 Fix Stream A — Scaling, Freeze, Exposure & Offline Test Selector Hardening

You are working in an isolated git worktree (`d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\wt_r7_fix_a`, branch `r7-fix-a`) to resolve Tier-L pre-execution audit defects **P1-01, P1-02, P1-03, P1-04, P1-05, P1-06 (exposure/audit side), P1-07, P2-04, and P2-05** cleanly and completely.

**STRICT RULES:**
- Reply **strictly in English**.
- **STRICT FILE WHITELIST (modify ONLY these 6 files — ZERO other files may be touched!):**
  1. `sensingcompress/v2/scaling_protocol.py`
  2. `sensingcompress/v2/exposure_ledger.py`
  3. `scripts/v2/audit_hpc_aliases_and_exposure.py`
  4. `tests/test_v2_phase2c_scaling_and_exposure.py`
  5. `tests/test_v2_vertical_pilot.py`
  6. `tests/test_v2_round2_hardening.py`
- Pure offline synthetic verification ONLY (`PYTHONDONTWRITEBYTECODE=1`, `pytest -p no:cacheprovider`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Read `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/04_codex_pre_exec_audit_report.md` first for exact reproduction details of every defect below.

## Required Fixes

1. **P1-01 — Reliable recovery of BOTH integer/floor AND continuous fractional/sublinear laws in `DiscreteFirstHitHazardModel` (`scaling_protocol.py`)**:
   - Tier-L reproduced failures on the 8 heterogeneous networks (`C=[60,120,200,300,420,560,680,786] -> target C=9000`) for:
     - Continuous `0.20 * C` (target first passing grid budget `1800` got `P(1800)=2.25e-9`, predicted `2700`)
     - Continuous `0.70 * C` (target `6300` got `P(6300)=0.000667`, assigned `0.9993` to no-hit because some training networks have `floor(0.70*C) < 0.70*C` so `0.70*C` is right-censored on their capped grid!)
     - Sublinear `C**0.75` (target `1800` got `P(1800)=0.2907`)
   - Root cause: passing-count regularization anchored fitted locations to the upper endpoint `b_j` of the discrete interval `(b_{j-1}, b_j]` instead of properly modeling interval-censored likelihood `F(b_j) - F(b_{j-1})` (and right-censored survival `1 - F(b_max)`) with mild regularization on parameters (not pulling away from the true continuous boundary inside `(b_{j-1}, b_j]`!).
   - Fix `DiscreteFirstHitHazardModel` cleanly (e.g., parametric/smooth interval-censored cumulative hazard or logistic/cloglog/probit cumulative-threshold hazard over `log(b)` with `log(C)` features where the exact interval likelihood is `S(b_{j-1}) - S(b_j)` for observed first-hit in `(b_{j-1}, b_j]` and `S(b_max)` for right-censored, with mild L2 regularization on slopes/scale and NO biased attraction to the upper grid point `b_j`!) while preserving:
     - `b=20` constant-count recovery (`P(20) > 0.95`, `P(first positive) < 1e-4` on mixed heterogeneous grids `60..786 -> 9,000`)
     - `floor(0.20*C)` -> high probability at `1800`
     - Continuous `0.20*C` -> high probability at `1800` (and clearly document continuous vs floor-rounded estimand!)
     - Continuous `0.25*C` -> high probability at `2700`
     - `floor(0.70*C)` -> high probability at `6300`
     - Continuous `0.70*C` -> explicitly handle right-censored training observations at `floor(0.70*C)` (note: if `0.70 * C` is non-integer on training grids capped at `floor(0.70*C)`, verify exact behavior when `0.70*C` is exact vs strictly above cap: on `C=[60,120,200,300,420,560,680,786]`, `0.70*C` is exact integer on `60,120,200,300,420,560,680` and `550.2 > 550` only on `786`! So 7/8 rows observe exact hit at `floor(0.70*C)` and only 1/8 is right-censored at `550` — with true interval/right-censoring likelihood, target `C=9000` (`0.70*9000 = 6300` exact!) MUST recover `P(6300) > 0.80`!)
     - `2*sqrt(C)` -> high probability at `450`
     - `C**0.75` -> high probability at `1800` (note `9000**0.75 = 924.02`, so on the canonical grid `[..., 450, 900, 1350, 1800, ...]` wait: check `9000**0.75`! `9000**0.75 = 924.02`, first grid point `>= 924.02` is `1350` or `1800` depending on grid fractions `[0.05=450, 0.10=900, 0.20=1800]` -> `1800`! With interval likelihood `S(b_{j-1}) - S(b_j)`, `C**0.75` fits `log(b*) = 0.75 * log(C)` cleanly and puts mass right on `(900, 1800]`, i.e., `1800`!)
   - Keep `predict_distribution`, count-support diagnostics, all-censored / single-step / constant-feature safety, and `null_size_only_hazard` working cleanly! Add unit tests covering ALL 8 synthetic laws!

2. **P1-02 — Strip ALL validation-derived response fields from target descriptors and feature lists (`scaling_protocol.py`)**:
   - Add `physical_errors`, `standardized_errors`, `physical_cells`, `standardized_sites` (plus any `errors`, `val_*`, `hit_*`, `first_hit_*`, `sustained_hit_*`, `floor_hit`, `no_hit`, `climatology_passed`, `nonmonotone_after_hit`, `evaluation_labels`) to the forbidden outcome/response field exclusion set.
   - Explicitly reject (`ValueError`) if `features` or group-effect columns include ANY forbidden validation-derived field, AND strip all forbidden fields from `target_descriptor_rows` in `export_frozen_predictions`!
   - Add Tier-L's exact regression test (`features=("log_n", "physical_cells")` with `physical_cells` changed from `100` to `300` MUST raise `ValueError`!).

3. **P1-03 — Bind complete evaluation identity into frozen predictions (`scaling_protocol.py`)**:
   - In `export_frozen_predictions`, freeze into each target's metadata (and therefore SHA-256 hash): `physical_station_ids` (sorted canonical list if supplied), `alias_components` (if supplied), `evaluation_labels` (if supplied), `window_id`, `window_start`, `window_end`, `exposure_status`/`status`, `ladder_id`, `unit`, `parent_group`, `provider`, `domain`, `eps_ratio`, `baseline_scale`, `eps_abs`, and `budgets`.
   - In `score_frozen_predictions`, strictly verify EVERY frozen identity and evaluation-window field against `observed_target_outcomes` (rejecting mismatched `window_id`, `window_start`, `window_end`, `evaluation_labels`, `physical_station_ids`, `ladder_id`, `unit`, `budgets`, etc.)!
   - Add Tier-L's exact regression test: exporting a 2022 target and attempting to score it against a 2018 window with the same target ID MUST raise `ValueError`!

4. **P1-04 — Enforce frozen `eps_abs` during scoring (`scaling_protocol.py`)**:
   - In `score_frozen_predictions`, reject any observed outcome whose `eps_ratio` or `baseline_scale` disagrees with the frozen `eps_abs` (within `rtol=1e-12, atol=1e-12`) AND extract first-hit using the frozen `eps_abs` directly!
   - Add Tier-L's exact regression test (`eps_abs=0.25` frozen, scoring with `eps_ratio=0.45` MUST raise `ValueError`!).

5. **P1-05 — Strict confirmation enforces `exposure_status` whitelist & alias propagation (`exposure_ledger.py`)**:
   - Check `exposure_status` alongside `status` and `embargo_status` in BOTH `AliasCrosswalk` strictest-status propagation AND `check_transfer_split_leakage(..., strict_confirmation=True)`!
   - If a registered eligible window carries `exposure_status="DEV_EXPOSED"` (or `DEV_ONLY`, or unapproved `CONDITIONAL_SEALED`, or `UNREGISTERED`), `strict_confirmation=True` MUST reject it!
   - Add Tier-L's exact regression test!

6. **P1-06 — Canonical physical identifier normalization & electrical bus namespacing (`exposure_ledger.py`, `audit_hpc_aliases_and_exposure.py`)**:
   - Normalize source-qualified IDs consistently in `_station_key` (e.g., if `station_id` already contains `"::"` or `":"`, do NOT double-prefix with `provider:`! Normalize single-colon `provider:id` and double-colon `provider::id` consistently to canonical `provider::id` when `provider` matches, so `webtris:735` == `webtris::735` and `usgs-l1` with `usgs::001` == `usgs-l2` with `usgs::001`!).
   - In `AliasCrosswalk`, resolve explicit aliases asymmetrically: if record A specifies `alias="provider::B"` (or `alias_component="provider::B"`) referencing record B's canonical `station_id`, join A and B into the SAME physical component even if record B does not list A!
   - In `audit_hpc_aliases_and_exposure.py`, namespace electrical bus IDs by panel/network (e.g., `f"{panel_id}::bus_{sid}"` for SimBench and TAMU) so distinct SimBench networks (L0/L1/L2) do not falsely collide on local integer bus IDs!
   - Add explicit regression tests for all 4 cases from Tier-L P1-06!

7. **P1-07 — Enforce panel harmonization inside shared scaling split paths (`scaling_protocol.py`)**:
   - Call `exposure_ledger.validate_panel_harmonization` on the combined training + target rows (for all rows carrying `ladder_id`/`parent_group` and `unit`) inside the shared split-validation helper called by BOTH `evaluate_scaling_protocol` and `export_frozen_predictions`!
   - Add Tier-L's exact regression test: TAMU `MW` L0 training row + `pu` L2 target sharing `ladder_id="F5_tamu"` MUST raise `ValueError` in `export_frozen_predictions` and `evaluate_scaling_protocol`!

8. **P2-04 & P2-05 — Pure offline `-k "not real"` test selector & Round 7 strict/rotation regression tests (`test_v2_vertical_pilot.py`, `test_v2_round2_hardening.py`, `test_v2_phase2c_scaling_and_exposure.py`)**:
   - Mark the 9 historical-data tests in `tests/test_v2_vertical_pilot.py` and `tests/test_v2_round2_hardening.py` with `@pytest.mark.real` (or add `real` to their test mark/condition so `pytest -k "not real"` cleanly deselects ALL real/historical-archive tests and runs 100% pure offline synthetic with 0 skips!).
   - Add Round 7 strict-confirmation tests in `tests/test_v2_phase2c_scaling_and_exposure.py` using an eligible training window against `UNREGISTERED` and `lamah_ce_2016_2017_locked` targets.

## Verification

Run:
1. `pytest -p no:cacheprovider -q tests/test_v2_phase2c_scaling_and_exposure.py`
2. Full offline suite (`tests/test_v2_*.py -k "not real"`) verifying 0 failures, 0 skipped, and that `git status --short` shows ONLY files within the 6-file whitelist!
3. Report concise summary with exact numerical probabilities for all 8 synthetic scaling laws.

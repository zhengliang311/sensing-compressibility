# Round 7 Stream 7A — Round 6.1 Scaling Protocol & Exposure Ledger Closure (`R6.1-P1-01`, `R6.1-P1-02`)

Please implement the exact Round 6.1 fixes for `R6.1-P1-01` and `R6.1-P1-02` prescribed in `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Review.md` and reproduced by `Round6_PathA_Probes.py`.

**Language & Strict File Whitelist Rules**:
- Respond strictly in **English**.
- You may ONLY edit these 3 files (zero edits outside this whitelist!):
  1. `sensingcompress/v2/scaling_protocol.py`
  2. `sensingcompress/v2/exposure_ledger.py`
  3. `tests/test_v2_phase2c_scaling_and_exposure.py`
- Do NOT touch any locked confirmation windows, `batch_001`..`batch_006` artifacts, or run any remote/real-data jobs.
- Preserve backwards compatibility where safe, update affected tests in `test_v2_phase2c_scaling_and_exposure.py`, and verify the full offline v2 suite (`-k "not real"`, `-p no:cacheprovider`) passes with 0 failures and 0 skips.

---

## Exact Required Fixes

### 1. Global Budget Grid & `floor_hit` Semantics (`scaling_protocol.py`)
- Update `canonical_budget_grid(n_candidates, fractions=(0.05, 0.10, 0.20, 0.30, 0.50, 0.70), abs_anchors=(0, 1, 2, 5, 10, 20, 40), ...)`:
  - Default `abs_anchors = (0, 1, 2, 5, 10, 20, 40)` globally (keeping `0` strictly separate as `zero_anchor = 0`, positive anchors `1, 2, 5, 10, 20, 40`).
  - **Enforce the operational fractional ceiling on ALL positive anchors too**: when `fractions` is non-empty, compute `op_cap = floor(max(fractions) * n_candidates)` (bounded to `<= n_candidates`), and filter ALL positive budgets to `1 <= b <= op_cap`! (Verify at `C = 50` with `max(fractions) = 0.70`: `op_cap = 35`, so `40` is excluded and `max(effective_budgets) <= 35`!) When `fractions` is empty (`()`), cap positive anchors at `n_candidates`.
- Fix `extract_first_hit_outcome`:
  - Define `floor_hit = bool(positive_hit_index == 0)` (NOT `hit_index == 0` on a zero-inclusive input grid!).
  - Verify counterexample: `extract_first_hit_outcome([0, 5, 10], [1.0, 0.2, 0.3], 0.25, 1.0)` MUST return `climatology_passed=False`, `positive_hit_index=0`, `first_hit_budget=5`, and **`floor_hit=True`**!

### 2. Count- & Interval-Width-Aware Regularized First-Hit Hazard (`scaling_protocol.py`, closes `R6.1-P1-01`)
- Reproduce and close Astra Pro's exact counterexample from `Round6_PathA_Probes.py`:
  - 8 training networks (`n_candidates = 60, 100, 120, 172, 250, 320, 555, 786`), every network first passes at **exact count `b = 20`** on the mixed grid (`anchors=(0,1,2,5,10,20,40)` + `fractions=(0.05..0.70)`), predicting on `n_candidates = 9,000`: the old ordinal-position hazard predicted `P(first positive) = 0.7120`, `P(20) = 0.0067`!
- Replace the ordinal-position-only hazard in `DiscreteFirstHitHazardModel` with a **count- and interval-width-aware regularized discrete-time survival / first-hit model**:
  - Model conditional first-hit hazard at each budget interval `(b_prev, b_j]` (with `b_0 = 0` for the first positive step) as a regularized function of the **actual numerical budget geometry** (e.g., smooth basis / spline or piecewise-linear / log-count + interval-width `log(b_j)` and `log((b_j - b_prev) / max(b_j, 1))` or discrete cumulative log-count hazard increments $\Delta H_j = \exp(\eta_j) \cdot \text{step\_width}_j$ / cloglog hazard on `log(b_j)` + interval width!) plus historical network covariates (`log_n`, `log_deff`, `c_sigma`, `missing_rate`, etc.), carefully avoiding algebraically redundant collinear combinations (`log_b`, `log_n`, and `log(b/n)` simultaneously!).
  - Specifically, make sure a **count-based** law (`b* = const`, e.g., `b* = 20`), a **fraction-based** law (`b* = c * N`), AND a **sublinear power law** (`b* = c * N^beta`, `0 < beta < 1`) are ALL accurately recoverable across heterogeneous mixed grids (`60..786 -> 9,000`)!
  - Explicitly record `at_risk_counts` (or supported count range `[b_min_supported, b_max_supported]` and number of training rows at risk in each count bin) and ensure steps with **zero training observations at risk** NEVER silently receive an unregularized `0.0 -> 0.5` conditional hazard!
  - Retain an optional `mode="ordinal"` legacy sensitivity if helpful, while making the count-/interval-aware model the default `DiscreteFirstHitHazardModel`.
  - Add an **architecture-matched `null_size_only_hazard`** comparator alongside `null_const_frac`, `null_const_count`, and `null_size_only` (AFT) in `fit_null_comparators`.
  - Explicitly freeze the default primary predictor feature list for `CensoredAFTScalingModel` (e.g., `("log_n", "log_deff", "c_sigma", "missing_rate")` when available, flagging/warning when only `log_n` is supplied so it never silently masquerades as distinct from `null_size_only`).

### 3. Split Within-Parent Extrapolation vs Independent Transfer, Strict Positive Eligibility, TAMU Guard & Canonical IDs (`exposure_ledger.py`, closes `R6.1-P1-02`)
- Fix ALL 4 reproduced counterexamples from `Round6_PathA_Probes.py`:
  1. **Two Explicit Transfer Modes** in `check_transfer_split_leakage` (and `evaluate_scaling_protocol`):
     - `mode="independent_transfer"` (default for `lopo`, `loprovider`, `lodomain`): strictly enforces disjoint `parent_group`, `provider`/`domain` as applicable, `physical_alias_component`, `physical_station_ids`, and `evaluation_labels`.
     - `mode="within_parent_extrapolation"` (used for `l0l1_to_l2`): permits shared `parent_group` / shared physical infrastructure across scales ONLY while enforcing **disjoint evaluation keys at `physical_alias × variable × time` resolution**! Specifically:
       - If two network summaries share a parent with **different stations OR disjoint evaluation time windows** (`2018` vs `2022`), `within_parent_extrapolation` MUST **ACCEPT** them!
       - If two network summaries share identical `(station_id, variable, overlapping window)` (or overlapping `evaluation_labels`), `within_parent_extrapolation` MUST **REJECT** them (even when `allow_nested_within_parent=True`!)!
  2. **Positive Stage-Specific Eligibility under `strict_confirmation=True`**:
     - `UNREGISTERED` window IDs (missing or not in `DEFAULT_EXPOSURE_LEDGER`) MUST be **REJECTED** (`ValueError`) under `strict_confirmation=True`!
     - `CONDITIONAL_SEALED` (e.g., `lamah_ce_2016_2017_locked`) MUST be **REJECTED** under `strict_confirmation=True` unless explicit stage authorization (`allow_conditional_windows=frozenset(...)`) is passed! Only explicitly `SEALED_ELIGIBLE` / `STRICT_BLIND_SEALED` (when authorized for confirmation stage) pass!
  3. **TAMU Harmonization Guard**:
     - `validate_panel_harmonization` MUST **REJECT** mixed `MW` and `pu` sharing the same `ladder_id` EVEN WHEN `harmonized_quantity_split=True`! Mixed physical quantities require **distinct `ladder_id` values** (e.g. `tamu_load_mw` vs `tamu_voltage_pu`).
  4. **Separate Canonical Physical Identity from Geographic Proximity Dependence**:
     - In `AliasCrosswalk`, expose BOTH `physical_components` (exact source-qualified canonical IDs + explicit `reach_id`/`alias_component` joins — NEVER collapsing 735 WebTRIS stations into 18 or SimBench into 1!) AND `spatial_block_components` (optional transitive geographic proximity `max_km` for spatial-dependence stress testing, clearly distinguished from physical gauge identity!).

### 4. Prospective Two-Entry-Point Prediction Freeze (`scaling_protocol.py`, closes `R6.1-P1-02`)
- Add two clean prospective entry points:
  1. `export_frozen_predictions(train_rows, target_descriptor_rows, *, split="l0l1_to_l2", model_spec=..., require_thinning_provenance=True, strict_confirmation=False)` -> rejects any target row containing hidden outcome fields (`hit_index`, `first_hit_budget`, `positive_hit_index`, `errors`, `climatology_passed`, `no_hit`) so target labels CANNOT be seen during fitting; fits Path A hazard, Path B AFT, and all null comparators (including `null_size_only_hazard`) strictly on `train_rows`; computes full predictive distributions (per-grid probabilities, no-hit probability, expected log-budget) for EVERY eligible target row; and returns a JSON-serializable payload with canonical `freeze_sha256` digest!
  2. `score_frozen_predictions(frozen_payload, observed_target_outcomes)` -> verifies `freeze_sha256` tamper-check first (raising `ValueError` on any tampering!), then evaluates log-likelihood, calibration, MAE/RMSE, and null contrasts on `observed_target_outcomes` WITHOUT refitting!
- Add a deterministic regression test proving that **perturbing hidden target labels produces byte-identical `export_frozen_predictions` output and `freeze_sha256`**!

---

## Mandatory Verification Before Finishing
1. Run `pytest -p no:cacheprovider -q tests/test_v2_phase2c_scaling_and_exposure.py` -> **0 failures, 0 skips**, explicitly locking down EVERY Astra Pro counterexample (`b=20` constant-count recovery on `60..786 -> 9,000` mixed grid, constant-fraction recovery, sublinear recovery, `C=50` cap `<= 35`, `floor_hit=True` on `[0,5,10]`, zero at-risk unsupported steps, all 4 `split_guards` cases, TAMU same-ladder rejection, canonical vs spatial proximity separation, and `export_frozen_predictions` byte-invariance).
2. Run the full offline v2 suite (`tests/test_v2_*.py -k "not real"`, `-p no:cacheprovider`) -> **0 failures, 0 skips**.
3. Report exact numerical results (including new `P(20)` on Astra Pro's `b=20` `60..786 -> 9,000` test!) in English.

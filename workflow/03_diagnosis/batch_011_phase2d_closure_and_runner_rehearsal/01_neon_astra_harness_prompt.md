# Round 11 Neon Surgical Harness Prompt — Tier-W P1-01..P1-05 Closure, P2-01/P2-02 & Isolated Runner Rehearsal (Codex `gpt-6.3-astra @ ultra`, `workspace-write`)

Reply strictly in **English**.

## Objective
Close **ALL 5 Tier-W P1 release conditions (`R11-P1-01`..`R11-P1-05`)**, incorporate both Tier-W P2 reporting refinements (`P2-01`, `P2-02`), and build + rehearse the isolated offline Phase 2D runner (`Round10_TierW_Review.md` §2–§4) so that **EVERY ONE of the 5 synthetic counterexamples in `workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/web_attachments/Round10_TierW_Checks.py` is deterministically REJECTED with `ValueError`**, while maintaining:
- **100% Python 3.10+ compatibility** (`timezone.utc`, trailing-`Z` ISO 8601 handling — NO Python 3.11-only APIs like `datetime.UTC`!).
- **ZERO bytes modified** in `sensingcompress/v2/phase2d_adapter.py`, ALL 16 frozen Stage 3B scientific files (`745e96da`), and ALL 471 tracked historical files in `workflow/03_diagnosis/batch_001`–`batch_010`!
- **ZERO external downloads, ZERO E1 Australia station inventories/observations, and ZERO real `val.npz` reads (`PHASE2D_DATA_ACCESS: SEALED`)!**

Read `workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/web_attachments/Round10_TierW_Review.md` and `Round10_TierW_Checks.py` directly before editing so every exact counterexample is covered.

---

## Strict File Whitelist (ONLY These Files May Be Created or Edited)
**Editable Round 10 Files (8):**
1. `sensingcompress/v2/phase2d_registry.py`
2. `sensingcompress/v2/phase2d_e1_harness.py`
3. `configs/phase2d_exposure_registry.json`
4. `configs/phase2d_e1_australia_spec.json`
5. `docs/phase2d_e1_australia_preregistration_v1.md`
6. `scripts/v2/verify_phase2d_preregistration.py`
7. `tests/test_v2_phase2d_registry.py`
8. `tests/test_v2_phase2d_protocol.py`

**New Standalone Phase 2D Runner & Rehearsal Files (3):**
9. `sensingcompress/v2/phase2d_runner.py`
10. `scripts/v2/run_phase2d_e1_runner.py`
11. `tests/test_v2_phase2d_runner_rehearsal.py`

**HARD ANTI-DRIFT BAN**:
- Do NOT edit `sensingcompress/v2/phase2d_adapter.py` (keep bit-exact `0.0` `gpu2` parity receipt `stage3b_primary_adapter_parity_receipt_v2.json` unchanged and valid!).
- Do NOT edit ANY frozen Stage 3B/3C file (`data_loading.py`, `decoders.py`, `exposure_ledger.py`, `phase2a.py`, `phase2b.py`, `phase2c_controls.py`, `placement.py`, `prior_forecast.py`, `receipts.py`, `representation.py`, `scaling_protocol.py`, `transformer_d4.py`, `run_stage3b_blind_freeze.py`, `run_phase2c_prescale_diagnostics.py`, `build_stage3b_roster_and_crosswalk.py`, `export_stage3b_descriptors.py`) or ANY file under `batch_001`–`batch_010`.
- Keep `access: "sealed"` and all 4 official NOAA GHCNh v1.1.0 documentation SHA-256 hashes verbatim.

---

## Mandatory Specifications & Closure Tests

### 1. `R11-P1-01` — Bind Access Decisions to Committed Release & Multi-Unit Cross-Host Journal (`phase2d_registry.py`, `configs/phase2d_exposure_registry.json`, `verify_phase2d_preregistration.py`)
1. **Normalized Station IDs**:
   - In `_station(namespace, value)`: strip surrounding whitespace AFTER splitting `namespace:local` AND AFTER `removeprefix(":")` BEFORE checking `value.lower().startswith("usgs-")`; reject any internal whitespace inside `namespace` or local `value` (or normalize/reject malformed whitespace) while preserving meaningful leading zeros! Confirm `["001", "usgs:: USGS-001"]` raises `ValueError("Duplicate...")`!
2. **Exact Purpose Equality**:
   - In `authorize_phase2d_request`: require exact equality **`request["purpose"] == _PURPOSE[role]`** (NEVER silently downgrade a `"strict_confirmation"` request to `"conditional_confirmation"`!). Thus `LamaH` (`CONDITIONAL_SEALED`) MUST raise `ValueError` when `purpose == "strict_confirmation"` even if `allow_conditional={lama}` and `degimpact_excluded=True`, and succeeds ONLY when `purpose == "conditional_confirmation"` + opt-in + `degimpact_excluded=True`!
   - Also validate optional `overlap_audit_receipt` (if present for `SEALED_AFTER_OVERLAP_AUDIT`, verify its canonical SHA matches `overlap_audit_sha256` and `receipt["status"] == "passed"` and `receipt["overlap_count"] == 0`). Keep `require_source_sha256=True` as default.
3. **Committed Registry Digest Pin & Traffic Half-Open UTC Windows**:
   - In `configs/phase2d_exposure_registry.json`, add explicit dual-calendar half-open UTC bounds & slot counts under `constraints` for:
     - `webtris_uk_2024_04_01_to_2024_06_30`: `interval_semantics: "interval_start"`, `utc_half_open_window: ["2024-04-01T00:00:00Z", "2024-06-30T23:00:00Z"]`, `cadence_minutes: 15`, `max_complete_slots_per_site: 8732` (explicitly excluding the first BST hour).
     - `pems_d4_2026_05_11_to_2026_05_31`: `interval_semantics: "interval_start"`, `utc_half_open_window: ["2026-05-11T08:00:00Z", "2026-06-01T00:00:00Z"]`, `cadence_minutes: 5`, `max_complete_slots_per_site: 5952` (explicitly excluding the last 8 PST hours).
   - Compute the new canonical `REGISTRY_SHA256` and pin it in `scripts/v2/verify_phase2d_preregistration.py`. Add `expected_registry_sha256=None` to `check_registry(path, *, expected_registry_sha256=None)` (if provided, raise `ValueError("Registry digest mismatch")` when computed SHA differs — `verify_phase2d_preregistration.py check-registry` ALWAYS passes `expected_registry_sha256=REGISTRY_SHA256` so a modified 2030 copy is rejected!).
4. **Separate Training Allowlist Validator (`authorize_phase2d_training_request(registry, request, *, expected_registry_sha256=None)`)**:
   - Because `authorize_phase2d_request` expressly forbids training, add `authorize_phase2d_training_request` requiring `role="train"`, `purpose="training"`, valid `source_sha256`, exact product/quantity/unit/time_convention match, and verifying that `min_ts..max_ts` (on BOTH provider-local and UTC calendars) lie strictly inside `dev_model_provenance` (`train_start..train_end`) and strictly disjoint from EVERY outcome interval across all intersecting entries/aliases (rejecting evaluation dates or mixed period-of-record files!).
5. **Authoritative Multi-Unit Cross-Host Release Journal (`validate_release_namespace` + `CrossHostReleaseJournal`)**:
   - Key attempt histories by **`(unit_id, role)`** (every attempt requires nonempty string `unit_id`, e.g. `"noaa_ghcnh_australia_e1"`, `"usgs_conus_L2_q"`, etc.; multiple distinct preregistered experiment units coexist cleanly in one journal under `release_id == "phase2d_e1_australia_v1"`!).
   - Valid attempt statuses: `{"ready", "completed", "failed", "infeasible_insufficient_common_sites"}` where `"infeasible_insufficient_common_sites"` is permitted ONLY for `role == "train"` (terminal stop; if a unit's train ends in `"infeasible_insufficient_common_sites"`, ANY `eval` attempt for that `unit_id` MUST be rejected with `ValueError`!).
   - Allow a valid **train-only prefix** (do NOT raise `"Missing evaluation record"` when a manifest contains valid train-only attempts!).
   - Enforce immutable **train -> freeze -> attestation -> first_outcome_access -> eval** linkage & chronology:
     - Completed `train` MUST carry `ended_at` (explicit timezone ISO), `forecast_sha256` (64-hex), `freeze_receipt_sha256` (64-hex), and `freeze_committed_at` (explicit timezone ISO, with `ended_at <= freeze_committed_at`).
     - Any `eval` attempt MUST reference the same `unit_id`'s completed `train`, carry `forecast_sha256 == train["forecast_sha256"]`, `freeze_receipt_sha256 == train["freeze_receipt_sha256"]`, `first_outcome_access_at`, `score_start`, and `pre_score_attestation` with matching `train_attempt_id`, `eval_attempt_id`, `release_id`, `unit_id`, `forecast_sha256`, `freeze_receipt_sha256`, `forecasts_frozen=True`, `outcomes_sealed_at_freeze=True`, and `attested_at`!
     - Enforce strict chronology: `train.ended_at <= train.freeze_committed_at <= att.attested_at < eval.first_outcome_access_at <= eval.score_start`!
     - Forbid replaying a completed `eval` attempt for the same `unit_id`; allow only trailing `ready` finalization per `(unit_id, role)` and byte-identical technical recovery (`score_start > previous.score_start` and `attested_at >= previous.score_start`).
   - Implement `CrossHostReleaseJournal(journal_path, release_id=RELEASE_ID)` with atomic `O_CREAT | O_EXCL` lockfile + atomic `os.replace` writes (`reserve_attempt(...)`, `finalize_attempt(...)`, `snapshot()`), proving two competing processes cannot both reserve the same `(unit_id, role)`, stale `prior_journal_sha256` is rejected, and `journal_sha256` chains every committed transition!

---

### 2. `R11-P1-02` — GHCNh Raw Schema Completeness, Co-Present Alias Reconciliation & Raw Pre-QC Duplicate Check (`phase2d_e1_harness.py`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`)
1. **Reconcile ALL Co-Present Metadata Aliases**:
   - In `normalize_ghcnh_v110_row(raw_row)`: for every metadata group in `GHCNH["station_metadata"]` (`station_name`, `latitude`, `longitude`, `elevation`), inspect ALL aliases present in `raw_row`. If `> 1` alias is present and their values disagree (for numeric `latitude`/`longitude`/`elevation`, compare `float(val)` with `isfinite` and exact equality `abs(a - b) <= 1e-12`, rejecting `Longitude=132` vs `LONGITUDE=145`; for strings, compare `.strip()`), raise `ValueError("Conflicting co-present GHCNh metadata aliases")`!
2. **Require ALL 5 Provenance Columns for ALL 3 Variables**:
   - Require every `(column, attr)` for `column in ("sea_level_pressure", "temperature", "wind_speed")` and `attr in ("Measurement_Code", "Quality_Code", "Report_Type", "Source_Code", "Source_Station_ID")` to be present as keys in `raw_row` (even if cell values are `None` or `""`!). Missing `wind_speed_Measurement_Code` MUST raise `ValueError`!
3. **Ancillary-Only Rows**:
   - After verifying `Station_ID` (FIPS `AS`), explicit UTC `DATE`, complete schema columns, metadata alias agreement, and zero prohibited report types (`FM13/FM14/FM18/BOGUS` anywhere on the row), if ALL 3 required variable values are missing (`None`, `""`, `"NaN"`, `NaN`, `99999`) AND ALL 3 `*_Report_Type` values are empty/null, mark `row["ancillary_only"] = True` (with `row["report_type"] = None`, `row["source"] = None`) so `align_reports` deterministically skips ancillary-only rows (still checking coordinates if present!). Document this explicitly in spec & preregistration doc.
4. **Canonical Pre-QC Raw Record Fingerprint Comparison**:
   - Store canonical pre-QC raw field values (`raw_values`) AND full `raw_attributes` AND a deterministic `raw_record_fingerprint` (SHA-256 over canonical JSON of `station_id`, normalized UTC timestamp, coordinates/elevation if present, pre-QC raw tokens/floats for all 3 variables, and all `3 x 5` provenance attributes) on every normalized row.
   - In `align_reports`: deduplicate `(station_id, stamp, priority)` by comparing **`raw_record_fingerprint` BEFORE QC masking** (falling back to full canonical pre-QC tuple when non-GHCNh synthetic unit rows omit `raw_record_fingerprint`)! Two rows with conflicting raw temperatures (`-5` vs `+40`, even when both have `Quality_Code="3"`!) OR different `Source_Station_ID` MUST raise `ValueError("Conflicting duplicate report")`! Preserve exact input-order invariance!

---

### 3. `R11-P1-03` + `P2-01` — Unified Level-1 Zero-Anchor Climatology, Mask-Digest & External Forecast Binding, and Descriptive Level-2 Prior Scoring (`phase2d_e1_harness.py`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`)
1. **Mandatory External Forecast SHA Verification**:
   - Update `evaluate_level1_scaling_transfer(frozen, outcomes, *, expected_freeze_sha256)`: require `expected_freeze_sha256` to be a valid 64-hex string (reject `None` or mismatch!) and call `sc._verify_freeze_digest(frozen, expected_freeze_sha256)`.
2. **Common Zero-Anchor & Mask-Digest Enforcement Across All 3 Placements**:
   - Require every outcome dict `outcomes[v, service, placement, rotation]` to supply:
     - `decoder == "D1"`
     - `baseline_scale` (float matching `p["baseline_scale"]` within `1e-12`)
     - `target_mask_sha256` (valid 64-hex string identifying the exact realized `(EVAL_TICKS, n_held)` target evaluation mask!)
     - `installation_order_sha256` (when `p` carries `"installation_order"`, must equal `sc.canonical_sha256(p["installation_order"])`!)
     - `valid_ticks`, `budgets`, `errors`
   - Across the 3 placements (`P2_phys`, `P2_std`, `MI`) for each `(v, service, rotation)`:
     - Verify identical `target_mask_sha256`, identical `valid_ticks`, identical `baseline_scale`, AND identical zero-anchor error `errors[0]` (when `errors is not None`; and if one placement's `errors` is `None` while another is finite, require `zero_anchor_error` to match or reject inconsistent unscorable-vs-scorable zero anchors unless explicit missingness reason is documented — specifically, if two placements both provide `errors`, `abs(errors_a[0] - errors_b[0]) > 1e-12` MUST raise `ValueError("Inconsistent zero-anchor error across placements")`!).
     - Compute ONE shared `climatology_passed` boolean per `(v, service, rotation, eps_ratio)` from that common zero-anchor error and reuse it across all 3 placements!
   - Reject the exact `Round10_TierW_Checks.py` `P1-03` counterexample (`errors[0] = 0.1` on `P2_phys` rot 0 vs `1.0` on `P2_std`/`MI` rot 0), shifted masks with identical tick counts (different `target_mask_sha256`), and mismatched `baseline_scale`!
3. **P2-01 — Descriptive Design-Only Level-2 Prior Scoring**:
   - On the EXACT same evaluable positive-grid targets scored for Level 1, score `level2_prior(capacity, eps_ratio)` descriptively (`first_hit_log_loss`, `achievability_brier`, `interval_coverage`, `open_intervals`, `mean_finite_width`, per-variable & equal-variable macro) and return it under `result["level2_prior_descriptive"]` without changing the registered `path_a` vs 2-null pass/fail rule!

---

### 4. `R11-P1-04` — Realized G3 Budget Vector, Window & Full Manifest Binding on All 38 Blocks (`phase2d_e1_harness.py`)
1. **Manifest Commitments in `freeze_g3_policies`**:
   - Extend `freeze_g3_policies(origins, raw, budgets, training_scale, activity, graph_weight, *, n_candidates, variable=None, rotation=0, held_site_ids=None, candidate_site_ids=None, installation_orders=None)`:
     - Validate `held_site_ids`, `candidate_site_ids`, and `installation_orders` (when supplied — and make `freeze_g3_bundle(...)` or require them cleanly so every frozen G3 object records `variable`, `rotation`, `n_candidates`, `held_site_ids_sha256`, `candidate_site_ids_sha256`, `installation_prefix_sha256` = `{layout: sc.canonical_sha256(order[:max(budgets)])}` for all 3 layouts, AND `forecast_sha256` over the canonical frozen payload!).
     - Verify `len(order) >= max(budgets)` for every layout order in `G3["layouts"]` and disjointness of `held_site_ids` and `candidate_site_ids`!
2. **Full Realized Verification Across ALL 38 Blocks in `evaluate_g3_decision_sufficiency`**:
   - Update `evaluate_g3_decision_sufficiency(forecasts, observations, *, rotation=0, expected_forecast_sha256)`:
     - Require valid 64-hex `expected_forecast_sha256` matching the canonical SHA-256 of the frozen 3-variable G3 `forecasts` bundle!
     - For EVERY variable and EVERY ONE of the 38 blocks (`36` full evaluation blocks + `partial` + `shift`), require `observations[v][block_key]` to be a structured dict carrying:
       - `budgets`: validated via `_g3_budgets(block["budgets"], frozen["n_candidates"])` (strictly rejecting `N`-grids, permuted grids, or missing `budgets`!)
       - `window`: matching `(block_key[0].isoformat(), block_key[1].isoformat())` or `block_key`
       - `variable`: `== v`
       - `rotation`: `== rotation` (and matching `frozen["rotation"]`)
       - `training_scale`: within `1e-12` of `frozen["training_scale"]`
       - `held_site_ids_sha256`: `== frozen["held_site_ids_sha256"]`
       - `candidate_site_ids_sha256`: `== frozen["candidate_site_ids_sha256"]`
       - `installation_prefix_sha256`: exact dict match against `frozen["installation_prefix_sha256"]`
       - `target_mask_sha256`: valid 64-hex string
       - `curves`: mapping `{layout: 1D array of len(budgets)}` for all 3 layouts!
     - Directly reject the exact `Round10_TierW_Checks.py` `P1-04` counterexample (`C=300` realized `N`-grid `max=210` supplied against `C=270` frozen decisions), missing metadata, permutations, and rotation swaps across ALL 38 blocks!

---

### 5. `R11-P1-05` + `P2-02` — Distance-Constrained 8-NN Rewiring, Complete G4 Specification & Exact Installed-Loss Intersection, G2/G4 Rotation Weighting, & Modern Vintage Framing (`phase2d_e1_harness.py`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`)
1. **Distance-Constrained Rewiring (`build_8nn_geodesic_graph`, `distance_constrained_rewire`)**:
   - Implement `haversine_km_matrix(coordinates)` (mean Earth radius `6371.0088 km`).
   - Implement `build_8nn_geodesic_graph(site_ids, coordinates, *, k=8)`: symmetrized `k`-NN graph (edge `(i,j)` exists if `j` in `i`'s `k` nearest or `i` in `j`'s `k` nearest, ties broken deterministically by lexical `site_id`), with Gaussian kernel weights `w_ij = exp(-(d_ij / d_med)^2)` where `d_med` is median positive undirected edge distance!
   - Implement `distance_constrained_rewire(adj, distances, seed, *, n_bins=5, min_changed_fraction=0.50, max_attempts_factor=40)`:
     - Partition undirected edges into `n_bins=5` quantile distance bins (sorted deterministically by `(distance, u, v)`).
     - Perform double-edge swaps ONLY when: (a) new edges do not already exist and have no self-loops, (b) BOTH new edges fall into the **exact same pair of distance bins** as the two removed edges (preserving exact distance-bin histogram AND keeping every rewired edge inside its bin's distance interval — never turning a 2-step ring edge into a 20-step chord!), AND (c) connected component membership is preserved!
     - Reassign original edge weights matched within each distance bin (deterministic rank/order mapping within bin).
     - Return `dict(status="ok" | "unresolved_insufficient_mixing", adjacency=..., accepted_swaps=..., attempted_swaps=..., changed_edge_fraction=..., max_edge_distance_before=..., max_edge_distance_after=..., bin_counts_before=..., bin_counts_after=..., components_preserved=True)`. If `changed_edge_fraction < min_changed_fraction`, set `status="unresolved_insufficient_mixing"` and `adjacency=None` (**ZERO unconstrained fallback!**).
   - Pin all parameters (`k=8`, `weight_rule="gaussian_median_edge_distance"`, `distance_bins=5`, `seeds=20261223..20261247` (`25` seeds), `min_changed_fraction=0.50`, `fallback=None`) in `configs/phase2d_e1_australia_spec.json` and `docs/phase2d_e1_australia_preregistration_v1.md`!
2. **G4 Resilience Complete Specification & Exact Intersection Verification**:
   - Pin in `configs/phase2d_e1_australia_spec.json` and `docs/phase2d_e1_australia_preregistration_v1.md`:
     - `rotation_weighting: "equal_across_rotations"` for BOTH **G2** and **G4**.
     - G4 training redundancy selection: evaluate `redundancy in [0, 0.05, 0.20]` strictly on training-only (`2018–2021`) paired 7-day outage-week normalized RMSE (`train_seed_start=20260101`, `train_seed_count=100`, disjoint from evaluation seeds `20270101..20270200`) with identical family/severity weights; leverage computed from retained training basis of dimension `K = ceil(0.10 * N_supported)`; normal service compared on full evaluation horizon; stress contrast computed strictly over each scenario's 7-day outage window with identical targets, masks, D1 decoder, and candidate footprint!
   - In `evaluate_g4_resilience(rows)`:
     - Require `coordinates`, `training_basis` (2D `(C, K)` with `K == ceil(0.10 * n_supported)` when `n_supported` is supplied, and positive row-norm sum), and `scenarios_sha256` (matching canonical SHA of `list(outage_scenarios(candidates, coordinates, training_basis))`) on each variable's row!
     - Reconstruct exact `expected_losses[fam_i, sev_i, seed_i, layout_i] = len(layout_set & set(scenario["failed"]))` for ALL `3 x 3 x 100 x 2 = 1,800` cells and raise `ValueError("Reported installed_losses disagrees with scenario intersection")` on ANY discrepancy (directly rejecting Tier-W's `4`-loss-on-`2`-failed counterexample!).
   - Add `evaluate_g2_placement_rotations(rotations)` and `evaluate_g4_resilience_rotations(rotations)` aggregating equally across the 3 rotations!
3. **P2-02 (Modern Product Vintage Framing) & Bootstrap/Spatial Reporting Rules**:
   - Update `docs/phase2d_e1_australia_preregistration_v1.md` to describe E1 explicitly as a **prospectively registered historical transfer experiment on NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)** (modern integrated product vintage with post-integration QC; explicitly NOT claiming historical 2021 as-issued availability/QC; archive retrieval vintage & file manifest), explicitly document the WebTRIS (`8,732` slots) and PeMS (`5,952` slots) dual-calendar UTC edges, and document bootstrap unresolved-replicate counts + fixed objects under 5° spatial deletions!
   - Update `SPEC_SHA256`, `DOCUMENT_SHA256`, and `REGISTRY_SHA256` in `scripts/v2/verify_phase2d_preregistration.py`.

---

### 6. Isolated Phase 2D Remote Runner & Full Offline Synthetic Rehearsal (`phase2d_runner.py`, `run_phase2d_e1_runner.py`, `test_v2_phase2d_runner_rehearsal.py`)
Build a clean, fail-closed remote runner module (`sensingcompress/v2/phase2d_runner.py`) + CLI (`scripts/v2/run_phase2d_e1_runner.py`) enforcing ALL 6 acceptance requirements in `Round10_TierW_Review.md` §4:
1. **Pre-Dispatch Pin Verification**: Verify `REGISTRY_SHA256`, `SPEC_SHA256`, `DOCUMENT_SHA256`, all 4 NOAA documentation pins, `STAGE3B_FREEZE_SHA256`, code ref, and explicit `unit_id`/`role` BEFORE any data read (forbidding synthetic overrides unless explicit `--rehearsal-mode` in offline synthetic rehearsal!).
2. **Atomic Cross-Host Reservation**: Use `CrossHostReleaseJournal` under `phase2d_e1_australia_v1`, keyed by `(unit_id, role)`, storing `job_id`, `host`, `attempt_id`, `process_id`, `code_ref`, `environment`, `inputs_ref`, `can_read_outcomes`, timestamps, and chaining `prior_journal_sha256`.
3. **Strict Two-Stage Physical Isolation (`run_e1_train_stage` vs `run_e1_eval_stage`)**:
   - `train` stage reads ONLY `--train-dir` (`2018..2021` isolated station-year files; refuses any eval-year filename or timestamp; validates raw file SHA-256 + `authorize_phase2d_training_request`), runs `normalize_ghcnh_v110_row` -> `align_reports(..., role="train")` -> `training_design`, terminates cleanly with `"infeasible_insufficient_common_sites"` journal record & receipt if `< 300` sites (never touching eval!), and if `>= 300` produces & commits an external `freeze_manifest.json` + SHA-256 receipt (including roster, rotations, Level-1 frozen predictions via `FrozenStage3BAdapter`, G3 frozen policies, G4 frozen scenarios, and bootstrap seed/calendar).
   - `eval` stage runs in a SEPARATE process/call with `--eval-dir` (`2022..2024` isolated station-year files) + `--freeze-manifest` + `--expected-freeze-manifest-sha256` + `--attestation-json`, verifies `train.ended_at <= freeze_committed_at <= attested_at < first_outcome_access_at <= score_start` AND `authorize_phase2d_request` (with `source_sha256`) BEFORE reading any outcome observation, scores Level-1 + descriptive Level-2 prior + G1–G4 + uncertainty, forbids replay of completed evaluation, and allows only logged byte-identical technical recovery!
4. **Full Offline Synthetic Rehearsal Test Suite (`tests/test_v2_phase2d_runner_rehearsal.py`)**:
   - Rehearse on realistic synthetic GHCNh station-year JSONL/PSV/Parquet-like records (including station closures, missing observations, aliases, ancillary-only rows):
     1. Valid `>= 300`-site train -> external SHA freeze -> separate eval single-shot lifecycle (PASS).
     2. `299`-site terminal `"infeasible_insufficient_common_sites"` stop leaving evaluation sealed and refusing any eval attempt (PASS).
     3. Hidden future-sentinel invariance (mutating unseen `2022–2024` synthetic observations produces byte-identical training & freeze artifacts!).
     4. Concurrent reservation collision on the same `(unit_id, role)` rejected atomically.
     5. Stale journal hash, tampered freeze SHA, premature attestation, replay of completed eval, and non-technical retry ALL rejected; logged byte-identical technical recovery after incomplete eval failure ACCEPTED.
     6. Explicit rejection tests covering EVERY SINGLE counterexample reproduced by `Round10_TierW_Checks.py` (`P1-01`..`P1-05`)!

---

## Mandatory Verification Commands (Run Before Finishing)
Run with single-threaded BLAS + PyArrow PYTHONPATH (`$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"`, `$env:PYTHONDONTWRITEBYTECODE="1"`, `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"`, `$env:OMP_NUM_THREADS="1"`, `$env:OPENBLAS_NUM_THREADS="1"`, `$env:MKL_NUM_THREADS="1"`):
1. `python scripts/v2/verify_phase2d_preregistration.py check-registry`
2. `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`
3. `python -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_phase2d_runner_rehearsal.py tests/test_v2_stage3c_single_shot.py`
4. Verify Python 3.10 AST/syntax check across all edited/created Python files (zero Python 3.11-only imports/calls like `datetime.UTC`).
5. Verify `git diff 745e96da -- <all 16 frozen Stage 3B files>` = empty, `git diff 80c9343b -- sensingcompress/v2/phase2d_adapter.py` = empty, and `git diff 283c62d4 -- workflow/03_diagnosis/batch_001* ... batch_009*` = empty!

Write a concise English implementation report listing changed files, new SHA-256 digests (`REGISTRY_SHA256`, `SPEC_SHA256`, `DOCUMENT_SHA256`), per-P1 closure mapping, and exact test counts.

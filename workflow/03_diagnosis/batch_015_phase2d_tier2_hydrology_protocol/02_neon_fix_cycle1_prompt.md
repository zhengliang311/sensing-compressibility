# Neon Surgical Harness Contract — Round 15 Fix Cycle 1 (Close ALL 2 P0 + 7 P1 + 2 P2 Tier-L Findings)

## Objective
Fix **ALL 11 findings** (`P0-01`, `P0-02`, `P1-01`..`P1-07`, `P2-01`, `P2-02`) from the independent Tier-L read-only audit (`workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/02_codex_audit_initial.md`) cleanly across ONLY the 10 Round 15 files, re-pin `TIER2_SPEC_SHA256` & `TIER2_DOCUMENT_SHA256`, add explicit regression tests for every single finding, and verify all checks pass.

Reply in **English**.

---

## HARD INVARIANTS (ZERO EXCEPTIONS)

1. **ZERO DIFF ON ALL IMMUTABLE / EXISTING TRACKED FILES**:
   - You may edit ONLY these 10 Round 15 files (0 diff bytes across ALL other tracked files, including `configs/phase2d_exposure_registry.json`, `phase2d_adapter.py`, `phase2d_registry.py`, ALL Australia `47bedea2` files, ALL Stage 3B `745e96da` files, and `batch_001`–`batch_014`):
     1. `configs/phase2d_tier2_hydrology_spec.json`
     2. `docs/phase2d_tier2_hydrology_preregistration_v1.md`
     3. `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
     4. `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
     5. `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
     6. `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
     7. `scripts/v2/verify_phase2d_tier2_hydrology.py`
     8. `scripts/v2/run_phase2d_tier2_hydrology_runner.py`
     9. `tests/test_v2_phase2d_tier2_hydrology.py`
     10. `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`
2. **STRICT SEALED-DATA BOUNDARY**:
   - `"access": "sealed"` remains immutable in `configs/phase2d_tier2_hydrology_spec.json`.
   - ZERO network access, ZERO provider queries, ZERO access to Tier 2 (`2023–2024` / `2016–2017`) or Tier 3 (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) confirmation data.

---

## EXACT REQUIRED FIXES (CLOSE ALL 11 FINDINGS)

### P0-01 — Matched-Operator-Family Q1 Spectral Comparison + Non-Trivial Mode Dimension
- **Root bug**: Previously `_retention()` compared `downstream_directed` (Chung Laplacian with `0.85` uniform restart -> 1 connected component) against `matched_rewired` (ordinary symmetric normalized Laplacian -> `C` components, `1.0` on isolated vertices), causing an isolated gauge or identical-signal weighted forest to score spurious `p = 1/26` in BOTH directions!
- **Exact mathematical fix**:
  1. **Same-family topology Q1 test (`symmetrized` vs 25 `matched_rewired`)**:
     - Both `symmetrized` and all `25` `matched_rewired` graphs use the **exact same undirected symmetric normalized Laplacian** `spectral.sparse_laplacian(W)`.
     - Compute Q1 retention using **exact component-wise eigendecomposition** (`_component_retention(W_sym, z)`): decompose each connected component of `W_sym` independently via `linalg.eigh` (isolated 1-node components have exact single eigenvalue `1.0` and eigenvector `[1.0]`; 2+-node components have exact local normalized Laplacian eigenpairs), merge all eigenvalues and mode energy fractions globally, and apply `e1.tied_retention(values, fractions, k_eff)`!
     - **Non-trivial dimension `k_eff`**: Let `n_zero = count(connected components of size >= 2)` (the exact multiplicity of eigenvalue `0` in `sparse_laplacian` since isolated 1-node vertices have diagonal `1.0`!). Define `k_eff = min(n, n_zero + ceil(0.10 * (n - n_zero)))` (which equals `ceil(0.10 * n)` when `n_zero == 0` or `1` when single-component — wait: to be exact, when `n_zero == 1` and `n = 100`, `1 + ceil(0.10 * 99) = 11`, or even cleaner: compute **retention strictly on non-trivial connected-component modes above zero** OR `k_eff = min(n, n_zero + ceil(0.10 * max(1, n - n_zero)))` so that even on CONUS with `n_zero ~ 700..794`, `k_eff` ALWAYS includes genuine positive-eigenvalue topology modes above the component-constant zero eigenspace! Document `k_eff = min(n, n_zero + ceil(0.10 * (n - n_zero)))` explicitly in BOTH `spec.json` and `preregistration_v1.md` AND also report `n_zero`, `n_isolated`, and `k_eff`!).
     - Compute **`Q1_topology_empirical_p`** strictly by comparing **`symmetrized` Q1** against the 25 **`matched_rewired` Q1** values (using `>= observed - 1e-12` tie rule matching `phase2c_controls.py#L791`: `(1 + count(null >= observed - 1e-12)) / 26`)!
  2. **Same-family directed Q1 diagnostic (`downstream_directed` vs `reversed_directed`)**:
     - Both `downstream_directed` (`directed_routing_laplacian(W)`) and `reversed_directed` (`directed_routing_laplacian(W.T)`) share the exact same Chung `0.85` restart operator family. Report their Q1 values side-by-side (`Q1_downstream_chung`, `Q1_reversed_chung`) strictly as a same-family directional diagnostic (NEVER compared against undirected `matched_rewired`!).
  3. **Updated `directed_mechanism_passed`**:
     - Require:
       - `Q1_topology_empirical_p <= 0.05` AND `symmetrized_Q1 > mean(matched_rewired_Q1)` (same-family topology significance), AND
       - On D1 reconstruction NRMSE: `downstream_directed` achieves `>= 0.01` relative improvement over EACH of `reversed_directed`, `matched_rewired` (25-seed mean), and `covariance_only` on at least one of `{physical, equal_site_standardized}`, with at most `0.01` deterioration against each on the other service!
  4. **Mandatory Regression Tests (Reproduce BOTH of Codex's P0-01 Counterexamples!)**:
     - Isolated-gauge signal test: signal exclusively on an isolated gauge MUST give `symmetrized_Q1 == matched_rewired_Q1` for all 25 seeds -> `Q1_topology_empirical_p == 1.0` (`directed_mechanism_passed == False`)!
     - Identical-signal weighted-forest test: identical temporal signal across all gauges MUST give `Q1_topology_empirical_p > 0.05` (`directed_mechanism_passed == False`)!
     - Component-wise eigensolve equivalence test: verify `_component_retention(W_sym, z)` matches dense full `linalg.eigh(sparse_laplacian(W_sym).toarray())` to `< 1e-12` on disconnected graphs with isolated nodes and tied eigenvalues!

### P0-02 — Pre-Discovery Authorization & Custodian Acquisition Receipt Chronology
- **Root bug**: Previously `eval` only checked scorer's `first_outcome_access_at`, without cryptographically binding custodian's earlier first discovery/acquisition timestamp after freeze & Tier-W authorization.
- **Exact fix**:
  1. Require an external read-only (`0o444`, outside repo/stage/output) **`custodian_acquisition_receipt.json`** (passed via `--acquisition-receipt-json` on CLI and `acquisition_receipt_json` in `run_eval_stage` & `Tier2Dispatch.verify("eval", ...)`):
     - Canonical JSON with `receipt_version == "phase2d_tier2_custodian_acquisition_v1"`, `release_id == TIER2_RELEASE_ID`, `synthetic == False` (in production), `tier2_freeze_authorization_review_sha256`, `authorization_issued_at`, `freeze_attempt_id`, `freeze_journal_sha256`, `freeze_manifest_sha256`, `freeze_receipt_sha256`, `freeze_committed_at`, `first_custodian_eval_access_at`, `acquisition_completed_at`, `staged_inputs_manifest_sha256` (`== inputs_ref`), `broad_inventory_discovery_performed == False`, `replacement_stations_added == 0`, `allowed_panels`, `allow_conditional_panels`, `snapshot_utc_by_provider`, and per-panel `roster_sha256`, `dates`, `observations_sha256`, `transfer_failure_count == 0`, `genuine_absence_fraction <= 0.20`.
  2. Anchor `custodian_acquisition_receipt_sha256` AND `first_custodian_eval_access_at` AND `authorization_issued_at` in BOTH `stage_grant.json` (`eval`) and `pre_score_attestation.json` (and journal `eval` ready event!).
  3. Enforce the **COMPLETE STRICT CHRONOLOGY** in `Tier2ReleaseJournal._validate_ready()` and `Tier2Dispatch.verify_frozen()`:
     `freeze_committed_at <= authorization_issued_at < first_custodian_eval_access_at <= acquisition_completed_at <= grant.issued_at <= attestation.attested_at < scorer.first_outcome_access_at <= scorer.score_start <= scorer.ended_at <= grant.expires_at`!
  4. Add negative unit tests verifying rejection if `first_custodian_eval_access_at <= authorization_issued_at`, if `authorization_issued_at < freeze_committed_at`, if `broad_inventory_discovery_performed` is True, if `replacement_stations_added > 0`, or if `staged_inputs_manifest_sha256 != inputs_ref`!

### P1-01 — Enforce Grant Expiration BEFORE Exposing Readable `evaluation.json`
- In `run_eval_stage()` (`runner.py`):
  - Before writing final `evaluation.json`, check `datetime.now(timezone.utc) <= _moment(grant, "expires_at")`; if expired, raise `ValueError("Stage grant expired before evaluation publication")` (logged as failed journal attempt, ZERO `evaluation.json` created!).
  - Write `evaluation.json` first to a temporary file (`evaluation.json.tmp`), compute its SHA-256, call `job.finish(journal, evaluation_sha256=digest)` (which re-checks `ended_at <= expires_at` inside the journal commit!), and ONLY AFTER journal completion succeeds atomically `os.replace(tmp, final)` and `final.chmod(0o444)`! Clean up `.tmp` in `except`/`finally` so an expired or failed journal transition NEVER leaves a readable `evaluation.json` on disk!
  - Add a unit test verifying an expired grant raises, logs a failed journal attempt, and leaves NO `evaluation.json` on disk!

### P1-02 — Verified LamaH-CE Redacted Metadata Projection Provenance
- Add `sanitize_lamah_meta_npz(src_meta_npz, dst_meta_npz, *, receipt_path=None)` and `verify_lamah_meta_projection(staged_meta_path, redaction_receipt, original_meta_sha256)` in `phase2d_tier2_hydrology_spec.py`:
  - `sanitize_lamah_meta_npz` reads original `aspub` `meta.npz`, removes ONLY `{"degimpact", "degimpact_policy"}` from `metadata_json`, writes redacted `meta.npz` (`0o444`), and emits `lamah_redaction_receipt.json` containing: `original_meta_sha256`, `redacted_meta_sha256`, `removed_keys` (`subset of {"degimpact", "degimpact_policy"}`), `preserved_member_sha256` (exact SHA-256 of EVERY unchanged NPZ array: `site_ids`, `coords`, `domain`, `unit`, `nonnegative`, `n_test_locked`, `W_phys_directed_*`, `W_phys_sym_*`), and `preserved_metadata_sha256` (canonical SHA-256 of `metadata_json` after removing `removed_keys`)!
  - In `runner.py` `_stage()` / `_training_input()` for `lamah_ce_L0_q`, require `entry["lamah_redaction_receipt"]` (or external `lamah_redaction_receipt_json`), verify `original_meta_sha256 == dev[LAMAH]["meta.npz"]`, verify `redacted_meta_sha256 == entry["sha256"]["meta.npz"]`, verify `removed_keys <= {"degimpact", "degimpact_policy"}`, AND recompute EVERY preserved array digest & `preserved_metadata_sha256` from the actual staged `meta.npz` (proving mathematically that NOTHING except `degimpact`/`degimpact_policy` changed!).
  - Add unit tests verifying round-trip sanitization passes AND tampering with `site_ids`, `coords`, `drainage_area_km2`, or `W_phys_directed` is caught!

### P1-03 — Prospective Snapshot Vintage & Revision-Precedence Duplicate Resolution
- Update `spec.json`, `preregistration_v1.md`, and `normalize_hydrology_observations()` in `phase2d_tier2_hydrology_spec.py`:
  - Require a single shared `snapshot_utc` per provider (`usgs` shared across CONUS/Mississippi/HUC-05!) in the acquisition receipt & input manifest.
  - When multiple valid rows exist for the same `(station_id, date)`:
    1. First select the highest valid quality tier (existing USGS tier 2 > 1 > 0).
    2. Within that highest tier, if explicit `revision` labels are present, select the **latest revision label** (parse numeric/semver/ISO-comparable key, e.g. `rev2 > rev1`, `2025-02-01 > 2025-01-01`, `2 > 1`; if some rows carry a revision and others omit it in the same tier, raise `ValueError("Mixed revisioned and unrevisioned duplicates")`!).
    3. Take the median ONLY across rows matching BOTH the highest quality tier AND the latest revision!
  - Add Codex's exact regression test: `10` ft³/s (`revision="rev1"`) + `30` ft³/s (`revision="rev2"`) on the same USGS site-day MUST return `30 * 0.028316846592` (NOT `20 * 0.028316846592`!).

### P1-04 — Station-Keyed DEV `huc2_by_station` Crosswalk for CONUS + Explicit Geographic Labeling
- Replace positional `entry["huc2"]` with station-keyed **`entry["huc2_by_station"]`** (dict mapping station ID -> 2-digit HUC-2 `"01"`..`"18"`), normalized via `_physical_id("usgs", alias_pairs)`!
- Validate exact key-set equality against `entry["station_ids"]` AND `huc2_crosswalk_sha256` in `_stage()` BEFORE model fitting (`_training_input()` aligns `metadata["huc2"] = [huc2_map[find(s)] for s in ids]`)!
- In `hydrologic_strata()`, distinguish real `regulation_class` from HUC fallback by returning `regulation_stratum = {"kind": "regulation_class", "groups": ...}` when `regulation_class` exists, `"geographic_huc2_grouping_no_regulation_class"` (with `{"kind": "geographic_huc2_grouping_no_regulation_class", "groups": ...}`) when falling back to HUC, and `"not_applicable_degimpact_excluded"` for LamaH-CE!
- Add unit tests verifying a missing/extra/misformatted station key in `huc2_by_station` fails closed AND reordered keys still map accurately to the exact right stations!

### P1-05 — Observed-Response Masking in Training Lag Regressions
- Fix `_freeze_lags(z, target_mask, sites, held, w)` in `phase2d_tier2_hydrology_harness.py`:
  - Pass explicit `target_mask = train.mask` (`bool` array `(T, N)`).
  - Keep zero-imputation strictly for missing predictor features (`z` on `sites`).
  - For each held target column `j`, restrict BOTH numerator AND denominator of `causal_ridge` AND `upstream`/`reversed` lag-1 regressions strictly to days `obs = target_mask[1:, held[j]]` where the training target was actually observed! (Use `obs_count = int(obs.sum())`, penalty `0.01 * max(1, obs_count)`, zero weights if `obs_count == 0`.)
  - Vectorize cleanly when all targets are observed (`target_mask[1:, held].all()` fast path!) and compute exact per-column masked solves ONLY for targets with missing days (both fast AND 100% exact!).
  - Add a unit test with 50% missing training target days proving the fitted slope equals the exact observed-only slope (zero shrinkage toward 0)!

### P1-06 — Python 3.10 Compatibility (Remove `hashlib.file_digest`)
- Replace `from hashlib import file_digest` in `phase2d_tier2_hydrology_runner.py` with `sensingcompress.v2.receipts.digest` (chunked `sha256` loop compatible with Python 3.10.14 on `gpu2`!).
- Scan all 10 Round 15 files to ensure ZERO Python 3.11+-only stdlib imports/features remain (no `file_digest`, `tomllib`, `datetime.UTC`, `StrEnum`, `Self`, etc.)!

### P1-07 — Exact Component-Wise Optimizations & Shared Operand Reuse Across QC Masks
- In `phase2d_tier2_hydrology_harness.py` & `runner.py`:
  1. **Component-wise exact symmetric Laplacian inverse/fusion**: For any symmetric graph `W_sym` (`symmetrized` and all 25 `matched_rewired`), compute `(I + beta * L_sym)^{-1}` (needed by `pl._fused(..., "covariance", weight=0.25, beta=0.01)` — check `placement.py` `_fused` exact formula!) **block-by-block on each connected component** (for isolated vertices `L=1`, inverse is exact scalar `1/(1+beta)`!) and assemble the exact block-diagonal matrix, matching `pl._fused` to `< 1e-13` while reducing CONUS `N = 7,780` matrix inversion cost by **~30×**!
  2. **Reuse precomputed directed-mechanism graph operands / fused covariances** across operational and paired QC evaluations (`evaluate_directed_mechanism(..., y_list={"operational": y, "clean": y_clean})` or shared operator cache) so `28` graph Laplacians + `28` fused covariances are NEVER built twice when `clean_mask != mask`!
  3. Verify exact numerical parity (`< 1e-12`) between block-component `_fused_sym_cov` and `pl._fused` in a unit test!

### P2-01 & P2-02 — Rotation-Specific Random Seed & Historical Stage 3B Physical Archive SHA-256
- **`P2-01`**: Change `random` placement seed in `phase2d_tier2_hydrology_runner.py` to `20261223 + r` (`r ∈ {0, 1, 2}`), matching `phase2c_controls.py#L1486`, and document `seed = 20261223 + rotation` explicitly in `spec.json` and `preregistration_v1.md`.
- **`P2-02`**: Pin `STAGE3B_ARCHIVE_SHA256 = "26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2"` (verbatim from `workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_remote_artifact_sha256.txt#L15`) in `spec.json`, `preregistration_v1.md`, `verify_phase2d_tier2_hydrology.py`, and production `run_freeze_stage()` (`_digest(suite_path) == STAGE3B_ARCHIVE_SHA256`)!

---

## MANDATORY RE-PINNING & VERIFICATION BEFORE FINISHING

After applying all 11 fixes:
1. Recompute and update `TIER2_SPEC_SHA256` and `TIER2_DOCUMENT_SHA256` in `scripts/v2/verify_phase2d_tier2_hydrology.py` so `check-spec` passes strictly!
2. Run ALL checks and report exact exit codes & outputs:
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py check-spec`
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py check-registry-bindings`
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py check-lamah-clearance --out-json workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`
   - `python scripts/v2/verify_phase2d_tier2_hydrology.py run-synthetic-rehearsal`
   - Offline pytest:
     ```powershell
     $env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"
     $env:PYTHONDONTWRITEBYTECODE="1"
     $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
     $env:OMP_NUM_THREADS="1"; $env:OPENBLAS_NUM_THREADS="1"; $env:MKL_NUM_THREADS="1"
     python -m pytest -p no:cacheprovider -q tests/test_v2_phase2d_tier2_hydrology.py tests/test_v2_phase2d_runner_rehearsal.py tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_e1_protocol.py
     ```
   - `python scripts/v2/verify_phase2d_preregistration.py check-registry`
   - `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`
   - `git diff --stat --untracked-files=no` (confirming ZERO tracked code/config/doc/test modifications outside pre-existing `workflow/loop_*.json`!)

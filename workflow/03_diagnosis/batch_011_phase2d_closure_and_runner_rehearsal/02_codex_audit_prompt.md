# Round 11 Tier-L Forensic Ground-Truth Audit Prompt (`read-only`, Codex `gpt-6.3-astra @ ultra`)

You are performing an independent **READ-ONLY** Tier-L forensic ground-truth audit of **Round 11 (`batch_011_phase2d_closure_and_runner_rehearsal`)** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**Strict Rules**:
- Reply strictly in **English**.
- Strictly **READ-ONLY** — do NOT modify any repository files.
- Do NOT download any external data or inspect any real `val.npz` files.
- Focus exclusively on concrete code, cryptographic digest, counterexample rejection, runner custody, remote Linux verification receipts, and sealed-gate integrity facts.
- Output a structured report ending with explicit `AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND`, `OPEN_P0_COUNT: <int>`, `OPEN_P1_COUNT: <int>`, `OPEN_P2_COUNT: <int>`, `R11_P1_01..R11_P1_05` statuses, `PHASE2D_DATA_ACCESS: SEALED`, and exact command outputs.

---

## Mandatory Forensic Checks

### Check 1 — Frozen Scientific, Adapter & Historical Archive Immutability
Verify via `git diff`:
1. **ZERO bytes modified** since `745e96da` across ALL 16 real frozen Stage 3B files (`sensingcompress/v2/{data_loading,decoders,exposure_ledger,phase2a,phase2b,phase2c_controls,placement,prior_forecast,receipts,representation,scaling_protocol,transformer_d4}.py` and `scripts/v2/{run_stage3b_blind_freeze,run_phase2c_prescale_diagnostics,build_stage3b_roster_and_crosswalk,export_stage3b_descriptors}.py`).
2. **ZERO bytes modified** since `80c9343b` in `sensingcompress/v2/phase2d_adapter.py` (confirming the archived `gpu2` bit-exact `0.0` production adapter parity receipt remains valid).
3. **ZERO bytes modified** since `54aef870` across tracked files in `workflow/03_diagnosis/batch_001`–`batch_010`.

### Check 2 — Direct Rejection Verification of ALL 5 Tier-W Counterexamples (`Round10_TierW_Checks.py`)
Independently execute synthetic in-memory probes reproducing EVERY SINGLE counterexample from `workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/web_attachments/Round10_TierW_Checks.py` and confirm EVERY ONE is now REJECTED with `ValueError`:
1. **`R11-P1-01` (Registry, Exact Purpose, Normalized Physical IDs, Pinned SHA, Multi-Unit Journal & Training Allowlist)**:
   - `["001", "usgs:: USGS-001"]` raises `ValueError` (duplicate physical station ID after normalization).
   - `LamaH` with `purpose="strict_confirmation"` raises `ValueError` even with `allow_conditional={lama}` and `degimpact_excluded=True`; succeeds ONLY with `purpose="conditional_confirmation"`.
   - `check_registry` with `expected_registry_sha256=REGISTRY_SHA256` rejects a tampered 2030 copy.
   - `authorize_phase2d_training_request` authorizes `2018–2021` training-only inputs and rejects `2022–2024` or mixed period-of-record files.
   - `validate_release_namespace` & `CrossHostReleaseJournal` accept valid train-only prefixes and terminal `infeasible_insufficient_common_sites` stops (barring subsequent eval for that unit), support multiple independent `unit_id`s in one journal under `phase2d_e1_australia_v1`, enforce `ended_at <= freeze_committed_at <= attested_at < first_outcome_access_at <= score_start` and exact `forecast_sha256` + `freeze_receipt_sha256` linkage, reject concurrent reservations, reject stale `prior_journal_sha256`, reject replay of completed evaluation, and preserve ready-to-terminal + byte-identical technical recovery.
   - Verify traffic dual-calendar half-open UTC bounds (`WebTRIS 8,732` slots, `PeMS 5,952` slots) in `configs/phase2d_exposure_registry.json`.
2. **`R11-P1-02` (GHCNh Raw Schema, Co-Present Alias Reconciliation & Raw Pre-QC Duplicate Check)**:
   - Co-present conflicting aliases (`Longitude=132` + `LONGITUDE=145`) raise `ValueError`.
   - Missing `wind_speed_Measurement_Code` (or any of the `3 x 5 = 15` provenance attribute columns) raises `ValueError`.
   - Conflicting raw temperatures (`-5` vs `+40`, even when both fail QC `Quality_Code="3"`) raise `ValueError`.
   - Duplicate rows with differing `Source_Station_ID` raise `ValueError`.
   - Ancillary-only rows are schema/platform/coordinate checked and deterministically skipped; input-order invariance holds.
3. **`R11-P1-03` + `P2-01` (Common Level-1 Zero-Anchor Climatology, Mask Digest, External Forecast Binding & Descriptive Level-2 Prior)**:
   - Missing/wrong `expected_freeze_sha256` raises `ValueError`.
   - Placement-specific zero-anchor error (`0.1` on `P2_phys` rot 0 vs `1.0` on `P2_std`/`MI` rot 0) raises `ValueError` (Tier-W verdict-reversal counterexample eliminated!).
   - Shifted target mask with identical valid-tick counts (differing `target_mask_sha256`) or mismatched `baseline_scale` raises `ValueError`.
   - `level2_prior_descriptive` is computed on the exact same evaluable positive-grid targets without affecting the registered `path_a` decision rule.
4. **`R11-P1-04` (Realized G3 Budget Vector & Full Manifest Validation on ALL 38 Blocks)**:
   - Supplying realized `N`-grid (`max=210` on `C=270` frozen forecast) raises `ValueError` (Tier-W verdict-reversal counterexample eliminated!).
   - Missing metadata, permuted budgets, wrong window, wrong rotation, wrong scale, or mismatched layout prefix hash rejected across full evaluation blocks, partial block, and shift stress block.
5. **`R11-P1-05` + `P2-02` (Spatial-Coherence Null, Conduit Distance-Constrained Utility, G4 Exact Intersection & Equal Rotation Weights, Modern Vintage Framing)**:
   - Verify `component_degree_nonspatial_rewire` preserves degree sequence, connected components, and exact edge-weight multiset (`25/25` seeds pass `>= 0.80` on 300 sites, zero fallback if unmixed) AND `docs/phase2d_e1_australia_preregistration_v1.md` + `configs/phase2d_e1_australia_spec.json` transparently frame E1 meteorology's 3rd directional contrast as `spatial_coherence_excess` (explicitly noting why pure geodesic `8-NN` graphs cannot separate non-distance conduit topology, while retaining `distance_constrained_rewire` strictly for conduit networks with zero fallback).
   - Verify `evaluate_g4_resilience` reconstructs exact `installed_losses` by scenario intersection and rejects Tier-W's impossible `4`-loss-on-`2`-failed counterexample!
   - Verify equal rotation weighting for G2 and G4, modern GHCNh v1.1.0 retrieval-vintage framing (`P2-02`), and explicit bootstrap/spatial-deletion documentation.

### Check 3 — Isolated Remote Runner & `gpu2` Linux Python 3.10 Full Rehearsal Receipts
1. Audit `sensingcompress/v2/phase2d_runner.py` and `scripts/v2/run_phase2d_e1_runner.py` for any bypasses of sealed-access blocking (`PHASE2D_DATA_ACCESS: SEALED` when not `--rehearsal-mode`), pre-dispatch commitment verification, physical train/eval isolation, atomic journal locking, external freeze verification, or non-replay enforcement.
2. Verify local CLI (`check-registry`, `check-e1-spec`) and local pytest (`tests/test_v2_phase2d_registry.py`, `tests/test_v2_phase2d_protocol.py`, `tests/test_v2_stage3c_single_shot.py` — single-threaded BLAS + PyArrow PYTHONPATH), AND inspect ALL pulled remote **`gpu2` Linux Python 3.10 full-rehearsal receipts** in `workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/` (`check_registry_receipt.json`, `check_e1_spec_receipt.json`, `stage3b_primary_adapter_parity_receipt_r11.json`, `linux_py310_full_pytest.txt`, `t49960_scheduleurm_summary.json`) confirming ALL 461 tests including the full 300-site Parquet rehearsal (`299`-site terminal stop + `300`-site end-to-end train->freeze->eval with `25/25` mixed graph trials and `6/6` resolved directional predictions + hidden-future invariance + technical recovery + replay denial) AND default-bound `0.0` primary Stage 3B adapter parity (`npz_files_opened: 0`, `is_production_primary_freeze: true`) passed on Linux Python 3.10 (`t49960`, `rc=0`)!

### Check 4 — Sealed-Gate Integrity
Confirm ZERO real E1 Australia station inventories, observational files, or Phase 2D locked future outcomes were downloaded, read, or stored anywhere in the repository.

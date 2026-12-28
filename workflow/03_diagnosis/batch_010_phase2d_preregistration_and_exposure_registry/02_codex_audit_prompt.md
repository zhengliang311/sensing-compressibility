# Round 10 Tier-L Forensic Ground-Truth Audit Prompt (`read-only`, Codex `gpt-6.3-astra @ ultra`)

You are performing an independent **READ-ONLY** Tier-L forensic ground-truth audit of **Round 10 (`batch_010_phase2d_preregistration_and_exposure_registry`)** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**Strict Rules**:
- Reply strictly in **English**.
- You are strictly **READ-ONLY** — do NOT modify any repository files.
- Do NOT download any external data or inspect any real `val.npz` files.
- Focus exclusively on concrete code, cryptographic digest, registry logic, adapter arithmetic, and sealed-gate integrity facts.
- Output a structured report with explicit `AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND`, `OPEN_P0_COUNT: <int>`, itemized findings (`P0` / `P1` / `P2`), and exact verification command outputs.

---

## Mandatory Forensic Checks

### Check 1 — Frozen Stage 3B/3C Code & Artifact Immutability
Verify via `git diff`:
1. **ZERO bytes modified** since Round 8 freeze `745e96da` across all frozen Stage 3B scientific files (`sensingcompress/v2/{data_loading,decoders,exposure_ledger,phase2a,phase2b_metrics,phase2c_controls,placement,prior_forecast,receipts,representation,scaling_protocol,transformer_d4}.py` and `scripts/v2/{run_stage3b_blind_freeze,run_phase2c_prescale_diagnostics,build_stage3b_roster_and_crosswalk,export_stage3b_descriptors}.py`).
2. **ZERO bytes modified** in historical batches `batch_001`–`batch_009` since `283c62d4`.

### Check 2 — Prerequisite A (`R10-P1-01`): Positive Phase 2D Exposure Registry & Stage 3C Sidecar
Inspect `configs/phase2d_exposure_registry.json`, `sensingcompress/v2/phase2d_registry.py`, and `tests/test_v2_phase2d_registry.py`:
1. Verify all 15 date-specific entries match Round 9 Tier-W rulings AND legacy CSV evidence:
   - `EPA 2023–2024`, `EEA 2023–2024`, `PeMS 2026-05-04..10`, `WebTRIS 2024-03-04..24`, `TAMU/SimBench Q4 2016` = `V2_SEALED_WITH_LEGACY_V1_OVERLAP` (`robustness_only`, hard-blocked from `strict_confirmation`).
   - `FeederBW` = `DEV_ONLY` (`dev_only_prohibited`).
   - `EPA 2022` = `DEV_EXPOSED` (`dev_only_prohibited`).
   - `NOAA GHCNh Australia E1 (2022-01-01..2024-12-31)` = `STRICT_BLIND_SEALED`, `USGS CONUS/HUC-05/Mississippi (2023–2024)` (one nested parent `usgs`) and `Hub'Eau (2023–2024)` = `SEALED_ELIGIBLE`, `LamaH-CE (2016–2017)` = `CONDITIONAL_SEALED` (`degimpact_prohibited: true`), `WebTRIS (2024-04-01..2024-06-30)` and `PeMS (2026-05-11..2026-05-31)` = `SEALED_AFTER_OVERLAP_AUDIT`.
2. Inspect `phase2d_registry.py` for any bypasses of deny-by-default unknown rejection, strictest-status-wins over overlapping dates/aliases, UTC rollover date checks, mixed-date file rejection, duplicate station ID rejection, missing `source_sha256` rejection, calendar extension rejection, `dev_model_provenance` vs `outcome_authorization` separation, and multi-host release namespace validation.
3. Independently verify `workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c_reporting_sidecar.json` against `batch_009.../results/` (confirming `eea_usgs_mixed_history`, explicit `log_loss`/`brier`/`joint` win counts, `0.763021 = 0.249697 + (82/180)*1.126809`, USGS drainage-area Q4 `98.33–99.20%`, `layer_weights=[0,0,1,0,0]`, Q3 caveats, and `D4_signed_readout` mechanism & paired wins) and verify `stage3c2_auxiliary_metadata_export.json` contains FeederBW `origin_weather_graphs.json` SHA-256 and rotation-level baseline scores.

### Check 3 — Prerequisite B (`R10-P1-02`): Prediction-Only Frozen Stage 3B Adapter & Production `<= 1e-10` Parity
Inspect `sensingcompress/v2/phase2d_adapter.py`, `scripts/v2/verify_phase2d_preregistration.py`, and the remote `gpu1` parity receipts in `batch_010.../results/`:
1. Confirm ALL fitting entry points in `FrozenStage3BAdapter` are hard-disabled (raise `RuntimeError`) and zero training optimization (`scipy.optimize.minimize`, `_fit_models`, `export_frozen_predictions`) can run through the adapter.
2. Confirm `stage3b_primary_adapter_parity_receipt.json` (`80baa188...`, `180 × 10 = 1,800` pairs) reports `status == "passed"`, `max_abs_error <= 1e-10` (measured `1.776e-15`) across ALL 5 fields (`log_probabilities`, `probabilities`, `no_hit_probability`, `achievability`, `expected_log_budget`), `npz_access == "blocked"`, and `npz_files_opened == 0` (and confirm `verify_frozen_suite_parity` strictly enforces the 180-target primary Stage 3B freeze `80baa188...`!).
3. Verify `discrete_central_interval` orders right-censored `no_hit` last and preserves the open tail when the 95th percentile falls in `no_hit`.

### Check 4 — Prerequisite B (`R10-P1-02`): Executable E1 Australia GHCNh v1.1.0 Level-2 Protocol
Inspect `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `sensingcompress/v2/phase2d_e1_harness.py`, and `tests/test_v2_phase2d_protocol.py`:
1. Confirm pinned NOAA GHCNh v1.1.0 (`Updated March 10, 2026`) documentation hashes (`ghcnh_DOCUMENTATION.pdf`, `ghcnh-columns.pdf`, `ghcnh-source-list.pdf`, `ghcn-countries.txt`), FIPS 10-4 country code `"AS"` (Australia, NOT `"AU"` Austria!), physically separate `by-year/<YYYY>/parquet/` file layout, mainland Australia + Tasmania polygons (excluding external territories/offshore/mobile), and `fallback: null`.
2. Audit `normalize_ghcnh_v110_row` and `align_reports`: verify `FM13/FM14/FM18/BOGUS` rejection, Table 3 QC code enforcement (accept blank/`0/1/4/5/9`, reject lowercase `a..z` and `2,3,6,7`), calm-wind `Measurement_Code == "C"` = `0.0` distinct from missing, prohibition of `station_level_pressure`/`altimeter`/`wind_gust` substitutions, 3-hourly UTC `<= 30 min` zero-carry binning, `< 300` deterministic infeasibility stop, and strict future-sentinel invariance.
3. Audit `evaluate_g1_representation`, `evaluate_g2_placement`, `evaluate_g3_decision_sufficiency`, `evaluate_g4_resilience`, `evaluate_level1_scaling_transfer`, and `stratified_block_bootstrap` against every margin and failure rule in Round 9 Tier-W (`Round9_TierW_Review.md` Section 4).
4. Run `python scripts/v2/verify_phase2d_preregistration.py check-registry` and `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec` and `pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py` (single-threaded BLAS + PyArrow PYTHONPATH) in read-only mode to independently confirm every check passes, AND verify the pulled remote `gpu2` Linux Python 3.10 (`csbapr-gpu-py310`, `t49807`) receipts in `batch_010.../results/{check_registry_receipt.json,check_e1_spec_receipt.json,linux_py310_pytest.txt}` match the pinned hashes and `261 passed`.

### Check 5 — Sealed-Gate Integrity
Confirm ZERO E1 Australia station inventories, observational files, or Phase 2D locked future window outcomes were downloaded, read, or stored anywhere in the repository or `batch_010.../results/`.

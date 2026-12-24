# Tier-L Pre-Execution Forensic Code Audit — Round 8 (`batch_008_phase2c_stage3b_fixes_and_blind_freeze`)

You are performing an independent **read-only pre-execution forensic audit** on branch `main` in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` after merging all three Round 8 parallel streams (`r8-stream-a`, `r8-stream-b`, `r8-stream-c`) closing **`R7-P1-01` through `R7-P1-05`** and **`P2-01..P2-04`** production wiring from `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Review.md`.

**Strict Rules:**
- **Read-only audit ONLY**: do NOT modify any repository files. Run only read-only inspections and pure offline synthetic verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B ...`, cached PyArrow `23.0.1` from `$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Reply **strictly in English**.

## Mandatory Adversarial Verification Scope

Inspect `git diff 9dd524a3..HEAD` line-by-line and run direct adversarial checks against ALL 5 Round 7 Tier-W P1 items plus integration interactions between Streams 8A, 8B, and 8C:

1. **`R7-P1-01` (USGS OGC Strict Contract & Accounting)**:
   - Run `Round7_TierW_Probes.py`'s `ogc()` challenge (2023-01-01 CSV followed by valid 2018 JSON, AND full-page `limit=1` CSV with 2023-01-01): confirm BOTH now raise `_ObservationContractError` (`ValueError`) with ZERO silent JSON recovery and ZERO leaked excluded measurement values in error messages/audit logs.
   - Verify missing/wrong unit, wrong station, wrong series (`parameter_code`/`statistic_id`) fail closed on fresh CSV, fresh JSON, AND resumed cache files.
   - Verify valid full-page (`limit=1` with valid 2018 CSV) falls back cleanly to JSON and counts EVERY response (`pages == 2`).
2. **`R7-P1-02` (Nested L2 Crosswalk, Novel Sentinels, Power Ancestry & Stage 3C Dev Allowlist)**:
   - Verify `build_stage3b_roster_and_crosswalk.py` NEVER opens `val.npz` (`_never_open(val.npz)`).
   - Verify EEA-like `146 -> 368 -> 725` nested roster yields `<= 357` novel targets and `3 x 73 = 219` strictly disjoint novel sentinels with ZERO overlap against L0/L1 while keeping all 725 sites in the installation candidate pool.
   - Verify `check_stage3c_dev_eligibility` strictly rejects Phase 2D sealed statuses (`SEALED_ELIGIBLE`, `STRICT_BLIND_SEALED`, `CONDITIONAL_SEALED`, `SEALED_AFTER_OVERLAP_AUDIT`) and unregistered panels.
   - Verify `audit_power_profile_ancestry` runs strictly on training/static metadata and detects duplicate/collinear trajectories.
3. **`R7-P1-03` (Dual-Service Freeze Adapter, Composite Identity, External Digest & Blind Train/Meta-Only L2 Descriptor Exporter)**:
   - Run `Round7_TierW_Probes.py`'s `protocol()` freeze challenges: verify `metric` is preserved in frozen predictions, duplicate target IDs `[t, t]` are REJECTED, physical-substituted-for-standardized is REJECTED, hidden-response perturbation remains byte-identical, internally consistent forged payload with mismatched `expected_freeze_sha256` is REJECTED, and conflicting `log_n` vs `n_supported`/`n_candidates` is REJECTED.
   - Verify `export_stage3b_descriptors.py` NEVER opens `val.npz`, cleanly separates `raw_roster_count`, `n_supported`, and `installation_capacity` (`C`), exports both `baseline_scale` and `standardized_baseline_scale`, and outputs records directly consumable by `scaling_protocol.export_frozen_predictions` (check cross-stream compatibility between Stream 8B `scaling_protocol.py` and Stream 8C `export_stage3b_descriptors.py`!).
4. **`R7-P1-04` (Hazard Structural-vs-Size Regularization Attribution)**:
   - Run Astra Pro's `C/5` alternating `1%/2%` missingness challenge (`C=60..786 -> 9,000`): confirm `path_a_common_size_prior` recovers `P(1800) > 0.99`, `null_size_only_hazard_matched_reg` matches `GenericRidge` identically, and frozen model records preserve `prior_mode` and `size_field`.
   - Check for any NaN/Inf, optimization instability, or broken compatibility on edge cases (all-censored, near-boundary, single-parent, missing structural features).
5. **`R7-P1-05` (Cross-Environment Spectral Short-Return Guard & `k_max` Lookahead)**:
   - Simulate short `eigh(subset_by_index=(21, 23))` returning 1 eigenpair on the 24-node complete graph: confirm `_fixed_spectrum` falls back cleanly to verified `evd` and returns the full 24-node block with `0` `IndexError`.
   - Verify `n > DENSE_FALLBACK_MAX_N` raises `RuntimeError` cleanly, and `k_max=5` on the 61-node 6-tributary river tree rejects split tied eigenspaces cleanly.
6. **Integration & Full Offline Suite**:
   - Check cross-stream integration between `exposure_ledger.py` (8C), `scaling_protocol.py` (8B), `phase2c_controls.py` (8C), `representation.py` (8A), `export_stage3b_descriptors.py` (8C), and `run_phase2c_prescale_diagnostics.py` (8C).
   - Run the complete **13-module** offline synthetic suite (`tests/test_v2_*.py -k "not real"`, cached PyArrow `23.0.1`, single-threaded BLAS) and confirm `0` failures and `0` skips.

## Required Structured Verdict Footer (exact keys on their own lines)
- `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FAIL_BLOCKER`
- `OPEN_P0_COUNT: <int>`
- `OPEN_P1_COUNT: <int>`

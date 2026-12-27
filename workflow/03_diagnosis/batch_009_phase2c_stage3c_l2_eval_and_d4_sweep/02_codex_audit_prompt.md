# Round 9 Tier-L Forensic Ground-Truth Audit Prompt (`read-only`, Codex `gpt-6.3-astra @ ultra`)

You are performing an independent **READ-ONLY** Tier-L forensic ground-truth audit of **Round 9 (`batch_009_phase2c_stage3c_l2_eval_and_d4_sweep`)** for the `sensing-compressibility` repository (`d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`).

**Strict Rules**:
- Reply strictly in **English**.
- You are strictly **READ-ONLY** — do NOT modify any repository files.
- Focus exclusively on concrete code, cryptographic digest, arithmetic, custody, and data-hygiene facts inside the repository. Do NOT invent off-roadmap scientific strategy or micro-threshold pedantry.
- Output a structured report with explicit `AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND`, `OPEN_P0_COUNT: <int>`, itemized findings (`P0` / `P1` / `P2`), and exact verification command outputs.

---

## Scope & Mandatory Forensic Checks

### Check 1 — Frozen Scientific Code Immutability Since Round 8 Freeze (`745e96da`)
Verify via `git diff 745e96da..HEAD`:
1. **ZERO bytes changed** in any frozen Stage 3B scientific file:
   - `sensingcompress/` (entire package)
   - `scripts/v2/run_stage3b_blind_freeze.py`
   - `scripts/v2/run_phase2c_prescale_diagnostics.py`
   - `scripts/v2/build_stage3b_roster_and_crosswalk.py`
   - `scripts/v2/export_stage3b_descriptors.py`
2. Verify that Round 9 code changes were strictly limited to the `R8-P1-01`/`R8-P1-02` custody/reconciliation additions (`scripts/v2/run_stage3c_single_shot.py`, `scripts/v2/audit_stage3b_historical_exposure.py`, `tests/test_v2_stage3c_single_shot.py`), and inspect `run_stage3c_single_shot.py` for any silent bypass of single-shot `O_EXCL` locks, hash verification, or separate suite isolation.

### Check 2 — Pre-Access Closure of `R8-P1-01` & `R8-P1-02` and End-to-End Custody Chain
Inspect all receipts in `workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/`:
1. `gpu2_remote_rehash_receipt.txt` & `ledger_verification_receipt.json`: confirm `8/8` host byte hashes, `4/4` canonical digests (`roster=78f8e59c...`, `export=cf7c82fc...`, `primary_freeze=80baa188...`, `retro_freeze=82955a21...`), `24/24` slice hashes, `allowlist=3929cf38...`, and `val_files_opened = 0`.
2. `stage3b_historical_exposure_reconciliation.json` & `stage3c1_preaccess_release_record.md`: verify commit order (`git log` timestamps/commits confirm `R8-P1-01` and `R8-P1-02` were committed BEFORE single-shot L2 scoring completion timestamps in `primary_5l2_release_completed.json` and `retro_epa_release_completed.json`), confirm `val_files_opened = 0`, `0` overlap across all `4,377` fixed frozen novel sentinels vs every v2 cohort, `unrecoverable_sources = []`, and transparent pre-access disclosure of legacy v1 `webtris_all_active_L2` (`N=6,521` vs v2 `N=6,080`) with predeclared `strict_zero_v1_2_real` sensitivity stratum (`eea_europe_L2` + `usgs_conus_L2_q`).
3. Cross-check EVERY custody receipt (`custody_eea_europe_L2.json`, `custody_webtris_all_active_L2.json`, `custody_usgs_conus_L2_q.json`, `custody_simbench_L2.json`, `custody_tamu_voltage_N10000.json`, `custody_epa_us_L2.json`) against `primary_5l2_release_completed.json` and `retro_epa_release_completed.json`:
   - Confirm every `mech_json_sha256` matches `per_panel_custody_hashes` byte-for-byte.
   - Compute the local SHA-256 of `stage3c_primary_5l2_scored_report.json` and `stage3c_retro_epa_scored_report.json` and verify exact byte-for-byte match against `out_json_sha256` in `primary_5l2_release_completed.json` (`25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12`) and `retro_epa_release_completed.json` (`ac28022c9e5a82282781f0d6e38174d4be13d88ced412d28d4f3c8114a0c654d`).
   - Confirm strict suite separation: `primary_5l2` contains ONLY the 5 primary DEV L2 panels (`180` targets, `0` EPA rows), and `retrospective_epa_l2` contains ONLY `epa_us_L2` (`36` targets, `epa` parent excluded from training folds).

### Check 3 — Independent Recomputation of ALL Stage 3C-1 Scored Contrasts, Strata & Path II Diagnostics
Write and run an inline Python verification (in memory, no repo writes) directly on `stage3c_primary_5l2_scored_report.json`, `stage3c_retro_epa_scored_report.json`, `stage3c_path1_path2_analysis.json`, `stage3c_q3_and_tamu_audit.json`, and `stage3c_usgs_conus_service_divergence_decomposition.json`:
1. Independently recompute all 12 slices and aggregate metrics (`overall_log_loss`, `std_log_loss`, `phys_log_loss`, `hit_nohit_log_loss`, `cond_budget_log_loss_on_hits`, `brier`, `log_budget_mae_on_hits`, `slice_wins_vs_all6_nulls`) for:
   - `all_5_primary` (`180` targets: `98` right-censored, `82` positive hits, `0` zero-hits, `0` unestimable)
   - `operational_3_real` (`108` targets), `strict_zero_v1_2_real` (`72` targets), `descriptive_2_synthetic_10k` (`72` targets)
   - All 5 individual panels and all 5 Leave-One-Parent-Out (`LOPO`) drops
   - Retrospective companion `epa_us_L2` (`36` targets)
2. Verify that `stage3c_path1_path2_analysis.json` reconciles to `stage3c_primary_5l2_scored_report.json` within `< 1e-12` (and verify zero NaN/Inf/silent row drops).
3. Verify the Path II stress-test tables (`tamu_voltage_N10000` vs `simbench_L2`, `usgs_conus_L2_q` physical vs standardized, `webtris_all_active_L2`, `eea_europe_L2`), the Q3 L2 budget-sufficiency totals (`option_b_regime_envelope` `0/87` FF, `9/96` FA vs `option_a_partial_pool` `0/81` FF, `15/96` FA vs `pooled_legacy` `5/94` FF), the TAMU standardized `0.25 -> 0.50` parameter audit, and the USGS CONUS service-divergence decomposition (`verify_max_abs_diff < 1e-6`).

### Check 4 — Stage 3C-2 Option A 7-Variant CUDA `D4` Sweep Accounting
Verify `stage3c2_option_a_d4_compact_summary.json`:
1. Confirm `12` files, `756` D4 fits (`4` L0 anchors × `3` rotations × `3` budgets × `7` variants × `3` seeds), `72` D1/D3 baseline scores, `36` subset-aligned groups (`23` scores/group), `0` non-finite values, `4/4` disjoint sentinel rotations, `12/12` external anchor SHA-256 digests + FeederBW `group_count = 121`, and `84` canary-repeat fits explicitly tagged.
2. Confirm ZERO L2 panels appear anywhere in Stage 3C-2 inputs or outputs.
3. Verify every reported linear-vs-nonlinear comparison (`lamah_ce_L0_q_aspub`, `pems_d4_fwy101_L0`, `epa_ca_L0`, `feederbw_4ch_p_mean`) matches the exact numbers in `stage3c2_option_a_d4_compact_summary.json`.

### Check 5 — Sealed-Gate & Security Hygiene
1. Verify **Phase 2D (`NOAA GHCNh E1` + all locked future windows)** remains 100% untouched (zero E1 acquisition scripts executed, zero locked test windows opened or present in any receipt).
2. Confirm zero credentials, tokens, API keys, or binary/large (>10 MB) files staged or tracked in `workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/`.
3. Confirm historical batches `batch_001`–`batch_008` remain clean and unmodified (except noting whether any untracked `.meta.json` exists in `batch_008`).

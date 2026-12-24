# Round 7 Triage Decision — Phase 2C Stage 3A, Round 6.1 Hardening & Staged Stage 3B Admission (`batch_007_phase2c_stage3a_and_r61_hardening`)

- **Reviewed Code Commit**: `8a5620a6` (`462/462` offline synthetic tests passing with cached PyArrow `23.0.1`, `0` failed, `0` skipped, `18` real-data deselected)
- **Reviewed Evidence Archive Commit**: `043b407d` (`37/37` remote-to-local SHA-256 receipts, `5,611,010` bytes, `160,904` finite non-boolean values, `0` NaN/Inf, `14` Stage 3A panels, `10/10` real L0/L1 sparse rehearsals up to `simbench_L1` `N_sup=5,477`, `252`-fit grouped 7-variant CUDA+CPU `D4` canary, `15`-task `scheduleurm_tasks_r7.json`)
- **Tier-L Verdicts (Codex `gpt-6.3-astra @ ultra`, `sandbox: read-only`)**:
  - Pre-execution clearance (`11_codex_final_clearance_report.md`): **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P0_COUNT: 0`**, **`OPEN_P1_COUNT: 0`**
  - Post-execution audit (`12_codex_results_audit_report.md`) -> `8a5620a6` code fix (`13_p0_fix_report.md`) -> Post-execution re-audit (`14_codex_results_reaudit_report.md`): **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P0_COUNT: 0`** (residual 1 table timing split `77.4 min` fit+score vs `84.6 min` full `t47599` wall time and provenance qualifiers applied before Web send at `043b407d`)
- **Tier-W Verdict (`6.3 Astra Pro` max, `03_web_diagnosis.md` + `web_attachments/Round7_TierW_Review.md` + `Round7_TierW_Probes.py`, reproduced locally `exit 0`)**: **`VERDICT: targeted_fixes_recommended`** (`P0_COUNT: 0`, `P1_COUNT: 5`, `P2_COUNT: 4`; `COMPLETED_EVIDENCE: ACCEPTED`, `REPEAT_COMPLETED_RUNS: NO`).

---

## 1. Accepted Evidence & Frozen Stage 3A / Mechanism Rulings (ZERO Blanket Repeat)

1. **Preserve ALL Completed Round 7 Runs**: All `14` materialized Stage 3A panels (`F1/F3/F4/F5/F6`), all `10` real L0/L1 full-horizon sparse rehearsals (`t47592`, `t47593`, `t47599`, `t47607`, `t47610`, `t47611`, `t47612`), and the `252`-fit grouped 7-variant CUDA+CPU `D4` canary (`t47576`, `126/126` exact `stop_epoch` matches) are accepted by BOTH Tier-L and Tier-W with **`P0 = 0`**. No completed experiment is repeated.
2. **Dated Stage 3A Scope Amendment (Frozen Before Stage 3B Fit)**:
   - **F1 PeMS**: Retain D4 `L0/L1` (`DEV_ONLY`); formally **defer `pems_04050607_mainline_L2`** due to missing 21-day D5-D7 partitions in searched HPC roots.
   - **F2 WebTRIS UK**: Attempt **ONE resource-bounded, cutoff-only (`2024-01-01..2024-03-03`) `L0/L1/L2` dev crawl** with predeclared request/time/coverage ceiling (zero mixed 12-week gzip; if incomplete at roster lock, retain valid lower levels as `DEV_ONLY` and defer L2 claim).
   - **F3 EPA**: Retain `2022` development calibration (`DEV_EXPOSED`, national 2022 labeled retrospective); keep `2023-2024` `SEALED_ELIGIBLE`.
   - **F4 EEA**: Retain `L2` (`725` sites) subject to `R7-P1-02` novel-target audit (`<= 357` sites outside L1, `219` distinct sentinels across 3 rotations of 73; full nested curve labeled descriptive).
   - **F5 TAMU**: Separate `tamu_load_N1125` (`MW`, singleton) from `tamu_voltage_N2000/N10000` (`pu`, `L1->L2` pair).
   - **F6 SimBench**: Retain simulated `L0/L1/L2` voltage ladder (`pu`); audit bus/scenario/profile ancestry before transfer claims.
   - **F7 USGS**: Allow in-flight `t47604` (`usgs_mississippi_L1_q`) to finish and audit separately; **prioritize `usgs-l2` CONUS acquisition via OGC** immediately AFTER closing `R7-P1-01` on a patched descendant of `8a5620a6` (no site cap, `<= 2022-12-31`, `cfs -> m3/s` provenance on all cached/fetched rows; no automatic 2023-2024 expansion beyond HUC-05).
   - **F8 Europe**: Allow in-flight `t47594` (`hubeau_L1_q`) to finish, verify `L/s -> m3/s` provenance + LamaH crosswalk (`routing unavailable`), and **formally defer UK EA (`HTTP 429`) and EStreams L2 (`12.28 GB` range timeout)** for this freeze.
   - Publish an explicit 8-family **sampling frame** separating materialized panels, development fits, fresh operational L2 targets, independent parents, and real vs. synthetic networks.
3. **Frozen Scientific Mechanism & Reporting Policy (`P2-01..P2-04`)**:
   - **Q3 (`P2-01`)**: Preserve `option_b_regime_envelope` as registered reference and `option_a_partial_pool` as mandatory parallel comparator alongside `latest_three_max`, `all_six_max`, and `pooled_legacy`; primary predictor `mask_averaged_mismatched_risk` with `oof_historical_d1_replay` separate; report full metric suite (`FF/declarations`, `FA/achievable`, `successes/achievable`, `declarations/all`, boundary coverage & FF, paired excess sensors, infeasible vs underbudget errors, pre-issue activity/season/horizon/delete-one stratification flags).
   - **Placement (`P2-02`)**: Report 5-method wins (`10/10` endpoint pair, `9/10` fixed `P2_std`, `7/10` fixed `P2_phys`, `28/30` rotations), repeated random distribution, independently tuned MI, covariance sensitivities, and retrospective interior `alpha` spread (`6/10`, `+0.115%..+1.495%`), requiring training-only chronological selection for deployable `alpha` claims.
   - **Cross-Grid Representation (`P2-03`)**: Distinguish graph bandwidth reduction (`8.47x` vs physical-only on TAMU load) from sensors saved at fixed service; report native + matched cadence, profile-duplication audit, standardized service at fixed tolerances, PeMS `obs100` sensitivity or explicit amendment, and absolute rewiring retention effects alongside z-scores.
   - **`D4` Lineup (`P2-04`)**: Retain `D4_OPTION_A_7_NAMES` ($\lambda=0.25$) + `D1`/`D3` + separately budgeted `D4_matched_random_mask`, verify multi-rotation 7-head enumeration (`252` fits/rot, `756`/3-rot) on the production runner, evaluate constrained/unconstrained/random masks on identical sentinel subsets, and include noise/outage sensitivity for affine signed rows (`L1 ~ 3.02` on FeederBW-P `b=100`).

---

## 2. Round 8 Execution Plan (`batch_008_phase2c_stage3b_fixes_and_blind_freeze`)

Authorized autonomously by user ("后续应该你自己推进，不用我干预了把") and strictly sequenced per Astra Pro's 8-item Stage 3B -> Stage 3C Release Contract:

1. **Parallel Code Hardening (`3` Isolated Codex `gpt-6.3-astra @ ultra` Worktrees -> Tier-L `PASS_NO_P0`)**:
   - **Stream 8A (`R7-P1-01` + `R7-P1-05`)**:
     - `R7-P1-01` (`acquire_phase2b_usgs_l0.py`, `acquire_stage3a_hydrology.py`): Validate ALL received CSV rows even on full `limit` pages BEFORE returning `None`; count every HTTP attempt/response before parsing; propagate ALL semantic/contract violations (`date`, `station`, `series`, `unit`, `schema`, `redirect`) without silently falling back to JSON; enforce confirmed daily mean discharge & `cfs` provenance on resumed cache files; add full adversarial test coverage.
     - `R7-P1-05` (`representation.py`): Validate returned `eigsh` eigenpair cardinality, finiteness, residuals, and boundary completeness BEFORE indexing; fall back cleanly to verified dense `eigh` within a declared size/memory bound and fail cleanly on unresolved large cases; disable explicit `k_max` truncation in production callers; add simulated short-return regression and pin BLAS/thread environment check.
   - **Stream 8B (`R7-P1-02` + `R7-P1-03`)**:
     - `R7-P1-02` (`exposure_ledger.py`, `scripts/v2/build_stage3b_roster_and_crosswalk.py`): Pre-scoring canonical `id x variable x time` crosswalk & prior-use registry binding historical target / validation input / calibration roles separately; novel-target sentinel selection for nested L2 panels (EEA L2 `<=357` novel sites -> `219` distinct sentinels across 3 rotations of 73; USGS CONUS L2 novel sites outside Mississippi L1) while labeling full nested curves descriptive; SimBench/TAMU bus/scenario/profile ancestry audit; dedicated positive Stage 3C development allowlist distinct from `strict_confirmation`.
     - `R7-P1-03` (`scaling_protocol.py`, `phase2c_controls.py`, `scripts/v2/export_stage3b_descriptors.py`): Explicit dual-service adapter (`physical_errors`/`baseline_scale` vs `standardized_errors`/`standardized_baseline_scale`); unique composite freeze identity `(fold, panel, variable, window, metric, placement, rotation, epsilon_ratio, endpoint)` rejecting duplicate target IDs, metric swaps, altered thresholds, changed orders, mismatched support, and substituted external digests; **train-and-meta-only blind L2 descriptor exporter** (strictly forbidden from opening `val.npz`, persisting `d_eff`, `c_sigma`, training missingness denominator, `raw_roster_count` vs `n_supported` vs installation capacity `C`, forbidding accidental `log_n` overrides).
   - **Stream 8C (`R7-P1-04` + `P2-01..P2-04` Production Readiness)**:
     - `R7-P1-04` (`scaling_protocol.py`): Retain registered Path A & Path B models; add an identical-regularization size-only hazard comparator matching the structural model's ridge penalty; add common-prior sensitivity applying the same size prior to both size-only and structural hazards + common-size sensitivity across Path A & Path B; add nuisance-variation (`1%/2%` alternating missingness), near-boundary, censoring, and parent-leverage tests; freeze model hierarchy before L2 outcomes.
     - Production `D4` & Q3 readiness (`run_phase2c_prescale_diagnostics.py`, `phase2c_controls.py`): Verify Option A 7-head 3-rotation 3-budget enumeration (`252`/rot, `756`/3-rot) + identical-subset mask evaluation + Q3 extended denominator fields (`successes/achievable`, `declarations/all`, `infeasible_vs_underbudget`, pre-issue activity/season/horizon/delete-one stratification fields).
2. **Remote Stage 3A Completion & Stage 3B Execution (`scheduleurm` Exclusively)**:
   - Finalize in-flight `t47594` (Hub'Eau L1) & `t47604` (USGS Mississippi L1) + run post-acquisition audits & L1 sparse controls.
   - Sync cleared Round 8 code to `node004`, `gpu1`, `gpu2`; verify BLAS/PyArrow/pytest on remote stack.
   - Launch bounded F2 WebTRIS cutoff-only dev crawl (`2024-01-01..2024-03-03`) AND patched F7 `usgs-l2` CONUS OGC (`<= 2022-12-31`, no site cap).
   - Run Stage 3B dual canonical-curve extraction (`--mode mechanistic --sparse-layers`) on all approved L0/L1 panels + commit Stage 3B roster/crosswalk/prior-use registry + execute the **real-cohort blinded end-to-end prediction rehearsal** (hiding a lower-scale response partition as pseudo-target, sealing & scoring without refitting) + export train/meta-only L2 descriptors + fit definitive Stage 3B Path A/B scaling models and commit the **externally verified SHA-256 L2 prediction freeze**!
3. **HOLD Until Verified External Freeze & Stage 3C Checklist Clearance**:
   - Stage 3C fresh L2 evaluation (`--allow-l2`) + `score_frozen_predictions` + Option A 7-variant CUDA `D4` sweep.
   - **Phase 2D (`NOAA GHCNh E1` & locked future windows)** remains **STRICTLY SEALED** for its own independent prospective authorization.

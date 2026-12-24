00_round7_delta_summary.md文档05_plan_fidelity_and_integrity_audit(20261224-084220).md文档14_codex_results_reaudit_report.md文档round7_results_39jsons.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 043b407d9d115bf967e67860f73bf1e47b080a88 | verified: https://github.com/zhengliang311/sensing-compressibility/commit/043b407d9d115bf967e67860f73bf1e47b080a88]

# Round 7 Tier-W Delta Review Request — Phase 2C Stage 3A Materialization, Round 6.1 Hardening (`P1-01..P1-05`), 10 Real L0/L1 Sparse Rehearsals & 252-Fit Grouped 7-Variant CUDA `D4` Canary

**Repository & Pinned Revision:**
- Repo: `https://github.com/zhengliang311/sensing-compressibility` (`branch: main`)
- Certified Code HEAD: `8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6` (`462/462` offline synthetic tests passing with cached PyArrow `23.0.1`, `0` failed, `0` skipped, `18` real-data deselected)
- Archived Evidence & Audit HEAD: `043b407d9d115bf967e67860f73bf1e47b080a88` (includes all `37/37` pulled JSON receipts, `remote_receipt_sha256.json` [`37/37` remote-to-local SHA-256 matches], `scheduleurm_tasks_r7.json` [`15` Round 7 scheduler records], and Tier-L audit reports `11`, `12`, `13`, `14`)
- Tier-L Independent Read-Only Re-Audit (`14_codex_results_reaudit_report.md`): **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P0_COUNT: 0`** (residual 1 table timing split `77.4 min` fit+score vs `84.6 min` full `t47599` wall time and provenance qualifiers applied directly in `043b407d`).

**Attached Package (all mirrored verbatim at pinned commit `043b407d`):**
1. `00_round7_delta_summary.md`: Complete Round 7 delta summary covering Round 6 Tier-W `P1-01..P1-05` closure, 14 Stage 3A cutoff-only materialized panels (`F1/F3/F4/F5/F6`), in-flight F7/F8 hydrology status & disclosed source gaps, all 10 completed real L0/L1 full-horizon sparse rehearsals (`N_sup=55..5,477`, including `simbench_L1` at `5.08 GiB` peak RSS), and the 252-fit grouped 7-variant CUDA+CPU `D4` canary (`126/126` exact `stop_epoch` matches, `20%` and `50%` budgets).
2. `05_plan_fidelity_and_integrity_audit.md`: Itemized Plan-vs-Implementation Fidelity Table (`EXACT` / `MODIFIED_OR_COMPROMISED` / `DROPPED_OR_DEFERRED`) and full-baseline dominance gate.
3. `14_codex_results_reaudit_report.md`: Independent Tier-L read-only re-audit confirming `P0-01` (EPA zero-touch GMT isolation), `P0-02` (USGS OGC JSON/CSV redirect guard), `P1-01/02/04/06`, `T01..T04`, and `N01..N07` closed.
4. `round7_results_39jsons.zip`: All 37 pulled scientific & manifest JSON receipts (`5,611,010` bytes, `160,904` finite values, `0` NaN/Inf) plus the 2 provenance JSONs (`remote_receipt_sha256.json`, `scheduleurm_tasks_r7.json`).

**Please reply strictly in English** with an independent, rigorous referee-grade Round 7 Delta Review addressing:
1. **Staged Release Decision (`Stage 3B` -> `Stage 3C` -> `Phase 2D`)**:
   - Do you accept the completed Round 7 evidence (14 materialized Stage 3A panels, 10 real L0/L1 sparse rehearsals up to `simbench_L1` `N_sup=5,477`, 252-fit grouped 7-variant CUDA+CPU `D4` canary, `8a5620a6` zero-touch fixes) without repeating completed runs?
   - Do you authorize **Stage 3B GO**: dual physical+standardized canonical-curve extraction (`run_phase2c_prescale_diagnostics.py --mode mechanistic --sparse-layers`) on all L0/L1 panels -> **blinded end-to-end prediction rehearsal** on the real scaling cohort -> definitive Path A/B scaling fit + SHA-256 freeze (`export_frozen_predictions`)?
   - What exact exit checklist must be verified before we immediately proceed from the committed Stage 3B SHA-256 freeze into **Stage 3C** (fresh L2 evaluation via `--allow-l2`, `score_frozen_predictions`, and the Option A 7-variant CUDA `D4` sweep), while keeping **Phase 2D (`NOAA GHCNh E1` & locked future windows)** strictly sealed for its own separate prospective release?
2. **Stage 3A Source-Gap & Scope Ruling**:
   - Should we run planned **`usgs_conus_L2_q`** on hardened `8a5620a6` so F7 provides a fresh real-world L2 hydrology cohort alongside `eea_europe_L2`, `tamu_voltage_N10000`, and `simbench_L2`?
   - Should we formally record a scope amendment deferring/excluding `F1 PeMS L2` (missing 21-day D5-D7 partitions on HPC), `F8 UK EA` (HTTP `429`), and `F8 EStreams L2` (`12.28 GB` range timeout), and should we run **`F2 WebTRIS`** dev crawl (`L0/L1` or `L0/L1/L2`) now or defer it?
3. **Scientific Mechanism & Q3 Policy Guidance**:
   - Given the empirical contrast between `eea_germany_L0` (`option_b_regime_envelope` `50/105` FF vs `option_a_partial_pool` `1/76` FF on rotation 0) and EPA (`option_a` `0/0` declarations), should Stage 3B/3C report BOTH `option_b_regime_envelope` and `option_a_partial_pool` side by side as a pre-declared conservatism-vs-coverage frontier (or adopt a specific pre-registered shift diagnostic)?
   - Any methodological recommendations on presenting (a) the 6/10 retrospective interior-`alpha` wins vs 10/10 five-method `P2` wins, (b) the cross-grid power contrast (`tamu_load_N1125` `MW` 8.5x compression vs `tamu_voltage_N2000` high-dim `pu` vs `simbench_L0/L1` ultra-low-rank `pu`), and (c) the `D4_signed_readout` 50%-budget breakout on `FeederBW-P` and cross-budget sweep on `LamaH-CE`?
4. **Structured Verdict Footer**: Please end with an explicit verdict (`VERDICT: milestone_passed` or `VERDICT: targeted_fixes_recommended` or `VERDICT: blocker_found`), exact `P0` / `P1` counts, and a concrete release table for Stage 3B / 3C / Phase 2D.

# Round 7 Tier-W Delta Review

**Decision: Accept the completed Round 7 experimental evidence. Authorize bounded Stage 3B execution. Retain the hold on definitive prediction freezing and Stage 3C pending five targeted corrections.**

The program has made substantial progress since Round 6. The remaining issues are sufficiently localized that another broad qualification campaign would be unnecessary. However, my independent tests identified two particularly consequential risks concerning structural scaling extrapolation and the integrity of the prospective prediction interface.

### Independent review artifacts

- Round7_TierW_Review.md — Complete referee report, methodological adjudication and release checklist.
- Round7_TierW_Probes.py — Reproducible receipt reconstruction, synthetic counterexamples and numerical diagnostics.

I inspected the pinned [certified code](https://github.com/zhengliang311/sensing-compressibility/tree/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6) and [archived evidence](https://github.com/zhengliang311/sensing-compressibility/tree/043b407d9d115bf967e67860f73bf1e47b080a88/workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening). No remote experiments, raw-data acquisition or sealed-window access occurred during this review.

## 1. Independent verification and Round 6 closure

| Evidence | Independent result | Ruling |
| --- | --- | --- |
| Scientific and manifest receipts | 37/37 SHA-256 matches | PASS |
| Scientific JSON integrity | 5,611,010 bytes, 160,904 finite numbers | PASS |
| Materialization | 14 panels, 42 NPZ digest entries, 126 invariance entries | PASS |
| Reconstructible invariance hashes | 14 calendar and eight complete-mask hashes reproduced | PASS |
| Sparse rehearsals | 10/10 CSR dispatch, three actual sparse spectral solves | PASS |
| Saved-state scoring replay | 10/10 zero changed scientific fields | PASS |
| D4 canary | 126/126 paired stopping epochs, zero epoch-cap hits | PASS |
| Round 6 hazard recovery | All 16 specified synthetic cases reproduced | PASS |
| Offline synthetic pytest | 462 passed on one numerical configuration, 461 passed on another | Qualified PASS |

The SimBench L1 timing correction is valid. I independently obtained **4,643.57 seconds** for fitting and initial scoring and **5,077.22 seconds** for complete scheduler execution.

The EPA certification gate and USGS redirect fixes address their originally identified defects. The archived evidence does not establish historical incorporation of protected measurements.

I accept the Tier-L reporting corrections at 043b407d. The remaining 104 array-dependent invariance hashes, deployed revisions and historical host-level access cannot be independently reconstructed from this package.

**No completed materialization, rehearsal or D4 canary requires a blanket rerun.**

---

## 2. Remaining P0/P1 findings

### P0 — None established

I found no demonstrated contamination of the submitted scientific outcomes, fabricated result, unauthorized confirmation-window evaluation or numerical inconsistency invalidating the completed milestone.

The following P1 findings affect prospective release.

### P1-01 — USGS semantic violations can disappear into JSON fallback

**Priority: Before CONUS acquisition.**

In [acquire_stage3a_hydrology.py](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/scripts/v2/acquire_stage3a_hydrology.py), the batch acquisition caller propagates redirect refusals but catches other exceptions and falls back to individual JSON requests.

My synthetic transport supplied an out-of-window CSV observation dated 2023-01-01, followed by valid 2018 JSON.

| Diagnostic | Observed behavior |
| --- | --- |
| CSV semantic violation | Detected by the parser |
| Acquisition outcome | Succeeded through JSON fallback |
| Actual responses | Two |
| Recorded pages | One |
| Full-page CSV boundary case | Returned before row validation |

This extends the Tier-L residual accounting finding into a prospective isolation concern.

**Required correction:** Propagate date, station, series, unit and schema violations. Count every response before parsing, validate full pages, and restrict fallback to explicitly permitted acquisition conditions.

There is no evidence that this occurred historically.

### P1-02 — Fresh L2 eligibility remains unresolved for nested networks

Materialization and scientific freshness must be assessed separately.

The EEA construction is especially important.

| EEA partition | Eligible sites | Validation |
| --- | --- | --- |
| Germany L0 | 146 | 2022 |
| Western-Central Europe L1 | 368 | 2022 |
| Europe L2 | 725 | 2022 |

By construction, L1 is nested inside L2. At most **357 sites** lie outside the L1 roster before additional exclusions.

USGS Mississippi and CONUS have the same structural problem.

I recommend two complementary analyses.

1. **Primary incremental-target extrapolation.** Preserve the full L2 installation network while restricting scored sentinels to genuinely unused station-variable-time combinations. Freeze historical input reuse and target membership separately.
2. **Secondary full-network extrapolation.** Report overlapping nested-network results descriptively, alongside genuinely disjoint leave-parent and leave-provider transfer analyses.

Three nominal EEA rotations of 73 targets require 219 distinct targets. The initial arithmetic supports feasibility, subject to actual aliases, support and spatial strata.

Do not automatically designate an entire L2 panel as fresh because its corresponding result file has never been generated.

### P1-03 — Dual-service prediction freezing has an integration vulnerability

**Priority: Before definitive Stage 3B fitting.**

The [canonical-curve producer](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/phase2c_controls.py) emits both service metrics. The [scaling interface](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/scaling_protocol.py) consumes generic errors and baseline_scale fields.

My synthetic probes obtained the following results.

| Freeze challenge | Result |
| --- | --- |
| Hidden-response perturbation | Correctly invariant |
| Same-year USGS alias collision | Correctly rejected |
| Duplicate target IDs | Accepted |
| Service metric preserved in frozen identity | No |
| Physical series substituted for standardized series | Accepted, changing zero hits to one |

Implement an explicit service adapter.

| Service | Error series | Training baseline |
| --- | --- | --- |
| Physical | physical_errors | baseline_scale |
| Standardized | standardized_errors | standardized_baseline_scale |

Bind metric, placement, rotation, threshold, sentinel identities, order, support and descriptor digests to each frozen target.

There is another important integration detail. The mechanistic runner opens validation automatically after training. **A separate training-and-metadata-only L2 descriptor exporter is necessary for the blinded rehearsal.**

Also distinguish raw roster count, supported network count and supported installation capacity. These currently share potentially ambiguous field names across producers.

### P1-04 — Structural hazard extrapolation is sensitive to its regularization regime

**This is my most important new methodological finding.**

The revised count-aware hazard successfully resolves the original ordinal-grid problem. All 16 published synthetic examples passed independently.

However, the size-only hazard receives special elasticity bounds, location regularization and scale priors. Introducing a second varying feature changes those assumptions.

I reproduced the registered continuous $C/5$ law on the heterogeneous training grids, predicting at $C=9{,}000$, where the correct budget is 1,800.

| Synthetic configuration | Fitted size elasticity | Probability at 1,800 | Predicted mode |
| --- | --- | --- | --- |
| Constant 1% missingness | 1.0000 | 0.999741 | 1,800 |
| Irrelevant alternating 1%/2% missingness | 1.0585 | $5.60\times10^{-13}$ | 2,700 |

A separate size-only diagnostic replacing the special ridge rule with the generic interval-model rule reduced correct-bin probability to $6.37\times10^{-24}$.

This is a deliberately demanding boundary example. It demonstrates that the published recovery experiments establish grid functionality while leaving structural extrapolation robustness unresolved.

**Required action:**

- Retain the registered Path A and Path B models.
- Add a size-only hazard using the structural model's identical regularization.
- Add a sensitivity applying common size priors to both models.
- Test nuisance variation, near-boundary requirements, censoring and parent-level influence.
- Freeze the resulting comparison hierarchy before observing L2 responses.

A negative structural forecasting result remains scientifically valuable. The design must support attribution of any improvement to structural information.

### P1-05 — Cross-environment spectral portability

I independently reproduced the complete **462 passed, 18 deselected** result using an OpenBLAS Sandybridge kernel.

Under the default Haswell kernel in this environment, the same offline test selection produced **461 passed, one failed**. Both SciPy 1.17.0 and 1.15.3 exhibited the failure.

The 24-node synthetic complete-graph case requested three eigenpairs and received one, causing _fixed_spectrum to index beyond the returned array.

A temporary in-memory full-decomposition fallback passed the failing test.

Before production dispatch, enforce returned eigenpair cardinality, residual and tied-block completeness checks. Permit a bounded dense fallback for small matrices and stop safely on unresolved large cases. Pin the production numerical environment.

This finding does not invalidate the archived experimental results.

---

## 3. Stage 3A scope adjudication

| Family | Decision |
| --- | --- |
| **F1 PeMS** | Retain L0/L1. Formally defer L2 under the documented partition shortage. |
| **F2 WebTRIS** | Attempt one bounded **L0/L1/L2** development crawl now, with a predeclared resource and coverage ceiling. |
| **F3 EPA** | Retain development fitting. Keep 2022 national evaluation DEV_EXPOSED. |
| **F4 EEA** | Retain L2 subject to the novel-target eligibility audit. |
| **F5 TAMU** | Keep load MW and voltage pu separate. Voltage supplies an L1→L2 pair. |
| **F6 SimBench** | Retain the complete simulated voltage ladder. Audit shared profile ancestry. |
| **F7 USGS** | **Prioritize CONUS acquisition after P1-01**, using a patched descendant of 8a5620a6. |
| **F8 Europe** | Complete Hub'Eau and verify its LamaH crosswalk. Formally defer UK EA and EStreams L2. |

WebTRIS merits a bounded attempt because it represents the remaining available route to operational traffic L2 evidence under the proposed scope. Use only the permitted development partition through 3 March 2024.

For USGS, explicitly select the OGC backend, verify the inherited Mississippi cache, preserve the 2022 acquisition ceiling and audit downstream-network coverage.

The eventual paper should distinguish **eight nominal sampling families** from the number of completed ladders, fresh operational evaluations and independent parent networks.

---

## 4. Scientific mechanism and Q3 policy

### P2-01 — Report both calibration policies, retaining the recency controls

**Yes. Preserve Option B as the registered research reference and Option A as a mandatory parallel comparator.**

My reconstruction across the ten rehearsal panels produced the following results for mask_averaged_mismatched_risk.

| Policy | FF / declarations | FA / achievable | Successful services / achievable |
| --- | --- | --- | --- |
| Option A | **1/177** | 56/232 | 176/232 |
| Option B | 11/194 | 44/232 | 183/232 |
| Latest-three maximum | 10/206 | **31/232** | **196/232** |
| All-six maximum | **1/169** | 64/232 | 168/232 |
| Pooled legacy | 22/209 | 33/232 | 187/232 |

These are descriptive aggregate counts over correlated decisions.

Moving from A to B produces **seven additional successful services at the cost of ten additional false-feasible declarations**.

The German result is even more informative.

| Germany, primary predictor | Option A | Option B |
| --- | --- | --- |
| FF / declarations | 1/16 | 10/21 |
| Successful services | 15/15 | 11/15 |
| Boundary FF | 0/4 | 4/4 |
| False abstentions | 0/15 | 0/15 |

B lost four successful decisions and gained none. All six single-calibration-block deletion cases retained its 10/21 failure count.

Conversely, A abstained on every EPA query. Its conditional FF rate is undefined.

I would therefore avoid claiming an established A/B Pareto frontier. Latest-three deserves continued inclusion.

Preregister a diagnostic using training-only activity percentiles, seasonal and horizon compatibility, available calibration blocks and deletion sensitivity. Initially use it for prospective stratification. A learned switching rule requires separate evaluation.

### P2-02 — The placement evidence is promising and selection-sensitive

Independent reconstruction gives a more useful hierarchy.

| Claim | Result |
| --- | --- |
| Better P2 endpoint beats the three displayed comparators | 10/10 |
| Fixed P2_std beats those comparators | 9/10 |
| Fixed P2_phys beats those comparators | 7/10 |
| Better P2 endpoint wins individual rotations | 28/30 |
| Interior alpha improves both endpoints | 6/10 |
| Magnitude of positive interior improvements | 0.115–1.495% |

Additionally, two of ten repeated random placements beat the best endpoint on EPA CA.

The defensible conclusion is that variance-weighted placement provides a strong family of designs, with heterogeneous optimal weighting. Prospective superiority requires training-only selection of alpha and covariance.

### P2-03 — Interpret cross-grid compression carefully

The TAMU load result is an **8.47-fold reduction in graph bandwidth** relative to the physical-only representation.

It does not establish an 8.47-fold sensor reduction at fixed service quality.

The strongest scientific observation is the contrast between TAMU and SimBench voltage systems despite their common pu units.

| Panel | $d_{\mathrm{eff}}$ | $d_{95}$ | $K_{\mathrm{optw}}$ |
| --- | --- | --- | --- |
| TAMU load | 9.17 | 28 | 119 |
| TAMU voltage | 73.02 | 1,057 | 1,761 |
| SimBench L0 | 2.13 | 3 | 17 |
| SimBench L1 | 2.06 | 3 | 28 |

Require matched temporal aggregation, profile-duplication diagnostics and standardized service comparisons.

The rewiring evidence also needs absolute effect sizes. SimBench L1's approximately 39-SD contrast corresponds to an absolute retention difference of only 0.00362.

### P2-04 — Preserve the seven-variant D4 lineup

The signed-readout result is sufficiently compelling to retain it as the primary nonlinear challenger.

- **FeederBW-P, 50%:** Signed wins among D4 variants in all three paired seeds. D1 and D3 remain superior.
- **FeederBW-P, 20%:** Temporal-only retains the lower mean error among D4 variants.
- **FeederBW-|P|:** Temporal-only retains the lower D4 mean at both budgets.
- **LamaH:** Signed wins all six paired seed-budget comparisons against the alternatives.

LamaH's signed mean RMSE increases slightly from 4.5734 to 4.5921 with increasing budget. Claim cross-budget leadership while acknowledging the absence of monotone improvement.

The mechanistic interpretation should emphasize affine signed readout flexibility. At FeederBW-P 50%, mean sentinel negative mass of approximately 1.01 implies an average affine-row $L_1$ norm of approximately 3.02. This motivates a targeted measurement-noise and outage sensitivity analysis.

Retain the seven variants, $\lambda=0.25$, D1/D3 controls and separately budgeted matched-random-mask diagnostic.

---

## 5. Exact Stage 3B → Stage 3C release contract

The following requirements should be machine-verifiable.

1. **Scope lock.** Commit eligible panels, exclusions, parent networks, quantities, evaluation roles and exposure records.
2. **Canonical extraction.** Export dual service curves, training descriptors, candidate populations, sentinel IDs and installation orders. Preserve the global Round 6 budget grid and separate zero climatology.
3. **Blinded rehearsal.** Use an actual lower-scale response partition as a concealed pseudo-target. Demonstrate prediction freezing and scoring without refitting. Restrict actual L2 preparation to approved training and static metadata.
4. **Adversarial interface checks.** Reject duplicate targets, metric swaps, altered thresholds, changed orders, mismatched support and overlapping outcome identities.
5. **Scaling specification.** Freeze both paths, matched-prior nulls, censoring rules, feature lists, thresholds and parent-macro scoring.
6. **External prediction commitment.** Verify the committed SHA-256 and associated manifests independently before opening L2 validation. --allow-l2 alone is insufficient.
7. **Compute qualification.** Meter the exact mechanistic workload, peak RSS, disk, concurrency and clean-process reproducibility. The default mechanism implementation can generate 135 greedy objective orders before additional controls.
8. **D4 production manifest.** Verify enumeration of all seven variants, four anchors, three budgets and three seeds. This gives 252 CUDA fits per rotation, or 756 across three rotations. The existing grouped canary covers a different configuration matrix.

Once these checks pass, Stage 3C may proceed for the committed eligible roster without another broad qualification cycle.

## 6. Final release ruling

| Stage | Decision | Release condition |
| --- | --- | --- |
| Completed Round 7 evidence | **ACCEPT** | No blanket repetition |
| Outstanding Stage 3A CONUS | **CONDITIONAL GO** | Close P1-01 |
| Stage 3B L0/L1 canonical extraction | **BOUNDED GO** | Explicit roster, descriptor export and qualified numerical stack |
| Stage 3B blinded rehearsal | **GO** | Implement the service and identity checks |
| Stage 3B definitive fit and freeze | **HOLD** | Close applicable P1-01 through P1-05 and pass the rehearsal |
| Stage 3C fresh L2 evaluation | **HOLD** | Verified external freeze, eligible outcomes and execution qualification |
| Stage 3C Option A D4 | **HOLD** | Verified freeze and production sweep manifest |
| Phase 2D | **STRICTLY SEALED** | Separate prospective authorization |

NOAA GHCNh E1 must remain unacquired. All locked future windows remain sealed. FeederBW November 2024–March 2025 remains permanently DEV_ONLY, and LamaH retains its conditional prospective status.

**Overall assessment:** The research architecture remains scientifically promising. The strongest emerging contribution is the distinction between representational compressibility, attainable service compressibility and reliable prospective budget forecasting. Preserving that distinction through Stage 3C will substantially strengthen the eventual Nature-level scientific argument.

纯文本

`ROUND: 7
REVIEW_TIER: W
COMPLETED_EVIDENCE: ACCEPTED
REPEAT_COMPLETED_RUNS: NO
P0_COUNT: 0
P1_COUNT: 5
P2_COUNT: 4
STAGE_3B_EXTRACTION: BOUNDED_GO
STAGE_3B_BLINDED_REHEARSAL: GO_WITH_ENTRY_CHECKS
STAGE_3B_DEFINITIVE_FREEZE: HOLD
STAGE_3C: HOLD_PENDING_VERIFIED_FREEZE
PHASE_2D: STRICTLY_SEALED
VERDICT: targeted_fixes_recommended`

Round7_TierW_Review.mdRound7_TierW_Probes.py

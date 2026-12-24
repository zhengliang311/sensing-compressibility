# Round 7 | Phase 2C staged release review

**Decision — accept the completed evidence and release bounded Stage 3B work. Hold the definitive prediction freeze and Stage 3C until the applicable gates below pass. Maintain the separate Phase 2D seal.** No completed qualification experiment warrants a blanket repeat. The most consequential remaining issue is defining what a fresh forecast predicts. A new L2 network file can contain hundreds of previously evaluated site-years.

I reviewed [code 8a5620a6](https://github.com/zhengliang311/sensing-compressibility/tree/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6) through [archive 043b407d](https://github.com/zhengliang311/sensing-compressibility/tree/043b407d9d115bf967e67860f73bf1e47b080a88/workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening). The intervening GitHub comparison contains no Python changes. I read the three supplied documents, compared the evidence with the archive, inspected the relevant v2 code and ran local offline tests and original synthetic probes. I did not access remote hosts, raw measurements, locked windows or E1. This review gives scientific release recommendations and does not submit jobs.

## 1. What the evidence establishes

| Check | Independent result | Scope |
|---|---|---|
| Archive | Three documents and 37 scientific or manifest receipts agree byte for byte. The two provenance files agree after CRLF normalization. All 37 SHA-256 digests match the recorded local and remote values. | 5,611,010 bytes, 160,904 finite numbers excluding booleans. These are comparisons to exported records. |
| Materialization | 14 panels across five nominal families, 42 NPZ digest entries, 126 invariance entries. I regenerated 14 calendar and eight complete-mask digests. | The other 104 invariance hashes and actual NPZ contents require host verification. Four materialized L2 panels have no rehearsal scores in the archive. |
| Scheduling | 12 done, one failed, two running in the exported snapshot. | The PeMS artifacts survive the aggregate failure of t47578. t47610 has no explicit exit code. t47604 and t47594 have no final evidence here. |
| Rehearsals | All ten used CSR graph layers, three used sparse solves for both reported bandwidths, ten saved-state replays changed zero scientific fields. | SimBench L1 had 5,477 supported sites, 5,200.45 MiB peak RSS and 4,643.57 s fit plus score. The full job took 5,077.22 s. These are distinct clocks. Replay tests scoring and aggregation. |
| D4 | 126 matched configurations, each run on GPU and CPU. All 126 stopping epochs matched, all below 80. The largest whole-sentinel RMSE difference was 0.00025728 on LamaH. | Prefixes, disjoint held IDs, RMSE from SSE and counts, and seedwise comparisons checked. Peak allocated CUDA memory and scheduler GPU usage measure different quantities. |
| Round 6 regression checks | The 16 size-only examples recover the specified bins with minima 0.999697 and 0.999568. The four disconnected cycles give K = 4 and held retention ≈1. The same-year USGS alias collision is rejected. | Those particular failures are closed. New integration and portability cases remain below. |

The final archive resolves the timing and historical attribution problems identified in report 14 sufficiently for this milestone. The EPA certification gate and OGC redirect refusal are meaningful forward fixes. Earlier runs cannot acquire new provenance retrospectively. In particular, exclusion from numeric accumulation and a host-level demonstration of zero payload reads are different assertions. No supplied evidence demonstrates incorporation of a sealed measurement into a reported result.

## 2. Findings and pass criteria

**P0 count is zero for the submitted evidence.** There are five open P1 findings. Each gates its affected work. A source can be excluded by a dated pre-fit amendment without holding unrelated work. An actual protected-window access, contaminated fit or pre-freeze outcome use would require stopping and quarantining the affected claim.

### P1-01 — Stop on USGS observation-contract violations before CONUS

In [the OGC parser](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/scripts/v2/acquire_phase2b_usgs_l0.py), a CSV page at the limit returns before row validation. In [the multi-HUC caller](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/scripts/v2/acquire_stage3a_hydrology.py), fetch_batch propagates redirect refusals but turns other exceptions into zero recorded pages and a JSON retry.

My offline transport supplied a valid-site CSV dated 2023-01-01 outside the 2018–2022 request, followed by valid 2018 JSON. Acquisition returned the 2018 row and reported one page after two responses. With limit one, the CSV parser returned None. This establishes a silent recovery path. It does not establish that the provider ever sent such a page.

**Exit.** Validate received rows even on a full page. Count every attempt and response before parsing. Stop and quarantine on interval, station, series, unit, redirect or schema inconsistency. Allow only enumerated safe retries or validated pagination. Require confirmed daily mean discharge and cfs provenance for every value, including resumed files. Exercise out-of-range, mixed, full-page, missing-unit, cache and normal fallback cases. A complete body has already arrived when the CSV parser checks dates. A zero-access claim additionally needs source partition or request-boundary evidence. Never retain excluded values in the audit log.

### P1-02 — Freeze a defensible target population

[Air materialization](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/scripts/v2/materialize_stage3a_hpc.py) uses a common series collection, common eligibility rule and 2022 calendar. The EEA L1 roster of 368 is nested in the 725-site European roster by construction. **At most 357 sites lie outside L1** before alias, support, prior-use and stratum checks. This is a roster calculation, not a count of reused scored sentinels. The six Mississippi HUC2 regions are likewise nested in CONUS 01–18. EPA 2022 is already DEV_EXPOSED regardless of a new file name.

**Preferred design.** Before selection, join every historical target, validation input, calibration use and whole-field diagnostic to canonical identity × variable × time. Bind roles separately. Draw fresh scored sentinels from genuinely unused sites, with group and spatial constraints, using the full intended L2 network for candidate selection. Freeze the parallel lower-scale estimand and report geographic composition. EEA's nominal three rotations of 73 would need 219 distinct targets. The arithmetic permits this, subject to the registry and stratum checks. Shared contemporaneous inputs narrow the claim to incremental target generalization. Do not relabel a 357-site subnetwork as a 725-site network.

**Alternative.** Give full nested curves descriptive status. Fit separate leave-parent, leave-provider and leave-domain transfer forecasts where disjoint outcomes exist. Removing a parent from fitting cannot erase prior inspection. Keep thinning derived from L2 outside fitting, distinguish expansion from densification, and report independent parent counts. Map panel-prefixed power bus IDs to underlying system, version, scenario and profile ancestry. Distinct strings prove little about shared trajectories. Report real and simulated evidence separately.

**Exit.** Commit the roster, crosswalk, prior-use matrix, conflict resolution, actual held IDs, retained inputs, group constraints, rotation seeds and eligible denominators before any target outcome read. The [exposure checker](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/exposure_ledger.py) rejects shared station-years when given truthful membership. Preserve that behavior. Use a separate positive Stage 3C development allowlist. The confirmation flag includes other phases' sealed sources.

### P1-03 — Bind the physical and standardized services end to end

[Canonical curves](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/phase2c_controls.py) place physical loss in errors. [The scaling reader and scorer](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/scaling_protocol.py) consume errors and baseline_scale. The metric field is absent from the frozen identity. Hidden-label perturbations left my forecast bytes unchanged, a positive result. However, duplicate target IDs were accepted, and a physical series substituted for a standardized one changed zero positive hits to one under the same valid digest. This is a prospective integration risk. The qualification tables use separate code.

| Service | Project into errors | Project into baseline_scale | Population to audit |
|---|---|---|---|
| Physical | physical_errors | baseline_scale | Observed sentinel cells |
| Equal-site standardized | standardized_errors | standardized_baseline_scale | Resolved sites with positive training variance and observations |

**Exit.** Require a unique composite identity including fold, panel, variable, window, metric, placement, rotation, epsilon ratio and endpoint. Bind the training baseline, absolute threshold, support, held sites, order, grid and descriptor digests. Keep realized validation-mask content sealed. Bind the mask rule and opaque partition commitment before scoring and verify the realized mask on opening. Test asymmetric scales, missing and duplicated rows, swapped metrics, changed orders, alias collisions and altered thresholds. Score raw zero-inclusive curves against the external commitment.

Capture descriptors on the first permitted training pass. The [mechanistic runner](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/scripts/v2/run_phase2c_prescale_diagnostics.py) opens validation after fitting and cannot serve as a blind L2 descriptor exporter. Build a train-and-meta-only entry point. Persist d_eff from basis.metrics, c_sigma, a defined training missingness denominator, candidate and sentinel identities, transforms and model features. Rename manifest n_candidates to raw roster count before joining. EEA has 1,960 raw candidates, 725 eligible sites and a smaller rotation-specific supported installation pool C. Path A uses C, Path B normally uses supported N. A supplied log_n overrides both. Forbid accidental overrides and silent feature omission.

### P1-04 — Separate size regularization from evidence for structural predictors

The count-aware hazard fixes the old ordinal-grid defect. Path A uses log-logistic count intervals, Path B uses lognormal intervals. Both extrapolate under parametric assumptions. In DiscreteFirstHitHazardModel._ridge the size-only regime can receive a bounded elasticity, a different location penalty and a count-resolution scale prior. A second varying feature removes that branch.

I used the dossier's continuous C/5 law on C = 60, 120, 200, 300, 420, 560, 680, 786 and extrapolated to 9,000, with d_eff = 30 and c_sigma = 0.5.

| Path A challenge | Estimated size elasticity | Probability at the correct 1,800 | Mode |
|---|---:|---:|---:|
| Constant missingness 1% | 1.0000 | 0.999741 | 1,800 |
| Alternating 1% and 2%, target 1% | 1.0585 | 5.60 × 10⁻¹³ | 2,700 |

A second probe kept only log size and substituted the base interval class's generic ridge for the special size-only rule. Correct-bin mass fell to 6.37 × 10⁻²⁴. The true requirement lies on a tested boundary, making this a deliberately sharp stress test. It demonstrates prior sensitivity and extreme confidence. It does not estimate real L2 error.

**Exit.** Retain the registered models. Add an otherwise identical size-only hazard with the structural fit's regularization and a common-size sensitivity across A and B. Provide a separate sensitivity applying the same size prior to both hazard designs. Test nuisance variation, near-boundary and off-grid counts, censoring, parent effects and leave-parent leverage. Fix the model hierarchy before real L2 responses. A disappointing forecast is an admissible scientific outcome. A comparison confounding regularization with feature value cannot support a structural attribution.

### P1-05 — Guard short eigensolver returns on the production stack

I reproduced 462 passes and 18 deselections on NumPy 2.3.5, SciPy 1.17.0, PyArrow 23.0.1 and OpenBLAS 0.3.30 using the Sandybridge kernel. With the default Haswell kernel the same unmodified selection yielded 461 passes, one failure and 18 deselections. SciPy 1.15.3 on the default kernel also failed this case.

The synthetic vertical pilot uses a 24-node complete graph. In [the spectral implementation](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/representation.py), the top-three subset returned one eigenpair locally. The tie check indexed the second and raised IndexError. A temporary in-memory fallback using a full evd decomposition on this small matrix passed the failing test. No archived run is shown to have suffered this fault.

**Exit.** Check returned cardinality, finiteness, residuals and boundary completeness before indexing. Use verified full decomposition only within a declared size and memory bound. Otherwise stop or retry using a qualified solver. Preserve complete tied blocks, disable explicit truncation for production, add a simulated short-return test and pin the deployment BLAS, CPU, solver and thread configuration. Repeat the synthetic suite on that stack.

## 3. Source and scope rulings

| Family | Pre-fit decision |
|---|---|
| F1 PeMS | Retain D4 L0/L1 as published. Formally defer L2 because the searched HPC roots lack the D5–D7 periods. The search does not establish global unavailability. |
| F2 WebTRIS | Attempt one resource-bounded, cutoff-only L0/L1/L2 crawl now. This is the remaining route to a traffic L2 under the proposed scope. Fix the inventory, request and time budgets, minimum coverage and stop date first. Use only 1 January through 3 March 2024, no mixed 12-week gzip. The current family loop iterates all levels. Audit actual nesting. If incomplete at roster lock, retain valid lower levels as development only and defer the L2 claim. |
| F3 EPA | Permit 2022 development calibration and label any national score retrospective. Keep 2023–2024 sealed. |
| F4 EEA | Materialization accepted. Release only audited novel targets to the fresh analysis under P1-02. An automatically written eligibility flag cannot authorize a later phase. |
| F5 TAMU | Keep load MW and voltage pu separate. Voltage supplies an L1-to-L2 pair. Load is a singleton. No same-quantity three-level ladder exists here. |
| F6 SimBench | Retain the simulated voltage ladder. Check scenario, profile reuse and buses before making a transfer claim. |
| F7 USGS | Retain CONUS as a priority real L2. Acquire only after P1-01 on a patched descendant, explicitly selecting usgs-l2 and OGC, no site cap, fresh or independently reverified cache, requests through 31 December 2022. Check dates, units, daily flags, HUC structure, downstream indexing, isolated gauges and alias intersections. Audit t47604 separately. A clean cache cannot prove response history. No expanded 2023–2024 permission follows from HUC-05. |
| F8 Europe | Require a final Hub’Eau manifest, L/s to m³/s provenance and an actual LamaH crosswalk. Mark routing unavailable. Formally defer UK EA and EStreams L2 for this freeze given the reported 429 and timeout. These are operational observations. Exclude later arrivals from the registered score. |

Publish an eight-family **sampling frame** with separate counts for materialized panels, development fits, fresh outcomes, independent parents and real versus synthetic systems. Do not describe this as eight completed ladders. If no fresh operational L2 passes, narrow the real-world claim. A simulator cannot fill that denominator.

## 4. Scientific assessment and P2 reporting items

### P2-01 — Q3 needs two policies and an explicit service denominator

Preserve B as the registered research reference and A as a mandatory parallel comparator. Keep pooled, latest-three and all-six controls. The primary predictor is mask-averaged mismatched risk, with historical out-of-fold D1 replay shown separately. Do not choose a winner by inspecting Germany or EPA. The following sums are descriptive across ten panels on rotation zero. Each predictor has 3 layouts × 12 thresholds per panel. These decisions share outcomes.

| Policy | Masked FF / declarations | False abstentions / achievable | Successful services / achievable | Replay FF / declarations |
|---|---:|---:|---:|---:|
| A, partial pooling | 1/177 | 56/232 | 176/232 | 1/167 |
| B, regime envelope | 11/194 | 44/232 | 183/232 | 12/195 |
| Latest-three maximum | 10/206 | 31/232 | 196/232 | 11/209 |
| All-six maximum | 1/169 | 64/232 | 168/232 | 0/166 |
| Pooled legacy | 22/209 | 33/232 | 187/232 | 16/207 |

Moving from A to B added seven successful services at the cost of ten additional false-feasible calls. Latest-three has fewer aggregate errors of both kinds than B, while individual panels differ. The A/B comparison is useful, but a two-point Pareto frontier is unproven.

On Germany, B's 50/105 and A's 1/76 pool five predictors. On the primary predictor B served 11/15 achievable decisions and failed 10/21 declarations, including all four boundary declarations. A served 15/15, failed 1/16 and failed zero of four boundary declarations. Both have zero false abstentions. B lost four services, gained none and saved 1.27 sensors on the eleven joint successes. All six single-origin deletions retained 10/21. On replay, B failed 10/21 and A 0/15. On EPA, A made no declarations and missed all 12 and 15 achievable primary queries. Its conditional FF rate is undefined. Neither SimBench panel has a boundary query on this grid.

Freeze FF/declarations, FA/achievable, successes/achievable, declarations/all, boundary coverage and FF, excess sensors on common successes, and infeasible versus underbudget errors. Report per parent and macro-average, with dependence-aware uncertainty and transparent small-parent limitations. If failure costs are specified, predeclare decision loss. For the illustrative loss cF × FF + cA × FA, the masked pooled B-minus-A difference is 10cF − 12cA, before installation costs.

For a prospective shift diagnostic, log each origin’s pre-issue activity percentile, season and horizon match, budget-specific calibration support and delete-one decision stability. Compare to matched-duration rolling blocks where data permit. The air calendar uses approximately 104-day calibration blocks versus a year of validation. A maximum over a small selected stratum offers no calibrated 90% guarantee. Use the flag for stratification now. A switch rule would need training-only development and later untouched evaluation. The receipts do not identify a causal air-quality shift.

### P2-02 — Place the selection step inside the estimand

I reconstructed physical RMSE from SSE and cell counts, integrated over distinct achieved counts within each rotation, then averaged rotations. The better endpoint won 10/10 against MI, the displayed random order and top variance. Fixed P2_std beat those three on **9/10**, fixed P2_phys on **7/10**, and the endpoint pair won **28/30** individual rotations. On EPA CA two of ten additional random draws beat the best endpoint. Include the random distribution, independently tuned MI, covariance sensitivities and separately marked target-aware upper bounds.

The best of three interior alpha values improved six panels by **0.115–1.495%** over the better endpoint. Report the spread and full curves. For a deployable claim, select alpha and covariance inside training-only chronological folds with identical budgets and target rules. Freeze the selected order before outer scoring. Separate the placement objective from the service metric. The canonical grid changes the integration range, so legacy ranks are not canonical results.

### P2-03 — Keep representation, service and causality distinct

The TAMU load ratio 1,008/119 = 8.47 is physical-only versus optimized graph bandwidth. Raw-to-optimized is 982/119 = 8.25. Neither ratio measures sensors saved at a fixed error. TAMU voltage has d95 = 1,057 and K_optw = 1,761. SimBench has d95 = 3 at both levels and K_optw = 17 and 28. The two voltage systems demonstrate heterogeneity within a unit. Quantity, generator, network type, cadence, normalization and profile reuse all remain potential explanations.

Show a common-cadence and native-cadence comparison, aligned horizons, a training-defined profile-duplication audit and equal-site standardized service at fixed relative tolerances. Report attained sensor fraction and censoring. PeMS is as-published. Restore the observed-only sensitivity or amend that roadmap item explicitly. Physical rewiring at 25 draws has minimum corrected tail probability 1/26. The SimBench L1 absolute retention gain is 0.00362 despite a 39.37-SD contrast. Report absolute effects and multiplicity, and distinguish graph alignment from decision improvement.

### P2-04 — Preserve seven D4 heads and the linear controls

On FeederBW-P at b = 100, signed wins the nonlinear comparison in all three paired seeds. Mean RMSE is 5.4217 kW versus 5.5566 for the closest D4, 5.2334 for D1 and 4.9068 for D3. At b = 40 the temporal-only mean wins among D4 variants. Temporal-only also wins both rectified-channel D4 means. On LamaH signed beats each alternative at both budgets across all six paired seed-budget comparisons. Mean RMSE increases slightly from 4.5734 to 4.5921 m³/s. Cross-budget rank leadership does not imply a monotone benefit of adding sensors.

The [signed readout](https://github.com/zhengliang311/sensing-compressibility/blob/8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6/sensingcompress/v2/transformer_d4.py) adds a row-centered correction to softmax. Temporal-only itself learns an unrestricted spatial linear map. The result supports readout flexibility on transformed signals. Negative coefficients do not identify reverse flow or a graph mechanism. At P100 the mean sentinel negative mass ≈1.01 implies mean row L1 norm ≈3.02 for affine rows. Test bounded perturbations and outages on the same held cells. Compare constrained, unrestricted and matched-random masks on identical sentinel subsets. Freeze flood-tail, export-sign and grouped uncertainty analyses. Fallback versus constrained gauge means alone cannot identify a mask effect.

## 5. Release checklist

### Stage 3B entry and freeze

1. Commit a dated scope amendment and a positive list of lower panels, roots and statuses. Supply explicit panel names to the mechanistic runner, whose defaults target earlier controls. On the first pass save the P1-03 sidecars. Verify the exact numerical environment and instrument representative upper L1 use before broad dispatch.
2. Keep legacy Q3 and D4 budgets separate from the canonical grid. Use the deduplicated positive union of 1, 2, 5, 10, 20, 40 and floor fractions 5%, 10%, 20%, 30%, 50%, 70% of C, all capped at floor(0.70 C). Keep zero climatology separate, first-positive and no-hit counts explicit, first hit primary and sustained hit a locked sensitivity. Missing service is unestimable. Freeze by metric, epsilon and placement or explicitly condition on them. MI and random currently occur only on rotation zero in this path. Use matched comparisons or extend the orders before extraction.
3. Use the real approved cohort for a blind rehearsal. Hide a lower-scale response partition as a pseudo-target, seal its forecast and score it once without refitting. For actual L2 use only approved training and static metadata. Deny access to validation files. Perturb mock hidden responses and require byte-identical exports. Require wrong service, threshold, station, order, support, digest, missing row, duplicate and extra row to fail. Verify no L2-derived thinning in the training rows.
4. Freeze both paths, common-prior comparisons, size-only and fixed count/fraction nulls, transforms, support ranges, at-risk counts, all probabilities including no-hit and log masses, and zero-action rule. Use parent-macro negative log score and achievability Brier, with conditional count errors, zero hits, censoring and extrapolation flags. Predefine handling of empty or all-censored folds. Freeze all descriptors and outcomes on the training side and all eligible prediction rows on the target side.

### Stage 3C exit from hold

5. Independently verify the committed external digest and runtime code, environment, command, split, descriptor, target, order, feature and policy manifests **before** permitting any L2 validation file to open. An internal digest and the --allow-l2 switch alone are insufficient. Force rejection of an internally consistent replacement payload with a different external digest.
6. Qualify the actual command and largest relevant shapes on synthetic data. The mechanistic default can generate 3 × (5 + 10 × 4) = 135 greedy orders before extra controls. Dense covariance, Gram and decoder operations remain. Measure peak resident memory, scratch, wall time, concurrency, GPU usage, restart and one clean-process reproduction. Permit serial execution when qualified. Otherwise set an explicit tested maximum. A lean canonical path needs prefix and score parity.
7. Commit Option A at four anchors × three budgets × seven heads × three seeds = 252 CUDA fits per rotation, 756 for three rotations if retained. Keep signed λ = 0.25, D1/D3, seed pairing, 80-epoch policy, cohort and grouped split. Budget extra channels and matched masks separately. The canary used rotation zero and two budgets on three channels. Verify the production runner enumerates all intended rotations and uses seven heads. Ordinary d4-diagnostics selects only two or five. Do not count prior exposed canary cells as new evidence.
8. Once every applicable gate passes, launch only eligible L2 rows. Persist the immutable raw service curves and verify identities before score_frozen_predictions. Do not refit scaling models, select winners or alter D4 settings after opening outcomes. Use logged identical retries for technical failures. Exclude contaminated cells rather than replacing the test retrospectively.

### Phase 2D

Separate authorization is required. Keep NOAA GHCNh E1 unacquired. Precommit one region, product, variables, station rules and executable pre-history predictions. Under a later release, freeze training-derived orders and forecasts before a single opening of confirmation outcomes. Keep all US/EU future windows sealed, including traffic, air, hydrology and grid Q4. Do not extend HUC-05 eligibility automatically. LamaH remains conditional and degimpact excluded from prospective selection. FeederBW November 2024 through March 2025 remains permanently DEV_ONLY.

| Stage | Ruling |
|---|---|
| 3A completed evidence | ACCEPT, retain qualifications |
| 3B lower-scale extraction and blinded rehearsal | BOUNDED GO with explicit panels, sidecars and qualified environment |
| 3B definitive fit and prediction commit | HOLD until P1-01 for included F7, P1-02 through P1-05 and rehearsal pass |
| 3C fresh L2 and Option A | HOLD until the external freeze, partition and execution checks pass, then GO for that roster only |
| 2D | SEALED, independent prospective decision |

### Reproduction

Use the archived checkout and its v2 dependencies. The second path is the extracted ZIP root containing the provenance directory. Omit that path to use the pinned checkout’s own archived results. The optional fallback check changes only the running test process. No project source is changed.

```bash
python Round7_TierW_Probes.py /path/to/repo /path/to/results --fallback-check
```

The offline test comparison used a single BLAS thread, disabled third-party pytest plugin autoload and selected the twelve v2 modules. Run from the repository root in a fresh process for each numerical environment.

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -B -m pytest -p no:cacheprovider -q tests/test_v2*.py -k "not real"
```

For the separate kernel comparison, the alternate process additionally used OPENBLAS_CORETYPE=Sandybridge on the same host. Use the kernel comparison only as a diagnostic on a compatible host.

P0_COUNT: 0  
P1_COUNT: 5  
P2_COUNT: 4  
VERDICT: targeted_fixes_recommended

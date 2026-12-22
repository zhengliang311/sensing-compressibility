# Round 2 — Independent forensic audit

**Disposition: Retain Round 2 as development evidence. Block Phase 2 pending two P0 corrections.**

The numerical results are substantially sound. The principal problems concern historical cohort selection and deployment with unsupported sensor scales. Both arise in the actual datasets.

## 1. Severity-tagged findings

### P0-1 — Historical site selection embeds future availability

The five development splits have correct calendar boundaries. However, EPA and M25 inherit site populations selected using periods extending into the locked windows.

- **EPA.** The historical builder applies 20% completeness and gap-filling requirements across 2018–2024. Reconstructing that eligibility rule using training data alone produced 816 sites, with 687 shared with the historical 689. Two historical members supplied only 284 and 290 observed days even through validation.
- **M25.** The historical builder applies 70% completeness across twelve weeks. Sites `1321`, `138` and `25` fall below 70% even across the first nine weeks.
- The M25 fresh-install extraction also decompresses mixed-period reports before rejecting excluded dates. It skips their volume parsing, so literal zero file access cannot be certified.

The historical membership limitation is disclosed in `round2_summary.md:156`. The cutoff-only coverage audit correctly measures eligibility but leaves the inherited populations in the experiments.

**Required correction:** Construct Phase 2 populations from static inventories and training-period eligibility, then rebuild their physical graphs and sentinel sets. Preserve the historical Round 2 comparisons.

Evidence: `scripts/v2/materialize_dev_splits.py:198–244,325–351,375–389`, `scripts/path_b_epa_multiyear_cache.py:54–55,115–136`, `scripts/revision/webtris_12week_cache.py:439–451,764–767`, `docs/webtris_12week_execution_log.md:635–638`.

### P0-2 — PeMS admits newly reporting sensors without estimable training scales

Confirmed independently.

| PeMS obs100 diagnostic | Verified value |
|---|---:|
| Training availability | 36.30632% |
| Validation availability | 48.02973% |
| Sites reaching 80% training coverage | 0/673 |
| Sites with no training observations | 323 |
| Sites without training variation | 326 |
| Previously unseen sites reporting in validation | 6 |
| Newly reporting validation cells | 5,466 |

At 472 installed sensors, direct restricted-system reconstruction reproduced all three rotations.

| Rotation | Original RMSE | Unsupported inputs suppressed |
|---|---:|---:|
| 0 | 38.7379 | 21.4685 |
| 1 | 78.2394 | 21.1365 |
| 2 | 183.3770 | 24.7938 |

Station `401469` alone demonstrates the mechanism. It had zero training observations, subsequently supplied 1,437 validation readings reaching 653, and entered rotation 2 at placement rank 343. Removing that station alone reduced RMSE to **29.2401**.

**Required correction:** Freeze a training-derived input eligibility rule before Phase 2. Exclude unsupported scales from reconstruction inputs while preserving the original target population and adverse results. Handle budgets exceeding eligible capacity explicitly. A blanket 80% rule would eliminate this entire cohort.

Evidence: `sensingcompress/v2/data_loading.py:76–81`, `scripts/v2/run_round2_hardening.py:90–108,117–144,538–563`, `results/pems_support_diagnostic.csv:7,13,19`, `data/v2_splits/round2/placement_orders.json:80890`.

### P1-1 — Incomplete split manifest

All **12/12 recorded SHA-256 digests match**. The three `pems_d4_fwy101_L0_obs100` files are omitted because the materializer discards the second `write()` return value and records only the parent panel.

Independent reconstruction confirmed the omitted panel's contents.

**Correction:** Include the three obs100 artifacts in the existing manifest generation.

Evidence: `scripts/v2/materialize_dev_splits.py:386–392`, `data/v2_splits/manifest.json:2–15`.

### P1-2 — Stage C can combine scores and changed fit metadata

Stage B correctly verifies the sealed artifacts before validation. Stage C checks the receipt associated with the scores, then independently reloads the current parameters and resource profile.

An in-memory substitution confirmed that Stage C accepts changed parameter and timing records alongside the original scores. This can occur after an interrupted replacement fit.

The delivered artifacts are internally consistent.

**Correction:** Verify the existing receipt entries for the fit metadata consumed by Stage C before exporting.

Evidence: `scripts/v2/run_round2_hardening.py:453–460,464–474,848–872`, `tests/test_v2_round2_hardening.py:315–364`.

### P2 — Reporting and numerical consistency

- **EPA abstention wording.** Three attainable *layout decisions* share the same threshold, 0.50. The summary describes three attainable thresholds. `results/round2_summary.md:55`, `results/decisions.csv:425,429,433`.
- **PeMS population wording.** The panel contains 673 sites, including 68 sentinels per rotation, leaving 605 installation candidates. `results/round2_summary.md:156`, `sensingcompress/v2/placement.py:144–166`.
- **Graph standardization.** Historical and final graph fitting compute scaling through slightly different floating-point operations. On EPA, 202 Laplacian entries differed, with maximum absolute difference \(4.43\times10^{-5}\). All 483 P2 selections remained identical, and maximum RMSE change was \(2.56\times10^{-8}\). Use one standardization calculation. `sensingcompress/v2/representation.py:177–182`, `scripts/v2/run_round2_hardening.py:90–94`.

## 2. Leakage, immutability and stage separation

| Audit item | Result |
|---|---|
| Protected directories against Round 2 opening commit `ab1b04cb` | **Zero changes** |
| Round 1 archived numerical results | Unchanged |
| Five split calendars, dimensions and observation masks | Pass |
| Stable site IDs, directed/symmetric graph storage, physical-bound metadata | Pass |
| PeMS raw development-day reconstruction | 4,070,304 cells matched |
| EPA 2018–2022 reconstruction | All 689 × 1,826 cells matched |
| Stage A direct validation access | None found |
| Stage B sealed artifacts | **166/166 matched** |
| Validation scores associated with current receipt | Pass |
| Strict cutoff-only population independence | **Fails P0-1** |

The previous Round 1 commit `8e98d187` gained five review/archive files when Round 2 opened. No protected files changed subsequently.

The materializer's numeric-buffer slicing correctly skips locked signal ranges and correlation payloads. PeMS daily reads end May 3, and EPA daily reads end in 2022. The inherited membership and mixed-period file-access limitations prevent unconditional zero-leakage certification.

Evidence: `scripts/v2/materialize_dev_splits.py:87–120,123–195,236–244,255–258`, `sensingcompress/v2/data_loading.py:90–111`, `scripts/v2/run_round2_hardening.py:436–474,599–611`.

## 3. Mathematical and algorithmic verification

| Component | Independent result |
|---|---|
| D2 disconnected components | Static loss, dynamic last-anchor loss and recovery passed. Maximum absolute discrepancy \(5.88\times10^{-10}\). |
| Measurement preservation | Exact live measurements retained, including negative readings. Bounds applied correctly to estimates. |
| D3 primal and dual solvers | All three variants matched restricted direct solves within \(3.25\times10^{-14}\). |
| Decoder ledger | All 192 rows reproduced. Maximum relative physical-RMSE error \(7.97\times10^{-14}\). |
| Mismatched-risk identity | Direct trace and optimal-risk-plus-excess decomposition agree. |
| Mask-averaged risk | Joint training masks and pooled observed-cell denominators correct. |
| Historical replay | Chronological refitting, preceding-origin losses and calibration reproduced. |
| P5 Schur gains | All 515 stored M25 selections reproduced. Direct conditioning checks agreed within \(7.59\times10^{-12}\) scaled error. |
| Geographic scoring | All 432 rows reproduced. |
| Representation | All five records reproduced, including PCA and random-subspace controls. |

Evidence: `sensingcompress/v2/decoders.py:10–75,82–150,184–256`, `sensingcompress/v2/prior_forecast.py:96–171`, `sensingcompress/v2/placement.py:227–321`, `sensingcompress/v2/representation.py:177–225`, `scripts/v2/run_round2_hardening.py:188–231,234–266,352–403,492–520`.

### D4 causality and matched capacity

**All twelve saved fits passed independent scoring and mutation checks.**

The model selects retained sites before token construction, masks unavailable measurements, computes age within trailing windows, uses training-derived normalization and graph parameters, and excludes retained outputs from the training loss. Validation batches correctly preserve causal history across boundaries.

Changing unretained values, hidden masks, unavailable inputs and future samples produced **zero earlier-output change** in all four variants.

| Sensors | Parameters per variant | D1 | D3 graph | D4 full | Graph-free | Shuffled | Temporal-only |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 74 | 54,615 | 55.22 | 55.66 | 60.11 | 73.90 | 74.56 | 84.97 |
| 147 | 108,270 | 52.36 | 54.05 | 53.75 | 56.21 | 56.42 | 81.03 |
| 368 | 270,705 | 53.32 | 52.78 | **49.09** | 49.35 | 49.35 | 77.25 |

Parameter counts, seed, training timestamps and optimization steps match. Temporal-only deliberately uses an unconstrained spatial linear readout. The 368-sensor improvement is genuine development evidence. The graph's independent contribution remains unresolved.

Evidence: `sensingcompress/v2/transformer_d4.py:33–82,88–137`, `tests/test_v2_round2_hardening.py:235–259`, `results/d4_smoke.csv:2–13`.

## 4. Scientific headline reconciliation

### Q3 operational decisions

All 720 feasibility calls, 360 layout choices and 120 decision-risk summaries independently reconciled.

| Calibrated predictor | Violations / declarations | Mean excess sensors | Missed feasible | Mean regret |
|---|---:|---:|---:|---:|
| Graph posterior | 7/33 | 0.00 | 11 | 1.0127 |
| LW posterior | 5/39 | 34.65 | 5 | 1.0117 |
| Mismatched risk | 5/39 | 26.74 | 5 | 1.0127 |
| Mask-averaged risk | 5/39 | 26.74 | 5 | 1.0127 |
| Scale baseline | 9/42 | 51.00 | 3 | 1.0158 |
| Historical replay | **3/34** | 29.71 | 10 | 1.0213 |

Replay minimizes violations but misses ten feasible decisions and has the highest mean layout regret. The mask mixture provides no aggregate violation-count improvement.

Evidence: `results/decision_risk.csv:2–13`, `results/round2_summary.md:34–55`.

### EPA covariance experiment

All four placement orders independently reproduced at every prefix in all three years. All 432 crossed-covariance rows and 216 normalization rows reconciled.

- **2022 optimum:** LW placement with Cov(0.40) reconstruction, RMSE **3.539504**.
- `_corr()` increased error in **17/18** fixed-layout comparisons under both curve-weighting methods.
- The sole exception was 2022 MI, improving from 3.742874 to 3.733787.
- Independently reconstructed 1,040 negative retained measurements contributed 1,696.399722 SSE, explaining **0.4450414%** of historical full-network SSE. The discrepancy against the archived SSE difference was \(1.23\times10^{-11}\).

Evidence: `sensingcompress/v2/placement.py:49–65`, `scripts/v2/run_round2_hardening.py:147–185`, `results/epa_cross_curves.csv:52`, `results/epa_normalization_curves.csv:34–35`, `data/v2_splits/round2_audits.json:249–255`.

### M25 geographic robustness

| Radius | P2 mean RMSE | P5 mean RMSE | Evaluation sites also in same-radius design disks |
|---|---:|---:|---:|
| 8 km | 55.167 | 55.053 | 87/422 |
| 15 km | 58.912 | 58.948 | 598/685 |

All twelve center identities are distinct and placement-independent. The physical overlap is substantial at 15 km. The reported conclusion of limited robustness improvement is justified.

Evidence: `sensingcompress/v2/placement.py:169–183`, `scripts/v2/run_round2_hardening.py:341–348,477–489`, `results/round2_summary.md:123–140,156`.

### L1 resource qualification

Verified the reported **932.7734375 MiB** cumulative process peak, first reached during P5. The sampled P5 operation peak was 922.9453125 MiB.

The synthetic harness exercises realistic principal array dimensions, including thirteen dense scenario residuals and a \(1496\times6416\) D3 design with a \(1496\times1496\) dual system. Its simple connected corridor and independent missingness do not establish resource requirements for the actual 30-freeway network or complete Phase 2 workload.

Evidence: `scripts/v2/run_round2_hardening.py:269–328`, `results/l1_profile.csv:2–10`, `configs/fullscale_systems_registry.csv:6`.

## 5. Complete ledger and pytest

| Verification | Result |
|---|---:|
| CSV files | **27/27** |
| Data rows | **6,520/6,520** |
| CSV fields compared with JSON | **86,748** |
| Field discrepancies | **0** |
| NaN / Inf | **0** |
| Semantically undefined empty fields | 1,198 |
| Stage B records reconciled | 4,997 |
| Sealed files verified | 166/166 |
| Round 1 pytest | 41 passed |
| Round 2 pytest | 30 passed |
| **Combined pytest** | **71 passed in 11.77 s** |
| Pytest exit code | **0** |

The requested command was executed with `PYTHONDONTWRITEBYTECODE=1` and cacheprovider disabled.

All eight curve-summary families were independently recomputed using the achieved retention fractions. The numerical tables in both reports reconcile at their displayed precision.

The initial D4 timing of **12.635933 s** and exported rescore timing of **12.798075 s** correspond to distinct executions. The recorded original full-run wall time is **340.316797 s**, exit 0. The original pre-restart tables were unavailable for an independent historical comparison of the claimed eleven unchanged tables. The current scientific results were independently checked.

Evidence: `results/execution.json:8–50`, `results/round2_results.json:2–7`, `astra_round2_build_report.md:7–16,64`.

## Final decision

Preserve the Round 2 outputs, including the adverse PeMS results. Resolve the two deployment blockers and the incomplete manifest and restart checks before Phase 2. No repository files were edited, no locked observations were opened during this audit, and no remote computation was launched.

AUDIT_VERDICT: FIX_P0_REQUIRED
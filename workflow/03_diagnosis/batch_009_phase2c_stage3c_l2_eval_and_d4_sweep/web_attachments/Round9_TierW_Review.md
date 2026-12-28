VERDICT: milestone_passed  
P0_COUNT: 0  
P1_COUNT: 0  
STAGE3C_ACCEPTED: YES  
PHASE2D_GO: CONDITIONAL  
PHASE2D_DATA_ACCESS: SEALED

# Round 9 Tier-W decision and proposed confirmation protocol

**28 December 2026 · [8ff59348](https://github.com/zhengliang311/sensing-compressibility/commit/8ff5934860e456bdaac64e36d67ac160230205fb)**

Counts apply to the completed Stage 3C milestone. Accept both experimental tracks and the three Tier-L reporting closures. Preserve every frozen forecast, outcome, score and denominator. No experimental rerun or refreeze is warranted. Phase 2D has two prerequisites before data access. Correct the dated exposure registry and commit a tested prospective analysis protocol. This review authorizes that preparation only.

## 1. Verification and evidence limits

I checked the [Round 8 to Round 9 comparison](https://github.com/zhengliang311/sensing-compressibility/compare/745e96dacd0778739291760e41f2fd0be4f14823...8ff5934860e456bdaac64e36d67ac160230205fb). Six commits changed 34 paths. The three non-workflow changes were additions for custody, historical exposure and testing. The scientific package and previously frozen scripts have zero changed files. From the Tier-L audited revision to HEAD the two new JSON receipts are additions and no existing result changed.

- Both supplied documents match pinned GitHub blobs. Seventeen receipts are byte-identical. The legacy reconciliation, per-fit D4 provenance and Q3/TAMU audit match after CRLF to LF conversion only. Both score hashes below use the original ZIP bytes, without normalization.
- The two targeted test modules passed **47/47** offline. I did not repeat the reported full 626-test run or any scientific experiment.
- The [single-shot wrapper](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/scripts/v2/run_stage3c_single_shot.py) matches the committed wrapper hash. The host transcript reports eight file hashes, four canonical digests and 24 slice hashes verified. The [pre-access record](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c1_preaccess_release_record.md) was committed 450.993 seconds before the first recorded panel start. The six custody entries match both completion records by panel, release, suite, roster, allowlist, freeze and payload digest.
- The primary suite has 51 fitting rows in each of 12 slices. The retrospective suite has 45 and excludes EPA training rows. Both have zero unestimable records and zero climatology hits. No Phase 2D target appears in the receipts.

| Suite | Forecast SHA-256 | Score SHA-256 |
|---|---|---|
| Primary | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` | `25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12` |
| Retrospective EPA | `82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc` | `ac28022c9e5a82282781f0d6e38174d4be13d88ced412d28d4f3c8114a0c654d` |

**Scope.** I independently hashed the committed reports and verified their chain of references. Remote-only full objects, mechanistic output bytes, scheduler history, release locks, raw residuals and individual Q3 decisions remain outside the compact archive. The evidence supports one recorded run per suite. Exclusive creation is local to a release path. Phase 2D should bind a single approved release namespace across all hosts and retain failed attempts, the execution environment and pre-score attestations.

### Tier-L corrections

| Item | Disposition |
|---|---|
| P1-01 · Historical EEA | **Closed for reporting.** The legacy receipt reports 62 + 60 + 60 = 182 of 219 station matches. All 30 supplied examples occur among the 669 unique historical station codes. Full held lists are unavailable for an independent 182-ID join. EEA and WebTRIS have v2 novelty with legacy overlap. Treat the WebTRIS overlap as conservatively assigned, with unresolved exact membership. USGS is the sole operational panel with documented zero earlier held-label overlap across both versions. Its parent was represented during training. |
| P1-02 · D4 repeats | **Closed.** All 756 distinct design labels and factorial tuples reconcile. I independently joined 84 configurations to the two older CUDA files by panel, rotation, budget, variant and seed, checked held IDs and retained-index hashes, and obtained identical recorded RMSE and stopping epochs. This establishes output agreement for those fields. Model weights and all intermediate tensors were not compared. |
| P2-01 · Slice wins | **Closed in prose.** For machine ingestion, supersede the obsolete `strict_zero_v1_2_real` key with `eea_usgs_mixed_history`, and identify `slice_wins_vs_all6_nulls` as log-loss wins. Add separate Brier and joint columns in a reporting sidecar. Keep the original files immutable. The USGS-only strict-history designation was resolved after scoring. |

## 2. Independent numerical review

I reproduced 1,728 primary and 1,152 retrospective non-null model contrasts, 1,120 Path I fields at displayed precision, and 510 Q3 aggregate fields. For an equal-weight five-parent metric, recover each parent from the all-parent score minus four times its stored drop-one influence. For conditional errors use the number of hit-bearing parents. The leave-one-parent-out summaries drop outcomes from a fixed comparison. They never refit without that parent.

| Path A population | Hits / total | Log loss | Brier | Slice wins vs all nulls, log / Brier / joint |
|---|---:|---:|---:|---:|
| Five primary | 82/180 | 0.7630 | 0.0864 | 12 / 12 / 12 |
| Operational | 46/108 | 0.9043 | 0.1127 | 12 / 12 / 12 |
| Synthetic | 36/72 | 0.5511 | 0.0469 | 12 / 12 / 12 |
| USGS | 10/36 | 1.0373 | 0.2261 | 8 / 6 / 6 |
| WebTRIS | 36/36 | 1.3560 | <0.0001 | 7 / 12 / 7 |
| EEA | 0/36 | 0.3196 | 0.1121 | 12 / 12 / 12 |
| Separate retrospective EPA | 0/36 | 0.2210 | 0.0849 | 12 / 12 / 12 |

**The positive result survives.** All five drop-one comparisons retain 12/12 joint wins. Path A lowers mean log loss by 60.6% versus constant fraction, 65.1% versus common-prior size-only and 69.2% versus matched-ridge size-only. Keep Path A primary despite CSP's 0.7073. Two size-only labels yield indistinguishable published predictions. The feature set includes missingness, so the incremental result concerns the descriptor bundle.

**P2-01 · Weighting and heterogeneity.** Four parents have identical hit status across all 36 targets each. USGS is the only mixed parent. It contributes about 3.45% of the total log-loss gain over constant fraction. The decomposed identity is 0.763021 = 0.249697 + (82/180) × 1.126809, to rounding. The reported 1.157316 is a separate average over hit-bearing parents within slices. Label it accordingly. For USGS, the combined improvement is driven by standardized service (0.7550 vs 1.1649). Physical service narrowly trails constant fraction (1.3196 vs 1.3140).

| USGS Path A losses vs constant fraction | Excess log loss |
|---|---:|
| P2_phys, physical, 0.25 | +0.7176 |
| P2_std, standardized, 0.50 | +0.9839 |
| MI, physical, 0.25 | +0.1824 |
| MI, physical, 0.50 | +0.6891 |

Only the first row corresponds to the cited borderline P2_phys misses. The largest miss assigns mean hit probability 0.9422 with zero hits. Report sharpness and reliability separately. The statistical unit is the parent or a prospectively defined block. Nested thresholds, placements, rotations and seeds do not create independent networks.

**P2-02 · What the mechanisms establish.** TAMU is censored for all 36 records. SimBench hits all 36. This confirms the ordering and leaves the conditional 485.93× budget ratio unmeasured. The TAMU tolerance inversion is a joint-coherence limitation. Small predicted hit probability implies high censoring probability. Path A uses an interval proportional-odds hazard and Path B a log-normal accelerated failure-time model. Preserve predictions. Test monotonicity only in comparable positive-budget risk sets.

For USGS at 350 installations, the highest training-SD 5% carry 91.67–96.74% of physical SSE gain and already carry 89.33–95.91% of baseline SSE. The within-rotation differences are only +1.41, +0.83 and +2.34 percentage points. The largest drainage-area quartile accounts for **98.33–99.20%** at 350, correcting the dossier's upper endpoint. Resolved held gauges number 772, 772 and 773 of 778. At the same budget, 84.6–97.4% of high-SD gauges versus 32.6–38.1% of low-SD Q1 meet site-standardized RMSE ≤0.50. This distributional contrast is compelling.

The [decomposition](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_usgs_conus_service_divergence_decomposition.json) gives layer weights (0,0,1,0,0). The [layer construction](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/representation.py) identifies the third as screened nonlinear MI, with physical neighbors included in screening. P2_phys denotes a physical error objective. The evidence establishes service-dependent reconstructability for the tested layouts and decoder. It cannot isolate a causal benefit of directed routing or prove intrinsic headwater incompressibility. Some singleton groups reach a median below 0.50 at 1,400 sensors.

**P2-03 · Q3.** The [Q3 implementation](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/phase2c_controls.py) uses rotation 0, three legacy layouts and 12 physical thresholds. The 96 achievable queries belong to a different experiment from 82 scaling hits. B serves 87 with 0 false feasible and 9 false abstentions, versus A at 81/0/15 and recency at 83/0/13. All additional successes come from USGS. Pooled legacy serves 89 with 5 false feasible and 6 false abstentions. Its preferred status depends on the cost of errors. B declares only 4/11 primary boundary queries and 1/8 USGS boundary queries. USGS has a horizon mismatch and a maximum of five false-feasible calls under deletion of one calibration block. EPA B abstains on all nine achievable queries. Avoid a universal dominance or 5% risk guarantee.

**P2-04 · D4.** All 84 variant-by-panel-by-budget mean RMSEs agree with the 756 per-fit records. The archive reports 72 baseline scores and 36 aligned groups of 23. Signed wins 5/12 against best linear, full wins 1/12, and D3 wins 6/6 on EPA and FeederBW. Excluding canary repeats, signed improves on full in 17/21 LamaH and 27/27 PeMS paired fits. The [signed head](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/transformer_d4.py) adds 0.25 times a centered affine row to graph-biased softmax. Configured output clipping persists. Count 672 new configurations. Archive the auxiliary FeederBW weather-graph hash and rotation-level aligned baseline scores at the next metadata export. No new fit is needed.

## 3. Prospective release prerequisite A — Correct historical exposure

The [legacy registry](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/configs/submission_systems_18scale_20260828.csv), [three-way split](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/scripts/revision/stage2_graph_regularized_reconstruction.py), [Round 2 audit](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/02_codex_audit.md) and [Round 7 chronology](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/00_round7_delta_summary.md) take precedence over blanket zero-history designations.

| Window | Ruling |
|---|---|
| USGS HUC-05, Mississippi and CONUS, 2023–24 | Eligible candidates for a common future-window test after date, alias, revision and overlap checks. Treat as one parent. Score each gauge-date once in a combined estimand or use CONUS primary with the two nested networks as sensitivities. |
| Hub’Eau, 2023–24 | Eligible candidate after cutoff, unit, calendar and cross-registry reconciliation. Keep distinct from routed USGS. |
| LamaH-CE, 2016–17 | Conditional only. Exclude degimpact from eligibility, features, tuning and inference. Pin prospective QC, aliases, gap provenance and the handling of unknown stations. |
| WebTRIS | 1 April 2024 is a reasonable lower bound. Fix a finite end, verify no later reuse and handle UK clock changes. Legacy March overlap stays outside the strict suite. |
| PeMS | The historical panel starts 13 April 2026 and ends 10 May. Week 4, 4–10 May, is designated test. Quarantine it. **11 May is the earliest candidate**, pending a complete later-use and availability audit. |
| EPA 2023 | **Withhold strict status.** Three historical hourly EPA cohorts span 2018–24, with 2023 assigned to validation. The 689-site daily cohort used full-period eligibility and gap filling. Audit actual execution, earlier feature/selection exposure and possible GMT spillover. A split rule alone cannot establish that all outcomes were scored. Default to robustness if unresolved. |
| EEA 2023–24, EPA 2024, TAMU and SimBench Q4 2016 | Legacy overlap, robustness only. |
| FeederBW | Permanently DEV_ONLY. No retrospective clean subset. |

The [current ledger](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/exposure_ledger.py) combines EPA 2023 and 2024. Create a separate Phase 2D positive registry indexed by provider, version, station alias, quantity, time convention, inclusive date interval, exposure role and approved purpose. Deny unknowns and apply the strictest overlapping status. Separate previously fitted development model provenance from outcome authorization. Unit-test mixed-date files, UTC rollover, duplicate identities, missing source hashes, calendar extensions and negative allowlist cases. Freeze every planned panel and exclusion before seeing the first result from any tier.

## 4. Prospective release prerequisite B — Executable E1 protocol

**Choose Australia.** Use mainland Australia and Tasmania under a pinned geographic polygon, exclude external territories and offshore/mobile stations, and prohibit switching to East Asia after seeing support. This reduces jurisdictional variation and offers a coastal–interior comparison. [NOAA's product description](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly) documents multiple source streams and retained QC flags. Do not assume source homogeneity. No E1 station inventory, signal history or locked future window was inspected here.

The following thresholds are my proposed reviewer defaults. They are new design choices. Commit or prospectively amend them with a scientific rationale before access. They apply to this finite confirmation exercise and are not safety guarantees.

### Level 2 — Before any E1 inventory or observations

1. Pin the historical product release, documentation hash, retrieval format, time-bounded request plan, region file, source/report priority, QC whitelist, identifiers, alias and relocation rules, UTC cadence, duplicates, unit conversions and handling of calm wind. Use reported sea-level pressure, air temperature and sustained wind speed. Reject substitutions of station pressure, gusts or missing wind as zero. Prohibit any full-period completeness filter. Use synthetic malformed-file tests before access.
2. Recommended primary cadence is one synoptic record every three hours UTC, using a deterministic report at or before the tick, at most 30 minutes old, without carrying reports across ticks. Choose a single co-located report with fixed priority independent of values. Require all three variables jointly valid at ≥80% of scheduled training ticks overall and ≥70% in each calendar year, positive training variance and a unique physical-site group. Fix 300 common sites as minimum main-cohort support. If fewer qualify, record E1 infeasible and do not switch regions or relax criteria. Take all eligible sites for the main analysis. Prespecify deterministic spatially balanced nested samples of 300, 1,000 and 3,000 only when available, as descriptive density checks.
3. Commit functions of design inputs, their coefficients, model hierarchy, numerical prediction intervals including censoring mass, random seeds and a locked scoring harness. For a pure Level 2 forecast, use precommitted count/capacity-only distributions or independently fixed variable-specific priors from outside E1. Identical stations and a size-only model imply identical variable predictions. Register the separate physical predictions that wind has higher standardized effective rank and lower fixed-layout reconstruction skill than each of SLP and temperature. Define coupling as the matched physical-graph retention excess over spatially constrained rewires and predict greater excess for SLP and temperature than wind. Any reversed pair counts as a failed direction.
4. Build a prediction-only adapter from the serialized [Stage 3B model records](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/scaling_protocol.py). Its ordinary exporter fits models. Disable every fitting entry point in the adapter and demand exact identity and budget agreement plus ≤1e-10 absolute error for finite log masses and probabilities on all 180 archived targets × 10 models, including tail mass. Require identical nonfinite support if any. Freeze all priors, feature definitions, standardizers and extrapolation handling. Demonstrate that arbitrary hidden future sentinels cannot affect selection, forecasts, orders or thresholds. Only after this audit and the registry commit may a custodian release 2018–21.
5. Precommit the 2022–24 outcome access procedure. No station availability maps derived from those years, cross-tier feedback, selection of favorable releases or fallback geography. Where a download mixes dates, use a separately authorized custodian with independently verified isolation. If separation cannot be established, stop before acquisition.

### Level 1 — After training access, before the first test read

Apply only the predeclared training operations. Measured rank, variance concentration, masks and missing rates make these **train-informed transfer forecasts**. Local representation, layout and decoder fitting must stay inside 2018–21. No scaling-law refit. Freeze station IDs, shared geometry, three disjoint 10% held rotations, ordered candidate prefixes, all model predictions, baseline scales, appearance and outage rules, and QC logic. A future realized mask cannot be frozen in advance. Commit its rule, hash its realization at issuance, and reserve simultaneous valid-target intersections for paired evaluation. Score native availability separately.

Use the native-mask raw-variable analysis for operational transfer. For the physical contrast, use identical locations selected by geometry alone, identical missing-input experiments and a common target scoring mask. Repeat on anomalies after subtracting training-only month-by-UTC-slot climatology. Allow variable-specific adaptive orders only in a separately labeled comparison. Do not apply nonnegative clipping to temperatures or signed anomalies. Show sensitivity to altitude, coast, instrument exposure, reporting source and pressure reduction conventions.

**Primary external forecast endpoint, Level 1 transfer.** Retain Path A on the two service scales, three placements, tolerances 0.25 and 0.50, three rotations and all three variables. Use the frozen canonical positive budgets, separate zero-anchor test and right-censoring mass. Average within variable and then equally over variables. To declare aggregate forecast transfer require lower first-hit log loss than both constant fraction and matched-ridge size-only, no worse Brier than either and improvement in log loss on at least two variables. Require all three variables evaluable, at least two scored rotations per cell and ≥90% resolved held stations per rotation, with a minimum of 50% valid evaluation ticks per resolved station for this adequacy check. Fail support explicitly without deleting difficult stations. Keep all nominal denominators. A one-class endpoint limits claims about discrimination or budget resolution. Freeze the central 90% first-hit interval as the 5th and 95th percentiles of the discrete distribution with the no-hit category ordered last, retaining the open tail. Report observed coverage and interval widths descriptively.

### Proposed G1–G4 decision rules

Preserve the [original gate meanings](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/workflow/03_diagnosis/batch_001_vertical_pilot_probes/web_attachments/Sensing_R1_Referee_Review.md). These are separate claims. Failure of a mechanism gate narrows the corresponding statement. Weighted averaging cannot rescue it. Each margin below is a proposed minimum effect for preregistration, not a historical milestone.

| Gate | Frozen contrast and proposed pass rule |
|---|---|
| G1 · Representation | Future standardized energy retained at common dimension K = ceil(0.10 × supported sites), identical preprocessing and masks. Fix tie-block handling before access. Compare adaptive fusion to the strongest inner-training-selected single layer, physical-only, constrained rewires and PCA. Require ≥0.02 absolute mean retention gain over the selected single layer and positive gain in ≥2 variables. A single-layer selection or tie gives no fusion credit. Report PCA gaps regardless of sign. |
| G2 · Placement | Hold D1 and the target set fixed. Divide RMSE by its own training service scale and take an equal-weight mean over 5, 10, 20, 30, 50 and 70% of candidate capacity. Compare P2_phys on physical and P2_std on standardized service to MI, LW-only P2, legacy QR, 100 seeded random orders and spatial coverage. Require ≥5% lower aggregate loss than the strongest comparator on each service, improvement on ≥2 variables per service and no variable degraded by >5%. |
| G3 · Decision | Keep Option B with mask-averaged mismatch, the original 12 threshold ratios and legacy physical layouts. Freeze the absolute thresholds as each ratio times the corresponding training scale. Compare A, both recency controls, pooled legacy, calibrated LW and historical D1 replay on identical queries. Require FF/declarations ≤5%, FA/achievable ≤20%, ≥20 declarations and ≥20 achievable queries per variable. Require ≥25% boundary coverage when boundary queries exist. For incremental value require ≥0.02 more successes per achievable query than both LW and replay at the same risk ceiling. A zero graph weight earns no graph-attribution credit. A delete-one-origin FF rate >5% fails the stability claim. Keep the full-block result visible. |
| G4 · Resilience | At equal 20% installation capacity select a positive-redundancy P4 policy in training, compare against P2 with identical fixed targets, decoder and operating masks. Require ≤0.01 additional normalized RMSE under normal operation and ≥0.02 absolute normalized RMSE reduction under the prespecified mixed stress distribution. Use equal weight for random, leverage and geographic hazards and 10/20/30% severity, with 100 paired held-out scenario seeds per stochastic cell. Freeze contiguous seven-day starts, leverage definition and geographic footprints in physical space, independently of which sensors are installed. Report realized losses of installed sensors. Require no hazard family to degrade by >0.01. Zero redundancy or an identical layout cannot pass. |

For G3 I recommend six disjoint 30-day training calibration blocks ending at the training cutoff, then nonoverlapping 30-day service blocks starting 1 January 2022 (retain the final partial block as descriptive). Freeze orders, thresholds and policy at the cutoff with no updating from test observations. This measures fixed-design 30-day service across increasing lead times. Report results by lead year and keep the full three-year curve as a distinct shift stress test. Issue using the same information set for all policies. Use each panel’s first rotation for direct Round 9 comparison and report the two other rotations separately. Freeze the exact boundary classifier from the development code. Delete one whole calibration block in each sensitivity, rebuild calibration only and keep all outcomes fixed. Count no declarations as undefined risk, never as zero. Require the stated risk, coverage and support criteria per variable. Apply the incremental margin to the equal-variable mean. If comparators abstain or breach the ceiling, report feasibility and the risk–coverage frontier separately. Do not silently award a comparative win.

**Inference and failure.** Use shared 30-day time-block resampling across variables and layouts, stratified by year, plus predeclared spatial deletion sensitivity. Recompute first hits and censoring in each replicate. Keep discrete counts and report dependence. Use simultaneous one-sided bounds over G1–G4 for inferential claims or label the gates finite-sample engineering thresholds. Zero observed false-feasible decisions is insufficient to certify a population bound. Use a common, preregistered release ID across all scheduleurm hosts, and separate the evaluation process from the training process and their filesystem permissions. If data or infrastructure fail, retain the attempt and affected outcomes. Only a logged, byte-identical technical recovery may resume an incomplete job. No outcomes-based retries. Archive even a negative or infeasible study.

## 5. Manuscript strategy

1. **Lead with the service definition.** Pair the exact same USGS held gauges and installations. Show aggregate physical and standardized curves beside the distribution of per-gauge service and missingness. Overlay baseline SSE shares so readers can separate variance weighting from improved reconstruction.
2. **Make prediction genuinely falsifiable.** Show full parent-by-slice losses and censoring alongside the aggregate. Put the adverse rehearsal, zero-history USGS limitations and E1 outcome together. One Australian region with three correlated fields tests a new setting. Extrapolation beyond the training range of N is a separate claim.
3. **Use decoder results to delimit the method.** Report three prespecified curves for D3, D4_full and D4_signed_readout, then show the best-of-seven envelope separately. Preserve aligned subsets, canary repeats and outage/noise sensitivity. A universal neural-superiority claim is unsupported.

### Reproduction

Run `python Round9_TierW_Checks.py round9_stage3c_receipts.zip`. Add `--repo /path/to/pinned-checkout` to check the earlier public metadata, forecast summary and original CUDA canaries. The script never requests raw signal files. The accompanying chart shows log-loss improvement over the best available null in each cell. The aggregate selects the best null after averaging parents.


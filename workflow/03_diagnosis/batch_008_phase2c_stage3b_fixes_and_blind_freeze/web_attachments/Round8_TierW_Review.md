VERDICT: targeted_fixes_recommended  
P0_COUNT: 0  
P1_COUNT: 2  
STAGE3C_L2_GO: NO  
OPTION_A_D4_GO: YES  
PHASE2D_STATUS: STRICTLY_SEALED

# Round 8 Tier-W delta review

**Decision at [745e96da](https://github.com/zhengliang311/sensing-compressibility/commit/745e96dacd0778739291760e41f2fd0be4f14823)** · 25 December 2026

Accept the existing Stage 3B forecasts and preserve their exact bytes. Hold the first Stage 3C-1 validation read until two controls are recorded. Once both pass, proceed on the same freeze without another scientific review. The separate four-anchor Stage 3C-2 sweep may proceed under its L0 input checks. No completed experiment needs to be repeated.

## 1. What was independently verified

All three documents and all 14 ZIP members matched the GitHub blobs at the pinned revision. I ran the 14 v2 test modules offline with PyArrow 23.0.1 and single-threaded BLAS. **585 passed, 18 real-data cases deselected, zero failed or skipped.** I independently reproduced 1,728/1,728 arithmetic model-minus-null contrasts from published rehearsal metrics. I did not reconstruct those losses from private responses, execute remote jobs, or read any real L2 or locked outcome.

The [external ledger](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_remote_artifact_sha256.txt), digest sidecars, allowlist and summary agree. The four available files in the eight-file ledger match their byte hashes. I compared all six roster partition commitments to their source manifests, including the four earlier EEA, EPA, SimBench and TAMU manifests. All six matched. This verifies agreement of published hashes. The actual archives remain on the host.

| Canonical object | Externally pinned SHA-256 |
|---|---|
| Roster | `78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705` |
| Descriptor export | `cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd` |
| Five-panel primary | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| EPA retrospective | `82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc` |

The ledger identifies execution code `dc8b523e`. The audit HEAD preserves both published forecast commitments. The [freeze runner](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/scripts/v2/run_stage3b_blind_freeze.py) scopes a Python open-event check to the blind phase. The roster and standalone descriptor exporter also emit explicit zero fields. The reported empty staging area and these checks support `val_files_opened=0` during blind construction. They cannot reconstruct the host's complete access history. Materialization itself writes and hashes archives. Keep these time periods distinct.

### Round 7 contract disposition

| Item | Ruling and evidence |
|---|---|
| R7-P1-01 | **Pass.** Full-page semantic checks and fail-closed data errors are present. The CONUS audit reconciles 14,919,881 returned site-days plus 14,651 duplicates to 14,934,532 cached rows from 8,996 files. All four violation counters are zero. The 31 pages/attempts describe a resumed run with 8,961 resumed batches. |
| R7-P1-02 | **Partial.** Six named panel/window/role entries match. Prior use is conservative within supplied rosters. The history universe needs the check in P1-02 below. Power profile comparisons use bounded samples of up to 512 sites, so report zero detected cross-panel matches in the sample. |
| R7-P1-03 | **Pass for frozen design and scorer logic.** The two scales have distinct error arrays, baselines and thresholds. The code checks identities, orders, budgets and expected digest. The summary gives 12 slices × 10 models, 51/51 fitted rows per slice and 45/45 for the companion excluding the EPA parent. Four large payloads require host rehash. |
| R7-P1-04 | **Pass for the comparisons.** The [scaling protocol](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/sensingcompress/v2/scaling_protocol.py) includes matched-ridge and common-prior pairs. Preserve the registered hierarchy. The common-prior sensitivity cannot become primary because it won the rehearsal. |
| R7-P1-05 | **Pass for the short-return defect.** Cardinality, finiteness and residual guards are present. The 6,144 cap applies to designated fallbacks. The normal solver still needs a resource envelope. |

## 2. Two P1 release conditions

**P1-01 — Bind the single attempt to its measured outcomes.** The [prescale runner](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/scripts/v2/run_phase2c_prescale_diagnostics.py) checks the supplied authorization, recomputes the training design and compares all three rotations before hashing or loading L2 validation. The scorer validates the forecast and the identities of supplied curves and makes no scaling refit. It accepts precomputed errors. In an isolated synthetic fixture I changed only the three error vectors in the mechanistic JSON and repeated the same score invocation with the same forecast digest and output path. The first report had 36 positive-grid records. The second overwrote it with 36 zero-budget hits. This demonstrates a missing custody control. There is no evidence this happened in production.

Close with a scheduler wrapper or equivalent supervised procedure.

1. On the host, verify the eight byte hashes against the pinned ledger, the four canonical object digests above and all 24 slice digests before any L2 read. Pin the exact external allowlist hash `3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a`. Use the published expected values independently of the files being tested. Bind a release ID, code, environment, manifests and per-suite output locations. Stop on any mismatch.
2. Reserve one attempt per suite atomically. Explicitly select approved panels with `--mode mechanistic --panels ... --allow-l2 --sparse-layers` and supply roster, allowlist, matching suite and external expected digest. Verify train/meta and complete manifest coverage. Preserve the runner's order of operations. Reconcile support, held IDs, candidates, prefixes, descriptors, scales and grids before the validation digest check. Hash each validation archive only after its authorization.
3. Write each resulting curve file once, commit its byte hash at generation, and check it again immediately before scoring. The score subcommand reconstructs eligibility from the roster. Carry the externally pinned allowlist through the wrapper. Run `run_stage3b_blind_freeze.py score` once for the complete five-panel suite and once separately for EPA, never a mixed six-panel call. Reject reused attempts, changed bytes and existing output paths. Preserve failures. A documented technical recovery should resume from identical committed inputs without selecting among results.

**P1-02 — Establish which real held sites are historically novel.** The [roster builder](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/scripts/v2/build_stage3b_roster_and_crosswalk.py) builds history from the supplied lower panels. Here that list matches the 17 fitting panels. The 20 diagnostics also include FeederBW S, strict LamaH and `webtris_m25_L0_cutoff_w6`. The latter has 743 supported sites and covers the same vehicle-count window of 12 February through 3 March 2024. The rebuilt M25 panel has 728 at a stricter coverage threshold. The count difference alone establishes neither prior exposure nor the number of exposed sentinels.

Before access, use metadata alone to intersect all previously used site aliases, quantity and overlapping dates with the fixed held IDs. Include the earlier 735-site M25 version, the 743-site version, and earlier EEA and USGS uses. Count target, validation-input, calibration and whole-field roles. Check disjoint rotations and commit counts by panel and rotation. If clean, retain the novelty label. If any intersection remains or historical IDs cannot be reconstructed, predeclare the affected frozen panel descriptive for reporting, retaining the original forecasts, keys, score and denominator. Never redraw, delete rows or change the frozen role fields. Either documented resolution closes this gate for DEV scoring.

## 3. Stage 3C-2 and P2 qualifications

**D4 GO.** The four L0 anchors are `pems_d4_fwy101_L0`, `epa_ca_L0`, `feederbw_4ch_p_mean`, and `lamah_ce_L0_q_aspub`. Keep `--mode option-a-d4 --device cuda --rotations 0,1,2 --budget-fracs 0.10,0.20,0.50 --seeds 3`, the seven existing heads, 80-epoch ceiling, and established stopping rule. Use separate L0-only roots with no L2 authorization. Verify actual train/meta/validation bytes, weather controls and FeederBW voltage groups externally. The default no-roster invocation does not enforce those hashes.

A synthetic one-epoch CPU dispatch yielded 4 × 3 × 3 × 7 × 3 = **756 fits**, 72 D1/D3 scores and 36 aligned groups of 23 scores. This tests accounting only. Check realized ceil-of-nominal-N budgets, held group disjointness, identical prefixes and identical sentinel/time masks across compared heads and baselines. Report natural coverage and fallback alongside aligned scores. Tag possible canary repeats by design hash, up to 84 CUDA fits on FeederBW-P and LamaH. Keep the separately budgeted random-mask control for causal mask claims and include signed-readout outage/noise sensitivity.

- **P2-01.** The HEAD patch rejects an altered L1 archive with a complete manifest. In a synthetic missing-digest case the optional non-L2 check skipped verification. Require complete digests for any future roster-bound lower-scale run. The L2 branch already requires all three entries.
- **P2-02.** In [representation.py](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/sensingcompress/v2/representation.py), fixed-rank requests can use subset EVR. Adaptive requests above 1,024 can jump to the full dimension and invoke dense EVD on connected 10k panels. Synthetic intercepted calls at 10,000 and 10,458 sites confirmed the distinction. A single 10,458-square float64 matrix occupies about 834 MiB before eigenvectors and workspace. Start with one large job per qualified memory allocation, record actual solver, peak RSS, threads and residuals, and avoid truncation on resource failure. The reported 7.04 × 10⁻¹⁶ residual belongs to a 6,150-site synthetic forest. The 1,127 CONUS weak components describe the physical graph. Other graph layers may connect them.
- **P2-03.** Keep Hub’Eau/LamaH overlap unverified where the registry was unavailable. For the rehearsal preserve the observed training-parent lists and document the absent exclusion field. Preserve all dated F1/F8 deferrals.
- **P2-04.** The 20-panel Q3 summary concerns `mismatched_graph_under_lw`. A gives 0/375 false feasible, 124/499 false abstentions and 33/93 boundary declarations. B gives 13/438, 67/499 and 59/93 respectively, with 7 boundary failures. B succeeds on 425/499 achievable cases versus A on 375/499. Keep B as the registered reference, A in parallel, and report `mask_averaged_mismatched_risk` and historical D1 replay separately under the [Round 7 decision](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/04_triage_decision.md).

## 4. Interpret the rehearsal before seeing L2

The [rehearsal report](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/rehearsal_scored_report.json) supports nine slice wins against all six labels on both scores for the common-prior model. Its 108 records come from three parents, including two simulations. Equal-weight means across slices are descriptive checks of magnitude. Lower is better.

| Model | Standardized log loss | Physical log loss | Overall log loss | Overall Brier |
|---|---:|---:|---:|---:|
| Registered Path A | 5.793 | 8.239 | 7.016 | 0.335 |
| Common-prior Path A | 0.998 | 4.077 | 2.5375 | 0.177 |
| Common-prior size only | 2.743 | 2.960 | 2.8515 | 0.330 |
| Constant fraction | 2.315 | 2.470 | 2.3922 | 0.243 |

TAMU dominates the loose physical failures. Against constant fraction, Hub’Eau also contributes +1.263, +1.891 and +1.011 log loss for P2_phys, P2_std and MI. Excluding TAMU leaves +0.196, +0.080 and −0.323. Withdraw the claim of complete attribution to TAMU. Two size-only hazard labels coincide on all 12 rehearsal metric sets and 60 primary summary pairs. The additional features include missingness, so even a clean comparison supports joint incremental prediction only.

## 5. Two reporting paths to commit before access

**Path I — Forecast validation by parent and service.** Preserve the full parent-macro score and add the following fixed strata. The counts denote target records per model before zero-action and estimability exclusions.

| Role | Panel | Held across rotations | Target records |
|---|---|---:|---:|
| Operational, pending history check | eea_europe_L2 | 219 of 357 roster-novel | 36 |
| Operational, pending history check | webtris_all_active_L2 | 1,824 of 2,975 | 36 |
| Operational, pending history check | usgs_conus_L2_q | 2,334 of 5,272 | 36 |
| Descriptive simulations | tamu_voltage_N10000, simbench_L2 | Ordinary draws | 72 |
| Separate retrospective companion | epa_us_L2 | Ordinary draws | 36 |

For each of the 12 service × placement × tolerance cells, reconcile unestimable, zero-action, positive first-hit and no-hit counts. Score the frozen discrete grid, retaining the no-hit tail. Show the binary hit Brier score and decompose first-hit log loss into hit/no-hit log loss plus, for hits, conditional budget-bin loss. Report log-budget MAE on hits with its own denominator. Show paired per-parent contrasts, the registered matched-regularization comparisons, constant fraction and leave-one-parent influence. Treat rotations as repeated designs. A single large surprise should remain visible. For example, the physical 0.25 common-prior forecast gives EEA a hit probability of 0.00000558 and WebTRIS 0.99653.

**Path II — Paired mechanistic stress tests.** Use the following [frozen summary](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_freeze_summary.json) contrasts as prespecified diagnostics.

- **Power.** At P2_phys and physical 0.25, TAMU and SimBench have 10,000 and 10,456 supported buses. Common-prior hit probabilities are 0.00006546 and 0.999750. Conditional geometric budgets are 3,255.53 and 6.70, a 485.93× ratio. The size-only comparator gives 0.9143 and 0.9162 with budgets 100.8 and 103.1. Compare hit status first. If TAMU is censored and SimBench hits, the ordering is supported while the ratio remains unmeasured. A TAMU hit would sharply penalize the forecast even if its realized budget were large. Plot full first-hit distributions, censoring masses and realized intervals. TAMU effective rank 1,082 is about 14.7 times the training maximum. Treat this as extrapolation under different simulation regimes. Audit the standardized TAMU probability decrease from 0.000435 at 0.25 to 0.000000697 at 0.50 on common positive-risk sets. Keep all original probabilities intact.
- **Hydrology.** With P2_phys and 0.25 fixed, USGS has physical versus standardized hit forecasts of 0.8442 versus 0.00497, against size-only 0.9029 versus 0.7332. Pair identical gauges, masks, rotations and sensor prefixes. Stratify physical squared-error contributions and equal-site standardized losses by training variability, drainage area, missingness and river component. Check whether high-variance gauges account for most physical improvement while the typical standardized gauge remains poorly reconstructed. A standardized hit challenges the extreme probability. A physical miss challenges the other half of the prediction. Preserve both service-specific baselines and report dependence across connected gauges.

**Phase 2D stays sealed.** No NOAA GHCNh E1 access or locked future-window reads, including exploratory summaries. FeederBW November 2024–March 2025 remains permanently DEV_ONLY. Require a separate prospective decision after the Stage 3C record is immutable.

### Reproducibility

Run `python Round8_TierW_Checks.py round8_stage3b_receipts.zip` for the offline checks. Add `--synthetic-repo /path/to/pinned-checkout` with project dependencies to reproduce the two scratch probes. The optional `--remote-root` takes the host directory containing the eight pre-outcome artifacts. It checks byte and canonical hashes, the current roster and suite structure. Its real-host branch remains unexecuted here. A separate historical exposure join and a single-attempt execution record remain necessary.


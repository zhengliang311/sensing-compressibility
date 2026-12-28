```text
VERDICT: targeted_fixes_recommended
P0_COUNT: 0
P1_COUNT: 5
R10_P1_01: OPEN
R10_P1_02: OPEN
PHASE2D_DATA_ACCESS: SEALED
```

# Round 10 · Independent preregistration and release review

**Decision for [80c9343b](https://github.com/zhengliang311/sensing-compressibility/commit/80c9343b3e878cb871d6542226aa4ebf6ac60e8a)**

Keep all inventories, observational files and future outcomes sealed, including the Australian training years. Approve offline remediation and synthetic rehearsal. Preserve Stage 3C acceptance and both historical freezes. The five P1 items below are prospective release conditions. I found no evidence of a compromised blind or a changed historical result. Two independent synthetic tests reversed an engineering decision while keeping the relevant forecasts fixed.

The Tier-L closure is credible for its enumerated cases. In particular, the coordinate tolerance at an exact decimal boundary and the six calibration grids are fixed. The new tests concern different inputs and the transition between components.

## 1. Evidence and limits

| Check | Independent finding |
|---|---|
| Source and history | The [comparison from 745e96da](https://github.com/zhengliang311/sensing-compressibility/compare/745e96dacd0778739291760e41f2fd0be4f14823...80c9343b3e878cb871d6542226aa4ebf6ac60e8a) contains no changes to the frozen Stage 3B paths. [From 283c62d4](https://github.com/zhengliang311/sensing-compressibility/compare/283c62d451e82efc031418940c025693b8e2c452...80c9343b3e878cb871d6542226aa4ebf6ac60e8a), no changes appear under batches 001–009. The inventory counts 16 and 471 come from the dossier. The last commit after ee7b984a changes only three review documents. |
| Package | Both attached Markdown documents match the pinned files byte for byte. Of 12 ZIP members, 10 match byte for byte. The original gpu1 parity receipt and auxiliary export differ only by CRLF versus LF. Their JSON values match. |
| Independent runs | Python 3.12.16 on Linux, single-threaded BLAS. Both Round 10 modules passed 321/321. The separate Stage 3C single-shot regression suite passed 43/43. The two local CLI checks reproduced the archived registry and E1 receipts. |
| Prerequisite A | The 15-entry registry and exposure classifications are acceptable. The production boundary still needs P1-01. |
| Reporting | Reconstructed all 180 comparisons from the two historical scored reports, 72 natural baseline RMSE identities, 36 aligned groups, 279 aggregate means and the four novel paired signed-versus-full win totals. The expanded export records the 432,567-byte weather graph digest `b0bf2b00…`. I did not rehash the graph itself. |
| Prerequisite B | Accept the prediction-only architecture and parity evidence. The acquisition and scoring contract still needs P1-02 through P1-05. |

**Digest reconciliation.** The registry and JSON design use canonical content hashes. The preregistration text uses its UTF-8 content with normalized line endings.

| Object | SHA-256 |
|---|---|
| Registry | `ea1c02657514215b0dfbafa21f8d232b0d41a1d9c7ce764f5e2936d2c1b94e53` |
| E1 spec | `767c5c33e8621fb1482f83b2d44898c522cc038070f14abac3ad873d76b395b4` |
| E1 text | `036ede2cd75a7f136972695f2cf46eccc54f7c88b0e1f69a89e8d588e184ba41` |
| Reporting sidecar | `271b4bd7b5812a4bde110086bdee8e3acc7574a7b84b7cdb8cc19b42b097400b` |
| Archived primary freeze referenced in both parity receipts | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |

The reporting correction is material. USGS is the sole zero-legacy-history operational L2 label cohort in this classification. The mixed EEA–USGS stratum is now named accordingly. The hit-weighted identity is 0.763021 ≈ 0.249697 + (82/180) × 1.126809. The separate parent-macro conditional mean is 1.157316. The sidecar also preserves the Q3 boundary caveat, the USGS MI-layer attribution and the paired D4 denominators.

The [adapter](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2d_adapter.py) binds the primary digest by default, disables all three fitting entry points, reuses archived transforms and handles the two CDF boundary cases. The gpu2 receipt reports maximum absolute difference 0.0 on five fields for 180 × 10 pairs. The gpu1 maximum is 1.77636 × 10⁻¹⁵. Both report zero NPZ opens. Zero numerical difference on checked fields establishes the requested parity criterion. It does not establish byte equality of every intermediate object. The 108 MB suite, remote host logs and four original NOAA documents were unavailable for a fresh replay or byte rehash. The [offline CLI](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/scripts/v2/verify_phase2d_preregistration.py) checks agreement of local documentation pins. Treat upstream verification and remote isolation as archived attestations. I accessed no station inventory, observation, or locked outcome.

## 2. Five closure tests

### P1-01 · Bind each access decision to the approved release

The [registry](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2d_registry.py) supplies useful validations but leaves the following decisions to its caller.

- At 75–86, `001` and `usgs:: USGS-001` survive together. Removing the space correctly raises a duplicate error. Normalize tokens before prefix removal or reject malformed IDs. Preserve meaningful leading zeros. Use a frozen alias crosswalk and one physical gauge-date key across USGS panels.
- At 287–300 an opted-in LamaH request labelled strict succeeds and returns conditional. The result remains conditional. A caller relying solely on absence of an exception can misclassify it. Require requested purpose, approved purpose and recorded analysis role to agree. Require source digests in production. Validate the actual contents of overlap receipts and feature lineage.
- The CLI reports the computed registry SHA. A temporary copy extended to 2030 still returned `ok` with a different SHA. The runner must compare against the externally committed digest. Never regenerate its allowlist from the proposal it is checking.
- At 349–443 the snapshot validator rejects a train-only prefix with “Missing evaluation record”. It accepts an evaluation whose supplied forecast digest differs from training and whose attestation precedes the supplied training completion time. These metadata are outside its enforced schema. It also treats a second completed training unit under the same flat role history as a retry.

**Closure test.** Use one authoritative cross-host journal for `phase2d_e1_australia_v1`. Key attempts by preregistered experiment unit and role within it. Validate a train-only prefix and a terminal infeasible outcome without fabricating an evaluation. Require immutable links from completed train to the forecast artifact and independent freeze receipt through to the evaluator. Demonstrate that two competing jobs cannot both reserve the same evaluation. Reject a stale prior record, changed forecast, wrong unit, premature attestation, reused process, unproved overlap or purpose mismatch. Preserve the existing ready-to-terminal and technical recovery tests.

### P1-02 · Resolve raw station identity before QC loses information

In the [E1 harness](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2d_e1_harness.py) at 104–221, a synthetic station at 132° passes with both `Longitude=132` and `LONGITUDE=145`. The first spelling wins. Omitting the wind measurement-code column also succeeds. Two otherwise identical rows having different source-station IDs collapse, as do conflicting temperatures −5 and +40 if both fail QC. The comparison runs on three post-QC values. The [protocol](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/docs/phase2d_e1_australia_preregistration_v1.md) allows identical duplicate reports only.

**Closure test.** Freeze one schema per approved format, reconcile all co-present aliases, and require the provenance columns even where documented cells can be null. Compare canonical raw record fingerprints before masking. Preserve the selected source, time, station epoch, report type and QC lineage. Specify the handling of rows carrying only ancillary fields. Reject contradictions before alignment and demonstrate input-order invariance. A typed timestamp conversion must have a documented UTC basis. Reject unsupported schemas without switching sources after looking at coverage.

Keep FIPS `AS`, the current polygons, explicit land eligibility, coordinate tolerance, no substitutions, calm versus missing wind and the previous-30-minute UTC rule. Assign physical epochs using training evidence alone. A future closure or relocation cannot rewrite the original cohort.

### P1-03 · Make the zero-sensor test common to all placements

At 663–767, valid-tick counts are compared, but the zero-anchor test is applied independently to each submitted curve. At zero installations, every layout uses the same empty prefix under [D1](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2a.py). Given the same field, service, rotation, decoder and target mask, placement cannot change that prediction.

I constructed one synthetic forecast set with low Path A hit probability in the affected cells. I held all positive curves, forecasts and tick counts fixed. Only the physical P2_phys zero error in rotation 0 changed in each field. The alternative submission should be rejected.

| Synthetic zero input | Scored | Path A log loss | Each null | Result returned |
|---|---:|---:|---:|---|
| 1.0 everywhere | 108/108 | 0.867036 | 0.693147 | Fail |
| 0.1 on those three curves alone | 102/108 | 0.105361 | 0.693147 | Pass |

**Closure test.** Produce one climatology result per field × service × rotation and reuse it for each placement and both tolerances. Bind actual held-site/tick mask digests, integer counts, baseline scale, decoder, threshold and order prefixes. Reject the second row, a shifted mask with equal counts, and a contradictory scale. Preserve legitimate zero hits, support failures and missing curves in the 108 nominal targets. Never repair conflicts by dropping a difficult placement.

### P1-04 · Verify the realized G3 grid before indexing by position

At 471–514, the final and six calibration grids are now validated. At 532–571, observed curves are checked by length. Even explicitly supplied contradictory observed budgets are ignored. The [development scorer](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2c_controls.py) looks up the forecast budget's array position and reads the realized value at that index.

I used the existing synthetic G3 forecast with N = 300 and C = 270. For every layout and block, the same monotone error function equals 0.65 through 150, 0.15 through 189 and 0.10 thereafter. Both possible grids have 12 entries.

| Observed curve grid | Maximum count | False feasible / declared | Gain over each control | Result returned |
|---|---:|---:|---:|---|
| Correct candidate grid | 189 | 324/3,888 (8.33%) | Unresolved | Fail |
| Incorrect total-site grid | 210 | 0/3,888 | +0.08333 | Pass |

The latter assigns the error at 210 to the decision at 189. This reproduces a decision reversal downstream of the audited calibration fix. The 3,888 calls are 3 fields × 36 full blocks × 3 layouts × 12 thresholds. They are dependent.

**Closure test.** Require each observed curve to carry the actual ordered integer budget vector and design identifier. Derive C from the frozen rotation. Check the field, window, layout, candidate and held IDs, installation-prefix hashes, masks and scales against the frozen manifest. Reject missing metadata, N-grids, permutations and same-length substitutions independently at each of 36 full blocks, the partial period and the three-year stress assessment. Test rotation swaps. Keep rotation 0 primary. Preserve both the full-block decision and the delete-one-origin sensitivities.

### P1-05 · Finish specifying the mechanism comparisons before seeing geography

The six inequalities and G1–G4 margins are clear. The scientific inputs that determine two of those comparisons still allow consequential choices.

- **Spatial coupling.** The E1 text requires distance-constrained rewiring. The direction scorer takes two scalars. The existing component-preserving double-edge switch in `phase2c_controls.py` at 721–785 has no distance test. On a synthetic 40-site ring it preserved every degree but changed the longest edge from 2 to 20 site intervals. A null that makes edges much longer can turn ordinary distance decay into apparent graph-specific coupling.
- **Resilience.** Freeze the training criterion generating the three P4 risks, training scenarios distinct from evaluation, leverage basis and dimension, selection scale, rotation aggregation and outage time denominator. A seven-day contrast and a full-horizon average answer different questions. At 628–658 the reducer accepts four installed losses even when the synthetic 10% hazard can remove only two candidates. A Boolean matching assertion is insufficient to establish the pairing.

**Closure test.** A concrete option is a symmetrized eight-nearest-neighbor graph with great-circle distances, physical-ID tie breaks and a fixed weight rule. Match component, degree and predeclared distance-bin counts under each double-edge swap. Bind the assignment of weights, seed list, mixing criterion and null averaging rule across the three fields. Publish accepted swaps, changed-edge fraction and distance balance. Mark insufficient mixing unresolved. Do not fall back to unconstrained swaps. This is a proposed implementation choice. Any fully specified, scientifically justified equivalent can be committed while sealed.

For G4 I recommend equal weighting of the three rotations, choosing redundancy on training-only paired outage-week loss with the same severity/family weights as evaluation and disjoint design seeds. Compare normal service on the complete horizon. Compute each stress contrast over its seven-day exposure with the same targets, masks, D1 and footprint for both layouts. Reconstruct installed losses by intersection and reject impossible values. Pin G2 rotation weighting as well. Either implement these rules prospectively or prospectively remove the affected comparisons from confirmatory claims.

## 3. Remote sequence after closure

| Order | Authorized scope at the next applicable gate |
|---|---|
| 0 · Current | Offline implementation, negative fixtures and isolated runner rehearsal only. Freeze the tier roster, exclusions and analysis choices before the first result. |
| 1a · Australia training | Once the five items pass an independent delta check, authorize only station-year discovery and training for 2018–2021. No full-history inventory, period-of-record objects, future directory listings or availability maps. Use 11,688 scheduled ticks. Require joint coverage ≥80% overall, ≥70% each year and positive variation. Below 300 eligible sites, write a terminal infeasibility receipt and leave evaluation closed. No fallback. |
| 1b · External freeze | Commit the roster, alias epochs, folds, three rotations, training masks, transformations, features, coefficients, decoder, orders, scales, nominal 108 predictions, G3 decisions and deletions, G4 scenarios and the bootstrap procedure. Freeze rules for future masks and availability. Hash realized masks when issued. Retain the shared design-only prior separately from train-informed Path A. |
| 1c · One evaluation | A separate custodian verifies external commitments before granting a fresh process access to the 2022–2024 station-year objects for the frozen roster. Run once at 8,768 ticks. Keep no-hit mass, zero anchors, open intervals and all nominal denominators. Archive the six directions, each G1–G4 result and support failures separately. Publish the partial December period and stress horizon separately. |
| 2 · Hydrology | USGS CONUS L2, 2023–24, primary. HUC-05 and Mississippi are nested sensitivities of the same parent. Count a physical gauge-date once in any pooled estimate. Reconcile calendar days, aliases and revisions. Convert ft³/s by ×0.028316846592. Hub’Eau L1 2023–24 is separate and unrouted, L/s divided by 1,000. LamaH-CE L0 2016–17 is conditional on a dated QC/gap audit, positive opt-in and exclusion of degimpact from eligibility, features, tuning and inference. |
| 3 · Traffic | WebTRIS 1 April–30 June 2024 and PeMS D4 11–31 May 2026 only after independent overlap, reuse and availability audits. Preserve the old March and early-May exclusions. Do not substitute other dates if coverage fails. |
| Secondary only | Defer EPA and EEA 2023–24, TAMU/SimBench Q4 2016 and the overlapped traffic windows. Keep them outside confirmation denominators, adjustment and rescue decisions. Exclude EPA 2022 and FeederBW from every Phase 2D outcome release. |

The hydrology status concerns the specified future labels. Earlier panel exposure remains part of the model history. Complete and seal each tier's records before advancing. A scientifically negative result never justifies another attempt or a different tier roster.

**Traffic calendar edge.** With both provider and UTC dates required to lie in the named interval, the maximal permitted UTC point-time windows are half-open. WebTRIS runs from 2024-04-01 00:00Z to 2024-06-30 23:00Z. PeMS at fixed UTC−08 runs from 2026-05-11 08:00Z to 2026-06-01 00:00Z. Thus the first BST hour and the last eight Pacific standard hours cannot be included under both bounds. For interval-start timestamps with exact cadence and complete coverage, the respective maxima are 8,732 quarter-hour slots and 5,952 five-minute slots per site. Pin interval-start versus interval-end semantics and the resulting denominators. If a daily object extends beyond permitted bounds, obtain an independently authorized bounded extract or stop. Filtering after exposing the unfiltered object to the analysis job is too late.

## 4. Runner acceptance record

1. **Verify before dispatch.** Pin the reviewed code and environment, approved registry and E1 text/spec, original documentation byte receipts, primary Stage 3B freeze, expected panel roster and task role. Prohibit synthetic overrides in production. A changed source, unresolved schema, missing hash or new fallback requires a recorded stop. Differentiate raw byte hashes from canonical JSON hashes. For example, the Stage 3B primary ledger records a raw file SHA of `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` and a canonical commitment beginning `80baa188`.
2. **Control the first read.** A single journal owner reserves each unit atomically against the last immutable receipt across all scheduleurm hosts. Store job, host, attempt and process identities, clocks, prior digest, input and code commitments, and actual role permissions. Exercise simultaneous dispatch, stale records and an interrupted job on synthetic objects. Isolate storage, network scope, caches, scratch space and logs. A pre-score flag cannot establish pre-read isolation.
3. **Enforce two separate grants.** The train job cannot list or read evaluation objects. A separate training allowlist is needed because the outcome registry expressly excludes training. Validate raw station-year object identity, original SHA, schema, file extent and units in custody. Distinguish annual file boundaries from the final 21:00 UTC scoring tick. Never carry observations across the cutoff.
4. **Bind evaluation externally.** Verify training completion ≤ external SHA commitment ≤ attestation < first outcome access ≤ score start. The current Level 1 scorer verifies an internal digest with no expected external SHA. Supply the independently stored prediction digest and check it together with policies, scenarios and design hashes before permission is granted. Run scoring offline with immutable staged inputs. Deny replay of a completed evaluation. Preserve every failure and affected outcome. Permit only documented, byte-identical technical recovery of incomplete work.
5. **Rehearse the complete computation.** Before training access, use realistic synthetic station-year objects including closures, missing observations and inconsistent aliases. Require one valid run, one 299-site stop, and rejection of every counterexample in this review. Change arbitrary hidden future sentinels and verify unchanged training artifacts. Require all six G3 forecasts to use earlier prefixes and a genuine replay warm-up. Describe historical calibration as conditional on the full training-cutoff cohort.
6. **Audit uncertainty and reporting.** Use the fixed 1,000 shared stratified 30-day draws to recompute errors, hits and censoring within each draw. Pin how unresolved replicates are reported and what remains fixed in each spatial deletion. The utilities generate indices and accept a callback. Verify the callback and report the effective number of usable draws. Use finite-sample engineering language for G1–G4. A passing aggregate cannot compensate for a failed gate.

### Two reporting refinements

- **P2-01.** Score the design-only prior descriptively on the identical evaluable Level 1 targets, including log loss, Brier and interval coverage. Keep Path A and its two registered comparators as the decision rule.
- **P2-02.** Describe E1 as a prospectively registered historical transfer test of a specified modern data vintage. [NOAA's product description](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly) describes integrated station records and quality checks applied after integration. Isolation by observation date cannot establish vintage-2021 data availability or QC. Report the vintage and retrieval manifest explicitly.

## 5. Reproduction and exit

Run `python Round10_TierW_Checks.py --repo /path/to/checkout --zip round10_phase2d_prereg_receipts.zip` using the pinned checkout and v2 test dependencies. It checks 19 pinned text files, both CLI results, archived parity fields and the historical arithmetic. It then reproduces the current defects using synthetic examples. A successful script exit means reproduction succeeded. It never authorizes data access. Convert the negative examples into rejection tests on the corrected revision.

One narrow offline revision is sufficient in scope. Return the changed-file list, updated prospective hashes, passing negative fixtures, unchanged historical commitments and an isolated journal rehearsal. The first release after closure should be training-only. No new Stage 3B fit, Stage 3C scoring or CUDA sweep is requested.

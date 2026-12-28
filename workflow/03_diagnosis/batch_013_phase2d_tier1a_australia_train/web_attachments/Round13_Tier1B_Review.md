# Round 13 · Australia Tier 1B external freeze ruling

```text
VERDICT: milestone_passed
P0_COUNT: 0
P1_COUNT: 0
P2_COUNT: 3
V11_SYNTACTIC_AMENDMENT: ACCEPTED
R13_P2_01: CLOSED
TIER1B_EXTERNAL_FREEZE_VERIFIED: YES
PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: AUTHORIZED
```

**Decision.** Release one historical transfer evaluation under amended v1.1, with the pre-discovery checks below. This is approval of the externally committed freeze and the stated protocol. The training run has already determined that G1, G3 and G4 cannot pass. The transfer test, the directional service and coherence comparisons, G2 and the actual decision-risk and outage measurements retain scientific value. Preserve every registered decision and comparator.

## 1. Evidence and limits

I compared the [executed revision](https://github.com/zhengliang311/sensing-compressibility/commit/47bedea2c0919fc038a555c153782bf8a5ce7a74) with the Round 12 baseline and the [archived handoff](https://github.com/zhengliang311/sensing-compressibility/commit/c7dbe0fd1c59ee15e7f0d2c5633db4dfcfbff862). The change from `9bae40ec` touched seven implementation, protocol and test files (+170/−45), plus batch 013 records. I found no protected-path change to Stage 3B, the adapter, registry, runner CLI or the earlier batch archives against the declared respective baselines. The later handoff adds evidence and updates the roadmap. Keep `47bedea2` as the executable revision. Both attached Markdown files matched GitHub exactly. Of 18 ZIP members, 17 matched byte for byte. The compact freeze diagnostics differed by 14,608 CR characters only, with identical parsed JSON.

**Independent local checks.** The four-file Linux fast suite passed 590 tests with two heavy synthetic rehearsals deselected, using Python 3.12 and PyArrow 25.0.1 in a selected-source fixture with a local Git reference. Both verification commands reproduced the archived 503 and 1,061 bytes. The original synthetic binary-view and dictionary-binary cases now fail before row conversion, and a 0644 child fails inside a 0555 training directory while a 0444 child passes. I independently reproduced denial of evaluation under the Tier 1A authority with tripwires on journal construction and stage input access. I verified the production parity receipt for 1,800 pairs, zero reported error and zero NPZ opens. The production suite and scheduler were not rerun.

**Scope of verification.** I verified the archived commitments and internal consistency. The raw training files, 59,522,329-byte forecast, 2,911-file input manifest, external staging helper and original collision log are outside the compact package. No assertion of exhaustive remote read history is possible. I accessed no evaluation inventory, observations or outcomes. The source interpretation below uses the supplied training evidence. Independent retrieval of the pinned original NOAA documentation PDFs was unavailable.

## 2. Custody ledger

| Object | Verified commitment |
|---|---|
| Authority | `0cc8ba8a5691656a27ae362a11ad3dd3d27bf41cc7153cf07a794d4591c561be` |
| Tier 1A grant | `3a00b405958ae7e7f1ec9a2163266a8b2e41f403efefad9b4d5549f2303acf0e` |
| Input manifest reference | `39fca57daf283884082ae28cf33fc1b81f539279a526a74d0163eecc06dc24fa` |
| Composite execution input identity | `99b0d440cffc1ee1c14c69ffb29ab2b8349a390288418e9fbc65c3aa577a7b25` |
| Physical isolation | `3fb24f742e8960a6ddaa543503802f89fe44396bc3b1e0f629b26f2c02cc2970` |
| Ordered eligible roster reference | `c4a60d30f629e90cf337e5527d50935fa1287c96aef0dd366f334dce0fb38266` |
| Level 1 | `5efa315be8b4efec72f0910848ec1749cd93495b28dee1169897671eea10df1d` |

The authority, grant, freeze receipt and physical-isolation receipt matched both raw and canonical SHA-256. The journal identity is the canonical digest of the execution commitments, input manifest digest and Stage 3B digest together. It correctly differs from the manifest reference. Both independent event hashing and the frozen journal implementation yielded a single training attempt with `ready` head `942f25c6…` and completed head `0d3701e3…`. The host, environment, grant window and timestamps reconcile. The production authority has `eval = null`.

**Incident disposition.** `t50273` is authoritative. Its 64.34-second test log and the refreshed 65.79-second `t50278` verification are distinct. The collision involved destructive staging cleanup before the overwrite check. Restoration is consistent with the archived authority and grant bytes and recorded input digest. I found no second training reservation, changed forecast reference or replaced journal. Require a remote rehash and isolate the evaluation staging path. Do not rerun training.

## 3. Format amendment and reporting corrections

I accept v1.1 for prospective scoring. Removing the version-update PDF pin and the `401` exception restores exact Round 12 specification equality. UTC normalization of the exact whole-second string and the hyphenated station key preserve alignment intent. The per-measurement blank-type exception preserves the stated ordering of report classes. The QC, support thresholds, budgets, estimators and decision rules are unchanged.

**P2-01 · Source eligibility and evidence.** The 401 exception is a material training-informed change in admissibility. The census projects 8 eligible sites under a strict registered-type screen and 354 in a blank-inclusive screen. Neither projection represents a completed production run. The original parser could reject the input. Production v1.1 retained 348 sites from 750 in-polygon stations. Record the exact reasons for the net six-site difference from training-only metadata if available. Do not infer six specific exclusions from aggregate counts alone. The original 300-site criterion stayed fixed.

The corrected 97.6387% is 4,627,720 of 4,739,637 preliminary joint-valid raw report counts. It exceeds the possible aligned site-tick denominator of 354 × 11,688. At the 46 overlapping stations, temperature peaks differ by one hour (04 vs 05 UTC) and troughs also differ by one hour (20 vs 19 UTC). Comparator pressure percentiles all equal 1,018.8 hPa. These are plausibility checks. Avoid claiming exact phase agreement, paired pressure equivalence or a direct estimate of source bias. The correction in the audit sidecar and superseding roadmap pin are sufficient for the two prior Tier-L documentation findings.

**P2-02 · Extrapolation count.** The handoff gives 10/12 cells. The compact forecasts give 11/12, or 99/108 targets, with zero unseen hazard steps. The nine exceptions all have two steps in physical service × P2 physical × 0.50. Preserve those cases and report their influence descriptively.

**P2-03 · Historical baseline.** In the [original scored report](https://github.com/zhengliang311/sensing-compressibility/blob/c7dbe0fd1c59ee15e7f0d2c5633db4dfcfbff862/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_primary_5l2_scored_report.json), equal averaging over the 12 slices yields 0.763021 for Path A, 1.934364 for the best null `null_const_frac` and 2.476905 for `null_size_only_hazard_matched_reg`. The 1.5419 “macro-comparator” label in the new audit has no support as this latter mean. Remove it or identify the different estimand and source. The 60.6% reduction versus constant fraction stands.

All three are reporting corrections for a separate dated sidecar. Preserve the frozen documents and scores.

## 4. Prospective scientific ruling

The 3,094 training files sum to 21,158,030 reported rows. The records reconcile 2,911 staged files and 183 geographic exclusions, with all eight mirror spot checks agreeing. The diagnostics report 1,735/1,735 positive edges, one component, 25 accepted spatial draws and 96.02–97.87% edge turnover. I verified 108 distinct Level-1 keys, 27 installation-order digests and 1,080 compact model records. The compact summaries cannot reproduce complete first-hit probability vectors.

| Field | Paired raw effective rank | Paired anomaly rank | Physical hit probability | Equal-site standardized hit probability |
|---|---:|---:|---:|---:|
| Pressure | 4.04 | 6.10 | 0.999539 | 0.999987 |
| Temperature | 5.18 | 33.44 | 0.999455 | 0.999949 |
| Wind | 68.53 | 116.99 | 0.944972 | 0.015166 |

Probabilities are frozen Path A means over nine placement–rotation targets per field and service at tolerance 0.50. The raw ranks use the simultaneous-observation version of the analysis. The all-available training ranks are 3.96, 5.07 and 67.50. Wind is the sharpest prospective test of service-definition dependence. A large training rank alone does not imply failure under physical service. Report the two metrics together, along with the lower tolerance, calibration and the actual support denominators. Keep three correlated fields within one region as the inferential scope.

- **G1 cannot pass.** Only temperature selected a mixture. Its inner advantage over stability is 0.000771. Pressure and wind earn zero fusion credit under the rule, so two positive fields are impossible. Score the spatial, single-layer and PCA comparisons regardless.
- **G2 remains open.** Retain both services, all six fractions, three rotations and all comparators. Select the best comparator only after the registered aggregation.
- **G3 cannot pass.** The proof follows. Zero graph weight in all nine field–rotation fits separately rules out graph attribution to the decoder. Decoupled placement remains distinct.
- **G4 cannot pass.** Pressure and temperature selected zero redundancy on all rotations. Wind selected 0.20, which is a training choice. Any improvement in future outages remains to be measured.

### G3 proof before outcome access

The [registered evaluator](https://github.com/zhengliang311/sensing-compressibility/blob/47bedea2c0919fc038a555c153782bf8a5ce7a74/sensingcompress/v2/phase2d_e1_harness.py#L839-L953) repeats frozen actions over 36 full blocks. The [counting rule](https://github.com/zhengliang311/sensing-compressibility/blob/47bedea2c0919fc038a555c153782bf8a5ce7a74/sensingcompress/v2/phase2c_controls.py#L567-L600) uses the same achievable-query count A for each method within a field. Let B and R be the total declarations of Option B and historical D1 replay. With a false-feasible rate at most 5%, replay must succeed on at least ceil(0.95 R) queries. Option B can succeed on at most B. In addition, at least A − B achievable queries must be missed if A exceeds B. The 20% false-abstention cap therefore requires A ≤ floor(B / 0.80).

| Primary rotation | Option B declarations | Replay declarations | Minimum replay successes at 5% FF | Upper bound on A from B's FA limit |
|---|---:|---:|---:|---:|
| Pressure | 1,116 | 1,296 | 1,232 | 1,395* |
| Temperature | 576 | 972 | 924 | 720 |
| Wind | 108 | 216 | 206 | 135 |

*Pressure also has the trivial total-query ceiling of 1,296.*

Temperature and wind have incompatible necessary bounds for joint feasibility. The temperature conflict persists at rotations 1 and 2 with upper bounds 765 and 900 against the same lower bound 924. Even ignoring that conflict, Option B’s maximum successes fall short of feasible replay’s minimum in every primary field. The required +0.02 equal-field improvement is impossible. Under the frozen logic, an infeasible comparison returns an undefined gain. Report the registered failure or unresolved reason and retain all seven risk–coverage frontiers, origin deletions, partial block and shift diagnostics. No continuation decision depends on rescuing G3.

## 5. Tier 1C authorization and hard stops

1. **Before discovery**, use `gpu2` and the original production commit, with Python 3.10.14, NumPy 2.1.3, SciPy 1.13.1, PyArrow 17.0.0 and the original single-thread BLAS settings. Keep the specification sealed. Acquire one exclusive release lock before any cleanup or job submission. Disable automatic retries. Rehash the read-only forecast, restored input manifest, authority, grant, freeze and isolation receipts, journal, Level 1, all three G3 bundles and ordered roster. Preserve immutable copies of the original artifacts. Any mismatch or inability to verify means stop before discovery.
2. **Discovery only for the frozen roster.** Separate the custodian from the scorer. Restrict requests to the original registered station epochs for the 348 sites and the 2022, 2023 and 2024 GHCNh v1.1.0 annual objects. Record 1,044 physical-site-year dispositions, expanding frozen aliases only as needed. No broad inventory, period-of-record object, refreshed roster, substitution or eligibility screen. Resolve transport failures separately from genuine absence. Keep absent observations missing. Apply identical raw-schema, timestamp, coordinate, source and QC rules. Stop on unexplained format or epoch mismatch.
3. **Before scoring**, finalize a canonical evaluation manifest and read-only flat mount with exact file equality. Use an isolated non-root evaluator, a fresh output directory and no archive network access. Publish a separate eval-only authority and time-limited `tier1c_eval_only` grant binding exact execution identity, scheduler job, host, environment, input digest, science pins and previous journal head. Archive the authority digest and approved invocation outside the job. Preserve the original Tier 1A authority. The five exact grant bindings are below.
4. **Score once.** Link a fresh, timestamped attestation to the completed training attempt and the named evaluation attempt. Record first custodian access separately from runner access. Execute `run_phase2d_e1_runner.py --role eval` on the intact journal lineage. Retain the durable scoring marker and bind the evaluation file digest to completion. Do not refit, refreeze, tune, replace a missing site, select a favorable rotation or repeat a completed score. Preserve any failure and stop for independent incident review before recovery. Keep every other locked panel sealed.

```json
{
  "train_attempt_id": "tier1a_australia_train_001",
  "train_journal_sha256": "0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5",
  "forecast_sha256": "2ec312fa284c2a84db2522c15fe5ca885a1f1bedca84deb03b0e617da26613b4",
  "freeze_receipt_sha256": "97b5a2f6b2469253824c57bb39d0c9b157999b15bfbe40749057dfcd8741fc24",
  "stage3b_freeze_sha256": "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
}
```

The accompanying checker runs against the original supplied ZIP. Its optional `--stage3c` argument accepts the primary 5-L2 scored report. Its optional `--training-root` argument reads the named Tier 1A artifacts on the custodian host. It performs no data discovery or scoring. Compact and Stage 3C checks passed here. The full production-host branch requires the two original large manifests and remains to be run on `gpu2`. A successful compact check alone never satisfies the pre-discovery condition.

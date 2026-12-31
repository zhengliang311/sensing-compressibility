# Round 15 · Tier-W hydrology protocol ruling

**31 December 2026** · [Scientific code 9ab0e3a8](https://github.com/zhengliang311/sensing-compressibility/commit/9ab0e3a85028e15b0580f404cdfbf9682252a4a6) · [Evidence 78d1153a](https://github.com/zhengliang311/sensing-compressibility/commit/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b)

**Decision.** Revise the sealed protocol. Adopt **M2** for same-day reconstruction and **R1** for the primary structural comparator. Admit LamaH-CE conditionally as secondary. The present revision cannot run a production freeze. Round 16 may proceed directly to a DEV-only joint freeze after the objective conditions in §6 are independently satisfied. No further protocol-only review is required for an exact implementation of this ruling. All confirmation access remains separately sealed.

## 1. Scope of verification

I compared both handoff documents and all seven ZIP members with the pinned GitHub evidence. Only the two result JSON files required line-ending normalization. The diff from the executed qualification revision to the handoff contains three evidence files. The [comparison from Round 14](https://github.com/zhengliang311/sensing-compressibility/compare/589d2a7125eb733862ecdb1ce27c3998c08c85de...78d1153a3518cdb28f8afa57b56cbc0b92d24c1b) contains four additions to Batch 014, no edits to previously tracked historical evidence, and a roadmap update. The applicable Stage 3B implementation, adapter and E1/registry baselines remain unchanged. The registry and spec verify by canonical JSON, the document by file bytes.

| Object | Verified commitment |
|---|---|
| Exposure registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Current specification | `33c04af7adff0a4358547f4756ec05a29a236df06372e876fe96fbdf52832c98` |
| Current preregistration | `5824aed6e344a10344fbd060177623f9705cc45629b6340a72647ebd71a8bbed` |
| Stage 3B scientific freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Stage 3B archive in [Batch 008 ledger](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_remote_artifact_sha256.txt#L15) | `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` |

I ran the pinned Tier 2 test module locally as a non-root user on Linux Python 3.12.16. **60/60 passed**, including the native POSIX fixture. I reproduced the specification, registry and static LamaH checks. Independent synthetic probes then exposed cases outside that test suite. The Python 3.10.14 results, remote permissions, geometry, memory and zero-access flags are receipt evidence from t51175. I did not inspect the host, historical production archive bytes, real NPZ files or any sealed inventory. Neither a Git diff nor self-reported flags establish absence of every possible unlogged access.

## 2. P0-01 · M2 is the confirmatory estimand

The [Chung operator](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/representation.py#L53) is symmetric after stationary balancing. Its construction depends on orientation, so forward versus reverse can be informative. The [decision](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L741) uses cross-sectional energy and contemporaneous error. None of its deciding terms requires temporal order.

### Independent numerical evidence

I used the repository's 128-site weighted-forest design with artificial coefficients. The installed physical mean column is an additional calculation on the same masks and prefixes. The pass column uses the original gate. The displayed errors are physical NRMSE.

| Generated case | Spatial Q1 | Forward | Reverse | Symmetric | Installed physical mean | Gate |
|---|---:|---:|---:|---:|---:|---|
| Identical flow, heterogeneous training means | .992744 | .587625 | .638272 | 1.044923 | < 3 × 10⁻¹⁵ | Pass |
| Synchronous graded sinusoid | .992744 | .161382 | .181420 | .289888 | .291979 | Pass |
| Synchronous graded independent daily factor | .992744 | .225113 | .253064 | .404367 | .407285 | Pass |
| Traveling wave | .992788 | .239107 | .249020 | .294655 | .393490 | Pass |
| Same wave with its 731 days jointly permuted | .992788 | .239107 | .249020 | .294655 | .393490 | Pass |

All five achieved rank 1/26. The maximum absolute change across both services and all existing aggregate reconstruction scores under the time permutation was **8.33 × 10⁻¹⁷**. Jointly permuting days preserves the same-day cross sections and their summed energies, yet destroys the original travel sequence. This establishes a limitation of the statistic. The examples refute a propagation interpretation of a pass. They do not imply that every instantaneous estimator passes these fixtures, or estimate a false-positive frequency on US rivers.

**Why a one-day causal gate is insufficient.** Let one hidden process drive three gauges with respective response delays zero, one and two days. Set U(t) = F(t), H(t) = F(t−1), D(t) = F(t−2). There is no gauge-to-gauge influence. U(t−1) predicts H(t) exactly. With independent daily F, neither H(t−1) nor D(t−1) predicts H(t). The corresponding synthetic regression gave RMSE 1.0272 for persistence plus a background covariate, below 10⁻¹⁵ with lagged U and 1.0273 with lagged D. Direct propagation and a delayed common driver can generate identical observations. A measured background control need not contain the latent forcing.

### Required amendment

1. Name the endpoint **direction-informed same-day reconstruction advantage**. Expose separate fields for topology retention, predictive advantage and their conjunction. Record propagation as `not_identified` for every outcome. Confine the claim to the stated networks, service definitions, controls and same-day information. Provider daily averages establish retrospective reconstruction, without establishing real-time release availability.
2. On CONUS only, require one common service to beat **all six** controls by at least 1% and the other to worsen by at most 1% against any of them. Use reversed Chung, the actual symmetrized graph, the mean over 25 R1 rewires, covariance only, installed standardized mean and installed physical-unit mean. Apply the same masks, prefix budgets, rotations, preprocessing and paired uncertainty. Fail on an undefined required comparison. A zero-error control cannot give a strict relative win.
3. The symmetrized control is essential. A direct test of the old gate returned true with downstream error 0.98, symmetric error 0.50 and all required comparator errors 1.00 on both services. The old rule allowed a strictly inferior directional prior to pass. Fix the comparator list, uncertainty exports, tests and wording together.
4. At each day use only observed installed gauges for the physical mean. Broadcast it to held targets in physical units, with held-site training climatology as the predefined no-input fallback. Score the same predictions on both services. Assert that identical physical flows cannot pass while an installed gauge is observed. Synchronous fields may still exhibit predictive advantage. No synthetic or real outcome can earn a causal label.
5. Keep lag analyses descriptive. The [joint ridge](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L549) includes day t. Label it contemporaneous plus lagged. Restrict any one-day-ahead comparison to t−1 or earlier with common reachable target-days, identical nuisance predictors, explicit reachability counts, matched missingness and paired losses. Historical held-target observations are unavailable to a deployable unsensed-site policy. Treat any oracle using them separately. A common-factor-adjusted lag gain would establish incremental forecasting value. A propagation claim would require additional identification assumptions and independent variation in forcing.

## 3. W-P1-09 · Adopt R1 and qualify it prospectively

The [geometry receipt](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/r15_gpu2_qualification_receipt.json) shows a deterministic failure of the present implementation for the registered seeds. Geometry alone suffices to detect this. No target values are needed.

| Routed DEV panel | Five-bin turnover range | Five-bin ≥50% | Existing global nonspatial ≥80% |
|---|---:|---:|---:|
| CONUS | 7.02–8.28% | 0/25 | 0/25 |
| Mississippi | 14.29–16.18% | 0/25 | 25/25 |
| HUC-05 | 14.94–20.69% | 0/25 | 25/25 |
| LamaH-CE | 10.04–15.36% | 0/25 | 25/25 |

**R1 implementation.** Start each seed from the original symmetrized graph. Use stable component and edge order and exactly 40 times the component edge count in proposed switches within each multi-edge component. Freeze seed derivation for 20261231–20261255. Preserve vertex identities, component membership and connectivity, per-vertex unweighted degree, simple edges and each component's weight multiset. Assert these properties by recomputation. Preserving weights as a multiset does not fix each node's weighted strength. Report strength and length changes.

Compute turnover as one minus the fraction of **all original undirected edges** retained. Include immutable edges in this denominator. Require at least 80% in each of 25 seeds on each included routed panel. Bind adjacency digests, attempted/accepted counts, turnover, invariants and between-seed overlaps. Repeat in a fresh process. Do not replace a seed, reduce the denominator or change the threshold after failure. Update both [generation](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L513) and [evaluation](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L823), including the current hard-coded 0.50 test. Withhold the freeze on unexpected failure under this release path.

The global implementation gives a component with m_c of m edges only about 40 m_c²/m expected same-component proposals. Per-component proposals remove that imbalance. A CONUS increase above 80% is unverified. The 6,541/6,653 bound merely excludes one-edge components. Stars and other rigid degree sequences further constrain movement. The real five-bin results establish empirical jamming under this proposal kernel, not a mathematical impossibility theorem.

**Interpretation.** R1 tests the observed network against a within-component structural reference. Geography, distance and weight assignment may contribute. The Q1 comparison uses the same symmetric operator on original and rewired graphs. With 25 draws, a rank at most .05 requires zero ties or exceedances. Retain it as a preregistered rank criterion. Turnover cannot certify exchangeability, uniform mixing or a calibrated type-I error rate. Report a fixed two-bin sensitivity if it mixes, otherwise mark it unresolved. Dropping connectivity under R2 changes null-space dimension and the topology estimand. No post-outcome substitution.

**Optional DEV diagnostic.** For a tree component of size n ≥ 3, uniformly permuting a Prüfer multiset with dᵢ−1 copies of vertex i samples the labeled fixed-degree reference exactly. Contracting an existing edge ij gives survival probability (dᵢ+dⱼ−2)/(n−2). Thus expected retained edge count is Σᵢ dᵢ(dᵢ−1)/(n−2). Count one retained edge for a two-node component and none for an isolate. Compare empirical overlap with this benchmark to detect obvious under-mixing. This diagnostic does not replace R1.

## 4. Requirement audit and remaining findings

There is one P0, four P1s and one P2. The comparator omission and temporal nonidentification belong to the same P0. The turnover failure is a P1 because it would make a registered comparison uninformative without generating a false positive.

| Round 14 requirement | Ruling |
|---|---|
| 1. Scope and hierarchy | Primary voting rule passes. USGS receives one vote through CONUS. HUC-05 and Mississippi are nested. France is unrouted and has an eight-year lead gap versus one for the US. Cross-file observation consistency needs W-P1-10. |
| 2. LamaH exposure | **CLEARED_CONDITIONAL** for the secondary, paired sensitivity subject to the original-to-staged proof below. |
| 3. Inputs and vintage | Daily calendars, conversions, availability and QC design are appropriate. Close P1-03 and W-P1-10. |
| 4. Level 1 | Accept the prediction-only, two-parent design. Keep the nominal 72 primary targets and 108 secondary targets with LamaH. The descriptive prior has no vote. Report parent replication separately from a macro win. |
| 5. Direction and topology | Close P0-01 and W-P1-09 using §§2–3. Restrict the primary topology verdict to CONUS. |
| 6. Service decisions | Accept the action ledger, stability, denominator and calendar logic. Freeze realized-action identity checks before discovery. |
| 7. Custody | The split roles and ten-stage chronology address the prior discovery-order concern. Publication safety still requires P1-08. |

### P1-03 · One revision grammar

I reproduced the [cutoff mismatch](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L511) on Python 3.12.16. With a 1 January 2025 UTC snapshot, the extended June timestamp was rejected. Basic `20250601T120000Z` and week-date `2025-W23-7T12:00:00Z` revisions were accepted, both alone and against an older record. Python versions differ in what their ISO parsers accept.

Use one explicit, version-independent parser returning a tagged date/time or version. Reject unsupported or ambiguous labels, including ambiguous eight-digit bare dates, or require explicit version tags. Use the same classification for snapshot enforcement and ordering. Check every supplied label before quality selection, including missing, singleton, losing and tied rows. Reject duplicate JSON field names. Test equality at the cutoff, a one-second excess, offset conversion and both timestamp forms on the actual production interpreter.

### P1-08 · Terminal journal and result publication

I reproduced the [post-replacement cleanup failure](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L256) using the repository's artificial staging fixture and a simulated terminal lock-removal error. One score was recorded. The journal replayed as completed with a digest. Both result files were absent.

Guard both cleanup operations. On any exception around [completion](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L621), replay the durable journal before permitting cleanup. If completed, preserve and verify the exact read-only result bytes and allow publication only. If the journal is unreadable or ambiguous, preserve the bytes and stop for independent recovery. Never convert a completed result to a failed attempt. Distinguish stale-lock cleanup from a new scoring grant. Exercise pending cleanup, lock cleanup, ambiguous replay, failed publication and interrupted directory synchronization. Assert one score total, intact digest and successful publication-only recovery.

### W-P1-10 · Nested USGS consistency

The [runner](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L428) sends [overlap accounting](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L307) only station IDs and validity masks. I supplied the same physical station, date, revision, approved quality and snapshot with 10, 1,000 and 0 ft³/s across the three panels. The normalized results were 0.283168, 28.316847 and 0 m³/s. Reconciliation reported one unique gauge-date. Counting a key once does not establish that its underlying measurement is consistent.

Prefer one custodian extraction for the canonical USGS union, with deterministic panel projections. Bind the selected revision, original flags, missingness and clean-mask identity per gauge-date. Before the scoring marker, require equality of shared canonical values, QC, status and dates, including valid versus absent disagreements. Test transitive aliases, preserved leading zeros, alternate unit spellings, disagreements and exact duplicates. There is no evidence here of a discrepancy in real observations.

### W-P2-01 · Qualify provenance and execution claims

The [final audit](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/02_codex_audit_final.md) describes HEAD `8a97776e` with ten untracked files. The qualification receipt names `9ab0e3a8`. The pushed evidence is consistent with the inspected code, but that audit does not itself attest a clean checkout of the later commit. Bind the final independent audit and Linux rerun to the exact revised SHA and a complete changed-file manifest. Identify 3,780 ledger rows, 174 escalations and 90,720 queries as synthetic rehearsal results. The 18-member redaction check was also a fixture. The CONUS timing and RSS measure selected component operations. They do not size the end-to-end freeze or scoring job.

## 5. Conditional clearance and analytical safeguards

**LamaH-CE.** I regenerated the [static report](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json) and obtained exact parsed agreement. The historical audit streamed post-cutoff bytes for calendar metadata. Discharge, QC and missingness were not decoded beyond the cutoff in the reviewed reader paths. The dated-gap ledger contains 230/230 negative payload-parse markers. Those markers describe code behavior, without constituting independent access logs. Limit the claim to the reviewed paths.

Use only the registered 874-gauge as-published roster, contracted NEXTDOWNID graph and 2011–14 training window. Keep 2015 validation closed. At staging, the custodian must verify original DEV meta `49843743…` and train `1413d634…` against Batch 005, remove only the prohibited metadata keys, verify each preserved member including shape and dtype and the canonical remaining metadata, and bind the source, staged bytes and projection receipt to the external grant. The independent side must compare the projection to the original commitments. The [staged-side verifier](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L202) alone checks the staged projection against the receipt. Prohibit retrospective impact variables in selection, model inputs, tuning, stratification and inference. Use as-published and strict QC masks on the same frozen predictions. If proof fails, log `excluded_unresolved_exposure` and omit this panel from both roles before freezing. Never substitute a cohort or alter primary votes.

**Scaling.** Preserve first raw crossing, zero-budget separation and explicit right censoring, the two services, both fixed nulls and joint = event + hit-weighted budget loss. Require two scored rotations per cell and retain the 366-day site and 90% held-support thresholds. Keep US and France weighted equally even with different scored counts. The 1,000 paired calendar-block replicates and geographic deletions assess sensitivity within these parent networks. They cannot establish generalization to a population of independent networks.

**G3.** The five-panel design gives 5 × 3 rotations × 7 policies × 36 actions = 3,780, then 90,720 repeated queries over 24 complete blocks. Without LamaH these totals become 3,024 and 72,576. Freeze all effective budgets and abstentions including escalation. In each primary rotation-zero panel compare the entire action vector against both required controls. Identical actions imply zero possible success advantage whenever defined. Equal counts alone prove nothing about budget equality. Preserve any structural negative without retuning. Keep risk feasibility, omitted-origin stability and +0.02 success gains separate from scaling and topology. Report the 11-day residual and 731-day shift separately.

## 6. Round 16 authorization boundary

**No action on the current production revision.** The exact closure below is sufficient for a DEV-only Tier 2A freeze without another protocol-only Tier-W round.

1. Amend the spec, preregistration, executable decisions, output labels, tests and digest pins prospectively. Archive the original failed geometry evidence and this ruling. Resolve P0-01, P1-03, P1-08, W-P1-09 and W-P1-10. Preserve historical baselines and `access = "sealed"`.
2. Verify the external HUC-2 supplement for all 7,780 CONUS gauges against already authorized DEV provenance. Require the committed crosswalk hash, valid 01–18 codes, alias-aware bijection and roster order. The geometry receipt has neither HUC-2 nor HUC-8. A complete crosswalk cannot be inferred from that receipt. Resolve conditional inclusion and projection before the freeze grant.
3. On gpu2, run the revised non-root suite, new counterexamples, complete synthetic workflow and R1 on every included routed DEV geometry. Require 25/25 per panel, all invariants, reproducibility and no validation or locked-window reads. Demonstrate resource headroom for the full dense covariance, lag, G3 and archive sequence with representative synthetic dimensions before setting grant expiry.
4. Obtain an independent Tier-L report at the same immutable code SHA with zero open P0 **and** P1 findings, including evidence for every closure. A bare `PASS_NO_P0` is insufficient. Resolve the provenance qualification in the receipt ledger.
5. Only then issue a role-specific external **freeze-only** grant with evaluation authority absent. On gpu2 use the approved canonical input manifest, historical Stage 3B archive, existing DEV training and sanitized metadata only, with the verified crosswalk. Require a fresh namespace-specific journal, separate custodian, non-root isolated staging, 0444 files, 0555 directories, exclusive lock and no automatic requeue. Preserve all parent forecasts, actions, controls and binary operands in a single externally committed digest chain.
6. **Stop at the joint freeze.** Submit its independent external verification before any custodian discovery. No Tier 2 or Tier 3 listing, download, mount, observation access or scoring is authorized. A failed qualification, modified estimand, fallback null, new exposure or changed threshold returns to protocol review. Following a valid, separately authorized hydrology readout, proceed to paper handoff regardless of sign.

### Reproduction

Use the companion probe script with the pinned repository and its scientific and pytest dependencies. It uses small generated arrays and temporary fixtures, plus compact receipts. Assertions reproduce defects on the old pin. For the closure revision, invert the relevant failure expectations and retain the numerical examples as scientific regression tests.

```bash
python Round15_Hydrology_Probes.py --repo /path/to/sensing-compressibility
```

```text
VERDICT: needs_revision
P0_COUNT: 1
P1_COUNT: 4
P2_COUNT: 1
DIRECTED_MECHANISM_RULING: OPTION_M2_PREDICTIVE_ONLY
REWIRING_NULL_RULING: OPTION_R1_PER_COMPONENT_DEGREE_80PCT
LAMAH_CE_CLEARANCE: CLEARED_CONDITIONAL
TIER2_HYDROLOGY_FREEZE_ACCESS: AUTHORIZED_AFTER_P0_P1_CLOSURE
TIER2_HYDROLOGY_EVAL_ACCESS: SEALED
```

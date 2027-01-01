# Round 17 | Tier-W hydrology custody adjudication and final sign-off

**1 January 2027 · batch_017_phase2d_tier2b_hydrology_eval · phase2d_tier2_hydrology_v1**

**Accepted for reporting with a mandatory custody caveat. Code Hub is closed.** Proceed directly to `paper-writing-relay` for *Nature Communications*. The existing five-panel evaluation is the sole readout. The three joint decisions remain **Level 1 failed, directed mechanism failed, G3 failed**. The disposition closes the review of a protocol deviation. It confers no further data access, change of model, selection of a different result, or authority to rerun any stage.

The defensible description is **a prospectively frozen evaluation on historical temporal holdouts, scored once after a documented acquisition deviation**. The predictions and decisions preceded the recorded custodian access. The observations concern earlier years, some networks were familiar, and provider revisions were retrieved later. Avoid language implying a live prospective intervention, a contemporaneous real-time forecast or completely unseen networks.

## 1. Decision on the two findings

### P0-01 · Sustained factual finding, limited reporting waiver

[Round 16, section 4](https://github.com/zhengliang311/sensing-compressibility/blob/018c273b61b5e4d7ba6ab220ff3bb147ff38331e/workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/web_attachments/Round16_TierW_Ruling.md#L90-L119) allowed one acquisition and required review on failure. **Both restarts occurred without that review.** Retain the original [Tier-L FAIL](https://github.com/zhengliang311/sensing-compressibility/blob/018c273b61b5e4d7ba6ab220ff3bb147ff38331e/workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/02_codex_audit_tier2b_eval.md) and attach this disposition separately. Terms such as “single acquisition,” “zero retries throughout” and “fully compliant” would misstate the evidence.

| Task | Evidence and consequence |
|---|---|
| t51243 | The external rehash receipt reports success over 14 source files, the freeze inputs, manifest and archives. It ended at 07:53:48 UTC, 894.393984 seconds before first recorded custodian access. |
| t51244 | First access was 08:08:42.393984 UTC. Gauge 127 triggered a LamaH missing-flag stop before French or US requests. The original first-access time is carried through the grant and journal. |
| t51245 | Tier-L reports a repeated LamaH extraction, 2,273 French requests and 272 successful USGS CSV batches covering 2,720 gauges. The timestamp parser rejected a space separator. The task was cancelled. The reported absence of USGS cache files or staged scorer inputs leaves the prior provider access in scope. |
| t51246 | Final complete extraction. The same LamaH archive digest and all French URL and response digest matches are supported by Tier-L. French production timestamps were retained. The USGS parser normalized a space to T for offset-bearing times before validation. A fresh final USGS union of 7,780 gauges was retrieved in 173 batches, then projected to the three US rosters. |
| t51247 | One evaluation attempt, one score marker, one completion. First scorer access was 10:16:50.911010 UTC, score start 10:26:46.769721 and completion 11:01:12.847240. The grant window was 96 hours. No scorer retry or recovery appears. |

**Basis for acceptance.** This is an exceptional post hoc decision about the scientific use of one preserved result. The record supports a fixed design throughout, parser and provenance corrections upstream of staging, a complete final acquisition with no indicated mixing of attempts, and a single downstream score. The prior stop rule referred breaches for review. The evidence gives no indication of outcome-dependent choice among scores, substitution of gauges, changes to decision rules or retuning. The sign of the findings carries no weight in this decision.

**Residual risk.** The 2,720 repeated gauges represent 34.96% of the US union. The cumulative USGS ledger reports 445 HTTP 200 and nine HTTP 429 responses. A zero final station-failure count cannot establish a retry-free history. The final script sets `single_logical_extraction=True` unconditionally at line 1262. That field can describe the final union only. Different request boundaries and unavailable earlier row-level evidence prevent establishing equality of the repeated USGS responses. Tier-L's direct remote inspection supports the French hash matches and the repeated LamaH archive identity. Neither archive identity nor a matching response hash proves identical staging transformations.

The final revision histograms cover all 5,540,334 USGS union rows and 1,477,622 French rows. The latest labels are 2026-12-30 17:54:12.079726 UTC and 2027-01-01 05:45:26 UTC respectively, both before first access. This reduces concern about revisions during the restarts. It cannot exclude changed availability, deletions or unlabelled differences between requests. Record the retrieval cutoffs on 1 January 2027 as LamaH 08:58:08.992499 UTC, Hub’Eau 09:07:41.457223 UTC and USGS 09:49:29.672464 UTC. They are retrieval bounds. Atomic historical snapshots were not independently established.

**Scope of waiver.** This disposition applies only to the identified evaluation. Keep the first-access timestamp, Tier-L report, original ledgers, acquisition summary and both scripts with the deviation record. The acquisition summary is a separate supporting artifact outside the scorer's input digest chain. No repeated acquisition or score can restore the initial pre-access state. Any later evidence of selective replacement, outcome-guided adaptation or another scoring attempt warrants an integrity review of this result.

### P1-01 · Score-neutral representation waiver, LamaH retained

In the deployed custodian, lines 257–283 and 400–426, a blank flag is assigned a zero placeholder only on an invalid flow. The log reports **1,040 blanks, all in qcol**, matching 1,040 negative −999 sentinels. A blank flag on a valid flow would fail parsing. The [pinned normalizer](https://github.com/zhengliang311/sensing-compressibility/blob/5d82fe94de7c81acf116ad42f5f8cefedb46af5f/sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L591-L624) validates binary fields and records returned-row QC before skipping invalid flows. The placeholder therefore affects source representation. It cannot supply a flow or make a missing observation eligible under either scoring mask.

The 874 selected members map to the frozen roster. Across 731 days, 638,894 returned observations minus 1,040 missing flows leave 637,854 valid observations. Strict QC excludes 5,232 additional valid observations, leaving 632,622. There are no duplicate LamaH rows. **Zero numerical impact on the scored observations is accepted under the recorded mapping.** Preserve the original missing flag in the provenance description. Report LamaH as a conditional paired secondary analysis with no deciding vote.

### Required Methods wording

> We froze the design, forecasts and operational decisions before recorded access to historical evaluation data. The protocol allowed one custodian acquisition and required review following a failure. Two acquisition tasks stopped on parsing errors, and the custodian restarted without the required intervening review. The completed extraction repeated requests for 2,720 USGS gauges. Equivalence of the earlier and final USGS responses could not be established. One offline scoring attempt produced the preserved result. A post hoc custody review accepted this result for reporting with the deviations disclosed. No retuning or selection among alternative scores was identified.

### Required supplementary provenance wording

> The first stop involved a missing LamaH-CE quality flag and the second involved the timestamp separator in USGS CSV records. The final parser normalized the timestamp separator before validation and retained French production timestamps. The remote audit found matching archive digests for LamaH-CE and matching URLs and response digests for all 2,273 repeated Hub’Eau requests. USGS batch boundaries changed. We used the completed 7,780-gauge union for all three US panels. Among 638,894 LamaH-CE returns, 1,040 observations with discharge −999 had missing qcol. The parser stored zero as a flag placeholder only when flow was missing. These observations remained excluded under both masks. A placeholder conveys no observed quality designation.

Include the task table, cumulative request counts, separate provider cutoffs and the deviation disposition in the supplement. Use “no evidence of outcome-guided adaptation” in place of any claim to have proved the absence of human viewing. The Hub’Eau field inventory lacks a row-level unit field used by the parser. Describe L/s as the QmnJ product convention applied by the custodian.

## 2. Scientific limits for the manuscript

**Recommended central statement.** “In a frozen temporal evaluation, improved sensor-budget forecasts on several panels and lower continental physical reconstruction error coexisted with failure of the two-parent transfer test, the joint directional test and the operational reliability test.” Keep the three negative verdicts in the abstract and lead results table. Use separate figures for first-hit distributions, same-day reconstruction, and decisions over 30-day blocks.

### Level 1 · Show censoring and event loss before discussing lead time

The [registered comparison](https://github.com/zhengliang311/sensing-compressibility/blob/5d82fe94de7c81acf116ad42f5f8cefedb46af5f/docs/phase2d_tier2_hydrology_preregistration_v1.md#L51-L57) gives the two primary parents equal weight. Joint log loss (JLL) must be lower against both nulls and the Brier score must satisfy its bound. Both parents were adequate. **60 of 72** targets were scorable. Path A achieved **2.1174** JLL against **1.4594** for constant fraction and **2.9787** for size only. The +0.6580 disadvantage against constant fraction decomposes into +0.7025 event loss and −0.0446 conditional-budget contribution, using unrounded numbers. Its paired central 90% block-bootstrap interval was [+0.4362, +0.7395] with 995 usable draws of 1,000.

| Panel and role | Intervening years | Hits / scored | Path A JLL | Δ vs constant fraction | Δ vs size only | Deletions passing / usable / scheduled |
|---|---:|---:|---:|---:|---:|---:|
| CONUS, primary | 1 | 11/36 | 1.1327 | −0.2577 | −2.1981 | 18/18/18 |
| Hub’Eau, primary | 8 | 3/24 | 3.1020 | +1.5737 | +0.4754 | 0/27/35 |
| Mississippi, nested | 1 | 14/36 | 1.3683 | −0.4469 | −1.2911 | 35/36/37 |
| HUC-05, nested | 1 | 28/36 | 1.4726 | −0.8012 | −0.6402 | 3/3/4 |
| LamaH-CE, secondary | 1 | 27/36 | 1.2529 | −0.8661 | −0.7128 | 23/23/24 |

- **Use “four of four panels with one intervening calendar year met their individual point criteria.”** Mississippi and HUC-05 are nested within the 7,780-gauge US primary. They add zero unique valid gauge-days to its 5,528,420. LamaH has no primary vote. Only CONUS passed every scheduled deletion. HUC-05's 90% JLL interval versus constant fraction crosses zero [−1.0073, +0.5382]. The panels cannot identify a causal effect of lead time, climate, or attrition.
- **Separate hit prediction from budget prediction.** All 30 scorable standardized primary targets were right-censored at the grid maximum. All 14 hits were physical. A better distributional score can reflect better no-hit probabilities. Avoid general claims that an attainable minimum sensor density was recovered. Show no-hit and insufficient-support counts separately.
- **Explain where the log loss arose.** Hub’Eau had 206, 204 and 206 resolved held gauges of 228 across rotations. Rotation 1 fell below the 206 required, leaving 12 unsupported targets. The remaining 24 had 21 no-hits and three hits. Event log loss was 2.8245 and the conditional contribution 0.2776. The paired Bonne-only sensitivity had zero scorable targets. The lower equal-parent Brier score (0.3374 versus 0.3723 and 0.6741) cannot establish calibration. The French Brier score was worse than constant fraction (0.4703 versus 0.4271).
- **Label this additional diagnostic post hoc.** All six supported French standardized targets at tolerance ratio 0.50 were no-hits despite predicted no-hit probabilities of just 0.0072%–0.1867%. They contributed 45.313 of 67.787 total event-loss units (66.85%) and 92.45% of the net French JLL excess versus constant fraction. This localizes the penalty for confident errors. Keep all six in every reported primary total.

### M2 · Present both failed criteria alongside physical performance

The [preregistered M2 rule](https://github.com/zhengliang311/sensing-compressibility/blob/5d82fe94de7c81acf116ad42f5f8cefedb46af5f/docs/phase2d_tier2_hydrology_preregistration_v1.md#L61-L89) uses CONUS alone. Both topology retention and predictive advantage failed. Use the phrase **“lower physical error for same-day reconstruction under the frozen design.”** Do not infer causal propagation, one-day-ahead superiority, or a guarantee of operational availability.

| CONUS control | Physical NRMSE | Downstream improvement | Lower-error draws / 1,000 | Equal-site standardized NRMSE |
|---|---:|---:|---:|---:|
| Downstream directed | 0.2744 | Reference | — | 386.6292 |
| Symmetrized | 0.2803 | 2.11% | 993 | 395.4807 |
| Covariance only | 0.3076 | 10.79% | 1,000 | 399.1030 |
| Reversed directed | 0.3198 | 14.19% | 1,000 | 380.8031 |
| Matched rewiring mean | 0.3516 | 21.96% | 1,000 | 392.3483 |
| Common mode only | 0.7147 | 61.61% | 1,000 | 305.4460 |
| Installed physical mean | 2.7679 | 90.09% | 1,000 | 18,106.5798 |

- Show the full range. The quoted 305–399 omits the installed-physical-mean control. The paired bootstrap counts measure lower error, with no 1% margin imposed on those counts. The registered predictive rule requires ≥1% improvement against every control on one common service and ≤1% harm against each on the other. Downstream worsened standardized error by 26.58% against common mode and 1.53% against reversed. Physical service uses P2_phys, while standardized service uses P2_std and weights site errors by inverse training variance. Layout and scale both change.
- Separate the size of the standardized errors from the downstream-minus-common-mode gap. The latter was +81.1832 and remained positive under **18/18** HUC-2 deletions. Omitting HUC-12 reduced it most, to +50.2219. Omitting HUC-15 left +71.4566 and omitting HUC-18 increased it to +84.8197. These contrasts do not isolate drought, aridity or a western-basin cause. Any proposed environmental explanation belongs in Discussion as an untested hypothesis.
- CONUS spatial Q1 was 0.1040 versus 0.1611 for the 25 matched references, with empirical rank 17/26. Mississippi, HUC-05 and LamaH passed regional topology retention at **1/26 each**, the smallest possible rank. HUC-05 also reached 1/26 under the two-distance-bin sensitivity. The other routed panels had insufficient mixing for that sensitivity. The reference permits geography and strength changes. These ranks carry no general calibrated significance guarantee.
- **Zero of three regional panels passed predictive advantage.** Relative to covariance alone, physical error increased 9.51% in Mississippi and 14.07% in HUC-05 and decreased only 0.23% in LamaH. Keep regional topology, directional prediction and causation distinct. Hub’Eau had no eligible routing graph.

### G3 · Pair risk with coverage and show the structural limit separately

The [decision rule](https://github.com/zhengliang311/sensing-compressibility/blob/5d82fe94de7c81acf116ad42f5f8cefedb46af5f/docs/phase2d_tier2_hydrology_preregistration_v1.md#L103-L113) uses rotation zero in both primary parents, with 36 frozen queries repeated over 24 complete 30-day blocks. Treat the 864 query-block combinations per panel as dependent. Keep the 11-day remainder and pooled shift separate.

| Panel | Option B false-feasible / declared | Option B false-abstain / achievable | all_six_max false-feasible / declared |
|---|---:|---:|---:|
| CONUS | 348/672 (51.79%) | 5/560 (0.89%) | 347/672 (51.64%) |
| Hub’Eau | 96/168 (57.14%) | 114/223 (51.12%) | 7/48 (14.58%) |
| Mississippi | 353/648 (54.48%) | 22/500 (4.40%) | 334/624 (53.53%) |
| HUC-05 | 244/816 (29.90%) | 23/788 (2.92%) | 228/816 (27.94%) |
| LamaH-CE | 38/720 (5.28%) | 71/782 (9.08%) | 31/696 (4.45%) |

**Scope the 29.90%–57.14% range to Option B on the four US and French panels.** The primary ceiling was 5%. On Hub’Eau, all_six_max reduced false feasibility to 14.58% while false abstention rose to 180/223 (80.72%) and boundary coverage fell to 34/195 (17.44%). LamaH's all_six_max was feasible in the full-block table. Neither the blanket range nor universal infeasibility holds across methods.

The frozen Hub’Eau rotation-zero actions of Option B and calibrated LW coincided on all 36 queries, with seven declarations and 29 abstentions. That equality ruled out the required +0.02 success gain wherever defined before discovery. The observed false-feasible rates are a separate empirical result. Both required comparators were infeasible in each primary parent. Report `infeasible_comparator` and **both gains undefined**, without substituting zero or estimating a negative gain.

## 3. Verification record and limits

- [Git comparison](https://github.com/zhengliang311/sensing-compressibility/compare/5d82fe94de7c81acf116ad42f5f8cefedb46af5f...018c273b61b5e4d7ba6ab220ff3bb147ff38331e) shows only workflow changes across 45 paths. The scientific tree and historical batches 001–015 are unchanged. Correct the handoff's “zero diff through batch 016” wording. The scientific pin precedes the addition of 27 batch-016 diagnosis files, a rollover brief and 16 batch-017 files. The roadmap also changed. The prior freeze material was preserved across the Round 17 evidence additions.
- I matched the three review documents and 12 compact JSON files to the archived Git blobs. The supplied ZIP contains the full evaluation and two custodian programs. Its 16 members were hashed and the programs were inspected as text. No stage was run. I checked the recorded t51243 result against the pinned prior verifier and freeze links. I did not repeat the remote DEV rehash.
- The five journal hashes and predecessor links recompute. The two-event prefix reconstructs the original Round 16 journal byte digest. The authority, grant, attestation, input manifest and acquisition receipt agree. The verifier checks 21 ordered UTC timestamps, including the 10 named milestones. The scoring attempt was within the grant. Host identity and isolation are receipt evidence.
- The [Round 16 audit summary](https://github.com/zhengliang311/sensing-compressibility/blob/db5c3e6012959e506da8a470f439e5fd26b4d7b3/workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/results/tier2a_freeze/tier2a_freeze_audit_summary.json) matches all five roster digests, 180 target definitions, 540 corresponding Path A and two-null probability and interval summaries at archived precision, 100 matched R1 adjacency hashes and 3,780 full action records. These checks cover the fields shared between the records. They do not reconstruct unreported probability vectors.
- The compact summary rebuilt from the lossless output matched its exact canonical file digest across **50,052 scalars**, including **23,333 paired-QC scalars**. All nine evaluation-derived receipt fields matched. I checked the panel loss means, equal-parent aggregation, topology ranks, predictive margins and decision denominators from existing outputs. No forecasts, bootstrap replicates, observations or scores were regenerated.
- The ZIP omits raw provider responses, staged observations, earlier program versions, full request ledgers and scheduler logs. Assertions about earlier task behavior rely on Tier-L's remote inspection and the supplied records. The evidence does not prove the absence of unlogged human viewing or network activity. The comparison of repeated USGS responses remains unresolved and is expressly covered by this limited waiver.

### Evidence identifiers

| Item | Identifier |
|---|---|
| Execution | `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` |
| Evidence | `018c273b61b5e4d7ba6ab220ff3bb147ff38331e` |
| Prior authorization SHA-256 | `9fc72c10ed10c52aebf3142d4c85aa7a92ec417678c35c143ae38c6310067cbc` |
| Evaluation SHA-256, 16,159,947 bytes | `119815e4eaa34b5c6afd6269b632769f8e035f109c4f8d56e6fab2b047660834` |
| Journal terminal event SHA-256 | `36fdaef3e014986764d3dba5ce39b56662efb89fa102bb7d15b76dcbdc188dd3` |
| Journal file SHA-256 | `6bcaaff9b2448db25aabfd4ec1d597b5240acd46e6ec2f43be2daca1ec2a378e` |
| Acquisition ledger summary SHA-256 | `bdaaf225407ceda9b9f2f10bb6e2e694c81129e1066b477367fe59d29ae95dc8` |
| Tier-L audit SHA-256 | `313fdc91cd4156b6404af7daef5201cdb9f3d3670be867f31bea9319629feb6d` |
| Offline verifier SHA-256 | `e8021e2ff0316d71ef1fcc12cc75a4de29a0ed5d5b7c42c1ee16f125c69937af` |

Both modes below were tested with Python's standard library. The first checks against a digest of the common Round 16 fields. The second additionally reconstructs them directly from the pinned Round 16 JSON. The checks read only the named files and print JSON.

```bash
python3 Round17_Evidence_Checks.py round17_tier2b_hydrology_eval_evidence.zip
python3 Round17_Evidence_Checks.py round17_tier2b_hydrology_eval_evidence.zip --freeze tier2a_freeze_audit_summary.json
```

## 4. Final disposition

The custody caveat is a binding reporting condition. It leaves no pending computational milestone. Under the Round 14/16 stopping rule, proceed directly to writing regardless of sign. Preserve the sealed configuration, authority history, journal, evaluation and Tier-L finding. No reacquisition, rescore, tuning, replacement panel, confirmatory rescue analysis or new grant is authorized. Tier 3 Traffic remains permanently deferred and sealed for this project, including WebTRIS from 2024-04-01 and PeMS from 2026-05-11, both inclusive. This decision authorizes the writing transition only.

```text
VERDICT: needs_custody_caveat
P0_01_ADJUDICATION: WAIVED_WITH_TRANSPARENT_DISCLOSURE
P1_01_ADJUDICATION: WAIVED_ZERO_NUMERICAL_IMPACT
CODE_STAGE_COMPLETE: YES
READY_FOR_PAPER_WRITING_RELAY: YES
TIER3_TRAFFIC_STATUS: DEFERRED_AND_SEALED
```

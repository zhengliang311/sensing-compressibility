01_handoff(20261224-043117).md文档phase2c_prescale_hardening_summary.md文档05_plan_fidelity_and_integrity_audit(20261224-043117).md文档round6_prescale_dossier.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: c10395203c1eb4b34c068628214788b0803f738f | verified: https://github.com/zhengliang311/sensing-compressibility/commit/c10395203c1eb4b34c068628214788b0803f738f]

Please perform a rigorous Round 6 Tier-W Path A Release Review of our Phase 2C Stage 2 pre-scale-out hardening and remote qualification dossier (commit c1039520 on https://github.com/zhengliang311/sensing-compressibility, built on Tier-L cleared code 6eefc410).

Reply strictly in English.

We have attached:
1. 01_handoff.md — executive summary and the 3 explicit decisions requested from you;
2. phase2c_prescale_hardening_summary.md — complete machine-verified summary of all 5 remote scheduleurm tasks (t47571 mechanistic controls, t47572 80ep D4 diagnostics, t47220 RTX 3080 Ti CUDA canary parity, t47573 sparse parity & N=10,458 x T=35,136 full-horizon production-l2 qualification, t47575 read-only selective buffer-skipping HPC audit);
3. 05_plan_fidelity_and_integrity_audit.md — itemized plan-fidelity audit with all 3 disclosed compromises and 1 stage-gated deferral;
4. round6_prescale_dossier.zip — all Tier-L Codex audit reports (08, 09, 10) and key pulled JSON artifacts for independent verification.

Please evaluate whether our Path A staged-release prerequisites are sufficiently satisfied to launch Phase 2C Stage 3 (Staged 8-Family Scale-Out: Stage 3A cutoff-only raw rebuilds + pandas-3.0.2 TAMU/PeMS export + keyless L1/L2 hydrology acquisition -> Stage 3B L0-L1 fit & SHA-freeze of L2 predictions + grouped 7-variant CUDA D4 canary -> Stage 3C fresh L2 evaluation + Option A D4 sweep), keeping NOAA GHCNh E1 and all locked confirmation windows strictly sealed until Phase 2D. Please provide an explicit machine-parseable VERDICT line (VERDICT: milestone_passed | targeted_fixes_recommended | major_rethink_required), numbered P0/P1/P2 items if any, and direct recommendations on Questions 1-3 in 01_handoff.md (including D4 7-variant vs 6-variant Option A lineup and whether to keep [0, 5, 10, 20, 40] or add b=1,2 for USGS).

# Round 6 Tier-W — Phase 2C Path A Release Review

**Decision — Approve bounded Stage 3A materialization and engineering qualification. Require targeted corrections before the definitive Stage 3B scaling fit and Stage 3C evaluation.**

The Round 6 work substantially addresses the previous review. I accept the completed mechanistic experiments, the signed-readout diagnostic and the full-horizon synthetic engineering qualification.

However, my independent examination uncovered three consequential problems that the Tier-L clearance did not resolve.

1. The discrete hazard model can produce severely misleading extrapolations even when every training network has exactly the same observed sufficient sensor count.
2. The transfer-isolation implementation rejects legitimate nested scaling experiments, while its optional relaxation permits overlapping evaluation labels in some representations.
3. The spectral implementation can produce materially different scientific conclusions from identical Laplacians when the bandwidth cuts through repeated eigenvalues.

All three are repairable without repeating the completed remote qualification campaign.

### Review deliverables

- Round6_PathA_Review.md — Full technical assessment, numbered findings and release conditions.
- Round6_PathA_Probes.py — Reproducible receipt checks and synthetic counterexamples against the pinned revision.

---

## 1. Independent forensic verification

I reviewed the four attachments, [commit c1039520](https://github.com/zhengliang311/sensing-compressibility/commit/c10395203c1eb4b34c068628214788b0803f738f), the [complete batch_006 results](https://github.com/zhengliang311/sensing-compressibility/tree/c10395203c1eb4b34c068628214788b0803f738f/workflow/03_diagnosis/batch_006_phase2c_prescale_hardening), and the corresponding implementation.

| Independent check | Result |
| --- | --- |
| Supplied Markdown documents matching GitHub | 3/3 |
| Python changes between 6eefc410 and reviewed HEAD | 0 |
| Round 6 targeted pytest | **98/98 passed** |
| Broader offline pytest | **262 passed, 17 deselected** |
| SHA-256 receipt matches | **15/15** |
| Verified artifact bytes | 1,658,639 |
| Finite numeric values | 46,306 |
| Dense/CSR Q3 decision matches | **288/288** |
| D4 diagnostic RMSEs reconstructed from SSE | **27/27** |
| Signed-readout paired seed wins over D4_full | **9/9** |

The broader test count differs from the reported 270 because I excluded additional tests that require materialized historical split archives.

I did not access raw observations, execute remote jobs, inspect protected windows or independently reconstruct remote access logs. The new counterexamples use synthetic inputs exclusively.

# Q1. Path A release decision

## 2. Scientific findings worth preserving

### 2.1 The signed D4 readout is a significant positive result

I reproduce the claimed improvements, including every individual paired seed contrast.

| Panel | D4_full | Signed readout | Improvement | Mean negative weight mass |
| --- | --- | --- | --- | --- |
| FeederBW P | 5.7878 | 5.6650 | 2.12% | 0.710 |
| FeederBW rectified P | 5.6936 | 5.5061 | 3.29% | 0.438 |
| LamaH published | 5.1015 | 4.5734 | 10.35% | 0.345 |

The maximum absolute row-sum error remains below $3.58\times10^{-7}$. The signed mechanism is demonstrably active.

The most interesting scientific implication is that the improvement is **larger on rectified power and nonnegative discharge than on signed electrical power**.

This substantially weakens the original bidirectional-export explanation. It supports a more general hypothesis that relaxing convex spatial mixing improves reconstruction when the conditional relationship requires subtractive combinations of retained signals.

I would elevate this hypothesis within the Phase 2C scientific narrative.

Two qualifications remain.

- Three optimization seeds establish numerical consistency within a split. They provide limited evidence of network-level generalization.
- A signed readout with substantial negative coefficient mass may amplify correlated measurement errors. Include retained-sensor noise, missingness and clustered outage sensitivities.

The matched topology-mask result is also informative. The 61.1% improvement over cardinality-matched random support establishes substantial predictive value in the selected neighborhoods. Report constrained-only performance separately from the 20/88 LamaH fallback sentinels.

### 2.2 Directed river mechanism now has substantially stronger evidence

The crossed factorial experiment directly answers my Round 5 concern.

I additionally calculated the decoder contribution under both possible orders of changing placement and decoding.

| Panel | Decoder changed first | Decoder changed last | Order-averaged contribution |
| --- | --- | --- | --- |
| USGS | 93.33% | 67.25% | **80.29%** |
| LamaH published | 99.84% | 84.67% | **92.25%** |
| LamaH strict | 100.95% | 86.35% | **93.65%** |

The order-averaged contribution divides the interaction symmetrically between placement and decoding.

**Decoder dominance survives this stricter analysis.** The 100.95% figure is mathematically legitimate because the placement contribution can oppose the decoder improvement along one path.

Retain graph-free Ledoit–Wolf as a mandatory comparator. Its USGS result of 62.229 remains better than forward-directed placement and decoding at 66.422.

The defensible conclusion is that **orientation matters considerably when a graph prior is imposed, while the usefulness of imposing that prior itself varies across networks**.

### 2.3 Variance weighting and Q3

The variance permutation findings are strong. Preserving $C_\sigma$ while disrupting the relationship between site variance and predictive covariance materially damages hydrological reconstruction.

This establishes variance–predictability alignment as a credible mechanism. It also demonstrates why the scalar $C_\sigma$ alone cannot determine the optimal placement objective.

For Q3, I obtain the following aggregate development counts.

| Predictor | False-feasible / declarations | False-abstentions / achievable |
| --- | --- | --- |
| Mask-averaged mismatched risk | 0/116 | 15/131 |
| Historical D1 replay | 0/119 | 12/131 |

Option B retains its research-priority designation. Nevertheless, the primary predictor makes **zero boundary declarations out of five queries on each FeederBW panel**.

The recency equivalence and USGS single-block fragility remain fully relevant. Preserve the latest-three and all-six controls. Require boundary coverage alongside false-feasibility performance before claiming operational reliability.

---

## 3. Remaining P0/P1/P2 findings

### P0 — No new demonstrated integrity breach

I found no evidence invalidating the completed Stage 2 experiments or demonstrating access to locked confirmation measurements.

The current evidence is sufficient to preserve the development results.

### P1-01 — The discrete hazard model fails a fundamental scaling recovery test

**This is the most important remaining scientific blocker.**

The [scaling implementation](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/scaling_protocol.py) estimates a separate intercept for each ordinal position in the budget grid.

However, combining absolute anchors and fractional budgets changes the meaning of an ordinal position across network sizes.

I constructed eight synthetic training networks with candidate counts of 60, 100, 120, 172, 250, 320, 555 and 786. Every network first achieves its target at **exactly 20 sensors**, and every grid contains 20.

The prediction target has 9,000 candidates.

| Model configuration | Predicted probability of first positive budget | Predicted probability of 20 sensors |
| --- | --- | --- |
| Current mixed-grid hazard | 84.61% at 5 | **2.35%** |
| Mixed grid with added 1 and 2 | 71.20% at 1 | **0.67%** |
| Common absolute-anchor hazard | 3.98% at 5 | 88.53% |
| Current constant-count AFT null | — | **99.65%** |

This counterexample is particularly concerning because the true sufficient budget is directly observed in every training network.

The reported synthetic slope improvement from 0.8691 to 0.0202 correctly validates an improvement in measured counts. It does not establish that the fitted hazard model recovers the underlying law.

**Required correction before Stage 3B fitting:**

- **Preferred approach:** use a regularized hazard depending on actual sensor count and interval width, with historical network descriptors as incremental predictors.
- **Alternative:** use a globally consistent absolute-count ladder for the primary discrete hazard and retain fractional budgets as a separate operational sensitivity.

Require recovery tests for constant-count, constant-fraction and sublinear synthetic laws across heterogeneous grids.

Also explicitly record the number of training observations at risk at each hazard step. Currently, completely unsupported steps can receive a zero penalized intercept and thereby imply a 50% conditional hazard at average covariates.

### P1-02 — Nested extrapolation and disjoint transfer require separate implementations

I reproduced two contradictory behaviors in the [exposure ledger](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/exposure_ledger.py).

| Synthetic test | Current behavior |
| --- | --- |
| Same parent, different station IDs and disjoint evaluation years | Rejected |
| Nested exception enabled, identical station lists and evaluation years in network summaries | Accepted |
| Unregistered window under strict confirmation | Accepted |
| Conditional LamaH window under strict confirmation without additional embargo metadata | Accepted |

The first behavior prevents legitimate L0/L1 → L2 extrapolation. The second creates a leakage risk if the exception is simply enabled.

Implement two explicit validation modes.

1. **Within-parent scale extrapolation** permits documented nested infrastructure while enforcing disjoint evaluation labels at physical-station × variable × time resolution.
2. **Independent transfer** enforces disjoint parent, provider or domain partitions according to the specified test.

Require positive stage-specific eligibility authorization before accessing protected data.

The current evaluate_scaling_protocol also constructs held-out outcomes before fitting. A prospective deployment requires separate prediction-export and scoring-only entry points. Freeze the complete predictive distributions before making L2 responses available.

### P1-03 — Standardized scaling outcomes and budget semantics remain incomplete

The implementation now handles genuinely standardized CV. That is a meaningful correction.

However, the [canonical curve exporter](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/phase2c_controls.py) still exports physical RMSE for every canonical placement, including P2_std.

Before Stage 3B, export both physical and equal-site standardized service curves with dimensionally consistent training baselines.

Two smaller executable inconsistencies also require repair.

- floor_hit currently refers to the first input position. With zero included, it reports zero floor hits across all 45 cases despite 16 first-positive successes. Use positive_hit_index == 0.
- Absolute anchors can exceed the declared 70% candidate ceiling. For 50 candidates the existing grid includes 40 sensors despite a fractional maximum of 35.

Finally, explicitly freeze the primary model features. The default Path B AFT specification with only log_n duplicates the size-only null comparator.

### P1-04 — Spectral parity is incomplete for repeated eigenvalues

The reported CSR parity results are correct within their tested configurations.

However, [the spectral solver](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/representation.py) permits a partial solve only when $3k<N$. With the initial $k=512$, the three parity networks of 200, 600 and 1,000 sites cannot exercise the main partial-solver path.

I independently tested four disconnected 400-node cycles, producing a four-dimensional zero-eigenvalue space.

| Quantity | Dense solver | Partial solver |
| --- | --- | --- |
| Laplacian | Identical | Identical |
| Training $K_{95}$ | 4 | 2 |
| Validation retention | **1.0000** | **0.1064** |
| Retention with complete tied eigenspace | 1.0000 | 1.0000 |

Specific numerical values can vary across BLAS implementations. The underlying mathematical ambiguity is reproducible independently of the solver.

This is a synthetic scientific-validity counterexample, with no demonstrated corruption of the published real-panel results.

**Required fix:** detect eigenvalue multiplicities at the bandwidth boundary and include complete tied eigenspaces, or implement an invariant fractional-projector convention. Add disconnected and near-degenerate tests above $N=1,536$.

### P1-05 — Production resource closure must extend to the scientific runner

The synthetic production qualification is a genuine engineering success.

| Measurement | Verified result |
| --- | --- |
| Network size | 10,458 |
| Training horizon | 35,136 |
| Peak RSS | 8.84 GiB |
| Wall time | 34.25 min |
| Schur steps | 7,321 |
| Restart scoring | Exact |

Nevertheless, the [benchmark implementation](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/scripts/v2/benchmark_phase2c_d4_and_l2.py) uses 32 synthetic validation rows, a single covariance specification and one physical placement order.

Several production CV and final-fit paths still default to dense graph construction.

The 664-second placement measurement illustrates the potential multiplier. Three rotations with five actual objectives and ten permutations of four positive objectives would require 135 similarly sized orders, corresponding to approximately **24.9 serial hours** at the measured per-order rate, before other computations.

This is an illustrative projection, not a measured campaign runtime.

Before Stage 3C, require an L1 rehearsal using the actual scientific runner, backend, complete validation horizon, missingness patterns, intended control matrix and concurrency.

### P2 — Reporting and interpretation

1. **P2-01:** Report both decoder-first and order-averaged factorial contributions.
2. **P2-02:** Distinguish activity-regime evidence from the demonstrated latest-three equivalence.
3. **P2-03:** Restrict the post_cutoff_values_read=False wording to protected measurement payloads. The permitted PeMS invariance experiment deliberately processed 1,400 developmental validation rows after its training cutoff.
4. **P2-04:** Document convergence qualification separately from absence of epoch-cap hits. One temporal D4 fit reached epoch 79 of 80.

---

# Q2. Recommended Stage 3 execution sequence

## Stage 3A — GO for bounded materialization

I endorse the proposed sequencing with the following requirements.

### F1–F4 and F5–F6

- Rebuild cutoff-qualified splits and resolve the seven outstanding registries.
- Extend future-row invariance beyond eligibility and training means to masks, graph construction, scaling and training artifacts.
- Enforce separate TAMU load and voltage ladders. The existing harmonization check can accept mixed MW and pu under the same ladder when a Boolean split flag is set.
- Confirm physical WebTRIS volumes because legacy metadata records log1p(total_volume).
- Separate physical identity from geographic dependence. The generic transitive proximity rule collapses 735 WebTRIS L0 stations into 18 components and SimBench L1/L2 into one component each.

### EPA eligibility ruling

The HPC evidence makes the Round 5 concern more concrete.

Of 460 historical EPA L2 IDs, 402 overlap Round 2. Of the remaining 58, another 44 already occur in the nested L1 cohort.

$$
460-402-(152-108)=14.
$$

Only **14 historical L2 IDs lie outside both sets**, before resolving historical exposure dates. This does not establish that those 14 are fresh evaluation labels.

Keep EPA 2022 DEV_EXPOSED. Preserve 2023–2024 as sealed, subject to completed historical eligibility verification.

An eight-family development evaluation remains appropriate. The prospective category must contain only demonstrably eligible families and outcomes.

### F7–F8 hydrology acquisition

Approve cutoff-bounded, keyless acquisition through 2022 for USGS and through 2015 for European development data.

One important harmonization hazard is that Hub’Eau documents discharge in L/s, whereas England's Environment Agency documents daily flow in m³/s. Confirm each endpoint's units and apply explicit conversions before pooling. [data.gouv.fr](https://www.data.gouv.fr/dataservices/hubeau-hydrometrie?utm_source=chatgpt.com)

Preserve date filters across pagination, daily-mean conventions, quality flags, gauge identities and catchment relationships.

## Stage 3B — Conditional GO

Engineering rehearsals and the grouped CUDA canary may proceed independently on authorized development inputs.

The definitive scaling fit must wait for P1-01 through P1-04.

Freeze the following before L2 scoring:

- Complete L0/L1 training membership and L2 evaluation eligibility.
- Model specifications, predictors, regularization and fallback behavior.
- Physical and standardized outcomes.
- All three null comparators and an architecture-matched size-only hazard comparator.
- L2 predictive distributions, including no-hit probability.
- Prediction, manifest and scoring-code SHA-256 digests.

## Stage 3C — HOLD until verified freeze

Require successful real L1 resource rehearsal, the immutable predictions, the eligible L2 outcome inventory and the grouped CUDA qualification.

Keep NOAA GHCNh E1 entirely unacquired until Phase 2D.

---

# Q3. Final architectural decisions

## 3.1 D4 lineup — Retain seven variants

**Promote D4_signed_readout as the primary nonlinear challenger and retain the original six variants.**

| Variant | Scientific function |
| --- | --- |
| D4_full | Softmax reference |
| D4_graph_free | Graph-bias removal |
| D4_shuffled_graph | Graph-information falsification |
| D4_temporal_only | Unconstrained spatial readout |
| D4_spatial_only_no_history | Temporal-history removal |
| D4_topology_constrained | Hard topology-support restriction |
| **D4_signed_readout** | Signed unit-sum spatial mixing |

**Budget:** 252 fits per rotation, 756 across three rotations.

Keep D4_matched_random_mask as a separately budgeted diagnostic.

The [D4 implementation](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/transformer_d4.py) currently defines six models in D4_ALL_NAMES and eight in D4_EXTENDED_NAMES. Create an explicit seven-variant manifest to prevent accidental changes in execution.

If hardware constraints require 216 fits, D4_shuffled_graph is the first variant I would remove through a prospective amendment.

## 3.2 USGS budget grid — Add 1 and 2 globally

My recommended grid is:

$$
\mathcal B(C)=
\{0,1,2,5,10,20,40\}
\cup
\{\lfloor fC\rfloor:
f\in\{.05,.10,.20,.30,.50,.70\}\},
$$

with duplicate removal and the declared operational ceiling enforced.

Apply this globally across networks. Keep $b=3$ as an optional predeclared sensitivity.

The current 16 first-positive successes comprise nine USGS observations, six paired LamaH observations and one FeederBW-P observation. The residual floor problem therefore extends beyond USGS.

Keep zero as a separate climatology action.

A successful $b=5$ is an exact first hit on the tested discrete grid. Left-censoring applies to the latent continuous AFT interpretation. A successful $b=1$ after a failed zero action resolves the true integer minimum.

Most importantly, **repair the hazard model before treating additional anchors as a scaling-law correction.**

---

# Final release ruling

| Stage | Decision |
| --- | --- |
| Completed Round 6 qualification | **ACCEPT** |
| Stage 3A cutoff-only materialization | **GO** |
| Stage 3B bounded engineering and CUDA canaries | **GO** |
| Stage 3B definitive scaling-law fit | **HOLD pending targeted fixes** |
| Stage 3C fresh L2 evaluation and D4 sweep | **HOLD pending verified release conditions** |
| Phase 2D confirmation and NOAA GHCNh E1 | **STRICTLY SEALED** |

The most promising scientific direction is now the combination of objective-dependent compressibility, decoder-mediated physical structure, signed spatial reconstruction and prospective sensor-budget prediction.

The remaining problems are concentrated in the executable extrapolation and validation architecture. I recommend a narrow Round 6.1 corrective cycle alongside Stage 3A, preserving all existing qualification evidence.

There is no justification for a major architectural rethink or a wholesale repetition of Phase 2C Stage 2.

VERDICT: targeted_fixes_recommended

Round6_PathA_Review.mdRound6_PathA_Probes.py

ChatGPT 可能会出错。请核查重要信息。

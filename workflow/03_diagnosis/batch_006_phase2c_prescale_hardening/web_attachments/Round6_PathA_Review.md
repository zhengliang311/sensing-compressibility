# Round 6 Tier-W release review
## Phase 2C Stage 2 and staged admission to Stage 3

**Ruling — Accept the completed Stage 2 development evidence. Release the bounded Stage 3A workstream. Require targeted fixes before the scientific scale fit and L2 release.** Preserve the five qualification jobs. No repeat of the entire batch is warranted.

[Reviewed commit c1039520](https://github.com/zhengliang311/sensing-compressibility/commit/c10395203c1eb4b34c068628214788b0803f738f) · [Batch 006](https://github.com/zhengliang311/sensing-compressibility/tree/c10395203c1eb4b34c068628214788b0803f738f/workflow/03_diagnosis/batch_006_phase2c_prescale_hardening) · [Roadmap](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/workflow/ROADMAP.md)

### Evidence and scope

The three submitted Markdown files match the pinned GitHub files. The ZIP contains a subset of the JSON evidence. I retrieved all five mechanistic files and the two progress records from the pinned revision. The ZIP manifest and repository manifest agree after newline normalization. No Python changes appear in the comparison from 6eefc410 to c1039520.

Independent replay verified 15 SHA-256 digests, 1,658,639 bytes, 46,306 finite numbers, 144 selected-weight plus 144 equal-weight dense/CSR decision matches, the 27 CPU fit errors from SSE and counts, and the legacy CUDA versus CPU mean comparisons. My offline run passed 262 tests including the 98 Round 6 cases. I excluded 17 tests by name to keep the review independent of split archives. The reported 270-case command uses a different selector and includes prior split-dependent cases. This distinction is about reproducibility scope. It is not evidence of a failed test.

I inspected Tier-L reports 08–10. The current summary appropriately narrows D4 qualification and corrects the residual rounding and naming issues. The remote logs, station registries, raw observations and independent access traces were outside this review. Recency and paired-decision aggregates are recorded statistics. Their individual query inputs are absent. No protected observations were requested, and no jobs were submitted.

## Q1. Release decision

| Workstream | Decision | Exit evidence |
|---|---|---|
| 3A, cutoff-only reconstruction and inventory | GO within the limits below | Immutable training manifests, auditable eligibility, alias and evaluation-label ledger, quantity-specific ladders |
| 3B, synthetic tests, resource rehearsal and grouped CUDA canary | GO independently on permitted inputs | Passing probes and measured resource matrix. Do not use L2 responses to choose controls |
| 3B, final L0–L1 fit and L2 prediction freeze | HOLD | Close P1-01 through P1-04 and pass a blinded end-to-end prediction rehearsal |
| 3C, L2 evaluation | HOLD | Verified freeze, eligible outcome partitions and P1-05 compute qualification |
| 3C, D4 sweep | HOLD pending its own canary | Correct grouped cohort, exact seven-model manifest, declared budgets, CPU/GPU agreement and resource ceiling |
| Phase 2D | SEALED | Separate prospective release remains necessary |

These are scientific recommendations for the staged gate. They initiate no execution.

## Q2. Execution sequence and numbered findings

**P0 — None demonstrated in the reviewed Stage 2 evidence.** No new evidence of scoring or inspecting locked measurements was found. A producer-assigned flag is weaker evidence than a separate file-access trace. Old EPA validation results remain development-exposed even after re-export.

### P1-01. Complete the exposure and quantity contract during 3A

Begin with a source, purpose, variable, permitted date range and destination manifest. Keep training access, developmental validation custody, and confirmation custody separate. Reserve L2 evaluation keys before L0/L1 selection or scoring. Do not make a future-dependent completeness field, graph attribute, station list or imputation available to the model builder.

- **F1–F4.** Rebuild PeMS, WebTRIS, EPA and EEA from cutoff-qualified source material. Use the pandas 3.0.2 environment for selective metadata export of the six incompatible registries. Resolve the seventh from raw static metadata or quarantine it. Do not deserialize a full mixed-window cache as a compatibility workaround. WebTRIS legacy metadata records log1p volume. Validate interval units and score restored physical volumes.
- **F3 EPA.** The 460-site historical L2 registry overlaps Round 2 in 402 IDs. L1 is entirely nested, with 152 IDs of which 108 overlap Round 2. Consequently only 460 − 402 − (152 − 108) = **14 historical L2 IDs outside both sets** remain before other exposure checks. This bounds candidate IDs under a site-disjoint interpretation. It cannot certify 14 unseen evaluation labels. Use 2022 as DEV_EXPOSED. Keep 2023–24 sealed and verify historical eligibility separately. Report an eight-family development table and a separately enumerated eligible prospective subset. Do not advertise eight fresh L2 tests.
- **F5 and F6.** A Boolean harmonization flag permits MW and pu under the same ladder ID in the current guard. Require distinct validated physical quantities and ladder IDs. Supply a like-for-like voltage L0 or report an incomplete ladder. Verify bus crosswalks and topology versions before interpreting local integer ID overlaps. Keep operational FeederBW separate from SimBench.
- **F7 and F8.** Restrict USGS to dates through 2022 and the European development sources through 2015. Preserve date filters on pagination. Request daily mean discharge, retain quality flags, audit complete returned calendars and verify variable, units and day convention. [Hub’Eau](https://www.data.gouv.fr/dataservices/hubeau-hydrometrie) documents L/s while the [Environment Agency](https://environment.data.gov.uk/hydrology/doc/reference) documents daily mean flow in m³/s. Check the exact endpoint schema and convert L/s to m³/s before pooling. Avoid unrestricted history downloads. Predeclare a rematerialization exclusion if a provider cannot enforce the cutoff.

The generic proximity rule yields 18 WebTRIS L0 components from 735 sites and a single component for each of SimBench L1 and L2. Transitive geographic proximity is useful for dependence stress tests. It does not establish physical identity. Use source-qualified canonical identifiers and separate alias, spatial-block and parent memberships. For rivers, reconcile provider aliases through reach, coordinates, area, variable and observation calendar. Preserve unresolved cases.

[The exposure code](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/exposure_ledger.py) accepts an unregistered window and a conditional window under strict confirmation when no other flag blocks them. Add a positive stage-specific eligibility check before data access. Keep unknown status in quarantine. The PeMS perturbation covers eligibility, means and training-row count. Extend it to masks, times, training values, scalers, graph, CV splits, placement and predictions using synthetic future rows or existing development observations.

### P1-02. Separate nested extrapolation from disjoint transfer

The [scaling evaluator](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/scaling_protocol.py) invokes disjoint transfer checks on the L0/L1 → L2 split. My synthetic test with truthful shared parent, different stations and different dates failed. Enabling the nested flag alone accepted two summary rows carrying identical station lists, variable and year.

Implement two explicit modes.

1. Within-parent extrapolation permits known common infrastructure. Expand membership and evaluation manifests down to physical alias × variable × time. Reserve scored targets from previous selection and evaluation. Record any common contemporaneous inputs. If these were used to develop earlier models, restrict the claim to incremental target generalization. Test disjoint time blocks separately where possible.
2. Transfer excludes held-out parent, provider or domain as specified, with no shared evaluation labels or unresolved alias components. Freeze component assignments globally. Keep every L2-derived thinning, including its responses, outside the scale fit.

The existing evaluator constructs all outcomes before fitting, including test outcomes for classification of zero successes. Its retrospective score is useful. Prospective use needs two entry points. The first can read L0/L1 development outcomes and approved L2 training descriptors only. Export all predictions, including per-grid probabilities, no-hit mass, zero-action policy, parent folds, transforms, nulls, features, thresholds and code/input digests. The second verifies the freeze and scores new outcomes without fitting. Verify that changing hidden labels cannot alter any freeze byte. Predict every eligible row before excluding observed zero-budget successes from positive-count scoring.

### P1-03. Fix the hazard estimand before the scale fit

The discrete hazard has a separate intercept for each ordinal position. Its probabilities depend on grid length, index and predictors. It does not use the numerical tested counts or their spacing in the hazard. Adding fractional budgets can move an absolute anchor to a different position for reasons unrelated to service.

I generated eight training networks with 60, 100, 120, 172, 250, 320, 555 and 786 candidates. All first succeed at exactly 20, an observed anchor on every grid. The test network has 9,000 candidates. No test label was supplied to prediction.

| Default predictor and grid | P(first positive) | P(20) | Constant-count null P(20) |
|---|---:|---:|---:|
| Hazard, current mixed grid | 0.8461 | 0.0235 | 0.9965 |
| Hazard, mixed grid plus 1 and 2 | 0.7120 | 0.0067 | 0.9966 |
| Hazard, original common absolute anchors only | 0.0398 | 0.8853 | 0.9973 |

This is a synthetic falsification of automatic grid invariance. The underlying slope diagnostic in the dossier concerns measured counts. It does not establish recovery by the fitted forecast model. Also, a step with no remaining training observations can receive a zero penalized intercept, giving 0.5 conditional hazard at mean covariates without empirical support. Count the at-risk records per step and predeclare a supported continuation rule.

**Preferred implementation.** Keep the mixed operational grid and fit a parsimonious regularized first-hit model using actual log count, preceding count or interval width and historical predictors. Avoid algebraically redundant size, count and fraction terms. Test it against an identical hazard with size alone, alongside the three AFT comparators. Retain the ordinal version as a sensitivity.

**Alternative.** Fit the ordinal hazard on common absolute anchors extending geometrically through L2. Treat capacity truncation explicitly and retain the fractional grid as a separate operational analysis. A fixed count and fixed fraction should both be recoverable on heterogeneous grids. Require out-of-sample calibration and an explicit inconclusive category for inadequate support. Use the continuous censored AFT as a structural sensitivity. Default AFT with log size only and no group effects duplicates the size-only null.

### P1-04. Lock the service endpoint and spectral definition

The [diagnostic exporter](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/phase2c_controls.py) uses physical RMSE and a physical training scale in every canonical curve. The label P2_std describes the design objective. It cannot substitute for the equal-site standardized service metric. Record both service curves at every canonical budget, including zero. Compute dimensionally matched training baselines with frozen sentinel masks. Define how unsupported targets are counted. Stratify by objective and threshold or fit a prespecified joint model with threshold effects. Never give the 45 correlated observations the interpretation of 45 parents.

The [spectral implementation](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/representation.py) allows a partial solve when 3k < N and k ≤ 1,024. The small parity sizes all start at k = 512 and cannot test this branch at their main bandwidth. The 10,458-site worker attempts partial solves but resolves its final bandwidth densely.

**Reproduced synthetic counterexample.** Four disconnected 400-node cycles have a four-dimensional nullspace. Use opposite signed component amplitudes for training and common-mode amplitudes for validation. For bitwise identical normalized Laplacians, full and partial solvers returned K95 = 4 and 2. The corresponding validation retentions were 1.000 and 0.106428. Retaining the entire tied nullspace gave 1.000 under both solvers. Specific values can vary with numerical libraries. The companion script, Round6_PathA_Probes.py, includes a solver-independent change of basis demonstrating the ambiguity.

Record neighboring eigenvalues, residuals and multiplicities. Grow the basis across boundary ties under a frozen tolerance. Use a complete block or a fractional boundary projector for common-effective-rank comparisons. Compare projector energy and K95 on disconnected and near-tied graphs above N = 1,536. This affects spectral claims. I found no demonstrated error in the archived real placement scores or in covariance effective rank from this probe.

### P1-05. Rehearse the actual dispatch before 3C

[The 10,458-site worker](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/scripts/v2/benchmark_phase2c_d4_and_l2.py) completes a meaningful full-training-horizon test. It fits 35,136 synthetic training rows, validates 32 rows, computes one fixed precision-fused physical order and re-scores saved state in a new process. It records 8.84 GiB, 34.25 minutes and 7,321 steps. Exact restart concerns scoring. This budget uses legacy ceiling of total N.

The normal CV and final diagnostic fit still use dense paths in several places. Pass the backend selection through CV, final representation, MI, Q3 and controls. Record the realized backend and compare small-case decisions end to end. Run a full-horizon, representative L1 rehearsal with all intended rotations, actual missingness patterns, concurrency, serialization and the largest planned retained budget. Meter wall time, peak memory, disk, thread use and restart behavior. Stop on unexplained loss or a resource limit violation. Retain the declared upper size of 10,458 until larger instances qualify.

At the measured 664 seconds per order, 135 similarly expensive orders (three rotations times five actual objectives and ten permutations of four positive objectives) would alone take about 24.9 serial hours. This is an arithmetic illustration. Predeclare a smaller mechanistic submatrix if necessary. Obtain separate approval for an expanded resource envelope instead of treating the single pass as total cost.

## Q3. Decisions to freeze

### Budget grid

**Add b = 1 and 2 globally, with zero separate.** Use [0,1,2,5,10,20,40] plus supported-candidate fractional floors. Adding 3 globally is reasonable in a predeclared precision sensitivity. Keep the original grid as a versioned comparison. If the operational cap is 70%, constrain absolute anchors too. At 50 candidates the existing grid includes 40 despite a 35-site fractional ceiling.

The archived physical curves contain 16/45 first-positive hits, 12/45 no-hits and zero zero-budget successes. Nine first-positive hits occur in USGS, six across the paired LamaH versions and one in FeederBW-P. Compute the first-positive flag from positive_hit_index == 0. The current floor_hit reports the first input position, hence zero such flags on the zero-inclusive curves. A first hit at 5 is exact on the tested grid. Continuous latent left-censoring is an assumption for Path B. A success at 1 following a failed zero action resolves the integer minimum. Do not invent unmeasured service at 1 or 2 from existing curves.

### D4 lineup

**Promote D4_signed_readout as primary nonlinear challenger. Retain seven models for the planned sweep.** Use the original six (full, graph-free, shuffled graph, linear temporal, spatial without history, topology-constrained) plus signed readout at λ = 0.25. This is 4 anchors × 3 budgets × 7 variants × 3 seeds = 252 fits per rotation and 756 for three. Keep the matched-random mask as a separately budgeted diagnostic. An explicit seven-name manifest is necessary. In [transformer_d4.py](https://github.com/zhengliang311/sensing-compressibility/blob/c10395203c1eb4b34c068628214788b0803f738f/sensingcompress/v2/transformer_d4.py), D4_ALL_NAMES contains six and D4_EXTENDED_NAMES contains eight. If the resource cap only permits 216 per rotation, drop shuffled graph by a dated amendment before any new results. Preserve graph-free, signed and unconstrained comparisons.

| Panel | D4_full | Signed | Mean negative coefficient mass | Paired wins |
|---|---:|---:|---:|---:|
| FeederBW P | 5.7878 | 5.6650 | 0.710 | 3/3 |
| FeederBW rectified hourly P | 5.6936 | 5.5061 | 0.438 | 3/3 |
| LamaH published | 5.1015 | 4.5734 | 0.345 | 3/3 |

The largest row-sum error across these fits is below 3.58 × 10⁻⁷. Stronger gains on rectified power and nonnegative discharge favor a general benefit from relaxing convex mixing. Three optimization seeds per panel indicate consistency at a fixed split. They do not create new networks. The 61.1% matched-mask improvement is informative about support selection. With 20 of 88 LamaH sentinel rows falling back to full support, report constrained-only scores and separate mask draws from training seeds. Maintain D1 and D3 on identical IDs, masks and retained sets. Include sentinel-specific negative mass and sensitivity to missing inputs.

Require the grouped 28-sentinel 80-epoch CUDA canary, with actual training configuration, paired CPU comparisons, deterministic seed receipts and the maximum planned shape at 50% retention. Report per-seed differences and stop epochs, allocated and scheduler peaks, and wall time by anchor. The legacy 20-sentinel CUDA evidence has no signed model. Removing the cap hit in all 27 CPU fits does not establish convergence at every budget. One temporal run reached epoch 79.

## P2. Interpretive corrections

**P2-01 — Directed factorial.** The reported ratios are decoder-first shares. Reverse the order of changing the two factors and average the two incremental decoder gains to allocate their interaction symmetrically.

| Panel | Decoder first | Decoder last | Two-order mean |
|---|---:|---:|---:|
| USGS | 93.33% | 67.25% | 80.29% |
| LamaH published | 99.84% | 84.67% | 92.25% |
| LamaH strict | 100.95% | 86.35% | 93.65% |

Decoder dominance survives. Exclusive attribution does not. Graph-free remains best in Ohio. The 18/18 permutation contrasts are wins against a mean of ten permutations at each positive α. They support variance alignment as a mechanism while holding concentration fixed.

**P2-02 — Q3.** The primary predictor has zero false-feasible calls in 116 declarations and 15 false abstentions in 131 achievable queries. Replay has 0/119 and 12/131. All ten published panel-predictor pairs favor Option B over A on common successful calls. The primary predictor issued zero boundary declarations out of five queries on each electrical panel. Latest-three matches the primary across all 180 budget calls. One USGS block deletion produces eight primary and nine replay failures. Keep the research comparison, report boundary service coverage and avoid a regime-specific or operational reliability claim.

**P2-03 — Audit wording.** Scope post-cutoff isolation to the protected payloads. The deliberate PeMS invariance experiment includes 1,400 permitted development rows after its training cutoff. Release counts should distinguish training, development, prior exposure, prospective L2 and strictly sealed outcomes.

## Final release contract

Keep FeederBW November 2024–March 2025 DEV_ONLY, EPA 2022 DEV_EXPOSED, USGS/EPA/EEA 2023–24 sealed, LamaH 2016–17 conditionally sealed, and all other locked windows under their existing embargoes. Keep NOAA GHCNh E1 unacquired until the Phase 2D freeze. The appropriate next review is a short delta on the new synthetic probes, registries, model manifests, resource rehearsal and prediction-only freeze.

VERDICT: targeted_fixes_recommended


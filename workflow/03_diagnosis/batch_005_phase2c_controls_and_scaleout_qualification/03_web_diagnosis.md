01_handoff(20261223-020252).md文档05_plan_fidelity_and_integrity_audit(20261223-020252).md文档phase2c_l0_controls_summary.md文档

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: b9718b40ec19798a9135fb2d233774117906bfdd | verified: https://github.com/zhengliang311/sensing-compressibility/commit/b9718b40ec19798a9135fb2d233774117906bfdd]

Round 5 / Phase 2C Milestone Review (Pre-Large-Scale-Out Gate). Please reply strictly in English.

We have completed all 5 Phase 2C qualification and mechanistic control workstreams requested in your Round 4 conditional GO (`R4-P1-01` through `R4-P1-06`) strictly on remote servers via `scheduleurm` (`0` locked-window peeking; `FeederBW Nov 2024–Mar 2025` remains permanently `DEV_ONLY`; NOAA GHCNh E1 remains untouched). Independent Tier-L read-only Codex (`gpt-6.3-astra @ ultra`) forensic audit + two fix cycles returned `AUDIT_VERDICT: PASS_NO_P0` (`30/30` locally verifiable SHA-256 receipts, `0` cold-restart drift, `850/850` summary table entries reconciled with `0` discrepancies, `164/164` offline synthetic pytest passed, `0` working-tree credentials across `4,905` files).

Attached are:
1. `01_handoff.md` — Provenance anchors, verified highlights, and the 4 architectural/methodological decisions we need your deep analytical adjudication on before requesting human approval (`pause_before_large_experiment`) for the full 8-family L0–L2 + Option A D4 sweep.
2. `05_plan_fidelity_and_integrity_audit.md` — Itemized plan-vs-implementation fidelity ledger, full-baseline dev table on frozen HEAD, and all 3 disclosed compromises.
3. `phase2c_l0_controls_summary.md` — Complete verified tables across all 7 real L0 control panels (`usgs_huc05_L0_q`, `lamah_ce_L0_q_aspub`, `lamah_ce_L0_q_qc_strict`, 4-channel `feederbw_4ch`), `R_alpha(S)` sweep, 25-seed 1-layer physical rewiring, downstream directed river operators, Q3 Option A vs Option B calibration, L2 memory profiler (`N=1k..10k` + 3x `17k` `BrokenProcessPool`), 1-item full-window 3-seed 6-variant `D4` canary, verified HPC 8-family asset inventory, and preregistered L0/L1 -> L2 scaling-law estimands (`§9.2`).

Please provide a rigorous Nature-referee-level analytical review addressing:
(A) Scientific validity & potential traps in our Phase 2C findings and disclosed compromises;
(B) Concrete adjudication with >=2 solution paths on each of the 4 questions in `01_handoff.md` §3:
    1. Promoting `option_b_regime_envelope` to primary Q3 calibration policy (keeping `option_a_partial_pool` & `pooled_legacy` as ablations);
    2. `D4` architecture decision before the 180-fit Option A sweep (freezing the 6 variants as an honest softmax-vs-signed-linear boundary study vs adding a signed/centered readout variant);
    3. Stress-testing our preregistered 8-family L0/L1 -> L2 scaling-law estimands (`§9.2`), censoring model, cutoff-only raw re-materialization of HPC caches, and cross-scale gauge-overlap rules;
    4. Explicit milestone verdict (`VERDICT: milestone_passed` vs `VERDICT: targeted_fixes_recommended`) and exact release conditions for launching the full Phase 2C 8-family L0–L2 scale-out.

# Round 5 / Phase 2C — Independent milestone review

**Recommendation — Accept the completed L0 scientific qualification, but require targeted fixes before requesting authorization for the combined eight-family scale-out.**

Phase 2C materially strengthens the project. The continuous placement objective, matched rewiring controls, four-channel electrical experiment and prospective decision calibration have substantially improved its scientific credibility.

However, my independent analysis identified three consequential findings beyond the Tier-L audit.

1. **The apparent benefit of regime-aware calibration is observationally indistinguishable from a much simpler recent-history rule on all seven panels.**
2. **The US and European directed-river improvements arise through different computational mechanisms.**
3. **The proposed national EPA L2 validation cohort appears to overlap a cohort already evaluated in Round 2.**

These findings change the interpretation and the prospective experimental design. They leave the completed development experiments valuable.

### Review artifacts

- Phase2C_Round5_Review.md — Full technical referee report and release protocol.
- Phase2C_release_probes.py — Reproducible, standard-library-only receipt checks and additional scientific stress tests.

## 1. Independent verification

I reviewed all three attachments against [the pinned repository revision](https://github.com/zhengliang311/sensing-compressibility/commit/b9718b40ec19798a9135fb2d233774117906bfdd), including the [Phase 2C implementation](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/sensingcompress/v2/phase2c_controls.py), benchmark code and published JSON results.

| Independent check | Result |
| --- | --- |
| Attached documents matching pinned repository | 3/3 |
| Python changes from 031729b8 to reviewed HEAD | 0 |
| Offline synthetic pytest | 164 passed, 17 real-data tests deselected |
| Locally verifiable SHA-256 receipt links | 30/30 |
| Placement orders checked | 669/669 |
| Retained indices checked | 230,856 |
| Effective Q3 budget decisions reconstructed | 4,200/4,200 |
| CPU D4 fit records inspected | 36/36 |

I did not independently rerun the remote experiments, access raw observations, reproduce the entire 850-entry editorial audit or inspect remote historical access logs. The additional analyses below use published development receipts exclusively.

---

# A. Scientific validity and mechanistic interpretation

## A1. The continuous objective is promising, but the proposed law remains unestablished

I reproduce the **6/7 interior physical optima and 4/7 joint physical-standardized improvements**.

The important qualification concerns effect size.

| Panel | Best physical α | Improvement over α = 1 | P2_phys advantage over top_var |
| --- | --- | --- | --- |
| USGS | 0.50 | 0.074% | 1.22% |
| LamaH published | 0.75 | 1.90% | 0.96% |
| LamaH strict | 1.00 | 0% | 2.02% |

Moreover, top_var beats P2_phys in the second sentinel rotation on **all three hydrology panels**.

The genuinely strong discovery is the large movement along the physical-versus-standardized service frontier as α leaves zero. The incremental benefit of optimizing α beyond a physically weighted objective is considerably smaller.

Two additional observations deserve attention.

- The USGS standardized cost from α = 0 to 0.25 becomes **+0.28%** when both metrics use identical achieved-width trapezoidal integration. The reported 0.0% comes from rounded equal-grid standardized means.
- USGS area-normalized RMSE rises from 0.9533 to 1.0442 mm/day at the physical optimum α = 0.50. Flood RMSE favors α = 1 over α = 0.50.

Consequently, the optimal objective depends on the declared service requirement.

**Recommended mechanistic falsification:** permute training variance weights across sites while preserving the standardized covariance, graph, masks and variance concentration. This preserves $C_\sigma$ while disrupting its alignment with predictive leverage. It directly tests whether concentration alone explains the placement divergence.

Also correct a CV asymmetry. In [placement.py](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/sensingcompress/v2/placement.py), _CVFold.losses restores physical scales before calculating the common-target loss, including for standardized placement. Conversely, MI_indep_std uses genuinely standardized loss. Add a matched standardized P2 tuning arm before interpreting standardized service comparisons.

## A2. River topology is scientifically compelling, with an important mechanistic correction

The matched one-layer rewiring experiment is a substantial improvement. Retention gains of 0.172–0.261 are persuasive evidence of physical river-network alignment.

Nevertheless, 25 rewiring draws give a minimum empirical tail probability of $1/26=0.03846$. The exceptionally large SD counts describe the selected rewiring distribution. They cannot establish geographically independent replication or eliminate spatial-distance confounding.

I recommend distance-constrained rewiring, swap-acceptance diagnostics and a genuine physical-only bandwidth sensitivity. The current K_phys sensitivity actually obtains its bandwidth from the equal-weight multilayer K_std.

### The most important mechanistic finding

Direct inspection of the published placement orders establishes the following.

| Network | Placement covariance | Decoder covariance | Distinct orders across four operators |
| --- | --- | --- | --- |
| USGS | Ledoit–Wolf | Graph weight 0.15 | **1/4** |
| LamaH published | Graph precision weight 0.40 | Ledoit–Wolf | **4/4** |
| LamaH strict | Graph covariance weight 0.50 | Ledoit–Wolf | **4/4** |

This holds across every rotation and both placement objectives.

**The USGS −13.3% improvement is entirely decoder-side.** Both LamaH experiments instead change placement with a fixed decoder.

Furthermore, reversed direction wins the third USGS rotation, with RMSE 58.891 versus forward 64.995.

The appropriate next experiment is a crossed factorial design.

- Symmetric versus forward placement covariance.
- Symmetric versus forward decoder covariance.
- Fixed graph weights, graph-free controls and reversal controls.

The current travel_time_weighted_directed operator is also a static distance-decay construction. Its scientific label should reflect that until actual travel times or lagged routing are introduced.

## A3. FeederBW and LamaH controls

The four-channel matched experiment is among the strongest Phase 2C contributions.

Using a consistent denominator, the effective-rank increments account for:

| Transformation | Share of total rank change |
| --- | --- |
| Hourly sign rectification | +109.13% |
| Within-hour cancellation | −9.16% |
| Remaining apparent-power contribution | +0.033% |

The dossier’s −3.56% uses the preceding rank as its denominator. Both calculations are valid with explicit labeling.

I support the conclusion that rectification dominates this particular rank decomposition. General claims about reactive power require additional systems.

For LamaH, the −0.43% matched physical sensitivity is reassuring. Preserve strict QC as a parallel arm because MI and standardized placement shift appreciably. The archive gap inventory should also be complemented by an actual reconstructed-observation exclusion sensitivity where dates permit.

The seven panels represent **three principal parent-network settings**, with paired QC and electrical transformations. Statistical inference must preserve that dependence.

---

# B1. Q3 calibration policy

## Decision — Promote Option B as the primary prospective research candidate, with safeguards

I support promotion through an explicit preregistration amendment. I would withhold any operational reliability certification.

### Independent stress tests

Across the seven panels and five predictors, I reconstructed the following Option B results.

| Diagnostic | Result |
| --- | --- |
| False-feasible declarations | 0/663 |
| False abstentions among achievable queries | 112/775 |
| Panels selecting the baseline activity regime | 7/7 |
| Selected calibration origins per panel | 3/6 |
| Upper bounds reproduced by latest-three-origin maximum | **630/630** |
| Effective budget decisions reproduced by latest-three rule | **1,260/1,260** |
| Median-based layout choices reproduced | **210/210** |

This is the principal reason for caution. The present evidence cannot distinguish regime adaptation from recency.

All 90 upper multipliers in each hydrological panel are determined by one calibration block.

In a post hoc sensitivity test, I removed the influential USGS residual block, recomputed the regime split and retained the existing raw forecasts and replay histories.

| Predictor | Original FF | After residual-block deletion |
| --- | --- | --- |
| Each covariance predictor | 0/29 | **8/34** |
| Historical D1 replay | 0/30 | **9/35** |

Another diagnostic exposes threshold-grid sensitivity. USGS replay exceeds its upper curve in 7/18 layout-budget cells. At an exploratory threshold ratio of 0.165, P2_phys declares 62 sensors sufficient.

- Threshold = 81.84 m³/s.
- Forecast upper estimate = 81.11.
- Realized RMSE = 83.22.
- First actually sufficient budget = 124 sensors.

The registered zero-FF results remain correct. The broader safety interpretation requires qualification.

### Two implementation paths

**Path A — Preferred scientific design**

Promote Option B for budget sufficiency, freeze one designated predictor, and retain:

- Option A, pooled legacy and historical replay.
- Latest-three and all-six-origin maximum controls.
- Fixed-layout comparators.
- Additional sentinel rotations, high-activity periods and regime transitions.

I favor the mask-averaged mismatch forecast as the designated mechanistic predictor, with historical replay as a mandatory separately reported challenger.

**Path B — Guarded operational development**

Retain Option A as the reference and evaluate Option B in parallel. When activity support, missingness or forecast-horizon comparability fails a prespecified check, fall back to an all-origin envelope or abstention.

Option B currently uses empirical maxima. Even under exchangeability, a maximum of three continuous calibration scores provides only 75% marginal rank coverage for a fourth score in a fixed stratum. The implementation’s alpha_upper parameter governs Option A.

### Excess-sensor safeguard

Compare excess on **common successful declarations**.

For FeederBW-S graph forecasts, the reported separate averages increase from 38.33 to 44.44 sensors. On the six shared successful calls, however, Option B saves **36.67 sensors on average**, while serving three additional queries.

I propose freezing the following research thresholds before scale-out.

- FF ≤5%, with zero observed boundary violations.
- At least 50% of achievable boundary queries served.
- No reduction in overall successful service versus Option A.
- At most one percentage point of additional eligible capacity on common successful queries.

These are proposed experimental tolerances. Insufficient boundary coverage remains inconclusive. FeederBW-S currently makes zero declarations on five boundary queries per predictor.

---

# B2. D4 architecture

## Decision — Preserve the six-variant boundary study and separately test signed attention

The domain asymmetry is interesting. Its causal interpretation requires further isolation.

The closest existing comparison is D4_graph_free versus D4_temporal_only, because both retain history and remove graph bias.

| Panel | Softmax graph-free | Linear spatial readout |
| --- | --- | --- |
| FeederBW-P | 5.0837 | **4.7614** |
| LamaH | **5.1000** | 5.7177 |

The comparison simultaneously changes sign constraints and row normalization. Standardized latent signals can already be negative, including on nonnegative discharge data.

Additional qualifications from the [D4 implementation](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/sensingcompress/v2/transformer_d4.py) and receipts are material.

- All three LamaH linear variants reach the 40-epoch cap, with best epochs 39, 39 and 37. Undertraining remains plausible.
- The FeederBW canary uses 20 sentinels, whereas the new grouped rotation uses 28.
- Among the 665 constrained LamaH targets, the mean accessible count is only **2.95 of 175 retained sensors**. The remaining 209 rows allow all sites, including empty-support fallbacks.

The hard-mask experiment therefore strongly demonstrates support starvation at 20% retention. Add matched random masks and sentinel-specific support diagnostics before drawing broader topology conclusions.

### Path A — Frozen six variants, preferred

Retain all six as the primary boundary study. Fix comparable stopping rules, matched splits and identical evaluation masks.

There is a concrete budget discrepancy.

| Variants | Fits per rotation | Three rotations |
| --- | --- | --- |
| Original five | 180 | 540 |
| Current six | **216** | **648** |
| Six plus signed head | **252** | **756** |

The [roadmap](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/workflow/ROADMAP.md) budgets five variants. The current benchmark runs six.

If 180 is binding, retain the original five and separately archive the hard-mask experiment.

### Path B — Signed, centered readout

Introduce one additional head retaining the unit-sum constraint:

$$
A=\operatorname{softmax}(bW+B_G)
+\lambda\left(W-\bar W_{\mathrm{row}}\right).
$$

Freeze $\lambda$ before evaluation and record negative-weight mass and row sums.

A compact preliminary experiment would require **12 matched fits** across signed $P$, rectified $|\bar P|$, two readouts and three seeds at one budget.

This directly tests whether the signed-head benefit disappears following rectification. I recommend this focused experiment before expanding to seven variants across every domain.

---

# B3. Scaling-law protocol

## Decision — Preserve the research hypothesis and amend the estimand before L2 access

This is the most consequential release issue.

### P1-01. Budget denominator mismatch

[The current implementation](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/sensingcompress/v2/phase2c_controls.py) requests percentages of total $N$, followed by capacity clipping. Section 9.2 specifies percentages of supported candidates.

| First rotation | Current maximum | Eligible capacity | Proposed 70% ceiling |
| --- | --- | --- | --- |
| USGS | 432 | 555 | 389 |
| LamaH | 612 | 786 | 551 |
| FeederBW | 140 | 172 | 121 |

Freeze a common denominator and rounding convention across levels. Version any recalculated L0 curves separately.

### P1-02. Censoring and grid-induced scaling

All **9/9 hydrological P2_phys rotation curves** contain at least one upward step.

For example, LamaH published rotation zero follows:

$$
6.6385,\ 5.4731,\ 4.4778,\ 4.4701,\ 4.6135,\ 4.7502.
$$

At an error threshold of 4.60, earlier budgets succeed and the largest budget fails.

An equally serious issue occurs at the lower grid limit. Using the current Q3 training-RMS denominator, all three first-rotation hydrology panels already meet **every proposed physical threshold** at the smallest tested count.

If the minimum observed budget is always $0.05N$, the experiment can manufacture a scaling slope near one even when the true sufficient count remains constant.

Add smaller absolute counts and lower-budget sensitivity points while preserving the original thresholds.

### Two statistical paths

**Path A — Preferred discrete first-hit model**

Define $J$ as the first successful distinct achieved budget, with a separate no-hit category.

For conditional first-hit probability $h_j$,

$$
P(J=j)=h_j\prod_{k<j}(1-h_k),
\qquad
P(\text{no hit})=\prod_k(1-h_k).
$$

This accommodates nonmonotone realized curves. Evaluate proper log scores on all outcomes, achievability calibration and conditional log-budget errors on common successful observations.

**Path B — Latent continuous AFT model**

Explicitly assume a monotone latent service relationship or define sustained feasibility.

Use left censoring at the smallest budget, interval censoring between tested budgets and right censoring when no budget qualifies. Avoid double-counting achievability through a second unrestricted likelihood.

I favor Path A for primary operational claims and Path B as a structural sensitivity.

### P1-03. Identifiability and transport

The proposed multivariable model is ambitious for at most 16 nominal expanding-extent L0/L1 observations across eight families.

I recommend:

- A parsimonious primary predictive model, followed by the full structural model with regularization.
- Separate total size elasticity from the coefficient conditional on effective rank and concentration.
- Sensitivity to matched training length, because effective rank is bounded by temporal sample size.
- Sensitivity to $N_{\mathrm{supp}}^{-C_\sigma}$, which measures effective variance-support fraction and exposes the mechanical normalization of entropy by network size.
- Leave-parent, leave-provider and leave-domain evaluation with held-out effects integrated from training information.
- Parent-weighted comparisons against all three frozen nulls, with explicit treatment of unachievable cases.

Keep L2-derived thinning outcomes entirely inside the L2 evaluation partition. Otherwise, the supposed prospective scale extrapolation becomes partially retrospective.

### P1-04. Historical exposure and raw rematerialization

**The proposed F3 EPA L2 validation cohort requires immediate adjudication.**

The [Round 2 results](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/round2_summary.md) already report:

- 2018–2021 training eligibility.
- 1,160 qualifying EPA sites.
- 116 sentinels.
- $K=921$.
- 2022 placement and decoder results.

These characteristics closely match the proposed national L2 cohort.

Rebuilding the raw cache cannot restore prospective blindness to previously observed outcomes. Audit station IDs, dates, variable definitions and evaluation labels. Designate overlapping results as development evidence or evaluate a demonstrably fresh cohort separately.

I found no evidence here of entry into the sealed 2023–2024 EPA window.

### Cross-scale data contract

Before opening any additional L2 outcomes:

1. Build immutable, cutoff-filtered training partitions from raw sources.
2. Require synthetic future-row perturbation tests demonstrating training-artifact invariance.
3. Construct a physical-gauge alias ledger across providers, dates, reaches, station identifiers and catchment geography.
4. Apply the strictest relevant embargo across aliases.
5. Distinguish legitimate nested within-parent scaling from independent transfer.
6. Separate TAMU load and voltage estimands unless their measured quantities are demonstrably harmonized.
7. Keep simulated SimBench and operational FeederBW evidence separate.

The F8 European hydrology ladder also changes providers and geography. EStreams covers more than 17,000 catchments, so the proposed 8,000–10,000 eligible scale requires a verified cutoff-qualified inventory. [zenodo.org](https://zenodo.org/records/15756335?utm_source=chatgpt.com)

---

# B4. Engineering compromises and release conditions

## Resource qualification

The [memory benchmark](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/scripts/v2/benchmark_phase2c_d4_and_l2.py) measures a synthetic graph, at most 1,500 training rows, one covariance calculation and one 20% placement order.

The production [representation pipeline](https://github.com/zhengliang311/sensing-compressibility/blob/b9718b40ec19798a9135fb2d233774117906bfdd/sensingcompress/v2/representation.py) simultaneously constructs five graph layers and five Laplacians.

At $N=10,458$, ten dense float64 matrices alone would occupy approximately **8.15 GiB**, before eigenbases, covariance caches, time series, CV and repeated controls.

Consequently, the 3.13 GiB benchmark cannot support the full-pipeline memory projection.

Likewise, agreement of the lowest 512 eigenvalues cannot guarantee scientific equivalence of truncated representations. The previously measured EPA bandwidth of 921 provides a concrete warning.

The three disclosed compromises receive the following rulings.

| Compromise | Ruling |
| --- | --- |
| CPU D4 canary | Accept functional qualification. Require CUDA timing, VRAM and numerical parity before GPU dispatch. |
| Unknown 17k failure | Accept continued uncertainty if all actual target shapes pass production-path qualification. Require stage-level failure logging. |
| Historical credentials | Accept working-tree remediation as reported. Require owner-confirmed revocation or rotation before authenticated data acquisition. |

GitHub’s guidance also prioritizes credential revocation or rotation, with repository history remediation assessed separately. [GitHub Docs](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository?utm_source=chatgpt.com)

## Priority ledger

| Priority | Finding | Disposition |
| --- | --- | --- |
| **P0** | No newly demonstrated locked-window breach or invalidation of completed L0 results | No new scientific P0 established |
| **P1-01** | Candidate denominator inconsistency | Amend before scale-out |
| **P1-02** | Nonmonotone service and grid-induced censoring | Freeze revised outcome model |
| **P1-03** | Scaling identifiability and transfer design | Freeze executable validation protocol |
| **P1-04** | EPA historical exposure and cross-provider overlap | Complete eligibility ledger |
| **P1-05** | Option B regime mechanism unidentified | Add recency, block and coverage controls |
| **P1-06** | D4 split, convergence and fit-count inconsistencies | Correct experimental matrix |
| **P1-07** | Production memory and approximation qualification incomplete | Pass representative resource tests |
| **P2** | Rewiring diagnostics, bandwidth labels, aggregation conventions and rank denominators | Correct before manuscript synthesis |

## Two release paths

### Path A — Staged release, recommended

Proceed with bounded protocol implementation and qualification under existing authority. Before requesting the large-experiment approval, require:

- The amended and executable scaling protocol.
- Historical exposure and gauge-overlap ledgers.
- Candidate-budget consistency and censoring regression tests.
- Frozen Q3 comparators and D4 matrix.
- Representative production-path memory, runtime and restart tests at the actual maximum dimensions.
- Dense-versus-approximate scientific parity wherever approximation is proposed.

CUDA execution may remain separately gated until the GPU qualification receipt is available.

### Path B — Combined release

Complete all Path A conditions, obtain the CUDA receipt, freeze the corrected total fit count, finalize the CPU/GPU resource and retry budgets, and request explicit human approval through pause_before_large_experiment.

After approval, fit L0/L1 and hash the L2 predictions, null comparators, denominators and scoring implementation before accessing fresh L2 validation outcomes.

---

# Final editorial judgment

The project now has a credible high-impact scientific direction. Its strongest prospective contribution is explaining **when measured sensing compressibility predicts a deployable minimum sensor budget, when the inference breaks under distributional change, and when abstention is necessary**.

The most dangerous remaining threat is that budget discretization, historical exposure and changing network populations could generate an apparently successful scaling law without establishing genuine transportability.

I recommend one narrow pre-scale corrective cycle. Preserve all completed L0 evidence, avoid repeating the entire Phase 2C program, and keep FeederBW November 2024–March 2025 permanently DEV_ONLY. USGS, conditional LamaH confirmation and NOAA GHCNh E1 should retain their existing protections.

**The L0 scientific milestone is accepted. The combined large-scale experiment remains on hold pending the specified P1 closures.**

**VERDICT: targeted_fixes_recommended**

Phase2C_Round5_Review.mdPhase2C_release_probes.py

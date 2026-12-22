01_handoff(20261222-214842).md文档phase2b_summary.md文档05_plan_fidelity_and_integrity_audit(20261222-214841).md文档

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 24c151e0295fcf31bc5437d028b887401935b915 | verified: https://github.com/zhengliang311/sensing-compressibility/commit/24c151e0295fcf31bc5437d028b887401935b915]

Round 4 / Phase 2B Milestone Review (Continuing our canonical code thread; reply strictly in English).

All Phase 2B real-data qualification runs (US USGS HUC-05 Ohio River `usgs_huc05_L0_q` N=617, EU Alpine LamaH-CE `lamah_ce_L0_q` N=874, and real German DSO LV distribution grid Netze BW/KIT `FeederBW` paired signed active power `feederbw_L0_p` + apparent power `feederbw_L0_s` N=200) completed strictly on remote Linux `gpu2` via `scheduleurm` (`0` cold-restart drift), and passed Tier-L read-only Codex (`gpt-6.3-astra @ ultra`) forensic audit & Fix Cycle 1 re-audit (`AUDIT_VERDICT: PASS_NO_P0`, `P0=0`, `30/30` SHA-256 receipts + `4/4` metadata manifest matches, `27,514/27,514` Stage C fields reconstructed, `386/386` summary cells verified). All code + 51 tiny JSON receipts are pushed to `https://github.com/zhengliang311/sensing-compressibility.git` (`main` @ `24c151e0`).

Please review the three attached Phase 2B documents (`01_handoff.md`, `phase2b_summary.md`, `05_plan_fidelity_and_integrity_audit.md`) and deliver a rigorous, constructive deep analysis covering:
1. **FeederBW Holdout Eligibility Ruling (`P0-01` Historical Exposure)**: Given that our initial 15-file provenance audit computed aggregate scalar fractions spanning `2023-04..2025-03` (while zero locked rows ever entered hourly aggregation, Stage A fit, placement, or Stage B scoring, and code is now strictly cutoff-enforced in `62ba3eb8`), should FeederBW `2024-11..2025-03` be designated strictly **dev/validation-only** (keeping Phase 2D blind confirmation exclusively on 100%-unseen US/EU hydrology, Phase 2A/2C panels, and sealed NOAA GHCNh E1), OR kept eligible with an explicit provenance footnote?
2. **Scientific & Mechanistic Assessment**: Evaluate (a) the cross-continent directed hydrology replication (`12/12` physical `P2_phys` & `11/12` standardized `P2_std` wins, plus honest `1/3` per-rotation cross-budget heterogeneity and `2-4` false-feasible calls on `MI`/`random` under hydroclimatic shift), and (b) the real German DSO LV grid findings (GDPR weather-proxy natural control, `6/6` `P2_phys` sweep in reverse active-power export `P<0` with `88.3%` sign accuracy, `+67.5%` effective rank on `S` vs `P`, and `0/360` pooled false-feasible decisions with `5/6` oracle layout picks on both `P` and `S`).
3. **Phase 2C Concrete Architectural Proposals (>= 2 Options)**: Propose at least 2 concrete options for:
   - Integrating the deferred Phase 2C mechanistic controls (`P1-02` matched 1-layer physical-only rewiring, `P1-03` matched `|P|` rectification ablation, `P1-08` LamaH `qceq`/`qcol` sensitivity) cleanly into the 8-family L0->L1->L2 scaling-law sweep;
   - Handling nonstationary hydroclimatic shift in Q3 calibration without causing excessive false abstentions;
   - Budgeting the curated 3-seed CUDA `D4` suite across our 4 physical domains on remote GPUs.
4. **Release Verdict**: End with a clear verdict (`milestone_passed` with exact Phase 2C GO conditions, or `targeted_round5_recommended` if any concrete Phase 2B blocker remains).

# Round 4 / Phase 2B independent milestone review

**Decision: PASS for Phase 2B qualification and conditional GO for Phase 2C.**

My assessment is that Phase 2B has produced the strongest scientific evidence in this project so far. The cross-continent hydrology results establish a reproducible distinction between physical-error minimization and standardized-error minimization. FeederBW provides a valuable operational counterexample that helps delimit that distinction.

The principal scientific opportunity is now to establish **when sensing compressibility transfers across physical systems, when the optimal sensing objective changes, and when pre-deployment risk forecasts become unreliable**.

I would proceed to Phase 2C without another standalone Phase 2B remediation round.

## 1. Independent verification

I reviewed all three attachments, the [pinned repository revision](https://github.com/zhengliang311/sensing-compressibility/commit/24c151e0295fcf31bc5437d028b887401935b915), both Tier-L audits, the historical execution code at 2c2b5d51, the corrective delta at 62ba3eb8, and the [batch_004 results](https://github.com/zhengliang311/sensing-compressibility/tree/24c151e0295fcf31bc5437d028b887401935b915/workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results).

| Independent check | Result |
| --- | --- |
| Synthetic pytest, including PyArrow | **122 passed**, 17 real-data tests deselected |
| Receipt digest comparisons | 30/30 |
| Metadata-to-manifest digest references | 4/4 |
| Reconstructed Stage C scientific fields | 27,514/27,514 |
| Placement orders | 60/60 |
| Deployment prefixes | 360/360 |
| Recomputed threshold decisions | 864/864 |
| Recomputed layout selections and regret | 144/144 |
| Reported restart drift | 0 across all three runs |

The three previous Round 3 pipeline P1 findings are substantively resolved.

The independent checks used synthetic tests and published receipts exclusively. Private HPC checkpoints, raw observations and NPZ splits were unavailable for independent end-to-end replay. I did not access any locked observations.

**Reproducible review artifact:** Phase2B_release_probes.py. It includes the additional rotation, exposure, classification and decision analyses below.

---

# 2. Q1 — FeederBW holdout eligibility ruling

## Ruling: designate November 2024–March 2025 as development-only

Apply this ruling to **both feederbw_L0_p and feederbw_L0_s**.

I accept the Tier-L conclusion that the historical exposure did not contaminate the reported Phase 2B fits or validation scores. The cutoff correction is technically appropriate. Historical blindness, however, cannot be restored by a subsequent code correction.

### Additional evidence from the published receipts

I joined the 15 historically sampled Parquet member identities against the sealed sentinel rotations.

| Sentinel rotation | Historically sampled feeders appearing as sentinels |
| --- | --- |
| 0 | Feeder 161 |
| 1 | None |
| 2 | Feeder 003 |

The sampled feeders also occur among retained inputs across all three rotations.

This strengthens the case for exclusion. The audit exposed identifiable feeder-specific outcome distributions extending into the proposed confirmation period.

There is a second, independent qualification. The FeederBW producers selected their published cohort using two-year availability, a minimum measurement-coverage requirement and utilization criteria involving active-power observations. Consequently, inference already conditions on a retrospectively selected feeder population. [nature.com](https://www.nature.com/articles/s41597-026-08152-9?utm_source=chatgpt.com)

### Recommended ledger disposition

| Dataset | Confirmation eligibility |
| --- | --- |
| FeederBW, both channels, November 2024–March 2025 | **DEV_ONLY** |
| USGS HUC-05, 2023–2024 | Retain sealed eligibility |
| LamaH-CE, 2016–2017 | Retain conditionally, subject to the provenance checks below |
| Eligible Phase 2A/2C future windows | Retain after source-overlap audit |
| NOAA GHCNh E1 | Preserve strict independent blindness |

FeederBW's remaining window can still support an informative, frozen temporal robustness experiment. Report it separately from blind confirmation. Do not construct a post hoc 185-feeder “clean” confirmation subset.

**P0-01 is closed for Phase 2B scientific qualification once this disposition is recorded.** Claiming the affected FeederBW window as untouched blind confirmation would reopen the blocker.

### An additional LamaH provenance qualification

The original LamaH-CE paper states that the authors examined January and July hydrographs from **2017**, among other years, when constructing indicators of systematic diurnal variation that contribute to degimpact. The current pipeline uses this attribute for retrospective diagnostic stratification. [essd.copernicus.org](https://essd.copernicus.org/articles/13/4529/2021/?utm_source=chatgpt.com)

Keep those attributes out of prospective eligibility, graph learning, calibration and predictive scaling descriptors unless their origin-specific availability is established. This does not invalidate the current discharge reconstruction results.

---

# 3. Q2 — Scientific and mechanistic assessment

## 3.1 Hydrology is the strongest result

The most persuasive finding is the replicated **loss-dependent separation of placement strategies**.

| Result | US Ohio | EU LamaH-CE |
| --- | --- | --- |
| P2_phys achieved-width RMSE | 70.902 | 5.853 |
| MI achieved-width RMSE | 90.675 | 8.236 |
| Relative improvement | **21.81%** | **28.93%** |
| Physical wins across rotation-averaged budgets | 6/6 | 6/6 |
| Physical wins across individual rotation-budget combinations, all five arms | 16/18 | 18/18 |
| Standardized P2_std individual wins, all five arms | 14/18 | 14/18 |
| P2_phys integrated wins against MI across rotations | 3/3 | 3/3 |

The independently reconstructed **34/36 physical wins and 28/36 standardized wins** are meaningful. The six budgets share nested placements and the rotations share parent networks, so they remain correlated evidence.

I also decomposed the integrated physical advantage against MI. The 5–20% retention interval accounts for **63.5% of the US improvement and 57.5% of the European improvement**.

This suggests a particularly interesting mechanism at sparse budgets.

### The underlying scientific hypothesis

For standardized residual covariance $C_{V\mid S}$, the physical and standardized objectives approximately correspond to

$$
R_{\mathrm{phys}}(S)
=\operatorname{tr}(D_\sigma^2 C_{V\mid S}),
\qquad
R_{\mathrm{std}}(S)
=\operatorname{tr}(C_{V\mid S}).
$$

When station variances span several orders of magnitude, these objectives can favor substantially different installations.

The current evidence supports this explanation. The US specific-discharge result, where P2_std overtakes P2_phys, is particularly informative because changing the physical normalization changes the preferred placement.

**My recommended flagship mechanistic experiment** is a continuous objective interpolation,

$$
R_\alpha(S)=
\operatorname{tr}\!\left[
\operatorname{diag}\left(
(\sigma_i/\sigma_{\mathrm{ref}})^{2\alpha}
\right) C_{V\mid S}
\right],
\quad \alpha\in\{0,.25,.5,.75,1\}.
$$

Freeze this grid before Phase 2C. Measure placement overlap, downstream concentration, physical error, standardized error, specific-discharge error and flood performance. Test whether the separation between objectives increases predictably with training-period variance concentration.

That would elevate the result from a comparison of algorithms to a falsifiable scientific mechanism.

### Two important limitations

**First, retire the 14× and 7× sensor-saving claims as general conclusions.** Both cross-budget inequalities reproduce in only one of three rotations. Retain them as illustrative rotation-averaged observations.

**Second, directed hydrological topology has not yet been established as the performance mechanism.**

Inspection of [phase2a.py](https://github.com/zhengliang311/sensing-compressibility/blob/24c151e0295fcf31bc5437d028b887401935b915/sensingcompress/v2/phase2a.py) and [representation.py](https://github.com/zhengliang311/sensing-compressibility/blob/24c151e0295fcf31bc5437d028b887401935b915/sensingcompress/v2/representation.py) confirms that the directed operator currently enters as a representation control. The principal fused deployment path uses symmetric layers.

Moreover:

- US placement selected pure LW covariance.
- European placement selected raw precision fusion at 0.40.
- The directed representation underperformed the symmetric physical representation on both networks.
- The normalized directed random walk cancels distance weights wherever a node has exactly one downstream neighbor.

The defensible claim is successful replication **on river networks with directed topology available**. Directional transport advantage remains an open hypothesis.

## 3.2 FeederBW is a scientifically valuable boundary case

### A. The weather proxy is a useful quasi-negative control

The dataset is genuinely operational and valuable precisely because its electrical connectivity is unavailable. The producers explicitly describe the absence of published grid topology and acknowledge that feeders sharing a substation can share identical voltage measurements. [nature.com](https://www.nature.com/articles/s41597-026-08152-9?utm_source=chatgpt.com)

The weather-proxy experiment supports the value of statistical dependence layers under missing structural information.

However, the distinction between multilayer fusion and adaptive weighting is essential.

| Representation | Signed P | Apparent S |
| --- | --- | --- |
| Weather proxy alone | 0.8925 | 0.8885 |
| Equal-weight multilayer | **0.9509** | **0.9465** |
| Adaptive multilayer | 0.9508 | 0.9465 |
| Train PCA | 0.9851 | 0.9750 |

Adaptive weighting provides essentially zero incremental retention here. On S it selects equal weights exactly.

Preserve this negative result. It establishes a useful boundary on the adaptive-weighting hypothesis.

A valuable additional sensitivity would construct anonymous grouping proxies from identical, sufficiently long **training-only** voltage traces and rerun grouped sentinel sampling. This would test common-substation dependence without attempting to recover feeder locations or identities.

### B. Signed reverse export is more compelling than overall RMSE

The overall P improvement against MI is approximately **0.36%**, with integrated wins in two of three rotations. P2_phys wins only 8/18 individual physical comparisons against all five arms.

The reverse-export result is substantially more interesting.

| Rotation-0 reverse-flow metric | P2_phys | MI |
| --- | --- | --- |
| Mean export RMSE, kW | **7.3874** | 7.8961 |
| Mean export MAE, kW | **5.7177** | 6.1318 |
| Export recall | **88.32%** | 87.22% |
| Export precision | 88.61% | **89.20%** |
| False-positive rate | 1.383% | **1.287%** |

I reconstructed the classification metrics using the published paired import/export counts.

The reported 88.3% is **export recall**. P2_phys improves reverse-flow magnitude reconstruction and detection sensitivity, with a small precision cost.

Replicate this across all rotations, seasons, export episodes and generation-intensity strata before elevating it to a headline result.

### C. The 67.5% effective-rank increase deserves a dedicated experiment

I reproduce the increase from 12.4965 to 20.9325, or **67.5077%**.

This is potentially one of the project's most original results because the network, observation period and feeder identities are matched.

The FeederBW authors explicitly caution that phase cancellation can invalidate the usual aggregate $S=\sqrt{P^2+Q^2}$ relationship at feeder level. [nature.com](https://www.nature.com/articles/s41597-026-08152-9?utm_source=chatgpt.com)

Consequently, extend the proposed |P| ablation into a four-channel sequence:

$$
\overline P
\;\longrightarrow\;
|\overline P|
\;\longrightarrow\;
\overline{|P|}
\;\longrightarrow\;
\overline S.
$$

Use identical valid one-minute observations for all four hourly channels.

This separates hourly rectification, within-hour directional cancellation and the additional information in measured apparent power. Stratify the final contrast by reactive-power intensity and evidence of opposing phase flows.

---

# 4. Q3 — Risk forecasting requires a more demanding decision experiment

This is the area where my interpretation differs most from the current summary.

## 4.1 Hydrology

The apparent perfection of graph_posterior on P2_phys conceals a weakly tested budget-selection problem.

| Independent diagnostic | Result |
| --- | --- |
| Successful feasible declarations | 21/21 |
| Already achievable at minimum tested budget | **20/21** |
| Genuine interior-budget cases | 1 |
| Sensors required in that interior case | 88 |
| Sensors recommended | **437** |
| Excess sensors | **349** |

The hydrology layout oracle also selects P2_phys at every evaluated rotation-0 budget. The layout-insensitive scale_baseline achieves the same 12/12 oracle decisions through deterministic first-key tie-breaking.

Zero regret therefore provides limited evidence of adaptive layout-selection intelligence in these two panels.

A more actionable discovery is that **all 11 graph_posterior false-feasible calls on MI and random represented attainable service with insufficient budgets**. Six could have been recovered by moving up one tested budget level. The other five required larger increases.

This points directly to conditional budget calibration.

## 4.2 FeederBW

The pooled result is arithmetically correct. Its operational interpretation requires the decision denominator.

| Predictor group | Queries | Actual declarations | False feasible | Missed achievable targets |
| --- | --- | --- | --- | --- |
| Each of four non-replay model predictors | 72 | 30 | 0 | 9/39 |
| Historical OOF replay | 72 | 36 | 0 | 3/39 |
| Five predictors pooled | 360 | **156** | **0** | 39/195 |

The non-replay predictors miss 23.1% of achievable targets. Replay misses 7.7%.

More importantly, my paired reconstruction finds that historical replay:

- Serves six additional achievable queries compared with LW or mismatched risk.
- Recommends fewer sensors on 16/30 shared declarations against LW and 15/30 against mismatched risk.
- Never recommends more sensors on those shared declarations.

Thus, on these particular power validation panels, **historical replay is the stronger threshold-budget decision policy**, while LW and mismatched risk provide superior point forecasts and competitive layout selection.

This separation between forecast accuracy, layout selection and operational budget efficiency is scientifically valuable. Preserve all three endpoints.

---

# 5. Q4 — Concrete Phase 2C architecture

## 5.1 Scaling-law and mechanistic controls

### Option A — Matched factorial controls embedded in the scale sweep

**Recommended primary architecture.**

Keep the eight region-domain families and three scales. Treat FeederBW as an additional operational transfer cohort alongside the synthetic power families.

| Control | Phase 2C implementation |
| --- | --- |
| P1-02 Physical rewiring | Compare physical-only against matched physical-only rewiring at identical bandwidth, with 20–50 random seeds, preserved degree, weight distribution and component structure. |
| Directed mechanism | Compare symmetric, forward, reversed and travel-time-aware directed operators. Evaluate downstream placement and decoding as well as representation retention. |
| P1-03 Rectification | Run the four-channel FeederBW sequence above under identical masks, folds and sentinels. |
| P1-08 LamaH quality | Compare as-published, original-gap-excluded and additional QC-masked panels on common evaluation cells. |
| USGS duplicates | Rematerialize L0 using the deterministic resolver before L1/L2 comparisons. Preserve the original L0 result as historical qualification. |
| Placement fairness | Add targeted MI, targeted A-optimality, marginal-variance ranking, drainage-area ranking and repeated random placements. |

The last row is especially important. Current placement CV optimizes the combined P2 objectives. MI inherits that covariance selection. Add an equal-search-budget, independently tuned MI comparison alongside the shared-covariance experiment.

I would also explicitly test covariance selection by objective. On LamaH, the physical P2 inner-CV loss alone favors LW at **47.86**, while the jointly selected raw-precision candidate scores **58.93**. The joint criterion is materially consequential.

### Option B — Mechanism identification followed by frozen extrapolation

Perform the complete factorial experiment on representative L0 panels and selected L1 panels. Freeze the resulting mechanism hypotheses and prediction functions before opening L2 validation outcomes.

For each primary network, construct two sampling sequences:

1. Fixed geographic extent with increasing sensor density.
2. Expanding geographic extent with approximately matched density.

Fit parsimonious relationships for effective rank, bandwidth and required sensing budget, for example

$$
\log b_\epsilon^*
=
\alpha_d+\beta\log N
+\gamma\log d_{\mathrm{eff}}
+\delta H_\sigma
+\eta M,
$$

where $H_\sigma$ measures variance concentration and $M$ measures training-period missingness or availability.

Compare progressively against constant sensor count, constant retention fraction and effective-rank-only baselines. Treat unachievable service targets as censored observations.

The eight nominal families remain a small inferential population. Use leave-parent-network-out, leave-domain-out and L0/L1-to-L2 prediction. Avoid unconstrained multivariable scaling fits until enough independent parent networks exist.

**Recommendation:** combine Option A's matched controls with Option B's frozen L2 prediction protocol.

### Critical LamaH quality distinction

qceq flags persistent equal measurements, and qcol flags potential outliers that may include genuine extremes. The original data producers separately document interpolated gaps of up to six hours and retain original missing timestamps in separate files. [essd.copernicus.org](https://essd.copernicus.org/articles/13/4529/2021/essd-13-4529-2021.pdf?utm_source=chatgpt.com#page=21)

Restoring provenance masks therefore requires a separate original-gap audit. Check daily aggregation and interpolation across training, validation and confirmation boundaries before admitting LamaH to blind confirmation.

## 5.2 Nonstationary Q3 calibration

The current [calibration implementation](https://github.com/zhengliang311/sensing-compressibility/blob/24c151e0295fcf31bc5437d028b887401935b915/sensingcompress/v2/phase2a.py) pools layouts and budgets into one multiplier per predictor using only two post-warm-up calibration origins.

The resulting errors are strongly layout-dependent.

| Realized / calibrated graph risk at minimum budget | P2_phys | MI | Random |
| --- | --- | --- | --- |
| USGS | 1.090 | 1.608 | 1.514 |
| LamaH | 0.885 | 1.236 | 1.411 |

Hydroclimatic shift is plausible. The present experiment cannot distinguish its contribution from layout-dependent structural miscalibration.

### Option A — Partially pooled residual calibration

Estimate forward-origin residuals

$$
r_{o,l,b}=
\log\frac{R^{\mathrm{actual}}_{o,l,b}}
{\widehat R_{o,l,b}}.
$$

Fit a regularized correction using layout, retention fraction, training availability and observable seasonal descriptors. Shrink estimates toward a common factor when calibration histories are short.

Use a one-sided upper residual quantile to recommend the smallest budget meeting the service threshold. Evaluate all available budgets explicitly because realized risk need not be monotone.

### Option B — Regime-stratified empirical risk envelopes

Build rolling-origin calibration blocks covering wet, dry and transitional conditions, using longer pre-cutoff histories where available.

Compare empirical upper risk envelopes across historical replay, LW and mismatched risk. Condition only on information available before installation. Escalate to a larger qualifying budget before abstaining.

Evaluate both approaches jointly on:

- False-feasible rate among actual declarations.
- False-abstention rate among genuinely achievable queries.
- Excess sensors and deployment cost.
- Conditional performance near service boundaries.
- Layout regret against a fixed-layout policy.

Use basin-year or event-block uncertainty estimates. With arbitrary distribution shift, present empirical protection levels without claiming unconditional coverage guarantees.

**My preference is Option A as primary, with Option B as the conservative challenger and historical replay as a mandatory decision baseline.**

## 5.3 Three-seed CUDA D4 budget

First correct the [current D4 implementation](https://github.com/zhengliang311/sensing-compressibility/blob/24c151e0295fcf31bc5437d028b887401935b915/sensingcompress/v2/transformer_d4.py). It still hardcodes one seed and limits training to 128 timestamps.

There is also an architectural attribution issue. The graph-biased spatial weights have the form

$$
A=\operatorname{softmax}(bW+B_G).
$$

Since $W$ is unrestricted, a graph-free model can represent the same logits by absorbing $B_G/b$ into its learned parameters. The existing graph ablation primarily tests optimization and inductive bias. Add a topology-constrained or graph-regularized spatial variant if the paper claims structural necessity.

| CUDA design | Panels | Budgets | Variants | Seeds | Fits per rotation |
| --- | --- | --- | --- | --- | --- |
| **A. Mechanistic depth** | 4 domain anchors | 3 | 5 | 3 | **180** |
| **B. Cross-region breadth** | 8 region-domain anchors | 2 | 5 | 3 | **240** |

For Option A, I recommend PeMS, EPA, FeederBW-P and LamaH at 10%, 20% and 50% retention. For Option B, use one prespecified representative per family at 10% and 50%.

Run full-window training with matched initialization, minibatches, early stopping, retained sensors and evaluation masks. Include D1 and causal D3 comparisons. Record GPU memory, training time and inference latency.

**Start with Option A.** Expand to the second region under a preregistered replication rule. A full three-rotation Option A costs 540 fits. Benchmark actual GPU-hours on gpu2 before reserving the entire suite.

For L2, also qualify the dense covariance and eigendecomposition paths independently. A single float64 matrix at $N=17{,}000$ occupies approximately 2.31 GB. Multiple simultaneous matrices and cubic spectral computations can dominate the scale-out cost.

---

# 6. Remaining severity-tagged findings

| ID | Severity | Finding | Disposition |
| --- | --- | --- | --- |
| Historical P0-01 | **Closed by ruling** | FeederBW future-window descriptive exposure | Permanently classify as development-only |
| R4-P1-01 | P1 | Source-specific cutoff ceilings and cross-scale gauge overlap | Freeze before expanded acquisition |
| R4-P1-02 | P1 | LamaH original interpolation masks and future-derived metadata | Resolve before comparative and confirmation use |
| R4-P1-03 | P1 | Physical-edge, directed-routing and rectification mechanisms remain unidentified | Matched Phase 2C controls |
| R4-P1-04 | P1 | Pooled Q3 calibration obscures layout-dependent error and overprovisioning | Implement decision-aware calibration |
| R4-P1-05 | P1 | P2-specific covariance selection and insufficiently matched MI comparison | Add separately tuned and targeted baselines |
| R4-P1-06 | P1 | D4 smoke restrictions and graph-ablation identifiability | Resolve before CUDA production |
| R4-P2-01 | P2 | Export recall terminology and threshold decision denominators | Correct reporting |
| R4-P2-02 | P2 | Rotation dependence, nested flood strata and unsupported universal efficiency claims | Report paired heterogeneity |
| R4-P2-03 | P2 | degimpact terminology, component counts and inferred routing | Standardize provenance wording |

In particular, degimpact captures broader anthropogenic influence. Class x denotes exclusion from basin delineation, while u denotes no influence. Calling these dam-regulation or headwater classes overstates the metadata. [essd.copernicus.org](https://essd.copernicus.org/articles/13/4529/2021/?utm_source=chatgpt.com)

**Active Phase 2B P0 findings: 0, conditional on recording the holdout ruling.**

# 7. Final release conditions

I authorize Phase 2C development and remote qualification under five conditions.

1. **Freeze the revised eligibility ledger** and enforce immutable development cutoff ceilings across acquisition, auditing and materialization.
2. **Establish corrected L0 reference panels** with deterministic USGS resolution, LamaH provenance sensitivities and origin-specific FeederBW weather graphs for strict historical replay.
3. **Preregister the eight-family scaling estimands and mechanistic controls** before examining L2 validation outcomes.
4. **Separate point forecasting, layout choice and budget sufficiency** as three distinct decision endpoints, retaining replay and fixed-layout controls.
5. **Qualify full-window, three-seed D4 and L2 resource consumption** before broad GPU dispatch. Keep NOAA GHCNh and eligible confirmation windows sealed.

The project has earned its next scale transition. The strongest prospective Nature-level contribution is a predictive account of how **signal dimensionality, physical heterogeneity, observation reliability and the chosen service objective jointly determine sensing requirements**.

The hydrology replication supplies the strongest positive evidence. FeederBW supplies the counterexample needed to prevent the theory from becoming overly universal. Phase 2C should deliberately test both.

**VERDICT: milestone_passed**

Phase2B_release_probes.py

ChatGPT 可能会出错。请核查重要信息。

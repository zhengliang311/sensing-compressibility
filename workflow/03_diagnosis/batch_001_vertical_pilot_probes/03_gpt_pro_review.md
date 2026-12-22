01_handoff(8).md文档05_plan_fidelity_and_integrity_audit(20261222-044109).md文档pilot_summary.md文档ROADMAP(4).md文档

Please conduct a deep, Nature-referee-level scientific and architectural review of Round 1 (batch_001_vertical_pilot_probes) for sensing-compressibility on GitHub https://github.com/zhengliang311/sensing-compressibility.git (branch main, pushed commit 8e98d18736b9cab97f20013e77aa7770f2906de3). Read the four attached documents (01_handoff.md, 05_plan_fidelity_and_integrity_audit.md, pilot_summary.md, ROADMAP.md) and inspect sensingcompress/v2/ as needed. Answer all 5 strategic questions in 01_handoff.md directly (especially Q3 mismatched-risk forecasting vs graph prior, Q4 EPA precision(0.40) generalization & MI vs P2 sentinel gap, Q5 geographic-cluster resilience, Phase 2-3 US+EU 4-domain 3-scale + NOAA ISD E1 protocol critique, and Round 2 vs immediate Phase 2 scale-out verdict). Structure your verdict with explicit P0/P1/P2 findings and a clear decision tag (milestone_passed / targeted_round2_recommended / fix_required).

# Round 1 — Independent Tier-W Scientific and Architectural Review

**Decision tag: targeted_round2_recommended**

**Authorize one focused local Round 2. Hold the immediate 24-configuration Phase 2 launch. Keep all final tests and E1 sealed.**

I reviewed all four attachments against [commit 8e98d18736b9cab97f20013e77aa7770f2906de3](https://github.com/zhengliang311/sensing-compressibility/commit/8e98d18736b9cab97f20013e77aa7770f2906de3), inspected the implementation, and independently analyzed both the current results and the archived pre-fix results.

The complete review contains the mathematical derivations, numerical findings, source references, proposed experiments and release criteria.

- Sensing_R1_Referee_Review.md — Full scientific and architectural review.
- Sensing_R1_checks.py — Executable independent ledger verification and mathematical probes.

## 1. Executive assessment

Round 1 establishes a credible experimental foundation. Its most promising scientific contribution is the emerging distinction between **signal compressibility, sensor observability, reconstruction accuracy and the predictability of future service**.

These quantities can diverge substantially. Understanding and predicting that divergence could support a stronger paper than demonstrating another placement algorithm's average superiority.

### Independent verification

| Verification | Result |
| --- | --- |
| CSV rows reconciled against JSON | 6,088/6,088 |
| CSV fields matched | 116,136/116,136 |
| Finite numerical JSON entries | 82,657/82,657 |
| Forecast curves independently recomputed | 288/288 |
| Pareto comparison groups verified | 396/396 |
| Independently executable repository tests | 29/29 passed |
| Additional synthetic mathematical probes | Passed |
| Disconnected-network D2 failure | **Reproduced** |

The remaining 12 tests require the private NPZ splits. I could not independently reproduce those tests, the original split checksums or the complete 197-second pilot. I found no direct locked-outcome access in the reviewed production fitting path.

### Severity assessment

| Priority | Finding | Disposition |
| --- | --- | --- |
| **P0-1** | Historical panel eligibility and PeMS provider estimates compromise prospective confirmation | Rebuild confirmation cohorts using cutoff-only information |
| **P0-2** | Hard-coded nonnegativity, graph symmetrization and disconnected-component solver failure | Correct before transferring to new domains |
| **P0-3** | Service estimand, scaling law and E1 success criteria remain insufficiently specified | Freeze before confirmation |
| **P1-1** | Q3 conflates reconstruction covariance with predictive risk | Implement mismatched-risk and mask-aware comparisons |
| **P1-2** | EPA fusion comparison is confounded by simultaneous architectural changes | Run a crossed placement–decoder experiment |
| **P1-3** | Geographic resilience conclusions depend on budget weighting and one outage center | Evaluate multiple exogenous footprints |
| **P1-4** | Multilayer attribution and nonlinear-gain claims exceed current evidence | Add matched controls and independent temporal folds |
| **P2** | Reporting precision, uncertainty, computational scaling and checkpoint architecture | Resolve during Round 2 and L1 qualification |

The P0 findings are prospective release blockers. They do not invalidate the existing pilot arithmetic.

---

# 2. Q3 — Should reconstruction covariance and risk forecasting be separated?

**Yes. This should become a central theoretical contribution.**

However, the proposed correction does not guarantee that graph-based forecasts will outperform LW.

### The correct mathematical identity

Let standardized observations be $z=D^{-1}(Y-\hat\mu)$, and let $H_S$ select the available retained sensors.

For reconstruction covariance $A=\tilde\Sigma_{\mathrm{rec}}$, define the deployed gain

$$
B_A=AH_S^\top(H_SAH_S^\top)^{-1}.
$$

Let $M=\mathbb E[zz^\top]$ represent the deployment second moment in training-standardized coordinates.

The correct linear reconstruction risk is

$$
\boxed{
R_M(B_A)=
\operatorname{tr}\left[
Q(I-B_AH_S)M(I-B_AH_S)^\top
\right]
}
$$

where $Q$ incorporates physical-unit scaling and the evaluation targets.

Your proposed expansion is mathematically correct inside the trace, with the two cross terms combined by trace symmetry.

More importantly, defining $B_M$ as the optimal linear gain under $M$, we obtain

$$
\boxed{
R_M(B_A)=R_M(B_M)+
\left\|Q^{1/2}(B_A-B_M)
(H_SMH_S^\top)^{1/2}\right\|_F^2
}
$$

This separates the optimal linear risk from the excess risk caused by covariance mismatch.

The implication is important. Evaluating the graph gain under LW can only increase the corresponding uncalibrated, same-mask LW optimum. Whether that increase improves forecasting depends on the actual deployment distribution.

### What the current results reveal

I calculated the relative decline in P2 sentinel RMSE between the smallest and largest tested budgets. This diagnostic is invariant to scalar $\kappa$ calibration.

| Panel | Actual decline | Graph forecast | LW forecast |
| --- | --- | --- | --- |
| M25 | 22.77% | 53.14% | 53.14% |
| TAMU | 96.67% | 84.14% | 84.14% |
| EPA | 33.83% | **17.39%** | 42.57% |
| PeMS | 40.94% | **19.82%** | 61.71% |

The graph forecasts are too flat on both active panels. LW forecasts decay too rapidly. No scalar correction can repair these shape discrepancies.

There are three additional findings.

- EPA graph forecasting actually beats LW on **six of eight sentinel placement curves**.
- PeMS graph forecasting beats LW on the P2 full-network and unretained views.
- PeMS graph forecasting has a much smaller worst underestimate than LW, **0.512 versus 4.958**, despite its worse overall curve RMSE.

Consequently, the negative finding depends on the placement, evaluation population and decision objective.

### An additional theoretical opportunity

The existing uptime inflation has a precise interpretation.

For independent availability indicators $m_j$ with uptime $u_j$, define $x_j=m_jz_j/u_j$. Then

$$
\operatorname{Cov}(x)=
C_{SS}+
\operatorname{diag}\left(
C_{jj}\frac{1-u_j}{u_j}
\right).
$$

This is exactly the covariance used by the current uptime-adjusted forecasting calculation.

It describes the optimal fixed linear predictor operating on rescaled, zero-filled observations. Actual D1 adapts its gain to each observed mask. Under matched moments and exogenous masks with fixed target weighting, mask-aware reconstruction can achieve lower expected risk.

I verified this distinction numerically in the companion script.

**Round 2 should compare five forecasts** under identical placements and evaluation objectives.

1. Current graph posterior.
2. Current LW posterior.
3. Graph gain evaluated under LW second moments.
4. Explicit mask-averaged mismatched risk.
5. Historical out-of-fold replay using the actual D1 decoder, including clipping.

The fifth is a particularly important practical baseline.

The theoretical identity is established mathematics. The publication opportunity lies in connecting covariance mismatch, availability, graph structure and prospective sensor-budget decisions.

---

# 3. Q4 — Why does MI beat P2 on sentinels, and what happened to EPA?

## 3.1 Correcting the placement comparison

The independent recomputation gives the following results.

| P2 wins against | Sentinel | Full network | Unretained |
| --- | --- | --- | --- |
| Random | 30/35 | 35/35 | 35/35 |
| Physical degree | 34/35 | 35/35 | 35/35 |
| Spatial coverage | 32/35 | 32/35 | 32/35 |
| Legacy QR | 30/35 | 35/35 | 35/35 |
| Weighted QR | 28/35 | 34/35 | 34/35 |
| **MI** | **21/35** | **30/35** | **30/35** |

The distinction matters. P2 is the strongest broad candidate, but MI remains a genuinely competitive method.

### Why the sentinel gap appears

The current P2 objective rewards total physical variance reduction, including the direct benefit of measuring high-variance sensors.

MI is invariant to per-site rescaling and evaluates shared information among candidate sites. The implementation also excludes sentinels from its MI universe.

Neither method directly optimizes the reported fixed-sentinel objective.

Furthermore, full-network and unretained squared-error totals coincide to numerical precision for deterministic D1 placements on M25, TAMU and PeMS. Those two views provide highly dependent evidence.

I recommend retaining three A-optimal variants.

| Variant | Objective |
| --- | --- |
| P2_phys | Physical-unit network error |
| P2_std | Equal standardized site error |
| P2_target | Explicit known-target or sentinel-weighted error |

Keep P2_phys as the operational primary when absolute physical errors determine service costs. Introduce P2_std as an essential mechanism ablation.

## 3.2 EPA — the archived results change the diagnosis

**This is one of the most consequential findings in the review.**

I inspected [before_cycle_1.zip](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/before_cycle_1.zip).

| EPA result | Before Cycle 1 | Current |
| --- | --- | --- |
| Selected covariance | Covariance 0.50 | Precision 0.40 |
| Inner MSE | **25.1887** | 26.2486 |
| Pure LW inner MSE | 29.7941 | 29.7941 |
| P2 validation RMSE | **3.8393** | 4.0093 |
| Random validation RMSE | 4.1200 | 4.1191 |

The old winner actually achieved better inner and outer results.

The apparent inner-versus-outer reversal therefore does not exist against that historical comparator.

Several things changed simultaneously.

- The physical-layer weight decreased from 0.6792 to 0.2710.
- The stability-layer weight increased from 0.0020 to 0.1835.
- Covariance 0.50 disappeared from the new search grid.
- The P2 ranking and D1 covariance changed together.

The current precision winner improves over current covariance 0.40 by only **0.96% in inner MSE**.

The _corr() operation deserves an ablation, but it restores standardized marginal variances to one. Its potential harm comes through changes in gains and dependence structure. The evidence does not establish diagonal over-shrinkage.

### The decisive Round 2 experiment

Cross four placement covariance choices with four decoder covariance choices.

$$
\{\mathrm{LW},\ \mathrm{Prec}(0.40),\
\mathrm{Cov}(0.40),\ \mathrm{Cov}(0.50)\}
$$

This produces a $4\times4$ experiment under frozen graph weights, identical masks, chronological folds and common budget weights.

It separates placement effects, decoder effects and their interaction.

## 3.3 A further finding — EPA's ranking reverses under budget weighting

I independently integrated sentinel RMSE over the achieved retention fractions using trapezoidal weighting.

| Panel | Original P2 | Original MI | Integrated P2 | Integrated MI |
| --- | --- | --- | --- | --- |
| M25 | 55.498 | **54.208** | 53.954 | **52.083** |
| TAMU | **0.936** | 1.346 | **0.401** | 0.533 |
| EPA | 4.009 | **3.898** | **3.688** | 3.762 |
| PeMS | **31.253** | 32.308 | **28.325** | 29.482 |

EPA MI wins the first four budgets. P2 wins the final four.

This sensitivity directly changes the scientific interpretation. Preserve the original results and prospectively freeze the operational budget distribution.

---

# 4. Q5 — Should geographic-cluster resilience receive a new algorithm?

**Yes. Implement one lightweight expected block-dropout method.**

The current geographic result is scientifically interesting, but it is too sensitive to become an established mechanism claim.

### Independent sensitivity analysis

| M25, 30% outage | Original P2 | Original P4(.05) | Integrated P2 | Integrated P4(.05) |
| --- | --- | --- | --- | --- |
| Random | **57.086** | 57.764 | **54.419** | 55.068 |
| High leverage | 58.234 | **57.744** | 55.140 | **54.610** |
| Geographic | **67.217** | 67.446 | 65.881 | **65.682** |

P4(.05) actually beats P2 on seven of eleven geographic budgets. Its geographic ranking reverses under integrated weighting.

The headline 49% reduction in leverage-outage degradation corresponds to only a **0.84% improvement in absolute post-outage RMSE**, accompanied by higher normal-service error.

The existing geographic experiment also uses one center and removes a fixed fraction of each placement's installed sensors. Consequently, different placements can experience different physical outage footprints.

### Recommended block-aware objective

Generate exogenous outage footprints $F_\omega$ independently of the selected placement.

Define

$$
J(S)=
\sum_\omega a_\omega
\operatorname{tr}\left(
W C_{V\mid S\setminus F_\omega}
\right).
$$

With scenario-specific posterior $R_\omega$, the exact greedy marginal gain under this surrogate is

$$
\boxed{
\Delta_j=
\sum_{\omega:j\notin F_\omega}
a_\omega
\frac{R_{\omega,:j}^{\top}WR_{\omega,:j}}
{R_{\omega,jj}}
}
$$

Include normal service as a scenario, and evaluate on geographically disjoint centers and radii.

This gives a principled extension of the existing Schur architecture without requiring an immediate expensive minimax optimizer.

A persistent failure under spatially correlated outages could itself become a strong finding, once it survives multiple footprints, alternative budgets and independent networks.

---

# 5. Phases 2–3 — Dataset matrix and E1 critique

The proposed matrix is ambitious and potentially valuable. Its principal statistical weakness is treating 24 related configurations as 24 independent experimental systems.

## 5.1 Phase 2 admission requirements

| Domain | Major risk | Required correction |
| --- | --- | --- |
| Traffic | Provider imputation and incompatible time resolutions | Observed-only PeMS sensitivity and matched 15-minute comparison |
| Air | Scheduled missingness, duplicate monitor summaries and limited eligible scale | Freeze monitor eligibility, aggregation and sampling rules |
| Power | Synthetic versus operational systems, signed flow, bus versus sensor counts | Separate cohorts and verify measurement definitions |
| Hydrology | Catchment containment, routing direction and changing providers | Validate directed reach connectivity and common temporal support |

Several primary-source checks reinforce these concerns.

- **PeMS:** Positive pct_observed can still include imputed lane measurements. Require 100% coverage plus applicable lane flags and sample-quality checks for the observed-only analysis. [Traffic Data Downloads](https://pems.dot.ca.gov/?utm_source=chatgpt.com)
- **EPA:** AQS permits multiple daily records per monitor. EPA reported 1,069 PM2.5 reporting sites during 2019–2021, before training eligibility restrictions. A uniform thousands-of-sites ladder may be infeasible. [US EPA](https://aqs.epa.gov/aqsweb/documents/data_api.html?utm_source=chatgpt.com)
- **Power:** ACTIVSg's 2,000 and 10,000 designations refer to buses. Verify the number of actual eligible load signals. Operational power products can also include signed flows and imputation. [electricgrids.engr.tamu.edu](https://electricgrids.engr.tamu.edu/activsg-time-series-data/?utm_source=chatgpt.com)
- **Hydrology:** EStreams provides a catalogue and catchment hierarchy. Its containment relationships require processing into adjacent routed gauge relationships. NHDPlus also contains flow divergences. [nature.com](https://www.nature.com/articles/s41597-024-03706-1?error=cookies_not_supported&code=fa7838ff-4b22-46a8-b8e3-196ce58ec18e&utm_source=chatgpt.com)

The [current materializer](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/materialize_dev_splits.py#L179-L227) symmetrizes topology and sets nonnegative=True universally.

Applying this unchanged would discard directed hydrological structure and incorrectly clip negative temperatures and signed power flows.

## 5.2 Scaling-law design

Separate two different scaling mechanisms.

1. **Fixed geographic extent, increasing sensor density.**
2. **Increasing geographic extent, approximately fixed density.**

Combining them confounds physical correlation length, network geography and sampling density.

Require leave-network-out and leave-domain-out validation, and a genuine L0–L1 fitted prediction of L2.

Compare the proposed power law against constant sensor count and constant retention fraction. Define infeasible thresholds and nonmonotonic service curves explicitly.

One predicted $q^*(\epsilon)$ cannot determine a complete retention–service curve.

## 5.3 NOAA E1 protocol

I strongly support the co-located multi-physics experiment, subject to five changes.

1. Select East Asia or Australia prospectively. Canada remains within North America.
2. Pin the exact weather data product. NOAA identifies GHCNh as the successor to ISD. [ncei.noaa.gov](https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database?utm_source=chatgpt.com)
3. Use identical stations and paired common masks for the controlled comparison, alongside variable-specific operational availability.
4. Separate the hypothesis of higher wind bandwidth from the hypothesis of greater nonlinear prediction gain. Turbulence may introduce irreducible uncertainty.
5. Commit numerical Level 2 predictions before examining E1 signal histories. Then conduct Level 1 frozen-pipeline fitting on 2018–2021 and one-shot evaluation on 2022–2024.

The strongest conceptual requirement is that a scaling law using only $N$ cannot distinguish pressure, temperature and wind on identical station networks. Variable-specific predictions require independent explanatory descriptors or separately preregistered physical hypotheses.

---

# 6. Round 2 execution decision

I recommend the following bounded sequence.

| Work package | Priority | Release condition |
| --- | --- | --- |
| Training-only eligibility and PeMS observation tiers | P0 | Traceable membership and measurement provenance |
| Signed-variable and disconnected-network handling | P0 | Passing numerical regression tests |
| Q3 mismatched-risk and availability-aware comparison | P1 | Correct identities and frozen prospective predictions |
| EPA crossed covariance experiment | P1 | Placement and decoder effects separately identified |
| P2 physical, standardized and target-weighted controls | P1 | Matched objectives and rotated sentinels |
| Geographic block-dropout pilot | P1 | Independent hazard evaluation |
| Minimal local D4 prototype | P2 | Causality, masking and matched-compute verification |
| Representative L1 resource qualification | P2 | Verified memory, runtime and numerical parity |

**Do run the small D4 prototype.** Keep it subordinate to the scientific identification work. D3's current 7/29 wins provide insufficient evidence for a large nonlinear advantage.

There is also an immediate computational concern. At $N=10,000$ and $b=7,000$, the current D3 factor and gain require approximately **8.51 GB** in float64 for one prefix. Six cached core prefixes require approximately **17.22 GB**, before graph matrices, training designs and solver workspaces.

Full-scale dispatch should follow resource qualification.

## Final editorial judgment

The most promising breakthrough is a prospective theory of **when a compressible infrastructure network can actually deliver reliable service with fewer sensors**.

Round 1 already contains evidence that representation quality, placement quality, predictive-risk calibration and resilience can move independently. Round 2 should turn these discrepancies into testable mechanisms.

A credible negative graph-fusion result, spatial-resilience limitation or nonlinear ceiling remains publishable scientific evidence. None should become an artificial requirement for another optimization cycle.

**Final ruling — targeted_round2_recommended**

- **Round 1 historical pilot:** Accept as a development baseline.
- **Focused local Round 2:** Proceed.
- **Immediate 24-configuration Phase 2 dispatch:** Hold.
- **Locked future tests and NOAA E1:** Remain sealed.

Sensing_R1_Referee_Review.mdSensing_R1_checks.py

ChatGPT 可能会出错。请核查重要信息。

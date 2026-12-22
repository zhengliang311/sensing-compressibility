# Sensing compressibility | Round 1 independent scientific review

**Decision — `targeted_round2_recommended`**  
**Scope — `batch_001_vertical_pilot_probes` · [main at 8e98d18736b9cab97f20013e77aa7770f2906de3](https://github.com/zhengliang311/sensing-compressibility/commit/8e98d18736b9cab97f20013e77aa7770f2906de3) · 22 December 2026**

Authorize one bounded local development round and data-access planning. Hold the full 24-configuration launch, the original future windows and acquisition of the blind weather data. Retain the Round 1 record unchanged. A clean null for graph fusion, redundancy or nonlinear gains is an acceptable scientific result.

**Three results change the interpretation.** The old EPA winner was covariance 0.50 and outperformed the new winner on its own inner score as well as the reported outer score. Reweighting the existing budget points by their coverage reverses the EPA P2–MI ranking and the M25 geographic P2–P4(0.05) ranking. On PeMS, the better P2 curve forecast makes the larger worst underestimate.

## Editorial assessment

The strongest paper would tell infrastructure operators **when historical compressibility predicts how many sensors they can remove at a specified service standard, and when that inference fails**. It would separate representation, observability, reconstruction loss, and decision risk. A ranking across four fixed validation panels currently establishes none of the general laws in the roadmap. Two panels are traffic. One is synthetic power. No pilot panel tests hydrology.

The code makes reproducible progress on physical isolation, masked D1 solves, consistent placement comparisons and documenting negative findings. The main scientific risk is treating four different objectives as equivalent. Adaptive representation maximizes projection energy. P2 reduces modeled total variance. Inner covariance selection minimizes masked error on unretained sites for a few random layouts. The headline forecasts target service at one fixed sentinel set on a selected layout. Each can improve while another worsens.

A general-audience contribution needs an **out-of-family prediction with consequences**. Demonstrate which networks permit reliable budget selection, including abstention when a target is unattainable, under realistic observation and failure processes. Generic mismatch identities, posterior-trace minimization, Gaussian information placement and robustness already have precedents in [Esnaola, Tulino & Poor](https://iris.unina.it/handle/11588/675508), [Alexanderian et al.](https://doi.org/10.1137/130933381) and [Krause, Singh & Guestrin](https://www.jmlr.org/papers/v9/krause08a.html). I would prioritize a cross-network mechanism paper for *Nature Communications*. For *Nature Cities* add urban service distribution, dependence on location and practical consequences. For *Nature Machine Intelligence* establish a methodological gain against strong, equally informed methods.

## Scope and verification

I matched the [handoff](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/01_handoff.md), [integrity audit](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/05_plan_fidelity_and_integrity_audit.md), [summary](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_summary.md) and [roadmap](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/ROADMAP.md) to the four supplied copies, allowing for line endings. I read the [local re-audit](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/02_codex_reaudit.md), the modules, both scripts, tests, the [current ledger](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_results.json) and the [archived pre-fix results](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/before_cycle_1.zip). I verified Git blob identities for the fetched review files.

| Check | Result | Limit |
|---|---|---|
| Current CSV–JSON consistency | 6,088 rows, 116,136 matching fields, 82,657 finite numeric JSON entries | Checks agreement of exported artifacts |
| Independent recomputation | 288 forecast curves and 396 groups of Pareto labels matched | Uses exported validation scores |
| Repository test subset | 29 passed, 12 data-dependent cases excluded | Eight loader and four split-content cases require local NPZ files |
| Additional tests | White-noise result reproduced, mismatch and dropout identities checked, D2 failure reproduced | Constructed examples |
| Original run | Team reports 41 passes, 12 split digests and 197.06 s | Private files and original timing unavailable for independent verification |

The companion `Sensing_R1_checks.py` reads only committed results and runs small synthetic probes. It takes the repository root as its argument. I did not rerun the private-data pilot, access final outcomes, acquire E1 data, modify the repository or submit jobs.

## Findings by severity

Severity codes below concern review priority. Placement names such as **P2 placement** refer to methods.

| ID | Finding | Required disposition |
|---|---|---|
| P0-1 · confirmation | Legacy membership uses post-cutoff information in M25, TAMU and EPA. PeMS contains estimates of uncertain temporal provenance. | Limit the pilot to the historical panel. Rebuild eligibility and provenance for confirmatory panels or explicitly narrow the claim. |
| P0-2 · transfer | Current materialization forces nonnegative signals, symmetrizes physical adjacency and does not persist stable site IDs. A disconnected component can cause D2 failure. | Require variable-aware input contracts, stable ID maps and topology tests before applying this path to new networks. |
| P0-3 · scientific freeze | The deployed-risk claim, service threshold, weighting, fallback and E1 success definitions remain underdetermined. | Lock estimands, predictions, tolerances and failure rules before confirmatory scoring. Keep the existing forecast tagged as a surrogate. |
| P1-1 | Mismatch, uptime approximation, clipping, layout and calibration interact in Q3. | Run the factorial comparison in Section 1 below. |
| P1-2 | The EPA comparison changes several components. MI and P2 have different target populations. | Use common folds, matched rankings and decoders, target rotations and fixed weights. |
| P1-3 | One geographic center and a placement-dependent footprint confound outage comparisons. | Cross exogenous failure maps, scenario-aware placement and out-of-map evaluation. |
| P1-4 | Multilayer attribution, scale independence, nonlinear gains and sample-complexity claims exceed the evidence. | Add graph-free, spectral, temporal and negative controls, then audit transfer at the family level. |
| P2-1 | Several summary claims obscure their denominator or dependence. | Report comparator, view, budget distribution, absolute changes and uncertainty together. |
| P2-2 | Dense kernels, repeated prefixes and a combined result writer risk expensive failures. | Profile, checkpoint and enforce memory limits before broad scheduling. |

I found no direct future-outcome read in the reviewed production fitting path. These P0 findings restrict **future use**. They do not invalidate the historical CSV arithmetic. [The runner](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/run_vertical_pilot_probes.py#L403-L454) prepares each panel before attaching its validation set. The [file tests](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/tests/test_v2_vertical_pilot.py#L21-L78) intercept selected Python entry points. They cannot establish system-wide isolation, the historical source lineage or independence of site selection. Preserve the disclosed earlier TAMU aggregate access exception. A fresh cutoff-only reconstruction can improve the design, but historical use of later records should stay in the provenance statement.

## 1. Q3 — Evaluate the deployed gain under a separate risk model

**Adopt the mismatch calculation. It explains a category error and supplies a diagnostic. Better future forecast accuracy remains an empirical hypothesis.** Inner selection preferences alone do not establish a held-out reconstruction benefit.

### What the ledger identifies

The [forecast implementation](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/prior_forecast.py#L9-L84) substitutes a noise-inflated Schur complement for random availability. Two separate factors share the same graph-selected D1 error numerator on a single random inner order. The LW comparator predicts the **same deployed service** using LW's own idealized variance. The code does not compute the deployed graph gain's error under LW. The same factors transfer from one random placement scored at the fixed sentinels to every layout and view.

| P2 sentinels | Graph / LW curve RMSE | Observed fall | Graph fall | LW fall | Inner deployed / LW self RMSE |
|---|---:|---:|---:|---:|---:|
| M25 | 11.654 / 11.654 | 22.77% | 53.14% | 53.14% | 1.000 |
| TAMU | 0.428 / 0.428 | 96.67% | 84.14% | 84.14% | 1.000 |
| EPA | 0.444 / 0.208 | 33.83% | 17.39% | 42.57% | 0.968 |
| PeMS | 6.344 / 4.977 | 40.94% | 19.82% | 61.71% | 1.044 |

Fall is $1-r(b_{\max})/r(b_{\min})$ using actual tested endpoints. It is invariant to any positive scalar calibration. On both active panels the graph curve is too flat and LW too steep. With the shared LW denominator, $\kappa_{\rm LW}/\kappa_{\rm LW,self}$ recovers the final column. PeMS already loses about 4.4% in RMSE on this inner random sentinel criterion despite winning the separate covariance search. The ratio is one inner diagnostic, without an independent uncertainty estimate.

Three other checks matter.

- **Layout dependence.** On EPA, graph forecasts beat LW on six of eight sentinel placement curves. They lose on P2 and P4. For PeMS P2 the graph wins on full-network (2.962 vs 3.647) and unretained (3.689 vs 3.917). Neither active panel supports a universal graph ranking.
- **Calibration dependence.** EPA uncalibrated LW scores 0.177 versus 0.208 calibrated. A post hoc least-squares scalar fitted to validation would leave EPA graph/LW errors of 0.377/0.172 but PeMS errors of 3.384/4.215. These are descriptive scalar lower bounds only. They isolate calibration transfer as a plausible contributor on PeMS. They must never be deployed as fitted values.
- **Decision dependence.** For PeMS, LW's largest underestimate is 4.958 against 0.512 for graph. At an illustrative 27 veh/5 min, LW first predicts feasibility at 202, the first realized crossing is 337 and the graph never predicts a crossing. On M25 both predict 50 veh/15 min at 111 but the observed minimum is 52.194 at 221. These exploratory thresholds show why false feasibility, excess sensors and abstention deserve separate scores.

The scale comparator uses $(1-b/N)s_i^2$ even for excluded sentinels. Under independent sites these targets do not benefit from measuring other sites. The reported 15–28-fold ratio describes LW versus this uncalibrated comparator across four **panels**. Graph's ratio on EPA is only about 7.1. Curve RMSE divided by mean actual P2 service RMSE for LW is approximately 21.0%, 45.8%, 5.2% and 15.9% in the table order. A large ratio to the scale baseline need not yield a useful forecast.

### Correct identity and the limit of the theorem

Condition on all training choices. Let $D=\operatorname{diag}(s_i)$, $z=D^{-1}(Y-\hat\mu)$ and $A=\tilde\Sigma_{\rm rec}$ in standardized coordinates. For scenario $m$, $H_m$ selects **live retained** entries. Let $T_m$ be the diagonal indicator of observed targets in the declared view, $Q_m=DT_mD$ and $n_m=\operatorname{tr}T_m$. Set

$$
B_m=A H_m^\top(H_m A H_m^\top)^{-1},\quad E_m=I-B_m H_m,\quad
M_m=\mathbb E[zz^\top\mid m,\mathrm{train}].
$$

With no live entries set $B_m H_m=0$. For the linear, pre-clamp gain, the physical cell-weighted population MSE is

$$
R_{\rm lin}=\frac{\sum_m\pi_m\operatorname{tr}(Q_m E_m M_m E_m^\top)}
{\sum_m\pi_m n_m}.
$$

The numerator is in physical squared units summed over targets. Use the ratio of expected totals for the pooled-cell target, or condition on the entire realized mask schedule for a finite-window identity. Average per-layout MSEs before taking a square root to match the random-placement convention. Neither $\sqrt{\mathbb E[\mathrm{MSE}]}$ nor a ratio of expectations in general equals expected finite-sample RMSE.

The residual matrix is $I-B_m H_m$, since a bare rectangular gain cannot be subtracted from $I$. Inside the trace the expanded covariance is

$$
M_m-B_m H_m M_m-M_m H_m^\top B_m^\top
+B_m H_m M_m H_m^\top B_m^\top.
$$

The two cross terms give the proposed factor of two **after taking the trace with a symmetric weight**. A shift of the conditional mean contributes $\delta_m\delta_m^\top$ to $M_m$ in addition to covariance. Independent additive observation noise contributes $B_m R_m B_m^\top$ inside the weighted trace when the target is the latent field. Dropout alone calls for changing $H_m$. Do not count it twice.

For a fixed mask, take $B_M=M H^\top(H M H^\top)^{-1}$. Orthogonality gives $(I-B_M H)M H^\top=0$. Expanding around $B_M$ therefore gives

$$
r_M(B_A)=r_M(B_M)+
\left\|Q^{1/2}(B_A-B_M)(H M H^\top)^{1/2}\right\|_F^2 ,
\qquad
r_M(B)=\operatorname{tr}\{Q(I-BH)M(I-BH)^\top\}.
$$

For $M=\widehat\Sigma_{\rm LW}$ this correction can only **raise** the corresponding uncalibrated, same-mask LW optimum. It cannot be assumed to improve the calibrated CSV forecast. The published LW comparator also uses inflated noise. The distinct error from evaluating the **same gain** under two moments is $\operatorname{tr}\{Q E_A(A-M)E_A^\top\}$, which can have either sign. No Gaussian assumption is needed for these linear identities.

A useful additional diagnostic is $1/(A^{-1})_{ii}$, the residual linear variance at an omitted site after observing every other site under $A$. Positive definite LW has its own positive residual. Observing all sites noiselessly gives zero residual on those sites. A covariance blend with a positive definite graph component can raise the implied residual, but neither EPA's normalized precision mixture nor a small pooled $\kappa$ proves a graph-specific physical floor. Compare the implied lower envelopes, high-budget curvature and held-out residuals. Under the published PeMS mask there is zero recorded missingness, so the uptime approximation cannot explain its entire discrepancy.

### Why the current uptime calculation is scientifically useful

Let the live indicators $m_j$ be independent of the centered field with positive uptime $u_j$. The indicators may be mutually correlated. Form $x_j=m_j z_j/u_j$ on installed sites $S$. Under covariance $C$,

$$
\operatorname{Cov}(z,x)=C_{:S},\qquad
K=\operatorname{Cov}(x)=C_{SS}\odot
\left[\frac{\mathbb E(m_i m_j)}{u_i u_j}\right]_{ij}.
$$

For mutually independent failures $K=C_{SS}+\operatorname{diag}(C_{jj}(1-u_j)/u_j)$. This is exactly the covariance in the current uptime formula. Hence its Schur loss is the risk of the best **single fixed linear map on these rescaled zero-filled inputs**. With matched moments, exogenous masks and a fixed target weighting, refitting the conditional gain to each realized mask can only reduce the expected linear loss. The companion checks this on eight masks, including correlated failures. This bound does not automatically carry over to informative target missingness, shifted moments, clipping or the covariance-mismatched deployment. It explains both a useful surrogate and a falsifiable source of bias.

### Minimal Round 2 comparison

1. Fit on several expanding chronological origins inside training. Select graph weights and fusion inside each fit prefix. Produce out-of-fold calibration errors on later blocks with frozen choices and deployment layouts. Keep time and masks together. Reuse a small set of fixed shared random orders and compare policy-matched calibration to the current single-order factor.
2. On identical layouts and budgets compare the two current forecasts, mask-averaged matched graph and LW risks, graph gain evaluated under LW, and a direct historical replay of the full D1 prediction including clipping. Include an uncalibrated version, equally calibrated scale, and the last out-of-fold service curve as strong simple controls. A covariance estimated on forward-filled data targets that constructed field. Test an alternative moment estimate or replay on valid cells.
3. Separate mask effects, gain mismatch, centering drift and clipping one at a time. Use only training mask histories or an explicitly fitted availability model for actual forecasts. A calculation conditioned on the realized validation masks is an explanatory diagnostic. It cannot enter pre-deployment predictions.
4. Store the actual predictions and layout IDs before opening outcomes. Score integrated normalized error, maximum underestimation, threshold false feasibility and excess spend. Compare the selected layout's realized regret. On PeMS, choosing the lowest forecast among the eight method means incurs 0.17% graph versus 0.63% LW average relative regret despite the opposite P2 curve ranking. Treat this as exploratory and define the comparison set prospectively.

## 2. Q4 — Separate placement, target weighting and covariance selection

### Corrected placement results

| P2 has lower D1 RMSE than | Sentinels | Full network | Nominally unretained |
|---|---:|---:|---:|
| Random mean | 30/35 | 35/35 | 35/35 |
| Physical degree | 34/35 | 35/35 | 35/35 |
| Spatial coverage | 32/35 | 32/35 | 32/35 |
| Legacy QR | 30/35 | 35/35 | 35/35 |
| Weighted QR | 28/35 | 34/35 | 34/35 |
| MI | **21/35** | **30/35** | **30/35** |
| P4 at 0.20 | 25/35 | 18/35 | 18/35 |

The best of eight sentinel placements is P2 at 14 budgets, MI at 12, P4 at five, legacy QR at three and weighted QR at one. These are paired descriptive counts on nested prefixes. They cannot be entered as independent Bernoulli trials. Random is the square root of a mean of 20 MSEs. Keep per-order losses to estimate Monte Carlo variability.

| Panel | P2 wins vs MI | Reported equal-point mean, P2 / MI | Width-weighted mean, P2 / MI |
|---|---:|---:|---:|
| M25 | 4/11 | 55.498 / 54.208 | 53.954 / 52.083 |
| TAMU | 5/8 | 0.936 / 1.346 | 0.401 / 0.533 |
| EPA | 4/8 | 4.009 / 3.898 | **3.688 / 3.762** |
| PeMS | 8/8 | 31.253 / 32.308 | 28.325 / 29.482 |

Width weighting is trapezoidal integration of RMSE over achieved $b/N$, divided by the observed range. This post hoc sensitivity uses all points and assumes linear interpolation. Keep the original summary and freeze the decision-relevant budget distribution before future evaluation. M25 has extra points at 372, 492 and 520 near existing high-budget points.

EPA favors MI at 14, 35, 69 and 104 sensors, then P2 at every tested budget from 138 upward. On TAMU almost the entire net mean advantage comes from 23 and 57 sensors. The M25 prior ranks P2 ahead of MI on **11/11** sentinel budgets while the observed order agrees on four. EPA's graph prior predicts P2 ahead on **8/8** while four agree. This provides direct evidence of a deployment-ranking problem in addition to differences in target weights.

### What P2 and MI optimize

For current physical posterior $R$, adding noiseless candidate $j$ reduces diagonal-weighted trace by

$$
g_j(W)=\frac{R_{:j}^\top W R_{:j}}{R_{jj}} .
$$

[Current P2](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/placement.py#L176-L236) takes $W=I$ over **all** sites. It rewards measuring a high-variance site directly and improving other sites. It excludes sentinels as candidates and includes them as ordinary targets. MI computes information between selected and remaining **candidates**, excluding sentinels from both sets. Gaussian MI is invariant under invertible per-site rescaling. It can favor shared structure, but a story about spatial diversity needs selected locations, distance, leverage and overlap diagnostics. The [ledger](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q4_placement_comparison.csv) cannot establish that mechanism.

The full view rewards direct observation. The unretained set changes with the method and can become easier when high-variance sites are selected. For deterministic placements on M25, TAMU and PeMS the full and unretained SSEs agree to roundoff, so the two views supply little independent evidence. EPA at P2 $b=483$ has 1,696.400 extra full-view SSE, 0.445% of the full total, attributable by subtraction to retained cells. The model [clips all predictions](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/decoders.py#L107-L112), even measured values. Audit negative reported values and instrument conventions directly. The aggregates identify the residual discrepancy but cannot certify its cause. Preserve accepted measurements exactly if that is the service definition. Apply bounds only where physically appropriate.

**Minimum matched controls**

- Keep `P2_phys` primary for pooled physical squared error when larger absolute misses really carry higher cost. Add `P2_std` with $W=D^{-2}$ on the physical posterior, equivalently ordinary trace on the standardized posterior. Use only valid nonconstant sites. Score both in both units. Scaling the decoder back to physical units alone does not change placement.
- Add an availability-weighted design and a known-target diagnostic $W_{ii}=1\{i\in H\}\hat u_i$ for sentinels $H$. If those sites are identified to the designer, give MI the same target information via $I(z_S;z_H)$. Withhold evaluation-target identities from targeted optimization in the general-service task. Keep historical signal use explicit. The study is sensor retirement among previously measured sites, unless a separate never-observed-site experiment is added.
- Keep the original seed for continuity. Add reproducible, disjoint geographic or network-stratified sentinel rotations, with layout selection redone for each exclusion set. A small three-rotation screen is adequate for Round 2. Use more comprehensive coverage before publication. Split by persistent site ID, never by an unversioned row position. Model uncertainty using paired time/event blocks and spatial groups, preserving the complete curve in each replicate.

### EPA — the old comparator resolves the apparent contradiction

| Run | Selected fusion at β = 0.01 | Inner MSE | LW inner MSE | P2 outer mean | Random outer mean |
|---|---|---:|---:|---:|---:|
| Archived | Covariance 0.50 | **25.1887** | 29.7941 | **3.8393** | 4.1200 |
| Current | Precision 0.40 | 26.2486 | 29.7941 | 4.0093 | 4.1191 |

**The two runs are ordered the same way on inner and outer scores.** Precision 0.40 beats LW *within the revised grid*. No fixed-layout outer LW-D1 comparison was reported. The original covariance 0.50 was removed from the new search. Current covariance 0.40 scores 26.5040, just 0.96% worse in inner MSE than precision 0.40. The current optimum is at both a weight and a β boundary.

The physical graph weight fell from 0.6792 to 0.2710 and stability rose from 0.0020 to 0.1835. The training procedure, materialization, fusion, placement and decoder changed together. The 0.1700 increase appears at seven of eight budgets, with 79% of the net change concentrated at 14, 35 and 69 sensors. Random's mean changes by only −0.0009. That pattern makes the interaction with selection a leading hypothesis, without identifying a causal factor. PeMS provides a second warning. Its inner winning MSE improves from 1,505.0 to 1,493.5 while the P2 sentinel mean worsens from 29.364 to 31.253.

[The tuning loop](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/placement.py#L73-L114) uses two permutations at 10% and 20%, scoring observed unretained cells. The [75/25 split](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/run_vertical_pilot_probes.py#L49-L77) starts EPA's 366-day holdout on **31 December 2020**. The same interval influences layer choice, fusion choice and calibration. The reported primary target uses different layouts, budgets, sites, weights, chronology and a full-history refit. A change from 2021 to 2022 is plausible. It has not been identified.

[`_corr`](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/placement.py#L49-L70) normalizes the inverse fused precision to unit diagonal. Multiplication by the physical scales then restores $s_i^2$ for the precision model. It can change the gain even though it restores physical marginal variances. If $F$ is the inverse fused precision and $J=\operatorname{diag}(\sqrt{F_{ii}})$, the normalized gain is $J^{-1}B_F J_S$. Log the implied marginal scales, the trace multiplier, precision conditioning and gain norms. Separate this operation from shrinkage and compare normalized and unnormalized gains under fixed layouts.

**Decisive experiment.** Within every training origin lock the panel, graph weights, masks and budget weights. Compare LW, precision 0.40, covariance 0.40 and the archived covariance 0.50 specification on the current graph. Cross each covariance used to select a P2 ranking with each covariance used by D1. Add random and MI anchors. Differences along a row isolate decoder effects, along a column isolate layout effects, and differences of differences measure interaction. Repeat a small subset with old versus new weight-selection procedures refitted at each origin. Never import a weight learned from a later block into an earlier fold. For example, use calendar-aligned EPA origins to score 2020 and 2021 separately from earlier fit prefixes, evaluate by season, coverage and extremes, and choose the simpler model when differences fall inside a predeclared uncertainty or practical margin. Keep LW eligible. Treat 2022 as development after this review.

## 3. Q5 — Geographic resilience needs an explicit failure model

**Test a small block-dropout objective. Keep the hazard contrast as a hypothesis.** The [outage driver](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/run_vertical_pilot_probes.py#L190-L236) uses 20 common random priority vectors, one static ranking of individual leave-one-out trace losses and one full-network geographic medoid. Removing the nearest 30% of installed sites changes the physical radius across placements. It need not produce one connected road segment. A static list of large individual losses need not be the worst joint attack. The pre-outage unretained membership is correctly preserved within each layout.

| M25, 30% loss | P2 / P4(0.05), original mean | P4 wins | P2 / P4(0.05), width-weighted | P2 / P4(0.05), six common decoder budgets |
|---|---:|---:|---:|---:|
| Random | 57.086 / 57.764 | 3/11 | 54.419 / 55.068 | 55.914 / 56.960 |
| High leverage | 58.234 / 57.744 | 8/11 | 55.140 / 54.610 | **56.804 / 57.571** |
| Geographic | 67.217 / 67.446 | 7/11 | **65.881 / 65.682** | **66.998 / 66.672** |

The original mean frontier is correct on its specified grid. At 30% leverage loss, P4(0.05) costs 0.843 normal RMSE and saves 0.489 post-outage RMSE, about **0.84%** of P2's outage level. The roughly 49% reduction concerns degradation relative to two different normal baselines. Under a two-state linear preference over these mean RMSEs, P4 needs weight above about 0.63 on that stress state to win. This is a sensitivity to preferences, unrelated to the design's 0.05 parameter. When the three additional M25 budgets are omitted, 0.10 has lower mean leverage-loss RMSE than 0.05. The strongest current observation is the large **absolute** geographic loss at the chosen center. Even a 10% leverage deletion improves mean P2 sentinel error from 55.498 to 54.384. A model-trace attack need not worsen empirical sentinel loss.

### Proposed block design

Generate exogenous hazard maps $F_\omega\subseteq V$ from physical corridors, substations, river reaches or communication regions before selecting sensors. For a fixed fitted physical covariance $C$ and target weights $W$ define

$$
J(S)=\sum_\omega a_\omega\operatorname{tr}(W R_\omega),\qquad
R_\omega=C_{V\mid S\setminus F_\omega},\qquad \sum_\omega a_\omega=1.
$$

Include the no-failure scenario. For a candidate $j$ the exact one-step reduction for this finite, noiseless, matched linear surrogate is

$$
\Delta_j=\sum_{\omega:j\notin F_\omega}a_\omega
\frac{R_{\omega,:j}^\top W R_{\omega,:j}}{R_{\omega,jj}} .
$$

Skip zero-variance terms. Update each surviving scenario with a rank-one Schur step. This justifies greedy increments only. It gives no generic global optimality or submodularity guarantee. For multiple masks, a cheaper fixed-map alternative replaces the diagonal inflation by $C_{SS}\odot\operatorname{Cov}(m/u)$ from Section 1. Validate the surrogate with mask-aware replay. Never equate an additive spatial noise model with a realized block deletion without its assumptions.

For a local screen use a small preselected set of shared training centers and radii plus disjoint test centers, matched fixed-area and fixed-count stress, a normal-loss cap, and at most one robust alternative. Start with the expected loss. Report a worst-region or upper-tail loss separately and consider minimax only if such a threat is operationally justified. Benchmark P2, P4 and a simple geographically dispersed backup. Share natural uptime patterns, record effective fraction lost and radius, weight target populations explicitly, and evaluate absolute service and degradation. For all placements, separate design scenarios from evaluation maps and pair uncertainty across both time blocks and centers. An all-method loss under geographic failure is scientifically useful if it persists on genuinely independent footprints.

## 4. Phases 2–3 — Redesign the matrix as a set of related tests

### Phase 2 panel contract

Call the regions **US and Europe, including the UK**. Retain the proposed 24 cells as a coverage plan. They include nested observations, common providers, different physical systems and, for some domains, changes of source between levels. Twenty-four cells do not supply 24 independent draws for estimating a universal exponent. Define eight nominal region–domain families, track actual parent-network and provider IDs, and analyze additional real DSOs as separate transfer cohorts.

1. Build a cutoff-stamped inventory for **every** primary panel, including the legacy four. Use only information available by the relevant fit date for eligibility, quality rules, sensor metadata, geometry, topology, normalizers and graph features. Preserve physical IDs, relocations, site-to-row maps, source file versions, time conventions and graph hashes. Never drop sites for low future coverage. Report attrition, hours without targets, mask coverage and outcome-free reasons for infeasible panels.
2. Score what would have been available by a declared decision deadline. Same-row timestamps alone do not imply simultaneous availability. Distinguish historical reconstruction from real-time operation. Fix UTC conversions, local-day windows, daylight-saving duplicates, units and resampling coverage. Record *observed*, *mixed*, *imputed*, *absent*, *not scheduled* and *rejected* separately where supported. Treat unknown flags explicitly.
3. Give each network a native-resolution primary and a predeclared aggregation sensitivity where feasible. Compare 5- and 15-minute traffic at 15 minutes, half-hourly and hourly load at an hour, and daily air or discharge at daily support. Sum counts, integrate or time-average rates according to the target, and avoid converting missing intervals into zero. Run within-network time aggregation before attributing low rank to physics. Lags 1, 2 and 4 mean 5–20 minutes on PeMS and 1–4 days on EPA. Include matched physical durations and seasonal or clock-only baselines.
4. Report both physical service and a dimensionless comparison, e.g. RMSE divided by the training RMS scale of the same frozen target population. Distinguish pooled-cell and equal-site loss, high-error tails, day/night, extreme events and low-availability regions. If missingness is informative, the observed-cell result covers that measured population only. Add artificial masks to well-observed blocks for a controlled comparison.

| Domain | What threatens comparability | Admission test |
|---|---|---|
| Traffic | [Caltrans](https://pems.dot.ca.gov/) defines percent observed over lane points. Total flow is normalized to good samples. The pilot PeMS panel is numerically complete despite 49.57% training and 32.91% validation cells with zero reported coverage. | Use the historical file schema. Primary sensitivity requires 100% observed, applicable lane flags, valid lane configuration and a sample-quality floor. Call it observed-only five-minute aggregates. Compare positive coverage and as-published. Rebuild inputs, graphs, selection, calibration and labels. Keep a common-support scoring contrast and a separate coverage analysis. Audit M25 duplicate reports, missing days and calendar logic. |
| Air | [EPA AQS](https://aqs.epa.gov/aqsweb/documents/data_api.html) may include multiple local-day summaries per monitor. [EPA's national overview](https://nepis.epa.gov/Exe/ZyPURL.cgi?Dockey=P101APFR.TXT) counts 1,069 reporting sites in 2019–21, including intermittent instruments. L0 already has 689. | Freeze monitor/POC priority, sample duration, exceptional-event and standard deduplication, completeness and 88101 versus 88502 policies. Compare a single-parameter cohort. Audit [daily averaging](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/materialize_dev_splits.py#L167-L176) for repeated records. Report support before promising thousands of sites. Align EEA station types, pollutant definition and time base. |
| Power | [ACTIVSg](https://electricgrids.engr.tamu.edu/activsg-time-series-data/) labels 2,000 and 10,000 **buses**. Check whether 1,125 represents active loads from the first case. SimBench, synthetic transmission and real distribution are distinct settings. | Unit of analysis must be consistent. Separate transformer, station and feeder. Preflight [UKPN access](https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-primary-transformer-power-flow-historic-half-hourly-epn/information/) and [NGED products](https://dso.nationalgrid.co.uk/resource-centre/data-centre). Check signed MW, MVA, import/export, derivation and imputation for the exact feed. Keep operators separate first. Pooling disconnected operators changes the experiment. |
| Hydrology | [LamaH-CE](https://zenodo.org/records/5153305) is a strong starting point. [EStreams](https://doi.org/10.1038/s41597-024-03706-1) is a catalogue with provider-specific acquisition. Its [hierarchy file](https://zenodo.org/records/15756335) encodes containment. [NHDPlus](https://www.usgs.gov/ngp-standards-and-specifications/national-hydrography-dataset-nhd-data-dictionary-flowline-value) includes flow splits. | Validate consecutive gauged reaches, basin boundaries, gauge-to-reach mapping, diversions, regulation, travel-time lags and disconnected basins. Deduplicate gauges across Hub'Eau, CAMELS-DE, LamaH and EStreams. Check missing codes and overlapping years. Contrast directed routing, symmetric physical adjacency and distance-only controls. |

[The materializer](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/materialize_dev_splits.py#L179-L227) currently applies `W.maximum(W.T)` and `nonnegative=True`. [Layer construction](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/representation.py#L34-L86) also symmetrizes learned edges. Preserve directed edges separately and use them in a genuinely directed predictor or diagnostic. Retain a symmetric positive semidefinite Laplacian where the method requires it. Passing arbitrary asymmetric matrices to a symmetric eigensolver would be invalid. Make the sign convention per variable. A below-zero temperature or export value would be clipped by the current path. The same problem can affect a D0 log transform on signed observations.

### Establish a scaling test before fitting a law

Separate two interventions within each parent network.

- **Fixed extent, changing density.** Thin a common eligible population at several fractions with paired masks and repeated spatially stratified draws. Fix the geographic evaluation population and specify whether $N$ counts candidate sites or targets plus candidates.
- **Changing extent, comparable density.** Add predefined areas, basins or corridors, preserving sampling rules and temporal support. Treat changes in provider or simulation family as external transfer experiments. Report area, density, effective rank, correlation length, connected components and effective history length.

Predeclare retention $q=b/N$, the common budget grid, the target population and the tolerable normalized error $\epsilon$. For example, for service that must remain acceptable at all larger offered budgets define

$$
q^*(\epsilon)=\min\left\{q_j:\max_{k\ge j} r(q_k)\le\epsilon\right\}.
$$

Alternatively, if the operator can stop at one chosen budget, use the first feasible point and flag subsequent failures. Report left/right censoring at the tested limits, missing internal crossings and the maximum installable fraction after sentinel exclusion. Never substitute the largest budget for infeasibility. A prediction at one $\epsilon$ cannot recover a whole curve. Freeze a functional model or a grid of thresholds, with an explicit interpolation rule. A useful decision score is the fraction of declared feasible cases that actually violate service, accompanied by the number of declarations and the excess sensors on successes.

Compare constant retention, constant sensor count, a parsimonious bounded scaling curve and a power law. Fit to independent development families with leave-parent-network, leave-provider and leave-domain-out checks. Reserve a genuine scale extrapolation test by fitting through L1 and predicting L2. Fit the final candidate once on development after that comparison. Report prediction intervals, family-level signs, leave-one-family influence and failure to extrapolate. Three nested scales give weak curvature diagnostics. E1 sizes inside the original count range test transfer to a new family and domain. Strict extrapolation in $N$ requires that the predicted sizes lie outside the fitting range.

### Phase 3 E1 — two genuinely distinct commitments

Freeze one geographically disjoint region in East Asia or Australia. Canada is in North America. Pin the country list, boundaries, identifiers, report types, product version, time grid, duplicate and relocation policy, variable-specific quality flags, minimum coverage and deterministic smaller-scale or infeasible outcome. The proposed 300, 1,000 and 3,000 counts need training-only eligibility. Keep the roadmap promise of a signed protocol before E1 acquisition. [NOAA describes ISD](https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database) as a multisource archive and [GHCNh](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly) as its successor. Pin a reproducible historical product and record if a change requires a prospective amendment.

**Level 2 first, before seeing E1 signal histories.** Commit all numerical predictions or executable prediction functions of predetermined design inputs, intervals, ordering, baselines and scoring rules. If realized eligible $N$ must be learned, hash the function of $N$ before acquisition and report that conditioning. With only $N$ as input, identical geometry implies identical predictions for pressure, temperature and wind. A variable-specific law needs an independently specified variable descriptor or must leave the direction as a separate physical hypothesis. Results relying on measured E1 rank, covariance, uptime or other signal descriptors belong to a train-informed transfer analysis.

**Level 1 next.** Run the frozen procedure on 2018–21, allowing only deterministic training operations already specified. A fixed adaptive selection rule may fit E1 parameters. Log that as local fitting. Hash the predictions, sensor orders and mask policy before opening 2022–24. Restrict final access to one predeclared scoring path for all registered endpoints. Apply the same freeze to US and European locks, with no feedback across them.

**The co-located test is a paired observational contrast.** Use identical training-selected stations, the same geometric graph, a common simultaneous valid mask for a controlled analysis, and native masks separately for operational service. If joint availability requires looking at withheld variables, the intersection belongs in retrospective scoring or in an explicitly simulated common availability experiment. Never feed hidden target flags to placement or inference. Compare fixed locations across variables before permitting variable-adaptive locations. Pressure reduction conventions, elevation, seasonality, wind height, exposure, calm codes and variable-specific reporting may differ. Re-estimate on train-deseasonalized anomalies. Higher spatial bandwidth and nonlinear predictability are separate hypotheses. Local turbulence may raise irreducible error while leaving little recoverable temporal signal.

| Gate | A falsifiable version to freeze |
|---|---|
| G1 | Set a retention floor or a margin over the training-selected strongest single layer at a matched bandwidth. Include PCA as a strong reference. Distinguish a single-layer tie from fusion success. |
| G2 | Declare the primary target, normalized curve loss, strongest eligible comparator including MI and LW-only P2, required margin, and handling of domains with adverse effects. |
| G3 | Separate absolute service tolerance, false-feasibility control and incremental value over calibrated LW and historical replay. A zero graph weight is an attribution tie. |
| G4 | Choose a positive redundancy policy in training, a normal-service tolerance, an absolute outage benefit and a held-out hazard distribution. Mere membership of the baseline on a frontier cannot pass. |

Specify one primary gate, an ordered testing plan or simultaneous intervals, minimum support, direction and margin, tie/inactive treatment, and the consequence of every failure. Select margins from operational tolerances independent of locked results. One region with three correlated variables remains one external setting. Do not convert a null in one variable into a post hoc subgroup success.

## 5. Round 2 decision and architecture

### Keep the representation claim precise

The [white-noise probe](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/representation.py#L195-L209) is a sanity check. A short proof is stronger. Let $L_\ell$ be positive semidefinite normalized undirected layer Laplacians with norm at most 2. For $L$ layers with the implemented complete interlayer coupling, the $(N+1)$th eigenvalue of the supra-Laplacian is at least $\omega L$ by positive semidefinite addition. A replicated signal lies in the coupling nullspace and has Rayleigh quotient at most 2. Its fraction of energy above the first $N$ modes is at most $2/(\omega L)$. Here that is 0.04, so the 95% bandwidth is at most $N$ for **any replicated field**, under these assumptions. The statistic $1-K/(NL)$ is therefore at least $1-1/L$. The measured 58 modes in both representations yield 0.8067 and 0.0333 respectively. The guarantee depends on coupling, energy tolerance and replication.

[Representation selection](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/representation.py#L93-L175) chooses among single layers and mixtures on one holdout. M25 puts all weight on stability and exactly ties the selected single layer. M25 and TAMU choose pure LW for D1. The recovery from the M25 log blow-up cannot be credited to graph covariance fusion. The adaptive gains over equal weighting are about 1.017, 0.793, 0.230 and 0.047 percentage points in panel order. They coexist with *less than* 95% validation retention on three panels. Include a training PCA frontier, equal-rank random and degree-preserving rewired controls, physical-only, selected single, an ordinary time-of-week predictor and a simple covariance-only model. Test whether signal layers add beyond shared seasonality. Report imputation sensitivity. A full-field carry-forward energy score describes that filled field, including target histories unavailable at deployment.

An operational bridge is the smallest singular value of the sampled basis. For training basis $U$ with orthonormal columns, $z=Ua+r$, $U^\top r=0$, and full-column-rank $HU$, the noiseless subspace estimator $\hat z=U(HU)^\dagger H z$ satisfies

$$
\|z-\hat z\|^2=\|r\|^2+\|(HU)^\dagger H r\|^2
\le (1+\sigma_{\min}(HU)^{-2})\|r\|^2.
$$

This bound describes that estimator only. At $b<K$ it cannot apply without extra structure. For EPA the largest tested budget, 483, is below $K_{\rm optw}=523$. A strong D1 curve there is especially informative about soft covariance structure. Define an effective rank ladder below $b$, log sampled singular values or regularized conditioning, and test whether these add predictive value over rank alone. Distinguish changing sample length from changing missingness by thinning time and masking observations separately on the same parent network. Two graph-active panels cannot identify a sample-complexity law.

### A bounded local run

| Work | Minimum informative comparison | Stop or release rule |
|---|---|---|
| 1. Eligibility and data | Build train-only site and graph manifests. Include PeMS observation tiers and EPA monitor/negative-value checks. | Reject an untraceable physical-measurement claim. Retain any as-published cohort under its own label. |
| 2. Forecast and placement | Prioritize EPA and PeMS, with M25 and TAMU as zero-fusion controls. Use a small common set of chronology-preserving origins, at least low/mid/high budgets and original plus rotated targets. Run the covariance cross and risk diagnostics above. | Require algebraic equality on constructed data, matched information, no forward access, pre-score forecast receipts, and a permanent LW fallback. No requirement for graph superiority. |
| 3. Outages | M25 only. Use fixed footprints, matched counts, disjoint evaluation centers and a small positive redundancy policy chosen in training. | Release a resilience claim only under a predeclared service cap and material absolute benefit. Otherwise keep it descriptive. |
| 4. Temporal ceiling | Small M25 D4 prototype on matched P2 and legacy layouts, adding MI if affordable. Compare instantaneous D1, tuned D3, temporal-only, graph-free and shuffled-graph D4 at identical history and capacity. | Validate masks and chronology first. Escalate compute only for a stable, useful margin at matched cost. D4 can be dropped without blocking a sound linear study. |
| 5. Engineering | Test component coverage, all-missing inputs, no valid targets, duplicate sites, rank deficiency, negative measurements, tied modes and cross-scale identity. Profile a realistic L1 panel. | Require exact small-panel parity, explicit resource limits and a restartable output protocol before broad scheduling. |

Use development data only. For very short PeMS histories, clearly state any inability to obtain independent calendar cycles and extend development data separately if necessary. Repeated tests of the same 2022 or one-week validation do not create new confirmation. Aggregate time-block and spatial-cluster paired differences, keeping methods, budgets and shared hazards paired. Use fold-specific tables or wide uncertainty statements if the number of independent periods is too small. Retain per-block SSEs, valid counts, clipping rates, chosen IDs, masks and scenario IDs. The published aggregate tables cannot reconstruct valid uncertainty for these decisions.

**Decoder design.** D3 wins 7/29 matched budgets, five of eleven on M25, all five at $b\ge368$. Its [fit and smoothing](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/decoders.py#L66-L166) and D1 differ in more than lags. On the same layouts compare an instantaneous ridge, lagged ridge with zero smoothing and lagged ridge with selected smoothing. [The runner](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/run_vertical_pilot_probes.py#L150-L166) compares decoders only at legacy layouts, so a joint P2+D3 advantage is unresolved. For D4 permit current retained observations and causal retained histories with explicit age and masks. Prevent target history and future tokens from entering any layer, including normalization. Train with deployment-like exclusions. Mutate all forbidden cells and verify output invariance. Measure latency, memory, parameter count and variation over matched seeds. A training smoke test on CPU or local GPU is sufficient for Round 2.

**Failure reproduced.** [D2](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/decoders.py#L168-L183) factors $\alpha L + H^\top H$. For two disconnected two-node components, a sensor in just the first and $\alpha=10^{-6}$, Cholesky fails at the fourth leading minor in the companion probe. A component can also lose its last live anchor dynamically. Test both cases. Solve anchored components and define a train-mean fallback elsewhere, or predeclare a ridge with a numerical tolerance and test it as a separate decoder. Audit the [legacy QR rank assumption](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/sensingcompress/v2/placement.py#L143-L173) if sentinel exclusion deletes the support of a mode.

**Resource limit.** At $N=10{,}000$ one float64 square matrix is 0.80 GB. The D3 design width is $4b$, so at $b=7{,}000$ the factor and gain alone occupy 6.272 + 2.240 GB. Six cached core prefixes retain about 17.216 GB before the design, graph matrices, full eigenspaces, missing-feature solves or process copies. Full greedy orders take $O(bN^2)$ work, with $O(N^2)$ per step. Dense eigendecompositions are repeated in the search. Truncate to the maximum requested budget, bound caches and parallel BLAS threads, record peak resident memory and unique mask patterns, and consider dual or low-rank solvers after L0 comparison. Store train-only fits or deterministic recomputation inputs and prediction receipts before outcome access. A job-level restart must never trigger fresh selection on scored outcomes. In particular, the present runner computes forecasts before scoring but [writes them together with outcomes](https://github.com/zhengliang311/sensing-compressibility/blob/8e98d18736b9cab97f20013e77aa7770f2906de3/scripts/v2/run_vertical_pilot_probes.py#L457-L471). Split fitting, sealed prediction export and scoring into independently restartable stages.

**Release decision.** Proceed from Round 2 to a small L1 qualification job per distinct data and topology type. Advance the rest only when source coverage, exactness, resource and outcome-isolation checks pass. Freeze the complete algorithm, budget weights, inference, decision utility, E1 law and failure paths before acquiring E1. Report any scientific null and reduce the corresponding claim. The research opportunity is to predict whether a sensor budget will deliver service, including a defensible warning when the available information cannot support that decision.


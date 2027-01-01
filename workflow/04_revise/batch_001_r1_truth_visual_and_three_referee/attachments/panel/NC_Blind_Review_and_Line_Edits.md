# What sensor budgets can predict

Independent simulated Nature Communications review of *Prospective sensor-network compressibility and its operational limits across infrastructure and environmental systems*.

**Scope.** Mapped to the attached expanded source and bibliography. Numbers after L are one-based manuscript lines including blank lines, and B denotes bibliography lines. All quoted excerpts are exact LaTeX substrings. Suggested text that would add a method or procedure is conditional on verification. The written style cannot establish authorship.

## Senior editor  /  Decision — What sensor budgets can predict

*Simulated blind review for Nature Communications   |   Major revision*

> The most useful result is a change in the answer when the evaluation window changes. All six wind recommendations met their limits over three years combined. Applying the same recommendations to 30-day periods produced 23 failures in 216 assessments.

### What should survive revision

The paper poses two questions. Can we forecast the first tested sensor count that meets an error limit? Can we recommend a count that keeps meeting it over short periods? These questions use different procedures. The most persuasive evidence comes from showing how each fares on the same withheld records.

Keep the negative results in the main text. The US downstream model beat six controls on physical error, yet it lost to a common-mode predictor on standardized error. In France, the stricter rule missed most opportunities to meet the tolerance. Neither result requires a universal law of compressibility.

### Why I would return it before submission

The paper does not yet let an independent reader reproduce a recommendation from a training history. Resolve the scale of the error limit, the fitted forecast distributions, the decision rule and the calibration dates first. These four issues affect interpretation of the central results. The negative outcomes themselves are scientifically valuable.

### Scope and independence

All three referees recommend major revision. This simulated assessment uses the supplied expanded LaTeX and bibliography. The GitHub tree at 419ce2741930 contains a differently titled submission and no matching expanded text or references.bib. The attachments govern every quotation and scientific judgment. No internal reviews or project decisions inform the assessment.

The audit covers the text, all five captions, Table 1, all Methods, three Supplementary Notes and Tables S1–S6. It checks proofs and displayed aggregates. Artwork, logs and raw-data reproduction are outside the supplied record. Style alone cannot identify authorship.

> Part II quotes the source exactly. L counts lines in the expanded text including blanks. B denotes bibliography lines. Proposed wording for missing methods requires verification. The ledger counts each issue once.

## Senior editor  /  Evidence — Which results determine the verdict?

*The primary comparisons retain their original rules. Lower forecast scores indicate better predictions.*

### Forecasts of the first count meeting the error limit

| Evaluation | Scored | Model | Constant fraction | Size only |
|---|---:|---:|---:|---:|
| Development | 180/180 | 0.7630 | 1.9344 | 2.4769 |
| Australian weather | 108/108 | 2.4861 | 2.3896 | 2.3754 |
| US and French rivers | 60/72 | 2.1174 | 1.4594 | 2.9787 |

Table 1, lines 138–149. Values are mean joint log loss in nats. The US and France receive equal weight. In Australia the three fields receive equal weight. The development row excludes the separate US air-quality exercise.

The Australian model lost on average to both references, although it improved log loss for two fields. For rivers the model beat the size-only hazard and had lower Brier loss than both references, but missed the joint requirement against constant fraction. The paired 90% interval for this last log-loss difference was +0.4362 to +0.7395 nats.

### Direction and the cost of changing the objective

Figure 4 and Table S3. On the continental US network the downstream prior gave physical error 0.2744, compared with 0.2803 for the next-best control. The topology rank was 17/26. Standardized error rose to 386.63 from 305.45 for the common signal, exceeding the 1% harm limit. The joint test fails on both grounds even if the physical improvement is robust.

### Can operators rely on the recommended count?

Table 1, lines 153–167. The prespecified limit was 5% failed recommendations. In complete 30-day periods, 348/672 failed in the continental US and 96/168 in France. Across the whole period 21/28 and 5/7 failed, respectively. The two reference policies were ineligible for the gain comparison. Report the failures and the unavailable comparisons separately.

> A useful explanation for general readers   |   In Australia 35 of 348 sites were reserved for evaluation in each rotation. The 70% cap applied to 313 candidates, allowing 219 installed sensors, about 63% of all sites. Neither 70% nor 63% is an estimate of a safe retirement fraction.

## Part I  /  Referee 1 — What the mathematics establishes

*Graph signal processing, statistical learning and placement   |   Major revision*

### Proposition 1 is sound for the identical lift  ·  07, 21

The isometry J maps every x into ker A exactly. Min–max gives a bound of 2 from above on eigenvalue N and a bound of ωλ₂(Lᶜ) from below on eigenvalue N + 1. The stated projector bound gives a missed energy fraction at most [2/(ωλ₂−2)]². Thus ωλ₂ > 2 + 2/√ε suffices for every nonzero x. The convergence concerns the low spectral subspace. The proof needs no assumption about the compressibility of x.

For white noise, the ratio of expected projected energy to expected total energy is k/N for a fixed rank-k projector. This does not compute the expected random first crossing. Define r* by the cumulative energy of a fixed ascending basis and specify treatment of ties. Frame the contribution as a normalization warning in light of earlier multiplex spectral analysis.

### Three quantities measure different properties  ·  07, 22

Counting N physical coordinates removes layer replication. Dividing site deviations by training standard deviations changes the energy being measured. The Texas progression 982 to 154 to 119 is the informative comparison if the basis and threshold are controlled at each step. The entropy rank 9.17 and a 95% graph mode count are different statistics.

Small bandwidth cannot ensure recoverability. Even a one-mode signal is invisible if that mode is supported on an unsampled component. Exact recovery of arbitrary coefficients in a fixed K-mode space requires rank K of the sampled basis. Stability also depends on its smallest singular value. Call the reported statistic graph alignment.

Specify the masked Gram matrix and each layer’s edge construction, normalization, lag symmetrization, screening, tuning loss, search space and tie handling. The concentration formula is valid, but nearly uniform mass on √N sites, with negligible positive tails, gives cσ tending to 1/2 although the occupied fraction tends to zero.

### Placement is a surrogate objective  ·  08

For a fixed weighted trace and exact observations, the update Σ′ = Σ − Σ[:,j]Σ[j,:]/Σ[j,j] gives Eq. 7 directly. Name the initial matrix, positive pivot rule, eligible set and target set. If candidates count as targets, the direct reward qⱼΣ[j,j] survives even under independence. Held-site performance then evaluates a different objective. Greedy selection supplies no global minimum here.

## Part I  /  Referee 1 — From a fit to a forecast

*Forecasting, reconstruction and risk   |   Findings 01–03, 08–10, 15, 17*

### A formula for probabilities does not specify a fitted model

The first differences of the logistic CDF and the residual mass at the cap sum to one. They define a proper categorical target on the tested grid. State the placement names, rotation features, treatment of zero hits, weights, intercepts, link for scale, penalty, tuning splits, fitted coefficients and handling of zero or tiny probabilities. State how training labels from the 17 panels were made comparable to the prediction grid. A 15-panel exception needs its own specification.

Index the location and scale by service, placement and tolerance or specify their interaction terms. Otherwise identical descriptors imply identical forecasts. On a common positive grid and population, crossing the strict limit by budget b implies crossing the looser limit by b. The reported cap probabilities 0.00579 and 0.000000739 violate that order. Preserve the separate frozen scores and tabulate how often the forecasts cross. The paper cannot claim a coherent distribution across tolerances.

### Specify the predictor before naming its advantage

For positive-definite shrinkage and β > 0, the two fusion constructions are reasonable. Define corr, admissible γ, the noise model, treatment of missing inputs and the fallback when no sensor reports. The spatial decoder returns physical estimates after rescaling. Negative weights relax a constraint on the readout of learned features. They need not enable cancellations of raw measurements that all other architectures lack.

### Linear mismatch is exact within its scope

Expanding the quadratic about BΩ cancels the cross term by the normal equations. The excess is nonnegative and zero precisely when gains coincide under positive weights and nonsingular input moments. A = 2Ω is an example. For a through-origin gain the second-moment argument does not require the later field to remain centered.

For informative observation patterns use Ωₘ = E[zzᵀ given m] on the corresponding coordinates, or describe a shared moment as an approximation. Give the historical estimator, mask frequencies, regularization for sparse patterns and normalization. Taking the square root gives root expected squared error per observed cell. It is neither the expectation of a random window RMSE nor an upper probability bound. Clipping a negative prediction towards a nonnegative target helps that cell. Sampling variation and drift can still change realized error.

## Part I  /  Referee 1 — How to specify both decisions

*Suggested reporting template   |   Confirm every definition against the prespecified analysis.*

### 1   Define the error on exactly the observed targets

For eligible targets i in a period W, let nᵢ count observations and Eᵢ(b) sum squared physical residuals at count b. Under the stated interpretation, pooled physical RMSE is √[ΣᵢEᵢ(b)/Σᵢnᵢ]. Equal-site standardized RMSE is √[(1/h)Σᵢ Eᵢ(b)/(nᵢσᵢ²)], with h eligible sites and positive nᵢ and σᵢ. Give the rule for a period with no valid targets, sparse sites or no reporting inputs. Distinguish averaging these errors from taking a root after pooling across rotations.

For each normalized quantity in Figures 2–4 and Tables S3 and S5, identify the reference error and its window. Use R(b,W)/s only where s is the actual denominator. The ratio of an error to the same positive error is one, so comparing that identity with 0.25 or 0.50 cannot produce a zero-sensor hit. Explain how reference and evaluated climatology differ.

### 2   Report the probability of a first crossing

Let b₁,…,bₘ be the ordered positive grid and R the error for a fixed placement and service. Record the first k with R(bₖ,W) ≤ εs₀, or a no-hit category if none qualifies. State whether both tolerances share a zero-hit exclusion. For each model fit give the categorical likelihood, target weights, penalty and how predictions at the cap are computed. A no-hit earns −log(1−p), not a budget error at an invented count.

If a target crosses, −log P(k) = −log p − log P(k given hit). Average the second term with zeros for no-hits to recover the reported contribution. Do not ask the observed hit-only mean to describe networks without a single hit.

### 3   Report the rule that recommends a count

Show how a replay history determines the multiplier g and the curve U(b). If U is in physical units, choose the first b with U(b) ≤ r s, where s is the policy’s documented scale. State what happens when no b qualifies. The forecast cutoffs and the 12 policy ratios use different query sets. Nothing in the text establishes that the logistic probabilities feed this decision.

> A worked example should end with a recorded target count, selected action and denominator for each rate. Do not infer the original scale or calibration history from the tables alone.

## Part I  /  Referee 2 — What transfers to new records

*Empirical design and infrastructure monitoring   |   Major revision*

### The development gain is real as a descriptive comparison  ·  02, 10

The displayed losses imply 100(1 − 0.7630/1.9344) = 60.56%. The real and synthetic means reproduce the headline, (3 × 0.9043 + 2 × 0.5511)/5 = 0.76302. The physical-service comparison on the continental US network slightly favours constant fraction. Retain that exception. The 12 combinations reuse the same networks.

Supply a table for both scores against all six baselines, with tuning budgets and per-network results. A size-only hazard differs in functional form. To isolate the added descriptors, compare with the identical penalized logistic family using log capacity alone, and then capacity plus missingness, or limit attribution to the fitted model. Nothing in the listed features directly inputs graph bandwidth or river direction.

### Australia tests two pairwise predictions per measure  ·  12, 13

Two training rank contrasts and four held-out contrasts agree for anomalies. On raw common observations the wind–temperature coherence comparison reverses. Table S5 separates these masks, while the narrative switches between native and common estimates. A wind comparison with each other field gives no complete ranking of the three fields.

All 36 wind targets were no-hits, so the gain there concerns event probabilities alone. Temperature improves joint loss but loses on Brier score to both references. All 18 strict pressure crossings precede the reported lower interval limits. Give the interval construction and conditioning. Proper scores compare predictions and outcomes, but a score difference alone cannot diagnose calibration.

### Two networks determine the primary river test  ·  11, 14

The equal-weight mean is (1.1327 + 3.1020)/2 ≈ 2.1174. Pooling 36 and 24 targets would give 1.9204. Both primary networks enter the prespecified analysis. France has 206, 204 and 206 qualifying gauges where 206 are required. Explain the 12 unsupported targets separately from the 46 no-hits, and report sensitivity to support without changing the primary analysis.

All 14 hits are physical. The nested US panels add no independent gauge-days. Ohio’s interval spans zero. The one-year and eight-year contrasts confound country, network, gap and observation support. They cannot identify a lead-time effect.

## Part I  /  Referee 2 — Direction, scale and evidence

*Hydrology, fair comparison and historical data access   |   Findings 08–09, 11, 14–16*

### What is reversed in the river comparison?

Write Π = diag(π) for the stationary probabilities, T = Π^(1/2) P Π^(−1/2) and L = I − (T + Tᵀ)/2. Replacing P by its stationary time reversal Π⁻¹PᵀΠ replaces T by its transpose and leaves L unchanged. Reversing the river edges before building a new walk can give a different prior. Identify the operation actually used, branching weights, outlet treatment, restart support, stationary distribution and covariance transform. If the two matrices agree, explain why the predictions differ.

The spatial test uses a symmetric Laplacian. Document its energy denominator, centering, missing observations, component weights and null orientation in the predictive control. Fixed degrees and components do not match distances. Prüfer agreement checks a tree expectation, not uniform mixing of the chains. The best empirical rank possible is 1/26. A rank of 17/26 cannot pass.

### The size of standardized error warrants a worked example

In Table S3 the downstream error is 386.63 on the continental network and 0.3449–0.7489 regionally. This is possible under severe shifts or a small denominator. Report the calculation for one gauge and one rotation, training scale quantiles, units, large residuals, fraction of squared error due to the top sites and any scale floor. Report a labelled sensitivity to the most influential sites. Keep the original results.

The layout changes with the loss. A crossed layout-by-score table at fixed budgets would isolate each effect. Otherwise interpret the two combined designs. The high-variance decomposition at b = 350 is from development. It cannot explain a different set of gauges or establish harm by catchment size. All 18 basin deletions preserve the gap, a useful robustness check. Supply the promised paired intervals and describe what is recomputed during resampling.

### What was knowable and when?

In Table S1 the 2026 traffic development data postdate some historical holdouts. The study supports evaluation on previously withheld archives under a fixed protocol. It does not recreate information available in the original year. Keep the two restarts that breached the protocol, 2,720 repeated US gauge requests, unresolved equivalence and single scoring attempt visible. The record does not establish outcome selection. No misconduct inference is warranted.

## Part I  /  Referee 2 — What a failed recommendation means

*Independent arithmetic from Table 1 and Tables S4–S5   |   Findings 01, 03–04, 18*

### First resolve a conflict in the calendar

The Methods describe a 30-day warm-up and six successive 30-day calibration periods. This requires 210 days even before any additional fitting history. The five development networks include WebTRIS with 42 days and two grids with 182 days each. Give the actual units, dates, fallback and window lengths by network. This discrepancy does not establish leakage. Until resolved, describe 0/87 as a separate single-window observation.

### Reconstruct the denominators

Let D denote declarations, F failures at the selected budget, A achievable queries and U false abstentions. If success means meeting the limit on the same grid and mask, then D − F counts successes and A − U counts declarations on achievable queries. Their difference counts failures for which another tested budget could work. The remaining failures occurred where no tested count worked.

| Panel | D − F | A − U | Another count works | None works |
|---|---:|---:|---:|---:|
| US primary | 324 | 555 | 231 | 117 |
| France | 72 | 109 | 37 | 59 |
| Australian wind | 193 | 213 | 20 | 3 |

These are reviewer calculations conditional on that definition. Confirm it against query records before drawing an operational inference. In the US, 231 + 117 = 348. Thus the observed failures need not all reflect unattainable tolerances. No causal interpretation follows.

The field mean of 1153/1276, 875/1003 and 193/239 is 86.12%. The declaration fraction is 2484/3888 = 63.89%. The pooled failure fraction 263/2484 = 10.59% differs from the reported 10.55% equal-field mean. These numbers can all be correct.

### Keep the original decisions

Wind had 11 failures after 13 complete periods. With six fixed declarations per period, even 11/216 exceeds 5%. This predates the late loss of reporting. The pooled 0/6 is descriptive and too small for the 20-declaration rule. The two primary river networks exceed 5% under both horizons. Identical French actions preclude a positive difference under identical scoring. Comparative gains are undefined where the comparators fail the screen.

## Part I  /  Referee 3 — The article a broad reader can follow

*Narrative architecture and cross-section cohesion   |   Major revision*

### Give each question a clear outcome  ·  05, 20

The opening promises a minimum sensor density and safe retirement. The paper measures first crossings on a finite list of nested layouts and checks a separate policy against recorded observations. A count can pass at one budget and fail at a larger one. A site excluded from real-time input may still contribute historical data. Neither a permanent removal experiment nor a guarantee follows.

Lead with the six Australian wind recommendations. Then ask whether the same masking of errors occurs in rivers. There it does not explain the whole failure, because the long-window rates remain high. This gives the negative evidence a clear scientific role and avoids treating the development gain as the main discovery.

### Suggested title

> When fewer sensors meet long-term error limits but fail over shorter periods

### Proposed abstract   ·   135 words

> Can historical records tell us how many sensors are needed to reconstruct a field within an error limit? Across 28 analysis panels in five domains, we predicted the smallest tested count that would meet each limit. On five large development networks, a model using network characteristics reduced forecast log loss by 60.6% relative to a constant-fraction baseline. It performed worse than that baseline on average across Australian weather variables and across the two primary river networks. We separately tested whether recommended sensor counts met their error limits. For Australian wind speed, all six recommendations met their limits over three years combined, yet 23 of 216 assessments failed in 30-day periods. In the US and French river networks, more than half of these assessments failed. Long-term averages can conceal errors at the timescale of monitoring decisions.

### What to cut and what to retain

The submitted abstract has 142 words when LaTeX nonbreaking spaces are rendered and hyphenated terms, fractions and ranges count once. The raw count is 141. Even splitting both ranges gives 144. It meets the specified limit. Technical shorthand and the number of claims cause the difficulty.

Use Fig. 1 to show the two procedures side by side, Fig. 2 for development evidence, Fig. 3 for forecast transfer, Fig. 4 for the objective comparison and Fig. 5 for repeated decisions. Give each primary failure its reason in Table 1. Move exhaustive control lists, repeat-fit bookkeeping and deletion counts to the supplement. Keep the positive examples next to the criterion they failed.

## Part I  /  Senior editor — Closest work and defensible novelty

*Literature check   |   Findings 06, 19, 21, 26   |   Linked sources*

[Spectral perturbation](https://doi.org/10.1137/0707001) — Davis and Kahan give the subspace perturbation result invoked in Methods and Note 1. Add its reference at first use.

[Multiplex spectra](https://doi.org/10.1103/PhysRevE.88.032807) — Solé-Ribalta et al. studied the spectrum of coupled layers. The specific insight here is the consequence for an energy fraction normalized by the replicated dimension.

[Sparse reconstruction](https://arxiv.org/abs/1701.07569) — Manohar et al. use a basis learned from training data and pivoted QR. An unweighted graph basis with more columns than the observation budget is a narrower benchmark.

[Bayesian graph sampling](https://arxiv.org/abs/1704.01223) — Chamon and Ribeiro analyse greedy sampling for graph estimation. Relate the weighted Schur update to this literature and distinguish the assumptions behind any performance guarantee.

[Sensor sizing under error constraints](https://doi.org/10.1016/j.measurement.2025.120123) — Paredes-Ahumada et al. study joint sizing and placement with coordinate-level error constraints on air pollution and sea surface temperature. Forecasting a distribution of tested counts across panels is a different question.

[Spatiotemporal kriging](https://arxiv.org/abs/2006.07527) — Wu et al. reconstruct unobserved locations. Compare the use of site histories and masks. The cited imputation work by Cini and Marisca alone leaves this distinction unclear.

[Graph forecasting](https://research.google/pubs/diffusion-convolutional-recurrent-neural-network-data-driven-traffic-forecasting/) — Li et al. model future traffic values with directed diffusion. Here the forecast concerns a budget and the reconstruction uses readings at the target time. Different information sets make direct accuracy comparisons inappropriate.

[Stream monitoring](https://arxiv.org/abs/1912.00540) — Pearse et al. combine stream geostatistics and sampling design. Discuss flow connectivity, existing gauges and monitoring objectives. Consider a simple spatial or flow-aware reference if claiming method superiority.

[Gauge reduction](https://www.nationalacademies.org/read/10967/chapter/6) — The National Academies describe information loss from discontinuing gauges. Reconstruction alone cannot certify flood warning, long records or other station functions.

> Recommended novelty claim   |   We tested whether forecasts of sensor counts and separate recommendations continued to meet their stated objectives across networks and time windows. The main contribution is the comparison of these outcomes on withheld data.

## Part I  /  Senior editor — What would change the decision

*No new field campaign or post hoc replacement of a primary test is needed.*

### 1   Reproduce one complete query for each procedure

For one forecast, provide the historical inputs, service, placement, tolerance, fitted parameters, predicted grid masses, no-hit probability, recorded errors, support decision and score. For one operational query, show the historical moment and masks, point curve, multiplier, threshold in physical units, chosen count, observed error and contribution to each rate. Make the remaining rows available anonymously.

### 2   Identify what the tests rule out

The forecast test fails against constant fraction in the primary hydrology average despite lower Brier loss. The directional test fails both its topology condition and its limit on standardized deterioration. The repeated decision rule violates the false-feasibility limit in both primary networks. Success against an ineligible comparator cannot be evaluated. Keep the four Australian engineering outcomes alongside the two kinds of wind contrast.

### 3   Correct the attribution and uncertainty

Relative to constant fraction, Australian event losses changed by +0.6333 for pressure, +0.5212 for temperature and −0.7909 for wind. Their equal-field mean is +0.1212. The budget contribution changed by −0.0246. The net change from these components is about +0.0966 nats. The last decimal can differ when subtracting rounded totals. The separate Brier concentration is a within-wind observation.

Identify which statements rely on post hoc decomposition. Give paired intervals for the same-day comparisons and report support under deletion. These analyses describe uncertainty within the tested networks. They do not generate additional independent infrastructure systems.

### 4   Make the record legible

The 41 distinct citation keys match all 41 bibliography entries, with 65 key occurrences. No duplicated labels or unresolved explicit reference commands were found in either document. The 28 panels reconcile as 19 lower-scale panels plus six larger panels and three weather fields. The alternate M25 cutoff adds a displayed row. Only 17 rows are marked Fit.

[Weather data citation](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc%3AC01688/html) — NOAA lists 2023 and asks for the subset and access date. Distinguish the data citation from the version used. Bibliographic metadata checks were selective.

[French units](https://www.data.gouv.fr/dataservices/hubeau-hydrometrie) — Hub’Eau documents discharge in litres per second. State how conversion to cubic metres per second entered the analysis and retain the absence of a row-level unit field.

## Part II  /  Line edit — The promise on the first page

*Title, abstract and Introduction   |   L denotes a line in the expanded submission.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 20** — L21 Title · also 360 | `Prospective sensor-network compressibility and its operational limits across infrastructure and environmental systems` | The title obscures the observed contrast and can suggest live testing. | When fewer sensors meet long-term error limits but fail over shorter periods |
| **P1 · 05** — L26 Abstract | `whether historical compressibility prospectively predicts attainable sensor budgets and safe reductions remains untested` | The novelty claim is unbounded and retirement itself is unobserved. | Can historical measurements predict which of several sensor counts will meet a specified error limit? |
| **P1 · 20** — L26 Abstract | `Here we decouple compressibility, observability, reconstruction accuracy, and decision risk` | The reader needs the two tasks before the terminology. | We forecast the first tested count to meet an error limit and separately checked how often recommended counts met that limit. |
| **P1 · 10** — L26 Abstract | `structural descriptors cut first-hit budget log loss` | The comparator also differs in model form. A lower loss does not measure sensors saved. | The fitted model reduced forecast log loss by 60.6% relative to a constant-fraction baseline. |
| **P1 · 12** — L26 Abstract | `structure orders physics` | The contrasts compare wind with each of two fields. | Wind speed was harder to reconstruct than temperature or pressure after seasonal adjustment. |
| **P1 · 18** — L26 Abstract | `Option~B false feasibility` | The internal name conceals what failed. | In the two primary river networks, more than half of the recommendations assessed over 30 days missed their error limits. |
| **P1 · 05** — L26 Abstract | `Safe reduction requires metric-aligned design and abstention.` | There is no necessity result or demonstrated safe policy. | Meeting an error limit over a long period can conceal shortfalls over shorter periods. |
| **P2 · 24** — L35 Introduction ¶1 | `represent billions of dollars in capital and ongoing maintenance` | No cost estimate or corresponding source appears. | Monitoring networks are costly to maintain. |
| **P1 · 05** — L35 Introduction ¶1 | `identify that minimum density before sensors are retired` | The design tests selected counts on nested layouts. | predict the first tested count that meets an error limit on withheld observations |

## Part II  /  Line edit — What the introduction can claim

*Introduction and first Results subsection   |   Examples are grouped by the ledger numbers.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 06** — L37 Introduction ¶2 | `Four research traditions address pieces of this problem yet leave a decisive operational gap.` | This announces a gap before delimiting the nearest work. | Existing methods select locations and estimate how many sensors a reconstruction requires. We ask how well those estimates transfer to other networks and periods. |
| **P1 · 06** — L37 Introduction ¶2 | `spectral bandwidth is frequently conflated with an achievable operational budget` | No sources establish frequent confusion. State the technical distinction. | A bandwidth bound does not specify which noisy, intermittently reporting sensors will meet an error target. |
| **P1 · 07** — L39 Introduction ¶3 | `spatial observability` | The measurements do not test injectivity of a sampling operator. | alignment of measurements with low-frequency graph modes |
| **P1 · 20** — L41 Introduction ¶4 | `we enforce a three-tier evaluation architecture` | Process language obscures differences in exposure. | We developed the models on four domains, tested transfer to Australian weather and assessed river discharge in withheld years. |
| **P1 · 07** — L43 Introduction ¶5 | `Standardizing the signal space eliminates two widespread spectral artifacts` | Two operations have different effects. | Counting modes over physical sites removes the dependence on duplicated layers. Scaling each site by its training variability reduces the influence of high-amplitude signals. |
| **P1 · 05** — L43 Introduction ¶5 | `establish the exact conditions under which compressibility forecasts transfer` | The study observes a few settings without isolating causes. | Forecasts transferred unevenly. The US and French records differ in several ways, including the gap between training and evaluation. |
| **P2 · 21** — L50 Results · representation | `any lifted signal lies asymptotically inside the $N$-dimensional synchronous subspace` | The identical lift is in that subspace at every coupling strength. | The lowest N modes approach the subspace of signals replicated across layers as coupling increases. |
| **P1 · 07** — L50 Results · representation | `a more than 100-fold gap` | The statistics differ in definition and scale. Verify identical weights and thresholds for the first two counts. | At the same energy threshold, standardization reduced the equal-weight mode count from 982 to 154. Adaptive weighting reduced it further to 119. |
| **P1 · 08** — L50 Results · representation | `localized high-frequency modes hijack leverage scores` | Pivoted QR uses successive residuals. Retain this observation only if the selected sites document it. | At small budgets, pivoted QR on the selected graph basis favoured peripheral sites. |

## Part II  /  Line edit — Representation and placement

*Figures 1–2 and the placement comparison   |   Claims about layout quality require like-for-like scoring.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 23** — L55 Figure 1 title | `Conceptual decoupling framework and three-continent frozen evaluation design.` | This treats all development records as equally protected. | How the study links signal structure, sensor counts and reconstruction error. |
| **P1 · 07** — L56 Figure 1a | `Four distinct quantities separated across the study` | The caption duplicates the introduction and calls alignment observability. | We measured signal concentration and graph alignment, then evaluated reconstruction errors and decisions about sensor counts. |
| **P2 · 23** — L57 Figure 1b | `multi-scale development and single-shot scale-out, blind third-continent meteorological transfer, and prospectively frozen temporal-holdout river hydrology` | The stages differ mainly in prior exposure and outcome timing. | Development included networks of several sizes. The external tests used Australian weather and withheld years of river discharge. |
| **P2 · 24** — L61 Results · representation | `occupy the strongly compressible corner` | A location in a plot should not substitute for the statistic. | Traffic and European voltage panels had standardized effective ranks between 2.00 and 3.01. |
| **P1 · 08** — L63 Results · placement | `systematically outperforms` | The following results are specific to metrics, budgets and rotations. | Across the two development basins, placement optimized for physical error gave the lowest rotation-averaged physical error at all 12 tested budgets. |
| **P1 · 08** — L63 Results · placement | `achieved-width physical RMSE` | The integration weights are unexplained. Supply endpoints and interval weights. | We averaged physical RMSE across budgets using weights proportional to the represented budget interval. |
| **P1 · 15** — L63 Results · placement | `confirms strong topological energy excess` | The rank is relative to a finite set of constrained random graphs. | In each of the two development basins the observed graph retained more low-frequency energy than any of the 25 rewired graphs. |
| **P2 · 23** — L68 Figure 2 title | `linear--nonlinear decoding boundary` | Four examples do not locate a boundary. | Reconstruction errors for different sensor layouts and prediction methods |
| **P2 · 23** — L69 Figure 2a | `Intrinsic standardized effective-rank fraction` | Intrinsic implies invariance to scale and missingness. | Effective rank divided by the number of sites, calculated from standardized training data |
| **P2 · 23** — L70 Figure 2b | `real river basins (Ohio Basin HUC-05 and Central European LamaH-CE) and German low-voltage feeders (FeederBW active power, overall three-rotation and rotation-0 reverse export)` | State which comparisons share rotations. | Basin and overall feeder results average three rotations. The reverse-export analysis uses the first rotation only. |

## Part II  /  Line edit — Decoder claims and training details

*Figure 2c, decoder Results and Methods   |   Separate the output constraint from any physical explanation.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 23** — L71 Figure 2c | `across the 756-fit GPU ablation` | Hardware does not define the comparison. State the direction of improvement. | Each value compares a neural model with the better of two linear predictors for the same panel and budget. Four of seven variants are shown. |
| **P1 · 09** — L75 Results · decoder heading | `A domain-dependent boundary separates linear graph decoders from causal neural attention` | There is one example per domain. | Signed attention improved reconstruction in two of four networks |
| **P2 · 24** — L77 Results · decoders | `suffered severe extrapolation blowups` | The specific example makes the case. | On the M25, one back-transformed prediction exceeded two million vehicles in 15 minutes. |
| **P1 · 09** — L77 Results · decoders | `establishes a clean linear spatial ceiling` | Two fitted linear models cannot bound all linear predictors. The log transform and clipping changed together. | We therefore used regularized linear prediction on the original scale as the spatial benchmark. |
| **P1 · 09** — L79 Results · decoders | `zero future leakage and zero target-site leakage` | Specify any use of historical targets in means, covariance and training labels. | At prediction time the models used only current and earlier readings from retained sensors. |
| **P2 · 24** — L79 Results · decoders | `84 exact canary repeats matching to $0.0$ RMSE and identical stopping epochs` | This can be read as zero prediction error. | The 84 repeat fits reproduced the original errors and stopping epochs. |
| **P1 · 09** — L79 Results · decoders | `restricts reconstruction weights to convex combinations of retained sensors` | The values combined can be learned features. Describe their dimensions and mapping to predictions. | Softmax assigns nonnegative weights that sum to one across retained-site features. The centered term allows negative weights while preserving the row sum. |
| **P1 · 09** — L79 Results · decoders | `advective, wave- or routing-dominated flows` | The comparison did not manipulate transport mechanisms. | Signed attention beat the better linear model at three river budgets and two freeway budgets. Graph ridge performed best in all six air-quality and feeder comparisons. |
| **P1 · 09** — L272 Methods · decoders | `share identical initialization seeds, early-stopping budgets, and matched CPU/CUDA parity checks` | Reproducibility tests are secondary. Give lookback, lags, architecture, optimization, stopping data, seed aggregation and all seven results. | We used the same random seeds and stopping criterion for all variants. The comparison includes 672 new fits. The 84 repeats check reproducibility. |

## Part II  /  Line edit — What the forecast predicts

*Results on the five larger networks and Figure 3   |   Keep the retrospective US air-quality analysis separate.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 05** — L83 Results · forecasts | `the full probability distribution of the first positive sensor budget` | A finite set of prefixes is searched. Larger counts need not preserve an earlier crossing. | For each placement, error measure and tolerance, we predicted which tested count would first meet the limit or whether none would. |
| **P0 · 02** — L83 Results · forecasts | `180 nominal targets across 12 service--placement--tolerance slices` | Name the three placements. They cannot safely be inferred from the separate recommendation policy. | Three placements, two error measures and two limits formed 12 combinations. Each was scored in three rotations on five networks. |
| **P0 · 02** — L85 Results · forecasts | `all six size-only and constant-rate null models` | Only two primary baselines and a descriptive prior appear in Methods. Use the narrower claim until all comparisons are shown. | Across five larger networks, mean log loss was 0.7630 for the fitted model, 1.9344 for constant fraction and 2.4769 for the size-only hazard. |
| **P2 · 22** — L85 Results · forecasts | `$(82/180) \times 1.1268$ conditional budget contribution` | Label 1.1268 as the hit-only mean. Explain how the 1.1573 network mean handles zero hits. | The 82 hits had mean conditional loss 1.1268 nats. They contributed 0.5133 nats per target in addition to the 0.2497-nat event loss. |
| **P2 · 24** — L87 Results · forecasts | `opposite attainability polarity` | A two-count comparison is clearer. | None of the 36 US transmission targets was met. All 36 European distribution targets were met. |
| **P1 · 10** — L87 Results · forecasts | `a tolerance-coherence anomaly` | Name the ordering failure and preserve the original forecasts. | On the US grid, one pair of separately fitted models gave a lower probability of success at the looser limit. These marginal forecasts are inconsistent across limits. |
| **P0 · 04** — L87 Results · forecasts | `setting a clear baseline against which prospective temporal drift can be measured` | Network, calibration and window differences remain. | In the single development window, all 87 declarations met their limits. We assessed performance over repeated periods separately. |
| **P2 · 23** — L92 Figure 3 title | `Prospective sensor-budget density forecasting across scales, an unseen continent, and future hydrological holdouts.` | The distributions are discrete and the dates historical. | Forecasts of sensor counts in larger networks, Australian weather and withheld river records. |
| **P1 · 10** — L93 Figure 3a | `the structural forecaster wins 12/12 slices against all six nulls` | The 180 targets exclude the adjacent retrospective test. Supply per-combination evidence. | The five-network comparison uses 180 targets. The 36 US air-quality targets were scored separately using a model trained without EPA panels. |

## Part II  /  Line edit — Weather in Australia

*Figures 3b and 5a, Results on Australian meteorology   |   Separate observations from proposed explanations.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 12** — L94 Figure 3b | `deseasonalized directional physics contrasts pass 6/6` | Two of six are computed on training data. | For anomalies, the four comparisons of held-out error and coherence agreed with predictions, as did both training rank comparisons. |
| **P1 · 20** — L99 Results · weather heading | `Blind third-continent meteorological transfer orders physics but breaks calibration` | The field comparison and forecast comparison have different outcomes. | Wind was hardest to reconstruct, and average forecast loss exceeded both baselines |
| **P1 · 11** — L101 Results · weather | `To evaluate out-of-domain spatial generalization without domain familiarity` | Shared station history means this is not prediction without site history. | We tested transfer to a new domain using 348 Australian weather stations. We computed station characteristics from 2018–2021 and assessed performance in 2022–2024. |
| **P1 · 12** — L103 Results · weather | `Spatial structure transferred cleanly in physical ordering.` | Only wind-versus-other contrasts were tested. Specify the mask. | On the common observation mask, wind anomalies had higher training rank, higher reconstruction error and less excess spatial coherence than pressure or temperature anomalies. |
| **P1 · 13** — L105 Results · weather | `probabilistic density calibration failed equal-field transfer` | A proper score is sensitive to more than calibration. | Averaged equally over the three variables, forecast log loss was 2.4861 nats, compared with 2.3896 and 2.3754 for the two baselines. |
| **P1 · 13** — L105 Results · weather | `outperformed both constant-fraction and size-only hazard baselines on sustained wind speed` | Wind has no conditional count observations. | No tested count met any of the 36 wind targets. The wind advantage came entirely from the probability assigned to that outcome. |
| **P1 · 12** — L107 Results · weather | `All four preregistered Australian engineering gates also failed their strict cutoffs` | Name the tested quantities. Report endpoints, denominators and eligibility before any score was seen. | The tests of layer fusion, placement, operational reliability and outage resilience all missed their prespecified criteria. |
| **P0 · 03** — L107 Results · weather | `raising coverage by 9.01 percentage points to 86.12\%` | This appears to be success among achievable queries. Confirm the definition and provide the replay counts. | Averaged over variables, the rule met 86.12% of achievable targets at the recommended count. |
| **P2 · 23** — L107 Results · weather | `13 monthly blocks` | The windows do not follow calendar months. | 13 consecutive 30-day periods |
| **P2 · 23** — L107 Results · weather | `annual 2024 false-feasible rates` | The table groups windows by start date. | failure rates for complete 30-day periods beginning in 2024 |

## Part II  /  Line edit — Read the main table without the text

*Hydrology introduction, Table 1 and Figure 3c   |   Give the primary denominators and the reason for each failure.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 14** — L95 Figure 3c | `four of four panels with one intervening year meet individual point criteria` | Two panels overlap the main US network and one is secondary. | The US primary network, its two nested basins and the secondary Central European network met the individual point criteria. France did not. |
| **P1 · 20** — L109 Results · rivers heading | `Frozen temporal-holdout hydrology decouples transfer, direction, and reliability` | A result is clearer than a list of abstractions. | The river networks failed all three primary tests |
| **P1 · 15** — L111 Results · rivers | `real conduit networks with verified directed topology` | France has no eligible routing graph and just one network determines the joint directional test. | We tested forecasts and recommendations in five river panels. Four had routing data. The continental US network determined the directional test. |
| **P2 · 24** — L111 Results · rivers | `Summarizing the complete readout` | The following italicized sentence repeats the abstract. | The primary tests covered budget forecasts, same-day reconstruction and the reliability of recommendations over 30 days. |
| **P2 · 23** — L114 Table 1 caption | `Master scorecard across large-scale development transfer, blind third-continent meteorology, and prospectively frozen temporal-holdout hydrology.` | The table title need not describe every stage. | Accuracy of sensor-count forecasts and reliability of recommendations. |
| **P1 · 20** — L129 Table 1 · directed row | `US physical NRMSE 0.2744, below 6/6 controls` | The evidence column gives only the successful comparison beside a failure verdict. | Topology ranked 17th of 26. Standardized error exceeded the common-mode control by 26.58%, above the 1% limit. |
| **P0 · 03** — L134 Table 1 note | `Both G3 gains are \emph{Undefined (infeasible comparator)}.` | An output label obscures which comparisons are ineligible. | Neither reference policy met the feasibility criteria, so neither success gain could be evaluated. |
| **P1 · 12** — L149 Table 1 note | `6/6 anomaly contrasts held` | Readers could count training results as independent predictions. | All four held-out anomaly contrasts and both training rank contrasts agreed with predictions. |
| **P1 · 18** — L153 Table 1 · headers | `Regime envelope & Queries & FF/declared & FF rate & FA/achievable & FA rate` | Name each denominator in ordinary language. | Network or field / Queries / Failed recommendations / % of recommendations / Missed opportunities / % of achievable queries |
| **P2 · 23** — L167 Table 1 note | `False feasibility (FF) and false abstention (FA) use different denominators.` | This says little about what happened. | A failed recommendation missed its error limit. A missed opportunity arose when the rule abstained although a tested count could meet the limit. |

## Part II  /  Line edit — River forecasts and graph controls

*Hydrology Results and Figure 4   |   The primary directional result is a conjunction.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 24** — L172 Results · river forecast heading | `Sensor-budget density transfer (Level~1: failed).` | The protocol label sounds like a development stage. | Budget forecasts improved in the US and worsened in France. |
| **P1 · 14** — L173 Results · river forecasts | `Both primary parents met adequacy criteria` | The excluded rotation is essential to interpreting the result. | All three US rotations and two French rotations qualified. The remaining French rotation had observations at 204 of the 206 gauges required. |
| **P1 · 14** — L173 Results · river forecasts | `LamaH-CE holds no primary vote` | An analysis is not a vote. | Only the continental US and French networks contributed to the primary average, with equal weight. |
| **P1 · 14** — L173 Results · river forecasts | `paired Bonne-only sensitivity yielded 0/36 scorable targets` | Explain the French quality category and keep insufficient support separate from failure. | Restricting French observations to the Bonne quality category left too few gauges to score any of the 36 targets. |
| **P2 · 23** — L178 Figure 4 title | `Directed river topology lowers continental physical same-day error while decoupling from topology rank and standardized error.` | The comparison applies to a fitted prior. | The downstream model gave the lowest US physical error but exceeded two controls on standardized error. |
| **P1 · 15** — L179 Figure 4a | `all seven comparators` | There are seven estimates including the focal method. | the downstream model and six controls |
| **P1 · 15** — L179 Figure 4a | `reductions across 993--1,000 of 1,000 paired block-bootstrap replicates` | The reduction range consists of point estimates. The counts measure the sign of bootstrap differences. | Physical error was 2.11–90.09% lower across the six comparisons. Depending on the control, 993 to 1,000 of 1,000 paired draws favoured the downstream model. |
| **P1 · 16** — L180 Figure 4b | `full comparator range` | Name the comparison and scale directly. | Standardized error ranged from 305.45 for the common signal to 18,106.58 for the installed-site mean. The vertical axis is logarithmic. |
| **P1 · 15** — L181 Figure 4c | `Scale dissociation across all four routed river basins` | The continental method also fails the joint prediction condition. | The three regional networks passed the symmetric topology test. None of the four networks met the prediction criterion across both error measures. |
| **P2 · 24** — L185 Results · direction heading | `Direction-informed same-day reconstruction (M2: failed; causal propagation not identified).` | Use a result in the heading. State the causal limitation once in Discussion. | Downstream information improved physical error but missed the standardized error limit. |
| **P1 · 16** — L186 Results · direction | `Crucially, the $+81.18$ downstream-minus-common-mode standardized gap remained strictly positive` | The repeated intensifier and list of regions obscure a useful sensitivity check. | The gap remained positive after each of 18 basin omissions, ranging from 50.22 to 87.22. |

## Part II  /  Line edit — Decisions over 30 days

*Figure 5 and the final Results subsection   |   A small pooled failure fraction does not establish a policy pass.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 23** — L191 Figure 5 title | `Operational service reliability breaks under repeated short-horizon blocks and exposes a severe risk--coverage wall.` | A small set of policies does not trace an efficient frontier. | Failures and missed opportunities over repeated 30-day periods. |
| **P1 · 18** — L192 Figure 5a | `marking the early 25 January 2023 breach of the 5\% ceiling` | Clarify the difference between an interim fraction and a final lower bound. | By 25 January 2023, 11 of 78 wind recommendations had failed. Even with no further failures, the final rate would be at least 11/216, or 5.09%. |
| **P0 · 03** — L193 Figure 5b | `preregistered feasibility box` | Two plotted limits omit minimum sample sizes, boundary coverage and robustness. | The reference lines mark the 5% and 20% error limits. Other eligibility conditions are listed in Methods. |
| **P0 · 03** — L193 Figure 5b | `reaches feasibility under the maximum envelope` | Separate an absolute screen from the full comparative test. | In the secondary Central European network, the maximum rule met the two plotted limits, with 4.45% failed recommendations and 11.38% missed opportunities. |
| **P2 · 24** — L197 Results · reliability heading | `Repeated short-horizon service decisions (G3: failed; comparator gains undefined).` | Move the status of the reference rules into the comparison. | More than half of the recommendations failed in both primary river networks. |
| **P1 · 18** — L198 Results · reliability | `Unlike blind Australia, pooling the full 731-day hydrological window did not restore reliability` | The wording implies a formal Australian pass based on pooled proportions. | Pooled failure rates were 0–2.78% in Australia and 38.24–77.78% in the US and French panels. These pooled rates describe a different time window. |
| **P1 · 18** — L198 Results · reliability | `a steep operational frontier rather than uniform infeasibility across methods` | The observed trade-off can be quantified directly. | In France, the stricter rule reduced failed recommendations from 57.14% to 14.58%, but missed 180 of 223 achievable targets. |
| **P0 · 03** — L198 Results · reliability | `coincided identically across all 36 queries` | Show whether identical decisions also used the same decoder and whether the implication was known in advance. | The two rules selected the same action for every French query. With identical scoring, neither could exceed the other by two percentage points. |

## Part II  /  Line edit — What the discussion can conclude

*Discussion, paragraphs 1–6   |   Lead with the differences that can be interpreted.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 20** — L203 Discussion ¶1 | `Our multi-continent evaluation resolves a central tension in the science of large-scale monitoring networks.` | The actual finding is more interesting and more precise. | Historical network characteristics improved forecasts in development, but the recommended counts often missed short-term error limits. |
| **P1 · 08** — L203 Discussion ¶1 | `systematically improves sensor placement across traffic, air quality, distribution power feeders, and river basins` | The placement examples in Fig. 2b cover rivers and feeders. Panel c compares decoders. | In the development basins, placing sensors to reduce physical error improved on mutual-information placement. The best decoder differed among the four examples. |
| **P1 · 16** — L205 Discussion ¶2 | `Four interconnected mechanisms explain this decoupling and reconcile conflicting claims in prior literature.` | The design does not identify four causes or document each claimed conflict. | The US river comparison illustrates how a change in both layout and scoring can change the preferred model. |
| **P1 · 16** — L205 Discussion ¶2 | `smaller catchments severely under-served` | The development variance shares do not quantify harm to individual small catchments in the historical test. | High-variance gauges accounted for most of the aggregate gain in development. The held-out comparison does not establish which catchments lost accuracy. |
| **P1 · 13** — L207 Discussion ¶3 | `$+0.097 = +0.121 - 0.025$` | The equality fails at the printed precision. | The estimated event penalty of 0.1212 nats exceeded the 0.0246-nat improvement in the budget component. |
| **P1 · 13** — L207 Discussion ¶3 | `amplified by nine physical wind targets accounting for 99.97\% of wind Brier loss` | Wind offsets the event penalty. Brier concentration is a separate result. | Pressure and temperature raised event loss relative to constant fraction. Wind reduced it. Nine wind targets accounted for nearly all of the wind Brier loss. |
| **P1 · 15** — L209 Discussion ¶4 | `failed to gain predictive advantage from directed priors over covariance alone` | Mississippi improved on standardized error and Central Europe improved slightly on physical error. | None of the three regional networks improved enough across the controls to satisfy the joint rule. |
| **P1 · 15** — L209 Discussion ¶4 | `leaves causal flow propagation not identified` | An explanation makes the limitation intelligible. | Same-day measurements cannot distinguish downstream travel from weather shared across catchments. |
| **P1 · 18** — L211 Discussion ¶5 | `equal-site tail protection` | An equal-weight mean does not control the worst sites. A deployed update would also need observable feedback. | Report network averages alongside errors at poorly reconstructed sites. Updating thresholds after sensor removal would require a way to observe errors at those sites. |
| **P1 · 05** — L213 Discussion ¶6 | `monitoring systems that know both where sensors can be reduced and when uncertainty demands abstention` | The tested policy fails the criterion. | These records show why a proposed reduction should be evaluated at the locations and over the time periods for which accuracy matters. |

## Part II  /  Line edit — Signal definitions and the proof

*Methods on representation and Supplementary Note 1   |   The mathematical changes preserve Proposition 1.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 21** — L218 Methods · subsection title | `supra-Laplacian white-noise floor` | White noise is an illustration. The result applies to every nonzero identical lift. | Effect of layer replication on the mode count |
| **P2 · 22** — L220 Methods · Eq. 1 | `standardized training Gram eigenvalues $\{p_k\}_{k=1}^N$` | The p values are normalized eigenvalues. Define how missing entries enter the Gram matrix. | Let λₖ be the eigenvalues of the standardized training Gram matrix. We divided each by their sum before calculating spectral entropy. |
| **P1 · 07** — L230 Methods · Eq. 2 | `approaches $1$ when variance concentrates on a vanishing fraction of sites` | A vanishing fraction is insufficient if the number of sites sharing the mass grows. | For a fixed network, concentration approaches one as one site accounts for nearly all the variance. |
| **P2 · 21** — L235 Methods · Proposition 1 | `non-synchronous eigenvalues` | At finite coupling the eigenvectors can mix the two subspaces. | the remaining N(L − 1) eigenvalues in the upper spectral group |
| **P2 · 21** — L239 Methods · Proposition 1 | `whose expected energy in a fixed orthogonal basis requires` | Give the expectation explicitly. Use the same wording at L50 and L395. | For isotropic noise, the first k vectors of a fixed orthonormal basis capture k/N of the expected energy. |
| **P1 · 07** — L242 Methods · layers | `all operational representations in this study operate directly` | Specify which representations are in physical site space. The study also has graph-free controls. | We calculated graph bandwidth over the N physical sites using a weighted sum of five layer Laplacians. |
| **P1 · 07** — L242 Methods · layers | `causal lag dependence` | Lags alone do not identify an effect. State how a directed lag score became symmetric. | lagged association estimated from training records |
| **P2 · 21** — L382 Note 1 · spectral separation | `For any unit vector $y \in \mathcal{S}$` | The next expression introduces u without a local definition. | Write y = Ju, where u is a unit vector in the physical site space. |
| **P2 · 21** — L389 Note 1 · energy bound | `lies strictly in` | The qualifier has no mathematical role. | belongs to |
| **P2 · 21** — L395 Note 1 · energy bound | `regardless of the spatial structure of $x$` | The repeated white-noise parenthesis distracts from the uniform statement. | The bound holds uniformly for all nonzero physical signals. Thus the first N modes suffice at the stated coupling strength. |

## Part II  /  Line edit — Placement and reconstruction

*Methods on covariance, installation and decoding   |   Verify conditional formulations against the frozen implementation.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 22** — L255 Methods · Eqs. 4–5 | `denoted \text{precision\_raw}` | A variable name adds no information. Define correlation normalization mathematically. | We evaluated the inverse fused precision matrix both directly and after rescaling it to unit diagonal. |
| **P1 · 08** — L257 Methods · rotations | `Each network is partitioned into three disjoint, spatially stratified 10\% held-out sentinel rotations` | Three tenths do not partition the whole network. Explain any exclusion of exposed gauges. | We selected three disjoint, spatially stratified sets of target sites. In each rotation, sites outside its target set were eligible for installation. |
| **P2 · 22** — L257 Methods · rotations | `leaving candidate installation pool $C = N - \|H_r\|$` | Distinguish the set from its size. Reconcile eligible and supported counts in the largest grid. | Let Cᵣ be the set of sites outside Hᵣ and C its size. |
| **P1 · 08** — L257 Methods · Eq. 6 | `canonical floor-of-capacity positive budget grid` | The two grids have different denominators and rounding rules. List development fractions and widths. | We rounded development fractions of all sites up. For forecasts, we rounded fractions of the candidate pool down, added fixed counts, removed duplicates and imposed the 70% cap. |
| **P1 · 08** — L262 Methods · Eq. 7 | `maximizing weighted posterior variance reduction` | This is a noiseless step with a specified objective set. State whether the sum includes all sites or only held targets. | At each step we chose the candidate with the largest decrease in the weighted trace of the conditional covariance over the specified target set. |
| **P2 · 22** — L266 Methods · QR | `$K_{\mathrm{op}}$-dimensional subspace` | Define the operational rank, its budget dependence, ties and relation to the adaptive bandwidth. | We applied pivoted QR to the first K modes of the selected graph basis. |
| **P1 · 08** — L268 Methods · Eq. 8 | `produces the linear estimate in standardized space` | The displayed left side is in physical units. | We predicted standardized values from the available retained sensors and transformed the predictions back to the original units. |
| **P2 · 24** — L272 Methods · decoder inputs | `live validity bit, and time-since-observation age with zero held-target leakage` | Implementation shorthand obscures the time and site information available to the model. | The temporal model used each retained sensor’s standardized value, availability and time since its most recent observation. |
| **P1 · 09** — L272 Methods · signed weights | `adds a centered affine term` | Define U, the row mean, the axis of softmax, the bias restricted to retained sites and the handling of missing inputs. | We subtracted each row mean from the learned weights before adding a quarter of the centered matrix to the softmax weights. The resulting rows still sum to one. |

## Part II  /  Line edit — Forecasts and the river prior

*Methods on censored outcomes, directed graphs and uncertainty   |   Retain numerical rules and explain their purpose.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P0 · 01** — L276 Methods · forecast target | `training zero-sensor climatology scale` | Supply its estimator, window, sites, denominators and units. If tested on its own positive scale the zero rule cannot pass at ε below one. | We fixed a reference error from training data. We compared the evaluation-period error of the training climatology with the same threshold used for the sensor layouts. |
| **P1 · 05** — L276 Methods · forecast target | `right-censored category` | No crossing within this grid says nothing about other layouts or the exact intervening integer counts. | If no tested count up to the cap met the limit, we assigned the outcome to a separate no-crossing category. |
| **P0 · 02** — L278 Methods · forecast | `conditioned strictly on training-only descriptors` | Identify shared parameters and index the fit by service, placement and tolerance. | For each combination of placement, error measure and tolerance, we evaluated a logistic distribution on the log of the tested counts. |
| **P2 · 24** — L278 Methods · forecast | `via a frozen prediction-only adapter` | The reader needs to know whether any coefficients changed. | We applied the fitted model without updating its coefficients. |
| **P2 · 22** — L278 Methods · design prior | `$m = 0.50$` | The same letter denotes the number of tested counts. | Use a separate scale aε for the prior, equal to 0.50 at the stricter limit and 0.20 at the looser limit. |
| **P1 · 13** — L280 Methods · scoring | `averaged over all scorable targets` | Specify the order of averaging. The conditional contribution is zero for a no-hit, while a conditional mean with no hits is undefined. | Within each network or field, we divided the sum of hit-specific conditional losses by all scored targets. We then averaged the primary network or field means equally. |
| **P1 · 15** — L284 Methods · directed prior | `Forward and reversed Chung directed Laplacians` | Verify the operation. The following wording applies only if arrow reversal preceded walk construction. | For each orientation of the river edges, we built the transition matrix, applied the restart rule and recalculated the stationary distribution before forming the symmetric Chung operator. |
| **P2 · 24** — L286 Methods · nulls | `without distance jamming` | This is an unexplained software term. | We preserved degrees, component membership and the distribution of edge weights. We did not constrain edge lengths in the primary comparison. |
| **P1 · 15** — L286 Methods · topology | `Spatial topology retention $Q_1$ projects` | A projection alone does not define an energy fraction. Give the denominator, nullspace handling and averaging order. | We measured the fraction of residual energy in the lowest positive modes of the symmetric graph. Modes tied at the cutoff received equal fractional weights. |
| **P1 · 15** — L288 Methods · uncertainty | `95\% intervals for directed differences` | Table S3 reports counts of draws in one direction. Add the stated paired interval estimates or correct the description. | For each control, report the paired difference, its 95% interval and the number of draws favouring the downstream prior in separate columns. |

## Part II  /  Line edit — Operational risk and the decision rule

*Methods on risk and Supplementary Note 1   |   Wording that depends on the actual implementation is conditional.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 17** — L292 Methods · Eq. 9 | `true standardized second moment` | Identify the theoretical moment separately from the historical estimator and avoid suggesting access to future moments. | Let Ω denote the second moment of the standardized field in the population being evaluated. We estimate the risk curve using historical observations. |
| **P1 · 17** — L296 Methods · Eq. 10 | `empirical joint live-input and observed-target patterns` | Name the estimation period and whether moments are shared or conditional. | We grouped observation times by which installed sensors and target sites reported. Each pattern contributed in proportion to its frequency, with total squared error divided by the number of observed target values. |
| **P0 · 04** — L300 Methods · calibration | `Following a 30-day replay warm-up, six consecutive 30-day expanding-prefix calibration blocks` | This cannot describe all five development panels on the stated dates. Scope the sentence and supply the actual development schedule. | For the historical tests with sufficient training history, calibration used six successive 30-day periods following 30 days of initialization. |
| **P0 · 03** — L300 Methods · calibration | `a regime-envelope multiplier` | Give regime variables, cutoffs, pooling, the exact formula, fallback and a worked example. | For each query we multiplied the estimated error curve by a factor learned from historical replays. |
| **P0 · 01** — L300 Methods · threshold | `a query at physical tolerance $\varepsilon$` | The listed quantities are ratios. The right side must use the scale actually used in this procedure. | For ratio r and reference error s in physical units, the tolerance was rs. We chose the smallest tested count whose adjusted error did not exceed rs. Otherwise we abstained. |
| **P0 · 03** — L302 Methods · primary rule | `boundary declaration coverage` | Name the boundary set using a formula. The denominators in S4 are smaller than the achievable totals. | We divided the number of recommendations among queries near the decision threshold by the number of queries in that prespecified subset. |
| **P0 · 03** — L302 Methods · primary rule | `Primary operational feasibility required` | As written the gain condition is circular for the reference rules. State how origin deletions affect eligibility. | We first applied the absolute criteria to each policy. We evaluated the required gain in success coverage only for eligible comparisons. The joint test required both primary networks to qualify and meet the gain criterion. |
| **P1 · 17** — L402 Note 1 · Eq. S5 | `zero-mean standardized state vector` | A shift can change the mean. The through-origin identity uses second moments. | Let z be the state standardized using training means and scales, with finite second moment Ω. |
| **P1 · 17** — L413 Note 1 · Eq. S6 | `exact squared-error variance inflation` | Covariance mismatch need not change the gain. The identity is about expected loss. | The second term measures excess expected squared error. It vanishes whenever the fitted and optimal linear gains agree. |
| **P1 · 17** — L417 Note 1 · Eq. S7 · also 300 | `differs from realized clipped-decoder RMSE whenever non-negativity truncation is active` | Clipping changes individual estimates. The population and realized quantities differ for other reasons too. | The formula describes the linear predictor before clipping. The measured error also reflects the observed sample, missing readings and any clipping. |

## Part II  /  Line edit — Historical access and reporting

*Methods, Discussion and back matter   |   Keep stipulated disclosures at lines 311 and 440 intact.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 11** — L213 Discussion ¶6 | `All confirmation readouts are prospectively frozen evaluations on historical temporal holdouts` | Explain the ordering in plain language. Distinguish the weather transfer from familiar river networks. | We fixed the forecasts and recommendations before recorded access to the designated historical outcomes. Some development data were collected after those test periods. |
| **P2 · 25** — L213 Discussion ¶6 | `permanently deferred under our pre-committed stopping rule to prevent post hoc rescue testing` | This reads as an argument with an internal auditor. | As planned, we stopped before evaluating the later traffic records. |
| **P2 · 25** — L304 Methods · source heading | `Data curation, prospective governance, and hydrology custody disclosure` | The relevant facts concern eligibility and access. | Data sources, eligibility and access to withheld observations |
| **P1 · 11** — L306 Methods · access | `strictly unexposed transfer cohorts` | The networks and the particular outcome windows have different exposure histories. | The withheld outcomes covered Australian weather in 2022–2024, US and French discharge in 2023–2024 and Central European discharge in 2016–2017. |
| **P2 · 25** — L306 Methods · weather | `a pre-evaluation syntactic format amendment` | Move parsing details to Note 2. Keep the date and scope of the change. | We harmonized station identifiers, timestamps and missing report types using only 2018–2021 records before opening the later observations. |
| **P2 · 25** — L308 Methods · acquisition | `the following custody provenance disclosure applies verbatim` | Preserve the quoted disclosure without narrating the instruction to quote it. | Two restarts during river-data acquisition departed from the protocol. |
| **P2 · 25** — L314 Methods · acquisition | `zero-impact LamaH-CE missing-flag placeholder audit` | Say what was and was not counted. | Both quality filters excluded the 1,040 records with missing discharge and a missing quality flag. Supplementary Table S6 gives retrieval dates and counts. |
| **P1 · 19** — L320 Data availability | `archived with the project repository` | Use only once an anonymous link supplies data versions, rosters, predictions, decisions, masks and figure values. | The review archive contains the site lists, analysis periods and source values for each figure and table. |
| **P1 · 19** — L323 Code availability | `plotting and table scripts read directly from archived JSON ledgers via relative paths` | File mechanics do not establish reproducibility. Use only after supplying the code snapshot, protocol amendments and access instructions. | The review archive includes the analysis code, fitted models, software versions and instructions for reproducing each result. |
| **P2 · 26** — B48 Bibliography · menne2024 | `year         = {2024}` | NOAA’s dataset citation uses 2023. Preserve the actual version, subset and real retrieval date separately. The internal key may remain unchanged. | year = {2023} |

## Part II  /  Line edit — The supplementary record

*Notes 2–3 and Table S1   |   Separate scientific eligibility from logistics.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 25** — L420 Note 2 title | `Positive Exposure Governance` | This phrase is opaque outside the project. Also update the contents entry. | Data eligibility and previous use of the records |
| **P1 · 11** — L423 Note 2 · opening | `fixed strictly prior to accessing any evaluation outcome window` | Earlier exploratory use and development labels make the blanket statement too broad. | We used training records to determine eligibility. Some development records had been examined previously. We fixed the predictions before recorded access to the designated test periods. |
| **P1 · 11** — L426 Note 2 · development | `FeederBW (November 2024--March 2025)` | Split E ends in October 2024. Identify the screening and analysis periods and which supplied Figure 2. | The feeder analysis used April 2023 to October 2024. Records from November 2024 to March 2025 were examined separately during data qualification. |
| **P1 · 12** — L427 Note 2 · weather | `Built from NOAA GHCNh v1.1.0 station-year extracts` | The fragment omits how records became time steps. Explain duplicate records, quality flags and seasonal baselines. The stated total implies eight times per day. | We selected fixed land stations in mainland Australia and Tasmania. The evaluation grid contained 8,768 time steps over 1,096 days. |
| **P2 · 25** — L428 Note 2 · rivers | `Five river networks covering 731 daily dates each` | Use a full sentence and define the repeated US panels. | Each river panel covered 731 days. The Mississippi and Ohio analyses reused observations from the continental US network. |
| **P1 · 11** — L435 Note 3 · acquisition | `An independent read-only forensic audit (\texttt{FAIL})` | Preserve the adverse finding. Do not suggest that later permission restored compliance. | The initial review found that two restarts violated the acquisition protocol. A later review allowed reporting of the single offline analysis with the departures disclosed. |
| **P2 · 25** — L437 Note 3 | `The following supplementary provenance record applies verbatim` | Keep the factual paragraph that follows and drop the process cue. | The two restarts involved a missing quality flag and a timestamp format. |
| **P2 · 25** — L443 Note 3 · closing | `this statement records the absence of evidence rather than claiming to prove the absence of unlogged human viewing` | The qualification can be shorter without strengthening the claim. | The available records showed no retuning or selection among scores. They cannot establish whether anyone viewed the data outside the recorded process. |
| **P2 · 23** — L450 Table S1 title | `Complete 28-panel cross-continent infrastructure and environmental monitoring portfolio.` | The reader sees 29 displayed entries. Explain the extra row. | The 28 analysis panels and their observation periods. A second M25 row shows the alternate eligibility cutoff. |
| **P1 · 11** — L465 Table S1 · traffic | `M25, alternate cutoff` | Both rows use split B. Supply the actual eligibility rule for each and distinguish dates from thresholds. | M25 sensitivity analysis, 743 eligible sites compared with 728 under the main rule |
| **P1 · 19** — L513 Table S1 note | `NR indicates an unreported full-panel statistic.` | Forecast inputs for larger networks are important to the generalization claim. Report the features at the actual fitting granularity. | Where the model used rotation-specific inputs, list the values for each rotation separately from full-panel summaries. |

## Part II  /  Line edit — Supplementary tables as evidence

*Tables S2–S6   |   Keep the numbers that determine the outcome beside the rule they test.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 23** — L521 Table S2 caption | `Prospectively frozen temporal-holdout hydrology Level-1 sensor-budget density transfer` | The table concerns the same discrete target as Figure 3. | Forecasts of the first tested sensor count to meet the error limit in withheld river records |
| **P1 · 14** — L544 Table S2 note | `Panel tests use individual point criteria.` | Give the actual point rule if this is the implemented rule. Point criteria are distinct from interval exclusion. | A panel qualified when its mean log loss was lower and its Brier score no higher than those of both reference models. |
| **P1 · 15** — L594 Table S3 caption | `across all seven comparators` | One of the seven is the focal model. | for the downstream model and six controls |
| **P2 · 23** — L606 Table S3 headers | `Phys. & Gain & Lower & Std. & Gain & Lower` | The repeated heading can mean a lower confidence limit. | Physical error / Relative gain / Draws favouring downstream / Standardized error / Relative gain / Draws favouring downstream |
| **P0 · 03** — L710 Table S4 · LamaH-CE maximum | `Yes` | The column needs to identify the applicable absolute criteria. Comparative evidence is unavailable. | Met the absolute screen. Comparative gains were undefined. |
| **P0 · 03** — L730 Table S4 note | `Feasibility follows the prespecified policy criteria.` | Clarify the absolute screen, including whether every deletion was checked. | The feasibility column reports the absolute policy criteria. The gain comparison is reported separately and requires eligible reference policies. |
| **P1 · 12** — L739 Table S5 caption | `directional physics contrasts` | Name the reference measurements and describe the matching. | Wind speed compared with pressure and temperature on the same observations, before and after seasonal adjustment |
| **P1 · 12** — L780 Table S5 · G1 | `Physical $-$ rewired (P/T/W)` | The table substitutes an auxiliary comparison for the fusion criterion. Report both on separate rows. | Fusion improved retention by 0.00024 over the best single layer, below the required 0.02. The three physical-minus-rewired differences describe a separate comparison. |
| **P1 · 18** — L805 Table S5 note | `Counts show false-feasible decisions per declaration.` | The last rows report different horizons. Explain the declining annual denominators. | The counts give failed recommendations divided by all recommendations. We grouped complete 30-day periods by their start year and reported the final 16 days separately. |
| **P2 · 25** — L813 Table S6 caption | `Hydrology evaluation custody task ledger, cumulative provider request counts, retrieval cutoffs, and deviation disposition.` | Lead with what happened. Retain the protocol departures in the note at L872. | Retrieval and scoring of withheld river records, including departures from the acquisition protocol. |
| **P2 · 25** — L827 Table S6 · task column | `t51243` | Internal job identifiers distract from the sequence. Retain the mapping in the archive. | Use stage names for the five rows, from external verification through offline scoring. |
| **P2 · 25** — L858 Table S6 note | `They do not establish atomic historical snapshots.` | Explain what retrieval dates can show. | Providers may have revised individual records between requests. |
| **P2 · 25** — L865 Table S6 · quality | `blank qcol` | Define the data field before using its raw name. | missing quality flag (qcol) |

## Part II  /  Line edit — Details needed to reproduce a comparison

*Additional scientific edits   |   Make these distinctions explicit before supplying the numerical details.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P1 · 08** — L63 Results · placement | `relative to MI greedy` | State which information objective, covariance and decoder each layout used. Disclose tie rules, random seeds, aggregation and matched tuning. | We compared the two placement rules at the same retained counts and held sites. |
| **P1 · 09** — L79 Results · decoders | `17/21 novel river fits and 27/27 novel freeway fits` | The numbers of new fits differ. Map repeats to panel, seed, budget and rotation. Include uncertainty for paired errors. | Among newly fitted pairs, signed attention had lower error in 17 of 21 river comparisons and all 27 freeway comparisons. The summary by budget counts each panel–budget combination once. |
| **P1 · 10** — L85 Results · forecasts | `under all five leave-one-parent-out exclusions` | Removing an evaluation network from an average differs from refitting without a related training family. Identify any refits and shared networks. | The comparison remained favourable when we omitted each of the five evaluation networks in turn. |
| **P1 · 11** — L85 Results · forecasts | `all 2,334 held sentinel targets had zero prior historical exposure` | Describe which historical windows and studies were counted. Explain how the three spatial sets were selected from the 5,272 new gauges and any resulting population shift. | None of the 2,334 target gauges had appeared in the earlier development sample. Their own training history was available for the steps specified in Methods. |
| **P1 · 13** — L105 Results · weather | `frozen 90\% interval lower bounds` | State how grid quantiles and the no-hit category enter the interval. Distinguish bounds for hits from unconditional quantiles. | The strict pressure targets first met their limits at 10 or 15 stations. All 18 crossings fell below the corresponding lower endpoints, which ranged from 62 to 219. |
| **P1 · 12** — L107 Results · weather | `fault-resilient placement` | Specify the outage patterns, weights, comparator, definition of penalty and full decision rule for all four tests. Identify any rule known to be unattainable before scoring. | Under the prespecified mixture of outages, the placement gain was 0.00086, below the required 0.02. |
| **P1 · 14** — L173 Results · river forecasts | `8-year-gap France` | The comparison cannot isolate the effect of elapsed time. | France had the longest gap between training and evaluation and the largest forecast loss. This design cannot separate the effect of elapsed time from differences between networks. |
| **P0 · 01** — L288 Methods · direction | `averaged normalized RMSE equally` | Give the denominator for each service. State whether normalization precedes averaging. Include a worked example. | For each eligible rotation and budget we calculated the normalized error for the specified service, then averaged the resulting errors with equal weights. |
| **P1 · 18** — L300 Methods · policies | `latest-three and all-six block maxima` | Name the statistic being maximized, whether it is calculated by query and regime, and how an empty subset is handled. | The two comparison rules used the largest calibration multiplier from either the last three periods or all six periods. |

## Part II  /  Line edit — Names that obscure the analysis

*Cross-section vocabulary   |   Keep identifiers in a single mapping table if readers need to reproduce the protocol.*

| Finding and source | Exact excerpt | Editorial reason | Suggested wording or edit |
|---|---|---|---|
| **P2 · 24** — L63 Results · placement | `$\text{P2}_{\text{phys}}$` | The algorithm code does not name the objective. | placement minimizing predicted physical squared error at each step |
| **P2 · 24** — L71 Figure 2c | `best causal linear decoder (\text{D1} or \text{D3})` | Codes require a search through Methods. Clarify the selection level. | the better of spatial linear prediction and ridge regression with past readings for each panel and budget |
| **P2 · 24** — L83 Results · forecasts | `right-censored log-budget location--scale logistic survival forecaster (\text{Path A})` | Readers need the target in Results. Give the model family in Methods. | a model predicting the first tested count to meet the error limit, including the possibility that none does |
| **P1 · 18** — L87 Results · decisions | `regime-envelope operational decision policy (\text{Option B}, 180 rotation-0 queries, 96 achievable)` | Keep the denominator when removing the nickname. | The rule adjusted predicted errors using historical periods with similar conditions. Of the 180 development queries in the first rotation, 96 were achievable. |
| **P1 · 11** — L111 Results · hydrology | `prospectively frozen evaluation on historical temporal holdouts` | Repeated qualification blurs the actual sequence. | We recorded forecasts and sensor recommendations before accessing the withheld river observations. |
| **P2 · 23** — L192 Figure 5a | `monthly native station availability` | Identify the denominator and distinguish monthly availability from the error windows. | Monthly availability is the fraction of scheduled observations reported for each field. Recommendation errors use consecutive 30-day periods. |
| **P1 · 08** — L266 Methods · placement | `Gaussian mutual-information greedy placement` | Different partitions or noise assumptions yield different information scores. State the random vectors and conditional covariance used. | At each step the mutual-information rule selected the candidate with the largest gain in information about the specified prediction targets. |
| **P1 · 09** — L272 Methods · linear decoder | `augments \text{D1} with trailing causal lags` | Give lags by frequency, regularizer and historical target inputs. Clarify whether the fit uses residuals or joint features. | The ridge model also used earlier readings from retained sensors. |
| **P2 · 24** — L300 Methods · query list | `12 physical ratios` | Report the full grid once, outside the sentence explaining the decision. | We tested 12 relative error limits for each of three layouts. The limits increased in steps of 0.05 from 0.10 through 0.50, followed by 0.60, 0.75 and 1.00. |
| **P2 · 25** — L443 Note 3 · date precision | `08:58:08.992499~UTC` | The exact times already appear in S6. Preserve the provider-specific sequence there. | We retrieved the three archives separately on 1 January 2027. Supplementary Table S6 lists the cutoff for each provider. |

## Closing ledger  /  Priorities — Blocking and substantive revisions

*P0 blocks submission. P1 identifies important changes to the science or its presentation.*

| Priority | Finding | Required change | Source anchors |
|---|---|---|---|
| **P0** | 01 | Define the zero-sensor scale and every error denominator. Reconcile ratios with physical units. | Methods 257–276, 288, 296–302, Eqs. 6, 8, 10 · Fig. 4 · S3 608–642 |
| **P0** | 02 | Specify each forecast fit, target, comparator and score aggregation. Document the six-model claim. | Results 83–87 · Fig. 3a · Methods 276–280 · Table 1 138–149 · S1 459–513 |
| **P0** | 03 | Make the recommendation rule executable. Separate absolute eligibility from comparative success. | Methods 296–302 · Results 107, 198 · Table 1 153–167 · S4 674–732 · S5 783–805 |
| **P0** | 04 | Resolve the 210-day calibration schedule against the shorter development records. | Results 87 · Table 1 155 · Discussion 211 · Methods 300 · S1 467, 478, 481, 502, 504 |
| **P1** | 05 | Define the first passing tested count. Separate prediction, recommendation and actual retirement. | Abstract 26 · Introduction 35–43 · Results 83, 173 · Methods 257–262, 276, 300 · Discussion 213 |
| **P1** | 06 | Position the contribution against error-constrained sizing, graph sampling, kriging and stream design. | Introduction 35–39 · Results 50, 63, 79 · Discussion 209, 211 · Methods 242, 262–266 |
| **P1** | 07 | Separate node dimension, variance scaling, entropy rank and graph alignment. Specify the layers. | Introduction 39, 43 · Fig. 1a · Results 50, 61 · Methods 220–242, Eqs. 1–2 · S1 |
| **P1** | 08 | Define the placement population, update, information boundary and fair comparison grids. | Results 50, 63 · Fig. 2b · Methods 246–272, Eqs. 4–8 · Note 2 426 |

## Closing ledger  /  Priorities — Substantive revisions

*P1   |   Preserve the stated primary outcomes when addressing these items.*

| Priority | Finding | Required change | Source anchors |
|---|---|---|---|
| **P1** | 09 | Qualify the decoder comparison and document model inputs, fitting and uncertainty. | Results 75–79 · Fig. 2c · Methods 268–272 |
| **P1** | 10 | Separate model gains from descriptor attribution and report violations of tolerance ordering. | Results 83–87 · Fig. 3a · Methods 278–280 · Table 1 142–149 |
| **P1** | 11 | Distinguish earlier use, historical holdouts and global chronology. Preserve the acquisition deviation. | Results 85, 101, 111 · Discussion 213 · Methods 304–314 · Notes 2–3 · S1 499–513 · S6 |
| **P1** | 12 | Explain Australian masks, anomaly construction, availability and the engineering comparisons. | Results 101–107 · Figs. 3b, 5a · Methods 280, 306 · Note 2 427 · S5 748–805 |
| **P1** | 13 | Correct the Australian loss explanation. Distinguish forecast score, calibration and hit-only loss. | Results 85, 105 · Fig. 3b · Discussion 207 · Methods 280 · S5 762–773 |
| **P1** | 14 | State river support and dependence. Separate primary estimates from sensitivity analyses. | Results 111, 173 · Fig. 3c · Methods 280, 288 · S2 533–587 |
| **P1** | 15 | Specify Chung reversal, symmetric nulls and paired uncertainty. Correct the interpretation of regional tests. | Results 63, 185–186 · Fig. 4 · Discussion 209 · Methods 284–288 · S3 594–655 |
| **P1** | 16 | Explain the continental error scale and distinguish changing layout from changing loss. | Results 87, 186 · Fig. 4b · Discussion 203–205 · Methods 288 · S3 608–642 |
| **P1** | 17 | State the scope of the linear risk identity, the estimated moments and handling of masks. | Methods 292–300, Eqs. 9–10 · Note 1 402–417, Eqs. S5–S7 |
| **P1** | 18 | Distinguish pooled from repeated performance and unavoidable from budget-specific failures. | Results 87, 107, 198 · Fig. 5 · Table 1 153–167 · Discussion 211 · S4–S5 |
| **P1** | 19 | Provide anonymous access to the dated protocol, fitted objects and numerical evidence. | Results 83–107 · Methods 306–314 · Data and Code availability 319–323 · S1 513 |
| **P1** | 20 | Rebuild the abstract, Results and Table 1 around the two decisions and the failed primary tests. | Title 21, 360 · Abstract 26 · Introduction 39–43 · Results 111–198 · Table 1 114–167 · Discussion 203–213 |

## Closing ledger  /  Priorities — Editorial corrections and decision

*P2   |   Minor revisions. Numbers refer to findings, not the number of quotations.*

| Priority | Finding | Required change | Source anchors |
|---|---|---|---|
| **P2** | 21 | State precisely what converges and what the white-noise calculation averages. | Results 50 · Methods 218, 232–242, Proposition 1 · Note 1 373–398, Eqs. S1–S4 |
| **P2** | 22 | Standardize notation for ranks, candidate counts, grid indices and score components. | Results 50, 85 · Methods 220, 257–266, 278–280 · Note 1 382 |
| **P2** | 23 | Give captions descriptive titles and identify comparisons, units, denominators and time windows. | Figs. 1–5, 55–57, 68–71, 92–95, 178–181, 191–193 · Table 1 114–167 · S1–S5 |
| **P2** | 24 | Remove unsupported scene-setting, model nicknames, implementation detail and rhetorical emphasis. | Introduction 35–43 · Results 50–111, 172–198 · Discussion 203–213 · Methods 242–300 |
| **P2** | 25 | Shorten process language while keeping the acquisition facts and protected wording. | Methods 304–314 · Availability 319–323 · Notes 2–3 420–443 · S6 813–872 |
| **P2** | 26 | Align the weather data reference with the provider record and cite source versions. | Bibliography 44–50 · Results 101 · Methods 284, 306 · Data availability 320 · Note 3 443 · S6 858 |

> The 187 quoted passages are grouped into 26 findings. The completed goal is the independent review. Submission readiness remains unresolved until the blocking items are addressed.

```text
P0_count: 4
P1_count: 16
P2_count: 6
new_direction_proposed: no
disagreement_status: aligned
goal_achieved: yes
verdict: major_revision
```

# From over-sensing to smart-sensing: multilayer compressibility of large-scale infrastructure sensor networks

<!-- TODO before submission: fill in author list, affiliations, and corresponding-author email. -->

**Authors**: {{Author 1}}$^{1,*}$, {{Author 2}}$^{1}$, {{...}}

$^{1}${{Department, Institution, City, Country}}
$^*$ Correspondence: {{corresponding.author@institution.edu}}

---

## Abstract

Civil infrastructure has entered a state of *over-sensing*: traffic, power-grid and air-quality networks have accumulated large sensor populations whose capital, operational and environmental costs scale with deployed count. Yet the fraction of sensors that is structurally necessary for reconstructing network states is rarely measured across infrastructure types with a common framework. We introduce **sensing compressibility** as a quantitative measure of this redundancy, and use it to formalise the gap between over-sensing and *smart-sensing*. The framework combines physical-topology, statistical-correlation, mutual-information and Granger-causal relations in a multilayer graph operator, and measures an effective spectral bandwidth using projector-based energy capture. Applied to nine real and synthetic sensor systems spanning California traffic, TAMU synthetic power grids and EPA air-quality monitoring, the multilayer construction lowers effective bandwidth relative to the best single-layer baseline in the current cross-system sweep, with the largest gains occurring where individual relational layers are weakest. Two algorithmically distinct selection methods -- submodular mutual-information greedy and spectral D-optimal QR -- achieve similar reconstruction quality while often selecting substantially different sensors, indicating that deployable smart-sensing sets are not unique. A diagnostic mismatch on TAMU voltage data marks the regime where spectral compressibility outpaces covariance-based linear reconstruction, motivating temporally split validation and nonlinear reconstruction in future deployments. A transparent US-scale scenario translates measured compressibility into order-of-magnitude operational, capital and CO$_2$ reductions, while retaining the caveat that actual deployable savings depend on regulatory, reliability and operational constraints.

---
## Introduction

Civil infrastructure has entered a regime of *over-sensing*. The California Performance Measurement System (PeMS) operates over 40 000 loop detectors$^{1}$; the United States Environmental Protection Agency (EPA) maintains 4 600 fine-particulate monitors$^{2}$; continental power grids deploy thousands of phasor measurement units (PMUs)$^{3}$. Sensor deployment, calibration and operations are capital-intensive$^{4,5}$, the environmental footprint of the sensing layer itself is non-trivial, and a recurring question for operators is how many of these sensors are *essential* 鈥?that is, how the redundancy in a real network compares with what the underlying signal structure permits. We refer to the answer as the **sensing compressibility** of an infrastructure network, and use it to characterise the gap between over-sensing 鈥?operating at deployed counts 鈥?and *smart-sensing* 鈥?operating at the smallest sensor budget consistent with a target reconstruction tolerance.

Compressibility of graph-supported signals has been studied along three established lines. Krause and colleagues$^{6}$ introduced submodular mutual-information optimisation for Gaussian-process sensor placement with a $(1 - 1/e)$ approximation guarantee. Chen et al.$^{7}$ formulated bandlimited graph signal sampling, showing that $k$-bandlimited signals can be exactly recovered from $k$ appropriately chosen samples, with extensions to noisy$^{8,9}$ and stationary$^{10}$ regimes within the broader graph-signal-processing framework$^{11,12}$. These methods operate on a single graph, typically derived from one type of relational information (spatial proximity, empirical correlation, or causal structure). Real infrastructure signals are coupled by physical, statistical and dynamical relations *simultaneously*, suggesting that the natural sparsity structure lives in a *multilayer* signal subspace 鈥?a setting studied in multilayer-network theory$^{13,14}$ but not, to our knowledge, in operational sensor selection.

In this work we (i) construct a multilayer super-Laplacian that combines four relational layers 鈥?topology, Pearson correlation, mutual information, and Granger causality 鈥?into a single PSD operator, and define a basis-invariant compressibility ratio $\rho(\varepsilon)$ via spectral projectors of the lifted signal (Fig. 1); (ii) characterise $\rho(\varepsilon)$ across nine real and synthetic sensor systems spanning traffic (PeMS), electricity (TAMU ACTIVSg2000 and ACTIVSg10k) and air quality (EPA AQS), and establish (Methods, Supplementary Note 1) a strong-coupling correspondence between the multilayer operator and an averaged Laplacian on the same sensors (Fig. 3); (iii) trace the structural origin of compressibility to a sharp low-frequency concentration of signal energy on the multilayer eigenbasis (Fig. 4a), and show that this spectral prediction matches empirical reconstruction on eight of nine systems with a single diagnostic outlier (Fig. 4b鈥揷); (iv) compare two algorithmically distinct selection methods 鈥?submodular mutual-information greedy and spectral D-optimal column-pivoted QR 鈥?and find that they achieve similar reconstruction quality while choosing substantially different sensor subsets at the chance-level baseline; (v) test cross-city transfer within California PeMS districts; and (vi) translate the measured compressibility into an order-of-magnitude smart-sensing dividend at the US scale (Fig. 5).

The contributions together give a cross-system picture of how informational redundancy depends on multilayer graph structure in infrastructure sensing, identify a single mechanistically interpretable regime in which spectral compressibility outpaces the reach of linear reconstruction, and place a defensible lower bound on the operational and environmental cost of over-sensing under current US deployments.

---

## Results

### A multilayer graph framework for sensing compressibility

A useful theory of sensing compressibility must do two things: it must aggregate the *several* relational sources by which infrastructure sensors are coupled into a single operator whose spectral structure can be analysed, and it must produce a ratio that is invariant under arbitrary rotations within degenerate eigenspaces of that operator. We accomplish both with a multilayer super-Laplacian and a spectral-projector definition of $\rho(\varepsilon)$.

For each system we construct four sensor-relational layers 鈥?physical topology ($L_1$), Pearson correlation ($L_2$), mutual information ($L_3$, KSG estimator) and Granger causality ($L_4$) 鈥?together with a fifth caching layer of temporal-slice snapshots used only as preprocessing context, not in the compressibility analysis below (Methods). We combine the four relational layers into a single positive-semidefinite super-Laplacian

$$
\mathcal L_\omega \;=\; \underbrace{\operatorname{block-diag}(L_1, \dots, L_L)}_{L_{\mathrm{intra}}} \;+\; \omega\,\underbrace{(L^{(c)} \otimes I_N)}_{L_{\mathrm{inter}}},
$$

where $L_\ell$ is the normalised graph Laplacian of layer $\ell$, $L^{(c)}$ is the Laplacian of a path graph that couples adjacent layers (so $L_{\mathrm{inter}}$ is itself a Laplacian and $\mathcal L_\omega$ is PSD), and $\omega > 0$ tunes the inter-layer mixing. We lift a node-domain signal $\mathbf x \in \mathbb R^N$ to the super-graph via the consensus map $\tilde{\mathbf x} = \mathbf 1_L \otimes \mathbf x$. The compressibility ratio is defined in terms of *spectral projectors* of $\mathcal L_\omega$, making it invariant under arbitrary orthogonal rotations within degenerate eigenspaces. Let $r^\ast_\omega(\varepsilon)$ be the dimension of the smallest invariant subspace spanned by the lowest-eigenvalue spectral projectors of $\mathcal L_\omega$ that captures $(1-\varepsilon)$ of $\tilde{\mathbf x}$'s energy. Because the lifted signal lives in an $N$-dimensional consensus subspace, the natural per-sensor-equivalent bandwidth is

$$
k^\ast_\omega(\varepsilon) \;:=\; r^\ast_\omega(\varepsilon)\,/\,L, \qquad
\rho_\omega(\varepsilon) \;=\; 1 - k^\ast_\omega(\varepsilon)/N \;=\; 1 - r^\ast_\omega(\varepsilon)/(NL).
$$

We use $k^\ast$ throughout for the per-sensor-equivalent effective bandwidth (directly comparable to the single-layer bandwidth $r^\ast_\ell$ on $\mathbb R^N$) and $\rho$ for the fraction of sensors discardable at tolerance $\varepsilon$. Supplementary Note 1 contains precise definitions, the basis-invariance discussion, and a theorem (Theorem 1, using a Schur-complement/Riesz-projector strong-coupling argument) showing that as $\omega \to \infty$ the multilayer ratio converges to the corresponding ratio of an *averaged Laplacian* $\bar L = (1/L)\sum_\ell L_\ell$ on the same $N$ sensors.

For each system and each $\varepsilon \in \{0.05, 0.10, 0.20, 0.50\}$ we exhaustively evaluate all 15 non-empty subsets of $\{L_1, L_2, L_3, L_4\}$ across $\omega \in \{1, 5, 10\}$ (45 configurations) and report the best multilayer $\rho_\omega$ alongside the best single-layer $\rho_\ell$ (Methods, Supplementary Table S2).

Figure 3 details the nine-system results. The structural origin of compressibility is visible in the cumulative spectral energy of each system, which concentrates on the low-frequency modes of the relational operators across all nine systems (Fig. 4a): half the signal energy on most systems lies within the first ${\sim}5{-}15\%$ of eigenmodes, and 95% within ${\sim}20{-}40\%$. Multilayer compressibility $\rho_\omega(\varepsilon = 0.05)$ ranges from 0.27 (EPA monitoring at $N=103$) to 0.939 (TAMU voltage at $N=10\,000$). At the strictest tolerance $\varepsilon = 0.05$, the multilayer increment $\Delta\rho = \rho_\omega - \rho_\ell$ over the best single-layer baseline is positive on all nine systems in the current one-window sweep, ranging from $+6$ pp (EPA California) to $+87.5$ pp (TAMU V 10k); intermediate values are EPA US 2024 $+10$, EPA US 18鈥?4 $+6$, PeMS L0 $+11$, PeMS D4 L1 $+37.5$, PeMS L2 $+43.6$, TAMU load $+27$, TAMU V 2k $+57$ pp. At the looser tolerance $\varepsilon = 0.20$, used as the retention threshold for Stage 2 reconstruction below (Supplementary Table S2), $\rho$ saturates near 1 on the high-redundancy PeMS configurations (so $\Delta\rho$ collapses to $< 1$ pp), shrinks to $-1$ pp on EPA California (within the eigensolver tolerance of $\sim 1$ pp; Methods), and remains substantially positive elsewhere (TAMU V 10k $+74$ pp, TAMU V 2k $+47$ pp, TAMU load $+19$ pp, EPA US 2024 $+7$ pp). The systems with the largest multilayer gain are precisely those with the lowest single-layer baseline, where the layers carry complementary low-frequency information; in saturated systems no improvement is possible.

We deliberately do not claim a scaling law relating $k^\ast$ to $N$. A log鈥搇og least-squares fit across the nine systems at $\varepsilon = 0.05$ gives a multilayer slope $\hat\alpha = 0.25$, but the 9-system non-parametric bootstrap 95% confidence interval is $[-0.61, 0.64]$ (Methods) 鈥?wide enough to include both zero and approximately-linear scaling. Leave-one-system-out slopes vary from $-0.08$ (dropping EPA CA) to $0.40$ (dropping PeMS L2). The 9 systems are heterogeneous in infrastructure type, sample size, and construction pipeline, and the multilayer best-of-45 configuration is selected per system, so the slope is not a clean estimate of a population-level exponent. The qualitative observation that $k^\ast$ can be substantially smaller than $N$ across all systems 鈥?i.e., signals are compressible 鈥?is robust; the rate at which compressibility improves with $N$ is not statistically resolved on this dataset.

### Selection algorithms and reconstruction performance

Spectral compressibility characterises an *operator and a signal*; deployment requires a concrete *selection* of $k$ sensors and a method to reconstruct the remaining $N-k$. We use covariance-based linear minimum-MSE reconstruction throughout: given a selection $S$ and the empirical covariance $\widehat\Sigma$, the unselected nodes are predicted by $\widehat{\mathbf X}_{V\setminus S} = \widehat\Sigma_{V\setminus S, S}\,\widehat\Sigma_{S, S}^{-1}\,\mathbf X_{S}$ (the conditional-mean estimator under joint Gaussianity, with a $10^{-6}$ ridge for numerical stability; Methods).

We compare two principled and algorithmically distinct selection methods on the same reconstruction backbone:
- **MI-greedy (submodular).** Greedy maximisation of $\sum_{v \in S}\log\sigma^2_{v\,|\,S\setminus\{v\}}$ with rank-1 Schur-complement downdates, the canonical Gaussian-process near-optimal placement of ref. 6.
- **GSP-QR (spectral D-optimal).** Column-pivoted QR on the bottom-$K$ eigenvectors of the Pearson Laplacian, a D-optimal greedy of the bandlimited-recovery framework of ref. 7.

The two methods optimise different objectives but share the same downstream reconstruction. A 30-seed uniform-random baseline is included as a null. Reconstruction quality is reported as

$$
R^2_{\mathrm{unsel}} \;=\; 1 - \frac{\sum_{t,\,i \in V \setminus S}(X_{ti} - \widehat X_{ti})^2}{\sum_{t,\,i \in V \setminus S}X_{ti}^2}.
$$

At $k/N = 0.20$, MI-greedy attains $R^2_{\mathrm{unsel}} \in [0.39, 1.00]$ across nine systems and exceeds the 30-seed random baseline (mean $\pm 2\,$SD) on seven of nine systems (ED Fig. 4, Supplementary Table S3). The two principled selection methods agree to within 1 percentage point on six of nine systems and within 1.7 pp on every system 鈥?evidence that the achievable reconstruction is strongly constrained by the underlying signal structure, not only by the choice between these two algorithms.

Three configurations sit below $R^2 = 0.80$ at $\varepsilon = 0.20$ and deserve mechanistic attention:

- **EPA CA ($N=103$, $R^2 = 0.73$).** Budget exhaustion. At $k/N = 0.20$ the absolute count is $k = 21$, below the multilayer effective bandwidth $r^\ast(\varepsilon=0.20) = 34$. This places the tested budget below the graph-bandlimited identifiability count of ref. 7, which is consistent with the lower observed $R^2$ but should not be read as a tight lower bound for the covariance-based reconstructor.

- **EPA US 2018鈥?024 ($N=689$, $R^2 = 0.75$).** The achievable $R^2$ sits a few percentage points below the multilayer $1 - \varepsilon = 0.80$ reference level. We do not have a sharp theoretical decomposition of this gap; the magnitude is consistent with the submodular sub-optimality known for non-modular log-determinant maximisation$^{17}$ but a tight constant for this dataset is not available.

- **TAMU voltage 2k ($N=2\,000$, $R^2 = 0.48$).** A pronounced divergence between spectral compressibility and linear reconstruction quality: the multilayer $\rho_\omega(\varepsilon=0.20) = 0.93$ gives per-sensor-equivalent bandwidth $k^\ast \approx 140$, but the selection budget at $k/N = 0.20$ is $k = 400$ and $R^2_{\mathrm{unsel}}$ is only 0.48. Fig. 4b makes the dissociation explicit: on this system the empirical sensor count needed to reach $R^2 \geq 1 - \varepsilon$ lies far above the diagonal, whereas the other eight systems cluster on or below it. We diagnose the mechanism with the effective rank of the empirical covariance $\widehat\Sigma$ at the 95% energy threshold (Methods). For linear-MMSE reconstruction to succeed, the selection budget $k$ must approximately reach this effective rank; otherwise the inverted block $\widehat\Sigma_{S,S}^{-1}$ cannot resolve the remaining covariance structure of unselected sensors. Across the nine systems, $\mathrm{rank}_{0.95}(\widehat\Sigma)/k$ is $\leq 1$ on eight systems (so $k$ is sufficient) but equals $930/400 = 2.3$ on TAMU V 2k 鈥?the unique case where $k < \mathrm{rank}_{0.95}(\widehat\Sigma)$. The diagnostic isolates this regime as the operational reach of covariance-based linear reconstruction.

### Robustness of selected sensors to failure modes

Real sensor networks fail. We test the robustness of MI-greedy-selected subsets at $k/N = 0.20$ under three deployment-relevant failure modes (ED Fig. 5). *Uniform random dropout* removes a random fraction $p \in \{0.05, 0.10, 0.20, 0.30, 0.50\}$ of the selected sensors and is averaged over 30 seeds; it models component-level reliability failures (e.g. communication, calibration, individual-unit faults). *Worst-case adversarial removal* drops the top-$\lfloor pk \rfloor$ sensors by conditional-variance score $\ell_v = 1/(\widehat\Sigma_{S,S}^{-1})_{vv}$, a standard linear-time proxy for full greedy adversarial removal$^{23,29}$, and models targeted attack on the most informative sensors. *Spatial-cluster outage* removes all sensors within a random geographic radius and models physical disasters (power outages, flooding) that disable contiguous sub-regions of a network.

At 30% random sensor-failure rate, six of nine systems retain $R^2_{\mathrm{unsel}} > 0.97$ of the no-failure baseline (ED Fig. 5a, b). The TAMU voltage 10k configuration is the singular exception: $R^2_{\mathrm{unsel}}$ declines from 0.92 (no failure) to 0.73 (30%) and 0.57 (50%). To separate fragility forced by the spectral structure of the underlying signal from fragility introduced by linear-MMSE reconstruction, we write the local response as $R^2(p) \approx R^2(0)\cdot(1 - \alpha p)$ and decompose the empirical slope $\alpha_{\mathrm{actual}}$ into a *spectral-reference* component $\alpha_{\mathrm{ceiling}}$ 鈥?derived by interpolating the multilayer $\rho(\varepsilon)$ curve under the assumption that fewer sensors corresponds to a larger residual tolerance 鈥?and a residual $\alpha_{\mathrm{residual}} = \alpha_{\mathrm{actual}} - \alpha_{\mathrm{ceiling}}$ that captures reconstruction-induced fragility.

Across the nine systems, $\alpha_{\mathrm{residual}}$ exceeds $+0.1$ in exactly one case 鈥?TAMU voltage at $N=10\,000$ ($\alpha_{\mathrm{residual}} = +0.59$, ED Fig. 5c) 鈥?and is bounded by 0.10 in absolute value elsewhere, with six negative residuals indicating that linear reconstruction marginally outperforms the spectral-reference reference. The decomposition isolates TAMU V 10k as the regime where linear-MMSE fragility exceeds the spectral-reference prediction, consistent with the covariance effective-rank diagnostic of the previous section and locating the operational limit of the linear-MMSE backbone at this regime. Worst-case adversarial removal and spatial-cluster outage give qualitatively similar pictures (ED Fig. 5b): selected subsets are robust to roughly 20% loss without substantial $R^2$ degradation, with TAMU V 10k again the outlier under adversarial removal.

### Cross-city transferability of selection rules

A practical question for deployment is whether per-city selection requires per-city training data. We partitioned the PeMS dataset into four California districts 鈥?D4 Bay Area ($N=2\,291$), D5 Central Coast ($N=439$), D6 Central Valley ($N=651$), D7 Los Angeles ($N=1\,914$) 鈥?and constructed independent caches for each district. Spectral compressibility $\rho_\omega(\varepsilon)$ and $R^2(k/N)$ curves are consistent across districts (ED Fig. 6a鈥揵), suggesting that the underlying signal structure is shared and a transferable selection rule should be feasible.

We trained an $L_2$-regularised logistic-regression rule on three districts to predict $\Pr[\,\text{sensor } v \in \mathrm{MI\text{-}greedy}(D_{\text{train}})\,]$ from 23 per-sensor features: geographic (latitude, longitude), topological (along-freeway post-mile, lane count), categorical (direction, major-freeway one-hot, interstate indicator) and traffic-statistical (log standard deviation, log mean, daily-cycle amplitude, peak-to-off-peak amplitude). The rule was then applied to the held-out district, picking the top-$k$ sensors by predicted probability. In leave-one-district-out validation, the transferred rule degrades $R^2_{\mathrm{unsel}}$ by 0.5鈥?.1 percentage points relative to native MI-greedy run on the held-out district (ED Fig. 6b). A *cold-start* variant excluding the four traffic-statistical features 鈥?usable in a city with no flow observations yet 鈥?degrades by an additional 0.7鈥?.1 pp, for a total of 1.2鈥?.0 pp degradation against native selection.

We also explored transfer between two synthetic power-grid test cases, training on TAMU ACTIVSg2000 (Texas, $N = 2\,000$) and applying the rule to ACTIVSg10k (WECC-scale, $N = 10\,000$). The transferred rule degrades by 1.2 pp (1.0 pp cold-start) relative to native MI-greedy on the 10k case. We note an important caveat for this result: both datasets are TAMU synthetic test cases generated under a common modelling pipeline and simulated by us using a shared AC power-flow setup; the result therefore demonstrates transfer between *related* synthetic configurations rather than between independently operating power grids. Validation on a real PMU stream is beyond the data-access scope of this study and is left to future work.

### Equivalent sparse representations

The transferred logistic-regression rule agrees with native MI-greedy in only 12鈥?5% of selected sensors across districts, while reproducing the reconstruction quality of native selection. To probe this systematically, we computed pairwise Jaccard overlaps between four selection methods 鈥?MI-greedy, GSP-QR, the 23-feature transferred rule, and the 19-feature cold-start rule 鈥?at $k/N = 0.20$ across the four PeMS districts (ED Fig. 6c).

A useful reference point: for two uniformly random subsets of size $k$ drawn independently from $N$ sensors, the expected Jaccard overlap is $k/(2N-k)$, which evaluates to $\approx 0.111$ at $k/N = 0.20$. Across our 24 pairwise comparisons (four districts 脳 six method pairs), the *measured* mean Jaccard overlap is 0.16 鈥?slightly *above* the random baseline. Different selection rules thus do show modest mutual preference for similar sensors on average. But the picture changes when we focus on the two principled, theoretically distinct algorithms: MI-greedy (information-theoretic) and GSP-QR (spectral D-optimal) share only 10.9% of selected sensors on average 鈥?*essentially equal to* the random baseline of 0.11, indicating that the two algorithms sample the low-frequency subspace at chance-level overlap, neither systematically agreeing nor systematically avoiding each other across the four districts. The cross-district mean masks substantial system-to-system variation: PeMS D4 is at 0.145 (slightly above random), D5 and D6 cluster near 0.11, and PeMS D7 collapses to 0.001 (one shared sensor out of 765 in the union).

The D7 result is the striking outlier. We confirmed it is not an indexing artefact 鈥?selections were regenerated from the released code and matched bit-for-bit. On the Los Angeles district, the spectral D-optimal and information-theoretic objectives select almost entirely *disjoint* sensor subsets, far below the chance-level overlap of 0.11, while achieving similar reconstruction quality. This is a stronger pattern than mere independence; one would have to ascribe it either to a high-redundancy signal subspace structure in which many disjoint subsets reach the same reconstruction fidelity, or to systematic bias in one or both objectives. We have not isolated the mechanism and report it as an empirical observation worth further attention.

The broader practical implication, conservative relative to a "multiple equivalent sparse representations" claim, is that within an infrastructure class two principled selection objectives can choose substantially different sensor subsets and yet deliver similar reconstruction. Deployment can accommodate cost, geographic accessibility, regulatory restrictions or political feasibility while making the reconstruction penalty explicit, provided the selected subset is produced by a recognised principled algorithm and validated on held-out time blocks.

### Cost-saving potential at sensor-system scale

The compressibility ratios above can be translated into per-sensor savings only after fixing per-sensor cost and deployment-count assumptions, which vary widely across infrastructure types and operators. We provide a transparent scenario analysis (Methods; Supplementary Table S1 lists the per-sensor unit costs and deployment counts used, with sources) at the *per-system* level 鈥?keeping the analysis close to what our experiments actually measure 鈥?rather than extrapolating to global headline figures.

For a representative US deployment scenario with $50\,000$ inductive-loop traffic detectors at \$300/yr O&M, $4\,000$ PMUs at \$500/yr O&M, and $4\,600$ EPA-grade PM$_{2.5}$ monitors at \$2\,000/yr O&M (Supplementary Table S1), the per-class annual O&M baseline is approximately \$15M, \$2M and \$9M respectively, summing to ${\sim}\$26$ million per year. Applying compressibility-aware reductions at $\varepsilon = 0.20$ within each system class 鈥?taking the multilayer $\rho_\omega(\varepsilon=0.20)$ at face value per class (with the basis-mismatch caveat of the previous section retained for the PMU class), the per-class annual O&M savings are \$2M (PMU), \$15M (inductive loops), and \$7M (PM$_{2.5}$ monitors), summing to ${\sim}\$24$M per year at the US scale (Fig. 5a). Avoided capital expenditure on these counts is approximately \$308M as a one-time figure (Fig. 5b), and class-specific CO$_2$-equivalent reductions sum to ${\sim}180$ t per year (Fig. 5c) using a per-sensor lifecycle estimate of 5 t CO$_2$-eq amortised over a 10-year service life. Per-class compressibility ratios at $\varepsilon = 0.20$ 鈥?PMU $\rho_\omega = 0.995$, inductive loop $\rho_\omega = 1.000$, PM$_{2.5}$ monitor $\rho_\omega = 0.81$ 鈥?are summarised in Fig. 5d.

Global figures depend on uncertain extrapolations from infrastructure-count inventories that are not publicly available at the level of detail needed; we therefore restrict our headline estimates to the US scenario above. The figures should be read as order-of-magnitude scenario estimates conditional on the compressibility ratios we measure, not as audited deployment-savings projections; regulatory, redundancy and operational constraints not captured here will modulate actual deployable savings.

---

## Discussion

We have introduced and characterised, across nine sensor systems spanning three infrastructure classes, a multilayer graph framework for sensor compressibility. The framework places the topological, statistical, mutual-information and Granger-causal structure of a sensor network on the same operator and exposes a basis-invariant spectral compressibility ratio. The construction is theoretically anchored by a perturbation-style theorem (Supplementary Note 1) that, in the large-coupling limit, identifies the multilayer ratio with that of an averaged Laplacian on the same sensors. Empirically, this multilayer construction yields lower effective bandwidth than the best single-layer baseline on all nine systems in the current one-window sweep at the strictest tolerance $\varepsilon = 0.05$ (range $+6$ to $+87.5$ pp), with saturation on the high-redundancy PeMS configurations at looser tolerances.

The contribution of our framework relative to established sensor-placement literature is to combine multiple relational sources of structure on the same set of sensors. Krause and colleagues' submodular mutual-information placement$^{6}$ and Chen et al.'s bandlimited graph-signal sampling$^{7}$ operate on a single relational source 鈥?covariance and a chosen Laplacian, respectively. Joshi & Boyd's convex sensor selection$^{15}$ minimises an estimator-variance criterion under a sparsity constraint. Kalman-filter formulations$^{24}$ optimise placement for state estimation in dynamical systems. Determinantal-point-process samplers$^{22}$ provide diversity guarantees. Our multilayer construction is orthogonal to this body of work: it does not replace any of these objectives but reorganises the *input operator* by combining several relational matrices that prior work treats separately, and asks whether the combined operator exposes additional structure. Theorem 1 (Supplementary Note 1) shows that, in the strong-coupling limit, the combined operator's projector-energy compressibility converges to that of an averaged Laplacian on the same sensors, providing a principled reduction that connects to and complements the single-graph literature.

Three findings emerge from a careful comparison of spectral compressibility against deployable reconstruction.

First, *spectral compressibility does not in itself guarantee that a sensor budget at $k/N$ is sufficient to reconstruct the unselected sensors under linear MMSE*. On eight of nine systems the selection budget $k = 0.2N$ exceeds the empirical-covariance 95%-energy effective rank, and either selection algorithm achieves reconstruction quality close to the spectral reference. On one system (TAMU V 2k) the covariance has effective rank ${\sim}930$ at 95% energy 鈥?substantially larger than $k = 400$ 鈥?and reconstruction stalls at $R^2 = 0.48$ despite the multilayer spectral analysis indicating a much smaller effective bandwidth of roughly 140 sensors. The covariance-rank diagnostic identifies the regime where the inversion needed for linear MMSE is under-determined, marking the operational reach of linear reconstruction; closing this regime would require nonlinear graph-aware reconstruction, which is beyond the present scope.

Second, two algorithmically distinct principled selection methods 鈥?submodular MI-greedy and spectral D-optimal QR 鈥?achieve similar reconstruction quality while sampling the low-frequency subspace at chance-level pairwise overlap (mean Jaccard 0.11, matching the random-subset baseline $k/(2N-k) \approx 0.11$ at $k/N=0.20$). On one district (PeMS D7) the overlap collapses to 0.001 鈥?far below random 鈥?yet reconstruction quality is preserved. We have not isolated the mechanism behind the D7 outlier and report it as worth further attention. Practically, the broader observation that two principled algorithms reach similar reconstruction from non-overlapping sensor subsets means planners can accommodate cost, geographic, regulatory and political constraints while making the reconstruction penalty explicit, provided the selected subset is produced by a recognised principled algorithm and validated on held-out time blocks.

Third, *cross-city transfer of selection rules works robustly within the same infrastructure class*. A logistic-regression rule trained on three California traffic districts predicts informative sensors in a held-out district within ${\sim}1$ percentage point of native selection, with a cold-start variant (no flow data) within ${\sim}2$ pp. Transfer between two TAMU synthetic power-grid test cases is similarly successful; we note that those two cases share a common construction pipeline, so the result demonstrates transfer between related synthetic systems rather than between independently operating grids.

Several limitations deserve note. Our power-grid data uses synthetic test cases$^{3,20}$, not direct PMU observations from operating grids; data-access restrictions on real PMU streams (NERC compliance$^{21}$) preclude direct verification. Train/test temporal splitting was not enforced separately for graph construction and reconstruction 鈥?the same time window was used for both 鈥?so reported $R^2$ values may be modestly optimistic; we report this as a methodological caveat and a target for follow-up work. Our selection benchmark is restricted to four methods (MI-greedy, entropy-greedy, GSP-QR, random); a broader comparison against the convex-optimisation$^{15}$, Kalman-filter$^{24}$, and determinantal-point-process$^{22}$ traditions would strengthen the algorithmic claims. The cost and CO$_2$ figures are scenario estimates conditional on the per-sensor cost and deployment-count assumptions documented in Supplementary Table S1; they should not be interpreted as audited deployment-savings projections.

A natural follow-up is to replace the linear-MMSE reconstruction backbone with a learned nonlinear estimator 鈥?e.g., a masked spatio-temporal transformer$^{18,19}$ 鈥?that could in principle exploit multilayer spectral compressibility on systems where the multilayer basis and the empirical-covariance basis disagree. A preliminary end-to-end differentiable (Gumbel-Softmax) selector built on the linear backbone matches the principled algorithms on eight of the nine systems but actively under-performs uniform random selection on the TAMU 10 000-bus voltage configuration (ED Fig. 3) 鈥?the same system that shows the largest reduction in linear-MMSE robustness under sensor failure (ED Fig. 5). This is consistent with the basis-misalignment diagnosis above: when the loss surface visible to a gradient-based selector is misaligned with the underlying signal subspace, gradient information becomes actively misleading rather than merely uninformative. The exploration confirms that nonlinear reconstruction is structurally necessary, rather than merely beneficial, in the regimes where linear MMSE reaches its operational limit.

Taken together, these results give a cross-system characterisation of multilayer redundancy in infrastructure sensing and a transferable selection rule with quantifiable per-city degradation. They also identify a precise regime 鈥?operationally captured by the empirical-covariance effective-rank diagnostic 鈥?in which spectral compressibility analysis is necessary but not sufficient for sample-efficient deployment under linear estimation. By making *sensing compressibility* a measurable property of an infrastructure network rather than an aspirational claim, the framework provides operators with a principled basis for moving deployments from over-sensing 鈥?accumulated by historical inertia 鈥?towards smart-sensing budgets calibrated to the structure each network actually carries.

---

## Methods

### Data sources

**PeMS traffic data.** Caltrans Performance Measurement System (PeMS) 5-minute station data were downloaded from https://pems.dot.ca.gov for districts 4, 5, 6 and 7 (D4鈥揇7) over the 7-day window 13鈥?9 April 2026 (2 016 timesteps per station). Mainline detectors (`Type==ML`) were retained, yielding 2 291 (D4), 439 (D5), 651 (D6) and 1 914 (D7) stations. Stations with $<70\%$ non-NaN completeness were dropped (this threshold removes sensors that are persistently offline while retaining sensors that miss occasional 5-minute samples; sensitivity to thresholds in $\{60\%, 70\%, 80\%\}$ changed the retained station count by under 5%). The remaining time series were interpolated bidirectionally, log-transformed via $\log(1+x)$ to stabilise the variance of vehicle counts, and mean-centred per station so the covariance estimator sees zero-mean inputs. *Naming convention.* The cross-system Stage 1 analysis uses three PeMS configurations: PeMS L0 ($N=673$, US-101 Bay Area mainline subset), PeMS D4 L1 ($N=2\,291$, D4 mainline, identical to the D4 cache used in the cross-city analysis), and PeMS L2 ($N=5\,295$, D4鈥揇7 combined mainline). The cross-city transfer analysis (Results 搂4) re-uses the D4 cache and additionally builds independent D5, D6, D7 caches.

**EPA air-quality data.** Daily PM$_{2.5}$ observations from the EPA Air Quality System (AQS), with reference- and federal-equivalent-method measurements (parameter codes 88101 and 88502) merged. We construct three deployments: California 2024 ($N=103$, $T=366$, regional monitor coverage), continental US 2024 ($N=807$, $T=366$, all active US monitors with sufficient completeness), and a multi-year continental US set 2018鈥?024 ($N=689$, $T=2557$). Monitors with $<70\%$ daily completeness over the relevant time window are excluded. Daily PM$_{2.5}$ concentrations are mean-centred per monitor; no further transformation is applied as values are already on a normal-distribution-friendly $\mu\mathrm{g}/\mathrm{m}^3$ scale.

**TAMU power-grid data.** Synthetic AC-power-flow simulations on Texas A&M reliability test cases$^{3,20}$ ACTIVSg2000 ($N=2\,000$, Texas synthetic grid) and ACTIVSg10k ($N=10\,000$, WECC-scale synthetic grid). Hourly load profiles derived from ERCOT historical aggregates$^{25}$ were assigned proportionally to PQ buses; AC power flow was solved via PyPower$^{26}$ with a 0.5% Gaussian PMU noise model consistent with the IEEE C37.118-2011 standard$^{27}$. The full 2016 hourly load profiles contain 8 784 time points because 2016 is a leap year. Earlier one-window analyses used the first 2 016 contiguous hours for cross-system comparability; the revised analysis uses the full downloaded year for TAMU load and ACTIVSg2000 voltage, and uses temporal-split evaluation for reconstruction benchmarks. The corresponding 1 125-bus load time series forms the `TAMU load` dataset.

### Multilayer graph construction

For each system, we construct four relational layers used in the compressibility analysis, plus a fifth temporal-snapshot layer cached as preprocessing context but not entered into the Stage 1 subset search below (so the 15 non-empty subsets searched are subsets of the four relational layers). The four relational layers expose complementary information: $L_1$ encodes physical incidence relationships (which sensors are spatially or topologically adjacent), $L_2$鈥?L_3$ encode statistical co-variation (linear and nonlinear), and $L_4$ encodes directed temporal precedence (Granger causality). Hyperparameters: $K = 8$ nearest neighbours per node (chosen to balance graph connectivity against estimation noise 鈥?sparser graphs miss real correlations, denser graphs become noise-dominated), Pearson kernel width $\sigma = 1$ standard deviation, Haversine kernel width $\sigma_{\mathrm{km}} = 2$ km, KSG neighbour count $k_{\mathrm{nn}} = 5$ (standard choice in mutual-information estimation literature).

- $L_1$ *physical topology*: along-freeway $K$-nearest neighbours by Caltrans Abs_PM (PeMS), Dijkstra-distance $K$-NN on the reactance-weighted electrical graph (TAMU), Haversine $K$-NN (EPA).
- $L_2$ *Pearson correlation*: Gaussian kernel $\exp(-(1-r_{ij})^2/2\sigma^2)$ on the absolute correlation, thresholded to top-$K$ neighbours per node. Negative correlations are mapped via $|r|$ before kernelisation to guarantee non-negative edge weights and a PSD Laplacian.
- $L_3$ *mutual information*: KSG estimator$^{28}$ with $k_{\mathrm{nn}} = 5$. For systems with $N > 1\,500$, MI is computed only on $K$-nearest spatial-correlation candidates rather than all $\binom{N}{2}$ pairs, both to control cost and to match the $K$-NN sparsity of the other layers; this approximation is documented in the released code.
- $L_4$ *Granger causality*: pairwise OLS$^{30}$ with $\max{}\text{-lag} = 3$ and BH-corrected $\alpha = 0.05$ significance threshold; symmetrised via $\max(W^\top, W)$ before Laplacian construction. For $N \geq 5\,000$ we restrict the Granger evaluation to within a 50-NN candidate set per node to keep the computation tractable.

The symmetric normalised Laplacian is $L_\ell = I - D_\ell^{-1/2} W_\ell D_\ell^{-1/2}$ for each layer (with isolated-vertex convention $D_{ii}^{-1/2} = 0$ when $d_i = 0$). The inter-layer coupling is the Laplacian of a path graph on $L$ vertices that links adjacent layer-blocks: for each pair of adjacent layer-blocks $(\ell, \ell+1)$ and each sensor $v$ we add coupling weight $\omega$ between the replicas of $v$ in those two blocks, giving inter-layer Laplacian $L_{\mathrm{inter}} = L^{(c)} \otimes I_N$ where $L^{(c)}$ is the path-graph Laplacian. The super-Laplacian $\mathcal L_\omega = L_{\mathrm{intra}} + \omega L_{\mathrm{inter}}$ is PSD. Supplementary Note 1 contains the precise definitions of the spectral projectors $P_j(\mathcal L_\omega)$ and the compressibility ratio $\rho_\omega(\varepsilon)$.

### Stage 1: spectral compressibility

For each candidate subset $S \subseteq \{L_1, L_2, L_3, L_4\}$ and each $\omega \in \{1, 5, 10\}$, we construct $\mathcal L_{S,\omega}$ and compute its smallest $\min(800, |S|\cdot N - 1)$ eigenpairs by sparse Lanczos (`scipy.sparse.linalg.eigsh`). When the truncation $r_{\max} = 800$ is reached without satisfying the energy threshold for a given $\varepsilon$, we record $r^\ast \geq 800$ and exclude that $(\varepsilon, S, \omega)$ from the best-$\rho$ optimisation; this affects only the largest-$N$ smallest-$\varepsilon$ corners on TAMU V 10k. The signal is lifted as $\tilde{\mathbf x}_t = \mathbf 1_{|S|} \otimes \mathbf x_t$. The projector-cumulative energy is computed using spectral-projector grouping (Supplementary Note 1) rather than per-eigenvector ranking, making the resulting $\rho$ invariant under arbitrary orthogonal rotations within degenerate eigenspaces. Single-layer baselines $\rho_\ell$ are computed by the same pipeline with $|S| = 1$ ($\omega$ is degenerate). Up to eigensolver tolerance (numerically of order 1 pp), the multilayer optimum is at least the best single-layer baseline because the singleton subsets are members of the search; one $-1\,\text{pp}$ residual on EPA California at $\varepsilon = 0.20$ falls within this tolerance band.

**Bootstrap for the log鈥搇og slope.** For Fig. 3c we fit $\log_{10} k^\ast = \hat\alpha\,\log_{10} N + \hat\beta$ across the nine systems by ordinary least squares. The reported $\hat\alpha = 0.25$ is the point estimate; the bootstrap 95% CI [$-0.61$, $0.64$] is obtained by resampling the 9 systems with replacement 2 000 times and refitting. Leave-one-system-out slopes range from $-0.08$ to $+0.40$. Given the wide CI and the heterogeneity of the 9 sources, we do not interpret the slope as a population-level scaling exponent.

**Computational cost.** Stage 1 cache construction (per-system Pearson, MI, Granger, temporal layers) takes 5 minutes to 4 hours per system depending on $N$ and $T$, dominated by the KSG mutual-information estimator on large systems. For $N \geq 5\,000$ the MI and Granger evaluations are restricted to $K$-nearest spatial neighbours rather than all $\binom{N}{2}$ pairs, bringing TAMU V 10k from a projected ${\sim}50$ hours to under 4 hours. Stage 1 spectral analysis (per-subset, per-$\omega$ Lanczos eigendecomposition) takes seconds to minutes per configuration; the 45 configurations per system are evaluated serially with negligible total cost. Stage 2 MI-greedy and GSP-QR are dominated by the $O(k N^2)$ cost of Schur complement / QR updates; on TAMU V 10k the slowest end of our grid ($k = 7\,000$) takes approximately 3 hours single-threaded. All caches are saved to disk and re-used across Stage 1, Stage 2, robustness, and cross-city stages.

### Stage 2: selection algorithms

All selection algorithms operate on the time-domain signal matrix $\mathbf X \in \mathbb R^{T \times N}$ and the empirical covariance $\widehat\Sigma = (T-1)^{-1}\,\mathbf X^\top \mathbf X$ (mean-removed per sensor).

- *MI-greedy* (informative-Gaussian-process placement). Greedy maximisation of $\sum_{v \in S} \log\sigma^2_{v \mid S \setminus \{v\}}$ with rank-1 Schur-complement downdates after each selection. This is the canonical near-optimal Gaussian-process placement of ref. 6.

- *GSP-QR* (spectral D-optimal). Compute the smallest $K = \max(k, 32)$ eigenvectors of $L_2$ (Pearson Laplacian) and apply QR with column pivoting on $\mathbf U_K$. The pivot row indices form the selection $S$, following ref. 7.

- *Entropy-greedy* (variant Gaussian-process placement). Greedy maximisation of $H(X_S) = \tfrac{1}{2}\log\det\widehat\Sigma_{S,S}$.

- *Random baseline*. Uniform random permutation, top-$k$ prefix; 30 seeds, summarised as mean $\pm 2\sigma$.

The retention grid is $k/N \in \{0.05, 0.10, 0.20, 0.30, 0.50, 0.70\}$.

### Reconstruction: covariance-based linear MMSE

For each selection $S$ of size $k$ and each time $t$, the linear minimum-MSE reconstruction of unselected sensors is

$$
\widehat{\mathbf X}[t, V \setminus S] \;=\; \widehat\Sigma_{V\setminus S, S}\,\widehat\Sigma_{S, S}^{-1}\,\mathbf X[t, S],
$$

with diagonal ridge $10^{-6}$ added to $\widehat\Sigma_{S, S}$ before inversion. This is the covariance-based linear MMSE predictor 鈥?equivalently a kriging predictor under joint Gaussianity$^{16}$ 鈥?and we report it without claiming additional unbiasedness guarantees, which would require a parametric model and a noise assumption beyond what our data justify. Reconstruction quality is measured by

$$
R^2_{\mathrm{unsel}} \;=\; 1 - \frac{\sum_{t,\,i \in V \setminus S}(X_{ti} - \widehat X_{ti})^2}{\sum_{t,\,i \in V\setminus S}X_{ti}^2}.
$$

**Covariance effective rank.** For the TAMU V 2k discussion in Results, we report the empirical-covariance 95%-energy effective rank, defined as the smallest $r$ such that $\sum_{i=1}^r \mu_i \geq 0.95\,\sum_i \mu_i$, where $\mu_1 \geq \mu_2 \geq \cdots$ are the eigenvalues of $\widehat\Sigma$. This quantity bounds the rank that any $\widehat\Sigma_{S,S}$-based reconstruction must resolve to recover unselected sensors; for linear MMSE at retention $k/N$ to succeed in full, $k$ should be comparable to or exceed this rank.

### Robustness experiments

For each system and each of three selection methods (MI-greedy, GSP-QR, uniform random), we evaluate three failure modes plus a spectral-reference diagnostic:

- *Random failure*. 30 random subsets of size $k\cdot(1-p)$ for $p \in \{0, 0.05, 0.10, 0.20, 0.30, 0.50\}$.
- *Worst-case removal by conditional variance*. Remove the top-$\lfloor pk \rfloor$ sensors by score $\ell_v = 1/(\widehat\Sigma_{S,S}^{-1})_{vv}$, equal to the conditional variance of sensor $v$ given the other selected sensors. This is a linear-time proxy for greedy adversarial removal$^{23,29}$; we use the conditional-variance terminology rather than "leverage score" because the formula is the conditional variance under joint Gaussianity, not the standard statistical leverage score.
- *Spatial-cluster outage*. Pick a random sensor as the cluster centre; remove all sensors within an adaptive radius targeting $pk$ removals.
- *Spectral-reference diagnostic*. $R^2_{\mathrm{ref}}(k_{\mathrm{remaining}}/N)$ is computed by interpolating the Stage-1 curve $\rho_\omega(\varepsilon)$ at the $\varepsilon$ value satisfying $\rho_\omega(\varepsilon) = 1 - k_{\mathrm{remaining}}/N$. This is a heuristic reference, not a proven upper bound; we use it only to decompose the empirical fragility slope into a spectrally-predicted component and a residual.

### Cross-city transfer

For each held-out district $D_{\mathrm{out}}$ in PeMS D4鈥揇7, we train an $L_2$-regularised logistic regression for the binary target $\mathbb 1\{v \in \mathrm{MI\text{-}greedy}(D_{\mathrm{in}})\}$ on the union $D_{\mathrm{in}} = \{D4, D5, D6, D7\} \setminus \{D_{\mathrm{out}}\}$, with class-weight balancing and inverse regularisation $C = 1.0$. The 23 features per sensor are: latitude, longitude (Haversine-scaled), along-freeway post-mile (Abs_PM), lane count, 4-direction one-hot (N/S/E/W), 10-major-freeway one-hot, interstate-or-US indicator, log-standard-deviation, log-mean, daily-cycle amplitude and peak-to-off-peak amplitude. The cold-start variant drops the four traffic-statistical features (log-std, log-mean, daily-cycle, peak-off), yielding 19 static-only features.

The trained rule is applied to $D_{\mathrm{out}}$; the top-$k$ sensors by predicted probability form $S_{\mathrm{transferred}}$. Linear-MMSE reconstruction (above) on $S_{\mathrm{transferred}}$ yields $R^2_{\mathrm{transferred}}$, compared with $R^2_{\mathrm{native}}$ from running MI-greedy independently on $D_{\mathrm{out}}$.

For the synthetic-grid transfer experiment (TAMU ACTIVSg2000 鈫?ACTIVSg10k), 10 grid-specific features are used: $\log_{10}$ BASE_KV, four voltage-class one-hot bins (distribution / sub-transmission / transmission / extra-high voltage), area rank (0鈥?), big-area indicator, log voltage standard deviation, daily-cycle amplitude and peak-to-off-peak amplitude.

### Cost-saving scenario estimation

Per-sensor unit-cost estimates were compiled from public records (Supplementary Table S1 with sources): inductive-loop traffic detectors (\$3 500 capital, \$300/yr O&M), EPA-grade PM$_{2.5}$ continuous federal-reference monitors (\$25 000 capital, \$2 000/yr O&M), and PMUs (\$10 000 capital, \$500/yr O&M). Representative US deployment counts of $50\,000$ loop detectors, $4\,600$ EPA monitors and $4\,000$ PMUs are used (Supplementary Table S1); for the loop and PMU class these are operator-published counts, while EPA AQS counts are from the EPA. Per-class compressibility-aware reductions are obtained from $\rho_\omega(0.20)$ on the corresponding system. CO$_2$ savings use a per-sensor lifecycle estimate of 5 t CO$_2$-equivalent amortised over a 10-year service life. These figures are scenario estimates conditional on the cost and count assumptions; we do not attempt to estimate global savings, which would require deployment inventories that are not publicly available at the level of detail needed.

---

## Data availability

The PeMS$^{1}$, EPA AQS$^{2}$ and TAMU ACTIVSg$^{3,20}$ data underlying this study are derived from publicly available sources. Processed cache files, Stage 1 spectral analyses, Stage 2 selection vectors, all result CSVs and the random-subset null-model outputs are deposited at <!-- TODO before submission -->{{https://doi.org/10.5281/zenodo.<DOI>}}. Approximately 1 GB total; individual cache pickles range from a few MB to 152 MB.

## Code availability

The `sensingcompress` Python package 鈥?implementing the multilayer-graph framework, the Theorem 1 spectral analysis, the selection algorithms (MI-greedy, GSP-QR, entropy-greedy), the covariance-based linear-MMSE reconstruction backbone, the robustness simulator and the cross-city transfer rule 鈥?is publicly available at <!-- TODO before submission -->{{https://github.com/<user>/sensingcompress}} under an open-source licence (MIT). All Stage 1, Stage 2, Stage 3 and cross-city scripts that reproduce the figures and tables in this paper are included. Analyses were performed in Python 3.11 using NumPy$^{32}$, SciPy$^{33}$, pandas, scikit-learn$^{31}$ and Matplotlib.

---

## References

1. California Department of Transportation. Caltrans Performance Measurement System (PeMS). https://pems.dot.ca.gov (accessed 2026).
2. US Environmental Protection Agency. Air Quality System (AQS) database. https://www.epa.gov/aqs (accessed 2026).
3. Birchfield, A. B., Xu, T., Gegner, K. M., Shetye, K. S. & Overbye, T. J. Grid structural characteristics as validation criteria for synthetic networks. *IEEE Trans. Power Syst.* **32**, 3258鈥?265 (2017).
4. American Society of Civil Engineers. *2025 Report Card for America's Infrastructure* (ASCE, Reston, VA, 2025).
5. International Energy Agency. *World Energy Investment 2024* (OECD/IEA, Paris, 2024).
6. Krause, A., Singh, A. & Guestrin, C. Near-optimal sensor placements in Gaussian processes: Theory, efficient algorithms and empirical studies. *J. Mach. Learn. Res.* **9**, 235鈥?84 (2008).
7. Chen, S., Varma, R., Sandryhaila, A. & Kova膷evi膰, J. Discrete signal processing on graphs: Sampling theory. *IEEE Trans. Signal Process.* **63**, 6510鈥?523 (2015).
8. Anis, A., Gadde, A. & Ortega, A. Efficient sampling set selection for bandlimited graph signals using graph spectral proxies. *IEEE Trans. Signal Process.* **64**, 3775鈥?790 (2016).
9. Tsitsvero, M., Barbarossa, S. & Di Lorenzo, P. Signals on graphs: Uncertainty principle and sampling. *IEEE Trans. Signal Process.* **64**, 4845鈥?860 (2016).
10. Marques, A. G., Segarra, S., Leus, G. & Ribeiro, A. Stationary graph processes and spectral estimation. *IEEE Trans. Signal Process.* **65**, 5911鈥?926 (2017).
11. Shuman, D. I., Narang, S. K., Frossard, P., Ortega, A. & Vandergheynst, P. The emerging field of signal processing on graphs. *IEEE Signal Process. Mag.* **30**, 83鈥?8 (2013).
12. Sandryhaila, A. & Moura, J. M. F. Discrete signal processing on graphs. *IEEE Trans. Signal Process.* **61**, 1644鈥?656 (2013).
13. Boccaletti, S. et al. The structure and dynamics of multilayer networks. *Phys. Rep.* **544**, 1鈥?22 (2014).
14. Kivel盲, M. et al. Multilayer networks. *J. Complex Netw.* **2**, 203鈥?71 (2014).
15. Joshi, S. & Boyd, S. Sensor selection via convex optimization. *IEEE Trans. Signal Process.* **57**, 451鈥?62 (2009).
16. Cressie, N. *Statistics for Spatial Data*, rev. edn. (Wiley, New York, 1993).
17. Bian, A. A., Buhmann, J. M., Krause, A. & Tschiatschek, S. Guarantees for greedy maximization of non-submodular functions with applications. *Proc. ICML* **70**, 498鈥?07 (2017).
18. He, K. et al. Masked autoencoders are scalable vision learners. *Proc. IEEE/CVF CVPR* 16000鈥?6009 (2022).
19. Vaswani, A. et al. Attention is all you need. *Adv. Neural Inf. Process. Syst.* **30**, 5998鈥?008 (2017).
20. Birchfield, A. B., Xu, T. & Overbye, T. J. Power flow convergence and reactive power planning in the creation of large synthetic grids. *IEEE Trans. Power Syst.* **33**, 6667鈥?674 (2018).
21. Phadke, A. G. & Thorp, J. S. *Synchronized Phasor Measurements and Their Applications*, 2nd edn. (Springer, New York, 2017).
22. Kulesza, A. & Taskar, B. Determinantal point processes for machine learning. *Found. Trends Mach. Learn.* **5**, 123鈥?86 (2012).
23. Drineas, P., Magdon-Ismail, M., Mahoney, M. W. & Woodruff, D. P. Fast approximation of matrix coherence and statistical leverage. *J. Mach. Learn. Res.* **13**, 3475鈥?506 (2012).
24. Tzoumas, V., Carlone, L., Bullo, F. & Pappas, G. J. Sensor placement for optimal Kalman filtering: Fundamental limits, submodularity, and algorithms. *Proc. Am. Control Conf.* 191鈥?96 (2016).
25. Electric Reliability Council of Texas. *Hourly Load Data Archives*. https://www.ercot.com (accessed 2026).
26. Lincoln, R. & Zimmerman, R. D. PyPower 鈥?Power flow and optimal power flow in Python. https://pypi.org/project/PYPOWER (accessed 2026).
27. IEEE Power and Energy Society. *IEEE Standard for Synchrophasor Measurements for Power Systems* IEEE Std C37.118.1-2011 (IEEE, New York, 2011).
28. Kraskov, A., St枚gbauer, H. & Grassberger, P. Estimating mutual information. *Phys. Rev. E* **69**, 066138 (2004).
29. Mahoney, M. W. & Drineas, P. CUR matrix decompositions for improved data analysis. *Proc. Natl Acad. Sci. USA* **106**, 697鈥?02 (2009).
30. Granger, C. W. J. Investigating causal relations by econometric models and cross-spectral methods. *Econometrica* **37**, 424鈥?38 (1969).
31. Pedregosa, F. et al. Scikit-learn: Machine learning in Python. *J. Mach. Learn. Res.* **12**, 2825鈥?830 (2011).
32. Harris, C. R. et al. Array programming with NumPy. *Nature* **585**, 357鈥?62 (2020).
33. Virtanen, P. et al. SciPy 1.0: Fundamental algorithms for scientific computing in Python. *Nat. Methods* **17**, 261鈥?72 (2020).

---

## Acknowledgements

<!-- TODO before submission: fill in funding, computing, collaborator acknowledgements. -->

The authors thank {{collaborator names}} for helpful discussions on {{topics}}. This work was supported by {{funding source 1}} (grant {{grant ID}}) and {{funding source 2}} (grant {{grant ID}}). Computational resources were provided by {{computing facility / institution}}. The Caltrans Performance Measurement System (PeMS) is operated by the California Department of Transportation; we thank the Caltrans Division of Traffic Operations for maintaining the public-data interface. The TAMU ACTIVSg test cases were created by the Texas A&M Smart Grid Center.

## Author contributions

<!-- TODO before submission: fill in CRediT-style contributions. -->

{{Author 1}} conceived the multilayer-graph framework, designed the experiments, developed the Theorem 1 analysis and wrote the manuscript. {{Author 2}} implemented the selection-algorithm benchmarks and the cross-city transfer pipeline. {{Author 3}} carried out the TAMU power-flow simulations and the robustness experiments. {{Author N}} supervised the project. All authors discussed the results and reviewed the manuscript.

## Competing interests

The authors declare no competing interests.

## Additional information

**Supplementary information** is available for this paper at {{https://doi.org/...}}.

**Correspondence and requests for materials** should be addressed to {{corresponding author}}.

**Peer review information** *Nature Communications* thanks the anonymous reviewers for their contribution to the peer review of this work.

**Reprints and permissions information** is available at www.nature.com/reprints.

**Publisher's note** Springer Nature remains neutral with regard to jurisdictional claims in published maps and institutional affiliations.

---

## Figures

![](main_figures/Figure_1_overview.png){width=95%}

**Fig. 1 | Cross-system overview: from over-sensing to smart-sensing.** Graphical synthesis of the framework on three representative deployments at their *largest available scale*. *Top-left*: sample time series of one sensor per class (PMU voltage, $N = 10\,000$ on TAMU ACTIVSg10k; inductive-loop flow, $N = 5\,295$ on PeMS D4鈥揇7 mainline; PM$_{2.5}$ daily, $N = 807$ on EPA US 2024). *Top-centre*: continental-US map of the combined deployment ($N_\mathrm{total} = 16\,102$ sensors). *Top-right*: representative Stage 1 compressibility $\rho(\varepsilon)$ curve (multilayer solid, best single-layer dashed) and Stage 2 reconstruction $R^2$ versus retention $k/N$. *Bottom-left*: the multilayer super-Laplacian $\mathcal L_\omega = \mathrm{block\text{-}diag}(L_1, \dots, L_L) + \omega L_{\mathrm{inter}}$, where four relational layers (topology, Pearson, mutual information, Granger) and an inter-layer coupling combine into a single PSD operator whose spectral projectors define the compressibility ratio (Methods, Supplementary Note 1). *Bottom-right*: the over-sensing 鈫?smart-sensing compression cascade 鈥?retaining $k = 0.20\,N$ of a US-scale deployment yields a scenario saving of $\sim \$24$M/yr in O&M plus $\sim \$308$M in avoided capital expenditure (Methods; Supplementary Table S1). Bottom banner reports the headline cross-system finding.

\newpage

![](main_figures/Figure_2_geographic.png){width=92%}

**Fig. 2 | Geographic deployment of sensors and the resulting key-sensor selections.** Three-row 脳 two-column comparison of full-network deployment (left, dark dots) versus the top-$k$ key sensors selected by GSP-QR at $k/N = 0.20$ (right, viridis-coloured by greedy rank 鈥?lighter = picked first). Each row uses the largest available configuration for its sensor class. **a**, TAMU ACTIVSg10k synthetic WECC western US grid: 10 000 buses $\to$ 2 000 key buses. **b**, PeMS D4鈥揇7 mainline freeways across all four California districts: 5 295 loop detectors $\to$ 1 059 key detectors. **c**, EPA AQS PM$_{2.5}$ continental US 2024: 807 monitors $\to$ 161 key monitors. The retained key sensors preserve reconstruction $R^2 \geq 0.95$ on b and c (ED Fig. 5; Supplementary Table S3). Selections are basis-invariant only up to the chance-level overlap with alternative principled algorithms (ED Fig. 6c); the geographic pattern of retention varies meaningfully across systems.

\newpage

![](main_figures/Figure_3_compressibility.png){width=92%}

**Fig. 3 | Multilayer sensing compressibility across nine infrastructure systems.**
**a**, Compressibility ratio $\rho(\varepsilon)$ versus tolerance $\varepsilon$ on a log-$\varepsilon$ axis for the nine sensor systems. Solid lines: best multilayer configuration over the 15 non-empty subsets of $\{L_1, L_2, L_3, L_4\}$ and $\omega \in \{1, 5, 10\}$ (45 configurations). Dashed lines: best single-layer baseline on the same sensors. The vertical separation between solid and dashed lines is the multilayer increment $\Delta\rho$. **b**, Reconstruction $R^2$ versus retention $k/N$ for each system under both selection methods (solid: MI-greedy; dashed: GSP-QR). Dotted horizontal line marks $R^2 = 0.95$. **c**, Essential-sensor count $k^\ast(\varepsilon = 0.05)$ versus network size $N$ on log鈥搇og axes. Filled markers: multilayer construction. Hollow markers: single-layer best. Lines: ordinary-least-squares fits with annotated point estimates $\hat\alpha$ and 9-system bootstrap 95% CI on the multilayer slope. The proposal's prior expectation $N^{0.6}$ is drawn as a reference and labelled as *not replicated*. **d**, Multilayer increment $\Delta\rho = \rho_\omega - \rho_\ell$ at $\varepsilon = 0.05$ versus $N$. All nine points lie above zero, ranging from $+6$ pp (EPA California) to $+87.5$ pp (TAMU V 10k).

\newpage

![](main_figures/Figure_4_theory_empirical.png){width=92%}

**Fig. 4 | Spectral compressibility: theoretical prediction versus empirical reconstruction.**
**a**, Cumulative spectral energy of each system's signal projected onto its single-layer (Pearson) eigenbasis, plotted against the fractional eigenmode index $r/N$. Horizontal dotted lines mark the $1 - \varepsilon$ targets that define the effective bandwidth $r^\ast(\varepsilon)$. The pronounced low-frequency concentration on every system is the structural reason compressibility is possible. **b**, Theoretical effective bandwidth $r^\ast(\varepsilon)$ (from the spectral cumulant of panel a) versus empirical sensor count $k$ required for MI-greedy + covariance-MMSE reconstruction to attain $R^2 \geq 1 - \varepsilon$ at each $\varepsilon \in \{0.05, 0.10, 0.20\}$ (opacity increases with strictness). Diagonal: theory $=$ empirical. Points clustering on the diagonal indicate that the empirical-covariance basis aligns with the multilayer spectral basis; the dispersion below鈥搑ight of the diagonal localises TAMU V 2k as the regime where the two bases disagree and empirical $k$ must exceed the spectral $r^\ast$ for adequate reconstruction. **c**, Per-system comparison of multilayer $\rho_\omega$ (saturated bars) versus best single-layer $\rho_\ell$ (faded bars) at $\varepsilon = 0.05$. The gap summarises the empirical multilayer contribution in the current sweep; the magnitude reflects the structural complementarity of the four relational layers.

\newpage

![](main_figures/Figure_5_impact.png){width=85%}

**Fig. 5 | Economic and CO$_2$ impact of sensing compressibility at the US scale.**
**a**, Annual O&M savings (USD M / yr) at the US deployment scale per sensor class, using per-sensor cost estimates and operator-published deployment counts (Supplementary Table S1). **b**, One-time capital-expenditure avoidance (USD M) on the next deployment cycle, US scenario. **c**, Annual CO$_2$-equivalent savings (t / yr) per class, amortised over a 10-yr deployment cycle. The inductive-loop class dominates a鈥揷 because of its high US deployment count (50 000). **d**, Per-class compressibility ratios $\rho_\omega(\varepsilon=0.20)$ from the best multilayer configuration: PMU 99.5%, inductive loop near-saturated in the current sweep, PM$_{2.5}$ monitor 81.0%. Global figures are omitted; the global infrastructure-count inventories needed for a defensible aggregation are not publicly available (see Methods).




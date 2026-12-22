# Graph-derived compressibility guides sparse reconstruction of infrastructure sensor networks

**Authors**: {Author 1}$^{1,*}$, {Author 2}$^{1}$, {Author 3}$^{2}$, {Author N}$^{1}$

$^1${Department, Institution, City, Country}  
$^2${Department, Institution, City, Country}  
$^*$Correspondence: {corresponding.author@institution.edu}

---

## Abstract

Infrastructure operators increasingly face a paradox of abundance: dense sensor networks in traffic, power and air-quality systems improve visibility, but the cost of installation, maintenance and data handling scales with deployed count. We introduce **sensing compressibility**, a spectral measure of how many sensor-equivalent degrees of freedom are needed to describe a network state at a prescribed tolerance. The measure combines physical topology, Pearson correlation, mutual information, Granger dependence and temporal stability in a multilayer graph operator, and evaluates energy capture by basis-invariant spectral projectors. We test the approach on two parallel panels: nine United States traffic, power and air-quality scales and nine European traffic, air-quality and power scales, spanning $N=67$ to $N=10,458$ sensors and $T=8,064$ to $T=61,368$ time samples. The analysis separates full-window structural characterization from leakage-controlled reconstruction: statistical graph layers, spectral bandwidth, retained sensors and decoder parameters are re-estimated from training observations before evaluation on future blocks. In the largest PeMS field, 273.2 sensor-equivalent modes capture 95% of the lifted signal energy, corresponding to $\rho(0.05)=0.948$; the stable temporal layer improves this value by 1.74 percentage points over the best static multilayer graph. Complete PeMS L0/L1 comparisons further show that screened mutual information evaluates only 18.3% and 5.7% of candidate partners while preserving 7.55/8 and 6.44/8 full-MI top neighbours on average. These results establish a conservative route from measurable infrastructure redundancy to sensor placement and held-out state reconstruction.

---

## Introduction

Infrastructure sensing is simultaneously scarce and locally redundant. Many regions remain poorly observed, while mature traffic, power and environmental networks contain dense arrays accumulated through successive deployment cycles. These measurements remain essential for regulation, safety and control, yet installation, calibration, maintenance, communications and data stewardship all scale with network size. The relevant design question is therefore not whether sensors are useful, nor whether a universal fraction can be removed, but how many independently informative measurements are required to preserve a specified view of network state.

Graph sampling theory shows that a bandlimited signal can be recovered from selected nodes, and statistical design identifies informative subsets through covariance or mutual information.$^{6-12,15}$ Infrastructure signals, however, are rarely organized by one relation. Traffic detectors are coupled through road order, demand, nonlinear co-movement and lagged propagation; voltage fields through electrical topology and operating conditions; and air-quality monitors through geography, emissions, meteorology and regional transport. Multilayer networks can contain both complementary and structurally reducible relations, making the choice of representation part of the sensing problem itself.$^{13,14,38}$ Recent work on network coarse-graining, sparse-observation inference and super-resolution sensing further suggests that substantial dimensional reduction can preserve system-level or physical-field information, but does not establish whether the same principle holds across infrastructure classes or translates into physical sensor placement.$^{39,40,45}$

We introduce sensing compressibility as the fraction of sensor-equivalent spectral degrees of freedom not required to capture a prescribed proportion of network-state energy. The study separates two claims that are often conflated. Descriptive multilayer graph-spectral analysis asks whether observed signals concentrate in a low-dimensional multilayer graph subspace. Training-only sensor placement and future-block reconstruction ask whether a physically retained subset, chosen from that structure, reconstructs unobserved nodes during later time blocks. This separation distinguishes a descriptive spectral property from an operational reconstruction result and makes failure, distribution shift and mandatory coverage explicit deployment constraints.

The empirical design comprises parallel United States and European panels. Each contains traffic, power and hourly PM$_{2.5}$ systems at three spatial scales. The design spans measured networks and public synthetic power benchmarks, and therefore tests recurrence across system class, continent and scale without treating synthetic grids as independent field observations. The resulting 18 cases support three contributions: a common multilayer measure, an explicit structure-to-placement link, and a delineation of the regimes in which graph-guided nonlinear reconstruction adds value beyond a linear covariance ceiling. Hourly PM$_{2.5}$ networks are particularly important because regional pollution events reorganize correlation structure, while sparse reference-grade coverage remains a practical constraint.$^{41,42}$

---

## Results

### Multilayer spectral structure reveals scale-dependent compressibility

For every scale we form five sensor-relational layers: physical or topological proximity ($L_1$), Pearson correlation ($L_2$), KSG mutual information ($L_3$), Granger dependence ($L_4$) and a stable temporal layer ($L_5$). For a selected layer set, the normalised graph Laplacians are assembled into a multilayer super-Laplacian with inter-layer coupling $\omega$. A sensor signal $x\in\mathbb R^N$ is lifted to the layer-replicated graph, and the smallest low-frequency projector capturing $1-\varepsilon$ of the lifted signal energy defines $k^\ast(\varepsilon)$ and $\rho(\varepsilon)=1-k^\ast/N$.

The analysis covers 18 scales: nine in the United States and nine in Europe. The United States cases use full-year hourly TAMU load/voltage fields, four-week PeMS 5-minute traffic counts and seven years of EPA hourly PM$_{2.5}$ concentrations. The European cases use 12-week WebTRIS 15-minute traffic volumes, seven years of hourly EEA PM$_{2.5}$, and full-year 15-minute SimBench voltage magnitudes.

The projector-based analysis shows that the effective bandwidth can remain far below the deployed count even in large systems, but it also reveals substantial scale dependence. For PeMS D4-D7, the sensor-equivalent bandwidth satisfying the 95% full-energy criterion is $k^\ast(0.05)=273.2$, and the stable temporal layer increases $\rho(0.05)$ from 0.931 for the best static graph to 0.948. The corresponding values are 75.8 for national EPA PM$_{2.5}$ and 5.0 for SimBench L2. These results support compressibility as a graded system property rather than a universal deletion fraction: temporally stable relations contribute information beyond static dependence in some systems, whereas smooth voltage fields approach a low-dimensional physical ceiling.

The contrasts are scientifically useful. At PeMS L2, all five layers are selected after full-energy normalization, indicating that road structure, contemporaneous dependence, nonlinear association, lagged propagation and temporal stability retain complementary information at regional scale. SimBench voltage fields are more extreme: the field is almost perfectly smooth on the electrical graph, producing $\rho(0.05)>0.996$ at all three scales. These regimes distinguish the existence of compressibility from the additional value of multilayer mixing.

### Screened mutual information preserves the principal PeMS neighbours

Full all-pairs KSG mutual information is costly at large $N$, so PeMS and TAMU V10k use screened candidate sets derived from physical neighbours and strong Pearson candidates before KSG scores are computed. We validate this approximation on the PeMS scales where full KSG comparison remains feasible. At PeMS L0 ($N=673$), screened MI evaluates 18.3% of candidate partners, contains 96.7% of each target's full-MI top-8 neighbours and shares 7.55 of 8 top neighbours on average. At PeMS L1 ($N=2,291$), the evaluated fraction drops to 5.7%, while the screened list still shares 6.44 of 8 full-MI top neighbours. Edge-level Jaccard values after graph symmetrisation are 0.863 and 0.623, respectively.

**Table 2 | Full KSG comparison for screened mutual information on PeMS.**

| Scale | N | Candidate fraction | Full top-8 recall | Shared top-8 | Edge Jaccard |
| --- | ---: | ---: | ---: | ---: | ---: |
| PeMS L0, D4 US-101 | 673 | 0.183 | 0.967 | 7.55/8 | 0.863 |
| PeMS L1, D4 mainline | 2,291 | 0.057 | 0.908 | 6.44/8 | 0.623 |

The L1 result is not an equivalence claim. It shows that a 17.6-fold reduction in candidate evaluations still preserves most of the highest-MI neighbours and the majority of the symmetrised graph edges. This is sufficient for the role of $L_3$ in the multilayer graph, where mutual information contributes one relation among several rather than serving as the sole selection rule.

### Training-only graph structure links compressibility to sensor placement

For each scale, the training-only reconstruction analysis estimates all unobserved nodes during future time blocks from a retained set of approximately $0.2N$ sensors. The physical layer is fixed before outcome observation, whereas Pearson, mutual-information, Granger and temporal-stability layers are re-estimated only from the training partition. The layer set and sensor-equivalent bandwidth are then selected by the same projector criterion used in the descriptive spectral analysis, and QR pivoting on the resulting low-frequency sensor-domain basis fixes the retained locations before validation begins.

The nonlinear decoder receives observed sensor values, a binary observation mask, calendar features, spectral node features when computationally tractable and sparse graph messages over the training-derived aggregate graph. Three controls use the same retained sensors and temporal partitions: covariance-based linear minimum-MSE reconstruction, a true graph-free Transformer without node embeddings, and a spectral-only Transformer without graph message passing. Validation determines model settings and stopping time; the test block is used once for final comparison. This design tests two distinct transfers from multilayer spectral organization: whether its low-frequency structure identifies informative physical locations, and whether the resulting graph improves reconstruction beyond temporal attention and linear covariance alone.

### Reporting the full R2 profile reveals the error tail

A single $R^2$ number can hide different behaviours. We therefore report three complementary quantities. Mean node $R^2$ gives equal weight to each reconstructed sensor and is sensitive to low-variance tails. Median node $R^2$ describes the typical missing sensor. Pooled $R^2$ measures total explained energy over all missing sensor-time pairs. The fraction of nodes with $R^2<0$ reports how often reconstruction is worse than the train-mean baseline.

The full profile separates system-level reconstruction quality from small hard tails. Mean node $R^2$ can be dominated by low-variance sensors with small denominators, whereas pooled $R^2$ can be dominated by high-volume locations. Median node $R^2$, the complete node-wise distribution and native-unit MAE/RMSE are therefore interpreted jointly. No difficult node is replaced or repaired after inspecting the test block; any fallback or sensor augmentation must be selected from validation data and evaluated as a separate prespecified analysis.

### Implications for smart sensing

The results support a conservative interpretation. Sensing compressibility is not a licence to remove a fixed fraction of sensors from every network. It is a measurable property of the signal, graph relations and operating regime available in a deployment. Existing regulatory and safety-critical sites should be treated as mandatory anchors; predictable sites can provide virtual backup and maintenance prioritization rather than automatic removal. In new deployments, graph-selected sites should be combined with coverage, equity and failure-reserve constraints. This distinction is consistent with the broader network-resilience principle that nominal dimensional reduction and continued function under component failure are separate properties.$^{43}$

The operating value is therefore not a universal compression ratio, but a way to quantify redundancy, identify the relational layers that carry it, and choose retained sensors with an explicit reconstruction target. Cost and CO$_2$ calculations should be read as scenario estimates conditioned on unit costs, required redundancy for reliability and regulatory constraints.

---

## Methods

### Data sources

**United States traffic, power and air quality.** PeMS traffic data are 5-minute mainline detector counts from California districts 4, 5, 6 and 7 over 13 April to 10 May 2026 ($T=8,064$). The three nested traffic scales are D4 US-101 ($N=673$), all D4 mainline detectors ($N=2,291$) and D4-D7 mainline detectors ($N=5,295$). Detectors with less than 70% availability over the complete time grid are excluded; remaining gaps are filled by bidirectional interpolation. The modelling signal is $\log(1+x)$ total flow, and MAE/RMSE are reported after applying $\exp(x)-1$ to recover vehicles per 5 min. TAMU power data use Texas A&M ACTIVSg cases. The load field has $N=1,125$ buses, and voltage fields use ACTIVSg2000 and ACTIVSg10k. All three use the full 2016 leap-year hourly window ($T=8,784$). EPA AQS hourly PM$_{2.5}$ data cover 2018--2024 in GMT ($T=61,368$). Parameter-code streams 88101 and 88502 at the same AQS site are averaged within each site-hour before filtering. The three air-quality scales are California ($N=67$), the western United States ($N=152$) and the full United States ($N=460$). Stations are retained when hourly completeness is at least 50% and the longest gap is no more than 720 h; remaining gaps are filled by time interpolation. Load is reported in MW, voltage in p.u. and PM$_{2.5}$ in source concentration units ($\mu$g m$^{-3}$).

**European traffic, air quality and power.** UK WebTRIS traffic data are 15-minute volumes from 1 January to 24 March 2024 ($T=8,064$). The three scales are M25 detectors ($N=735$), major motorways M25+M1+M6+M4+M62 ($N=3,229$) and all active sites passing the availability filter ($N=6,521$). The modelling signal is $\log(1+x)$ total volume, and original-unit errors are vehicles per 15 min. EEA hourly PM$_{2.5}$ data cover 2018--2024 ($T=61,368$) and are grouped into Germany ($N=167$), Germany+France+Benelux ($N=359$) and Europe-wide high-completeness stations ($N=669$). Multiple PM$_{2.5}$ streams at the same physical station are merged by station code before filtering and interpolation. SimBench power data use pandapower AC power-flow solutions on German benchmark grids with full-year 15-minute profiles ($T=35,136$): HVMV mixed ($N=1,942$), MVLV rural ($N=5,479$) and MVLV urban ($N=10,458$). Voltage magnitudes are reported in p.u.

### Graph layers and spectral compressibility

The physical layer $L_1$ is system-specific: road order and spatial neighbours for traffic, electrical-distance neighbours for power, and Haversine-distance neighbours for air quality. $L_2$ uses absolute Pearson correlation. $L_3$ uses KSG mutual information, with screened candidates for large systems. $L_4$ uses pairwise Granger dependence with maximum lag 3. $L_5$ is a stable temporal layer obtained by estimating relation weights within time blocks and retaining edges that persist across blocks. Each weighted adjacency matrix is converted to a symmetric normalised Laplacian.

For a selected layer set $S$, the super-Laplacian is

$$
\mathcal L_\omega = \operatorname{blockdiag}(L_\ell:\ell\in S) + \omega(L^c\otimes I_N),
$$

where $L^c$ is the path-graph Laplacian over the selected layers. A node signal $x_t$ is lifted as $\mathbf 1_{|S|}\otimes x_t$. For the ordered eigenpairs $(\lambda_j,u_j)$, cumulative energy is normalized by the full Parseval energy $|S|\sum_t\|x_t\|_2^2$, not by the energy contained in a truncated numerical eigenspace. Thresholds are evaluated only after complete repeated or numerically indistinguishable eigenvalue blocks, so the result depends on spectral projectors rather than an arbitrary eigenvector basis. The smallest complete low-frequency eigenspace whose cumulative projection energy reaches $1-\varepsilon$ defines $r^\ast(\varepsilon)$; $k^\ast=r^\ast/|S|$ converts the replicated dimension to sensor equivalents and $\rho(\varepsilon)=1-k^\ast/N$. A configuration is unresolved when the computed spectrum does not reach the requested threshold.

For $L_1$--$L_4$, the analysis evaluates four singleton layers once and eleven multilayer subsets over $\omega\in\{1,5,10\}$, giving 37 unique configurations because $\omega$ has no effect for a singleton. The stable temporal layer is then compared through prespecified combinations including $L_5$ alone, the best $L_1$--$L_4$ subset, that subset plus $L_5$, and full $L_1+L_2+L_3+L_4+L_5$.

An optimum is reported only when its captured-energy threshold is resolved and its $\rho$ exceeds the upper bound of every unresolved configuration at the same tolerance. Larger eigenspaces are computed when this condition is not met; unresolved cases are not ranked as candidate optima.

### Sensor selection and reconstruction

The full-window descriptive multilayer graph-spectral analysis characterizes each system but is not used directly to estimate a future test period. For training-only sensor placement and reconstruction, $L_1$ retains the fixed physical topology, whereas $L_2$--$L_5$ are re-estimated exclusively from the training partition; the layer set and sensor-equivalent bandwidth are then selected by the same prespecified spectral criterion on these training-derived graphs. The resulting sensor-domain operator is $\bar L_S=|S|^{-1}\sum_{\ell\in S}L_\ell$. It is distinct from the layer-replicated supra-Laplacian used to define sensing compressibility; the coupling parameter $\omega$ is therefore not inserted into the collapsed sensor-domain graph. The retained set is obtained by graph-spectral column-pivoted QR on the low-frequency eigenvectors of $\bar L_S$, using $K=\max(k,32,\lceil k^\ast\rceil)$ basis vectors. The selected indices are physical sensors. Linear reconstruction uses the empirical covariance predictor

$$
\widehat X_{V\setminus S} = \widehat\Sigma_{V\setminus S,S}(\widehat\Sigma_{S,S}+10^{-6}I)^{-1}X_S.
$$

Temporal order is preserved in every reconstruction split. PeMS uses weeks 1--2 for training, week 3 for validation and week 4 for testing. WebTRIS uses weeks 1--8, 9--10 and 11--12, respectively. EPA and EEA hourly PM$_{2.5}$ use 2018--2022 for training, 2023 for validation and 2024 for testing. TAMU and SimBench use the first 60% of samples for training, the following 10% for validation and the final 30% for testing. Standardisation parameters, statistical graph layers, spectral features, retained sensors and decoder weights are estimated without access to validation or test outcomes; validation selects model settings and stopping time, and the test block is evaluated once.

The nonlinear decoder is a graph-temporal masked Transformer. Observed sensors retain their train-standardised values, unobserved sensors are zero-filled, and the model receives a binary observation mask, calendar features, training-derived low-frequency graph embeddings when available and sparse message passing over the training-derived multilayer graph. Temporal self-attention is applied along each node's window. The graph-free Transformer removes graph message passing and node features; the spectral-only Transformer keeps node features but removes graph message passing. All models are selected by validation performance and evaluated once on the held-out test segment. Neural comparisons use five initialization seeds while holding the retained sensor set fixed.

### Metrics

All $R^2$ values are computed after undoing train-only standardisation. For transformed traffic signals, signal-space $R^2$ is computed on $\log(1+x)$ and original-space MAE/RMSE are computed on recovered vehicle counts. For PM$_{2.5}$, MW and p.u. signals, the original space is the measured or simulated physical unit; PM$_{2.5}$ errors are in source concentration units ($\mu$g m$^{-3}$). We report mean node $R^2$, median node $R^2$, pooled $R^2$, the fraction of reconstructed nodes with $R^2<0$, MAE and RMSE. MAPE is calculated in the result tables for completeness but is not used as a headline metric for traffic, because near-zero flow denominators make percentage errors unstable.

### Scenario estimates

Economic and CO$_2$ effects are treated as threshold-conditioned scenarios rather than direct consequences of spectral $\rho$. For a planned deployment of $M$ sites, the avoidable count is bounded by $M(1-q)$, where $q$ is the smallest retained fraction that meets a validation service threshold after mandatory regulatory, safety, coverage, equity and failure-reserve sites are included. Costs combine source-year capital, annual operation, model-compute and maintenance assumptions; carbon combines equipment, installation, communication, computing and travel terms. All quantities are reported as sensitivity intervals per 1,000 planned sites, not as a universal global forecast.$^{44,46,47}$

---

## Data availability

The PeMS, WebTRIS, EPA AQS, EEA, SimBench and TAMU source data are derived from public data sources or public benchmark systems. Processed matrices, graph layers, selected sensor sets, result tables and figure source tables will be deposited in a permanent public research repository before publication.

## Code availability

The `sensingcompress` Python package implementing multilayer graph construction, spectral compressibility, sensor selection, linear reconstruction and masked-transformer reconstruction will be released in a public version-controlled repository under an MIT licence. The scripts that reproduce the figures and tables are included. Analyses were performed in Python using NumPy, SciPy, pandas, scikit-learn, PyTorch and Matplotlib.

---

## References

1. California Department of Transportation. Caltrans Performance Measurement System (PeMS). https://pems.dot.ca.gov (accessed 2026).
2. US Environmental Protection Agency. Air Quality System (AQS) database. https://www.epa.gov/aqs (accessed 2026).
3. Birchfield, A. B., Xu, T., Gegner, K. M., Shetye, K. S. & Overbye, T. J. Grid structural characteristics as validation criteria for synthetic networks. *IEEE Trans. Power Syst.* **32**, 3258-3265 (2017).
4. American Society of Civil Engineers. *2025 Report Card for America's Infrastructure* (ASCE, Reston, VA, 2025).
5. International Energy Agency. *World Energy Investment 2024* (OECD/IEA, Paris, 2024).
6. Krause, A., Singh, A. & Guestrin, C. Near-optimal sensor placements in Gaussian processes: Theory, efficient algorithms and empirical studies. *J. Mach. Learn. Res.* **9**, 235-284 (2008).
7. Chen, S., Varma, R., Sandryhaila, A. & Kovacevic, J. Discrete signal processing on graphs: Sampling theory. *IEEE Trans. Signal Process.* **63**, 6510-6523 (2015).
8. Anis, A., Gadde, A. & Ortega, A. Efficient sampling set selection for bandlimited graph signals using graph spectral proxies. *IEEE Trans. Signal Process.* **64**, 3775-3790 (2016).
9. Tsitsvero, M., Barbarossa, S. & Di Lorenzo, P. Signals on graphs: Uncertainty principle and sampling. *IEEE Trans. Signal Process.* **64**, 4845-4860 (2016).
10. Marques, A. G., Segarra, S., Leus, G. & Ribeiro, A. Stationary graph processes and spectral estimation. *IEEE Trans. Signal Process.* **65**, 5911-5926 (2017).
11. Shuman, D. I., Narang, S. K., Frossard, P., Ortega, A. & Vandergheynst, P. The emerging field of signal processing on graphs. *IEEE Signal Process. Mag.* **30**, 83-98 (2013).
12. Sandryhaila, A. & Moura, J. M. F. Discrete signal processing on graphs. *IEEE Trans. Signal Process.* **61**, 1644-1656 (2013).
13. Boccaletti, S. et al. The structure and dynamics of multilayer networks. *Phys. Rep.* **544**, 1-122 (2014).
14. Kivela, M. et al. Multilayer networks. *J. Complex Netw.* **2**, 203-271 (2014).
15. Joshi, S. & Boyd, S. Sensor selection via convex optimization. *IEEE Trans. Signal Process.* **57**, 451-462 (2009).
16. Cressie, N. *Statistics for Spatial Data*, rev. edn. (Wiley, New York, 1993).
17. Bian, A. A., Buhmann, J. M., Krause, A. & Tschiatschek, S. Guarantees for greedy maximization of non-submodular functions with applications. *Proc. ICML* **70**, 498-507 (2017).
18. He, K. et al. Masked autoencoders are scalable vision learners. *Proc. IEEE/CVF CVPR* 16000-16009 (2022).
19. Vaswani, A. et al. Attention is all you need. *Adv. Neural Inf. Process. Syst.* **30**, 5998-6008 (2017).
20. Birchfield, A. B., Xu, T. & Overbye, T. J. Power flow convergence and reactive power planning in the creation of large synthetic grids. *IEEE Trans. Power Syst.* **33**, 6667-6674 (2018).
21. Phadke, A. G. & Thorp, J. S. *Synchronized Phasor Measurements and Their Applications*, 2nd edn. (Springer, New York, 2017).
22. Kulesza, A. & Taskar, B. Determinantal point processes for machine learning. *Found. Trends Mach. Learn.* **5**, 123-186 (2012).
23. Drineas, P., Magdon-Ismail, M., Mahoney, M. W. & Woodruff, D. P. Fast approximation of matrix coherence and statistical leverage. *J. Mach. Learn. Res.* **13**, 3475-3506 (2012).
24. Tzoumas, V., Carlone, L., Bullo, F. & Pappas, G. J. Sensor placement for optimal Kalman filtering: Fundamental limits, submodularity, and algorithms. *Proc. Am. Control Conf.* 191-196 (2016).
25. Electric Reliability Council of Texas. *Hourly Load Data Archives*. https://www.ercot.com (accessed 2026).
26. Lincoln, R. & Zimmerman, R. D. PyPower: Power flow and optimal power flow in Python. https://pypi.org/project/PYPOWER (accessed 2026).
27. IEEE Power and Energy Society. *IEEE Standard for Synchrophasor Measurements for Power Systems* IEEE Std C37.118.1-2011 (IEEE, New York, 2011).
28. Kraskov, A., Stogbauer, H. & Grassberger, P. Estimating mutual information. *Phys. Rev. E* **69**, 066138 (2004).
29. Mahoney, M. W. & Drineas, P. CUR matrix decompositions for improved data analysis. *Proc. Natl Acad. Sci. USA* **106**, 697-702 (2009).
30. Granger, C. W. J. Investigating causal relations by econometric models and cross-spectral methods. *Econometrica* **37**, 424-438 (1969).
31. Pedregosa, F. et al. Scikit-learn: Machine learning in Python. *J. Mach. Learn. Res.* **12**, 2825-2830 (2011).
32. Harris, C. R. et al. Array programming with NumPy. *Nature* **585**, 357-362 (2020).
33. Virtanen, P. et al. SciPy 1.0: Fundamental algorithms for scientific computing in Python. *Nat. Methods* **17**, 261-272 (2020).
34. National Highways. WebTRIS traffic flow data. https://webtris.nationalhighways.co.uk (accessed 2026).
35. European Environment Agency. Air quality e-reporting database. https://www.eea.europa.eu/en/datahub/datahubitem-view/c5bbafc4-98d4-41cd-a3bb-58a80d3928a1 (accessed 2026).
36. Meinecke, S. et al. SimBench: An open source benchmark dataset for power system studies. *Energies* **13**, 3290 (2020).
37. Thurner, L. et al. pandapower - an open-source Python tool for convenient modeling, analysis, and optimization of electric power systems. *IEEE Trans. Power Syst.* **33**, 6510-6521 (2018).
38. De Domenico, M., Nicosia, V., Arenas, A. & Latora, V. Structural reducibility of multilayer networks. *Nat. Commun.* **6**, 6864 (2015).
39. Zhang, Z., Ghavasieh, A., Zhang, J. & De Domenico, M. Coarse-graining network flow through statistical physics and machine learning. *Nat. Commun.* **16**, 1605 (2025).
40. Zhai, Z.-M., Stern, B. D. & Lai, Y.-C. Bridging known and unknown dynamics by transformer-based machine-learning inference from sparse observations. *Nat. Commun.* **16**, 8053 (2025).
41. Bashan, N. F., Li, W. & Wang, Q. R. Dynamics of PM$_{2.5}$ and network activity during extreme pollution events. *npj Clim. Atmos. Sci.* **7**, 171 (2024).
42. Schmitz, S. & von Schneidemesser, E. Harness low-cost sensors for the targeted assessment of policy. *npj Clim. Atmos. Sci.* **8**, 360 (2025).
43. Gao, J., Barzel, B. & Barabasi, A.-L. Universal resilience patterns in complex networks. *Nature* **530**, 307-312 (2016).
44. Williams, E. Environmental effects of information and communications technologies. *Nature* **479**, 354-358 (2011).
45. Zhang, F. et al. Flexible, super-resolution skin with in-sensor hyperdimensional computing for real-time pressure field perception. *Sci. Adv.* **12**, https://doi.org/10.1126/sciadv.aee4065 (2026).
46. Federal Highway Administration. *Traffic Detector Handbook: Third Edition, Volume II*, FHWA-HRT-06-139 (US Department of Transportation, 2006); https://www.fhwa.dot.gov/publications/research/operations/its/06139/.
47. US Environmental Protection Agency Office of Inspector General. *Decline in EPA Particulate Matter Methods Development Activities May Hamper Timely Achievement of Program Goals*, Report 2003-P-00016 (2003); https://www.epa.gov/sites/default/files/2015-12/documents/pmreport20030930.pdf.

---

## Acknowledgements

The authors thank {collaborator names} for helpful discussions. This work was supported by {funding source 1} and {funding source 2}. Computational resources were provided by {computing facility / institution}. We acknowledge Caltrans PeMS, National Highways WebTRIS, the US Environmental Protection Agency Air Quality System, the European Environment Agency, the Texas A&M ACTIVSg project and the SimBench project for maintaining the data and benchmark resources used here.

## Author contributions

{Author 1} conceived the multilayer graph formulation, designed the experiments, developed the spectral analysis and wrote the manuscript. {Author 2} implemented the selection and reconstruction analyses. {Author 3} carried out the power-system simulations. {Author N} supervised the project. All authors discussed the results and revised the manuscript.

## Competing interests

The authors declare no competing interests.

## Additional information

**Supplementary information** accompanies this manuscript.

**Correspondence and requests for materials** should be addressed to {corresponding author}.

**Reprints and permissions information** is available at www.nature.com/reprints.

**Publisher's note** Springer Nature remains neutral with regard to jurisdictional claims in published maps and institutional affiliations.

---

## Figures

![](main_figures/Figure_1_study_design_us_eu.png){width=95%}

**Fig. 1 | Sensing compressibility and future-block reconstruction across two continental panels.** **a**, Descriptive multilayer graph-spectral analysis measures the sensor-equivalent degrees of freedom supported by physical topology, correlation, mutual information, lagged dependence and temporal stability. Training-only sensor placement then rebuilds the statistical layers, selects retained sensors and reconstructs unobserved states in future blocks. **b**, Number of sensors and time samples in the 18 analysed scales; colour denotes system class and shape denotes continental panel. **c,d**, Physical locations at the largest United States and European scales. Traffic and air-quality points are field monitoring sites; TAMU and SimBench power points are public synthetic-grid benchmark buses and are not presented as independent field observations.

# Supplementary Information

## Supplementary Note 1 | Data panels and scale definitions

The numerical study contains 18 infrastructure scales grouped into two geographic panels. The United States panel contains California PeMS traffic, TAMU ACTIVSg power-system states and EPA AQS hourly PM$_{2.5}$ monitoring. The European panel contains UK WebTRIS traffic, EEA hourly PM$_{2.5}$ air-quality monitoring and SimBench German benchmark power systems.

PeMS traffic data are 5-minute mainline detector counts over 13 April to 10 May 2026. The three nested scales are D4 US-101 ($N=673$), all D4 mainline detectors ($N=2,291$) and D4-D7 mainline detectors ($N=5,295$), all with $T=8,064$ time samples. TAMU data use full-year hourly 2016 load and voltage states with $T=8,784$. The load field has $N=1,125$ buses, and voltage fields use ACTIVSg2000 and ACTIVSg10k. EPA hourly PM$_{2.5}$ data cover 2018--2024 ($T=61,368$) for California ($N=67$), the western United States ($N=152$) and the full United States ($N=460$). Multiple PM$_{2.5}$ streams at the same AQS site are averaged within each site-hour before completeness filtering.

WebTRIS traffic data are 15-minute volumes from 1 January to 24 March 2024 ($T=8,064$). The scales are M25 ($N=735$), major motorways M25+M1+M6+M4+M62 ($N=3,229$) and all active sites passing the availability criterion ($N=6,521$). EEA hourly PM$_{2.5}$ data cover 2018--2024 ($T=61,368$) and are grouped into Germany ($N=167$), Germany+France+Benelux ($N=359$) and Europe-wide high-completeness stations ($N=669$). SimBench uses full-year 15-minute AC power-flow voltage magnitudes ($T=35,136$) for HVMV mixed, MVLV rural and MVLV urban grids.

Traffic models use $\log(1+x)$ as the modelling signal and report physical errors after applying $\exp(x)-1$. PM$_{2.5}$, MW load and p.u. voltage models use the physical signal after undoing train-only standardisation.

## Supplementary Note 2 | Multilayer graph and spectral compressibility

For each scale, five relational layers are constructed. $L_1$ encodes physical or topological proximity: road-order and spatial neighbours for traffic, electrical-distance neighbours for power and Haversine-distance neighbours for air quality. $L_2$ is based on absolute Pearson correlation, $L_3$ on KSG mutual information, $L_4$ on Granger dependence with maximum lag 3, and $L_5$ on temporally stable relations estimated across time blocks. Each layer is converted to a symmetric normalised Laplacian.

For a layer set $S$, the super-Laplacian is

$$
\mathcal L_\omega = \operatorname{blockdiag}(L_\ell:\ell\in S) + \omega(L^c\otimes I_N),
$$

where $L^c$ is the path-graph Laplacian connecting selected layers. A node signal $x_t$ is lifted to $\mathbf 1_{|S|}\otimes x_t$. If $U_r$ contains complete low-frequency eigenspaces through rank $r$, its captured-energy fraction is

$$
E(r)=\frac{\sum_t\|U_r^\top(\mathbf 1_{|S|}\otimes x_t)\|_2^2}{|S|\sum_t\|x_t\|_2^2}.
$$

The denominator is the full lifted-signal Parseval energy. Numerically truncated spectra are not renormalized to one. Repeated and near-repeated eigenvalues are accumulated as complete projector blocks, and a result is reported only when $E(r)\geq1-\varepsilon$ before the truncation boundary. The smallest complete eigenspace satisfying this criterion defines $r^\ast(\varepsilon)$, $k^\ast=r^\ast/|S|$ reports sensor-equivalent bandwidth and $\rho(\varepsilon)=1-k^\ast/N$.

### Projector invariance and residual interpretation

Let $Y$ collect the lifted snapshots as columns and let $P_r=U_rU_r^\top$.
If a repeated-eigenvalue block is represented by another orthonormal basis
$U_rQ$, then

$$
(U_rQ)(U_rQ)^\top=U_rQQ^\top U_r^\top=P_r.
$$

Consequently $E(r)=\|P_rY\|_F^2/\|Y\|_F^2$ is independent of the numerical
basis returned inside a complete eigenspace. Orthogonal decomposition also
gives

$$
\frac{\|(I-P_r)Y\|_F^2}{\|Y\|_F^2}=1-E(r)\leq\varepsilon.
$$

Thus $k^\ast$ is the sensor-equivalent dimension of a low-frequency subspace
whose projection has at most $\varepsilon$ relative squared error over the
analysed snapshots. This is an aggregate energy statement, not a worst-case
guarantee for every time instant or node. It also does not imply that
$\rho N$ arbitrary sensors can be removed. Recoverability from physical nodes
depends on the conditioning of the sampling operator, distribution shift and
model error; these are tested separately by QR selection and future-block
reconstruction on held-out future observations.

### Supplementary Table S1 | Spectral compressibility across 18 scales

Each row in the complete table is generated from a configuration that reaches
the requested energy threshold before the numerical spectral boundary. The
reported optimum must also exceed the compression upper bound of every
unresolved configuration at the same scale. Table fields include the selected
layer set, coupling, captured-energy fraction, $k^\ast$, $\rho$, stable-layer
gain, numerical mode count and the upper bound for unresolved configurations. Values obtained by
renormalizing a truncated eigenspace are excluded.


## Supplementary Note 3 | Screened mutual information comparison on PeMS

Full all-pairs KSG mutual information is computationally expensive in large systems. For PeMS and TAMU V10k, candidate partners are first restricted by physical neighbours and high Pearson-correlation candidates, and KSG scores are then evaluated only on the screened set. PeMS L0 and L1 permit direct comparison against full KSG mutual information.

### Supplementary Table S2 | Screened KSG comparison against full KSG on PeMS

| Scale | N | Targets | Candidate fraction | Full top-8 recall | Screened/full top-8 overlap | Shared top-8 count | Edge recall | Edge precision | Edge Jaccard |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PeMS L0 D4 US-101 | 673 | 673 | 0.183 | 0.967 | 0.943 | 7.55/8 | 0.928 | 0.925 | 0.863 |
| PeMS L1 D4 mainline | 2,291 | 2,291 | 0.057 | 0.908 | 0.805 | 6.44/8 | 0.764 | 0.771 | 0.623 |

The screened set evaluates 18.3% of candidate partners at PeMS L0 and 5.7% at PeMS L1. It preserves 7.55 of 8 and 6.44 of 8 full-MI top neighbours on average, respectively. The approximation is therefore used as a sparse information layer rather than as a stand-alone selection rule.

## Supplementary Note 4 | Sensor selection and reconstruction metrics

Full-window graphs quantify descriptive multilayer spectral energy concentration. Before training-only sensor placement and future-block reconstruction, fixed physical topology is retained as $L_1$, whereas $L_2$--$L_5$, the selected layer set and sensor-equivalent bandwidth are re-estimated using the training partition only. Retained sensors are selected by graph-spectral column-pivoted QR on the low-frequency basis of the resulting collapsed sensor-domain graph $\bar L_S=|S|^{-1}\sum_{\ell\in S}L_\ell$. This operator preserves layer identity but is not the layer-replicated supra-Laplacian and does not reuse its coupling parameter $\omega$. Reconstruction uses the same retained set for all compared methods. The reported graph-guided decoder is a graph-temporal masked Transformer with observed values, binary observation masks, calendar features, training-derived spectral node embeddings when tractable, temporal self-attention at each node and sparse graph message passing between nodes. It does not contain dense spatial self-attention. Comparison methods are covariance-based linear reconstruction, a true graph-free Transformer and a spectral-only Transformer without graph message passing. For systems above the current eigensolver threshold, zero spectral features are explicitly identified as a zero-embedding control rather than a spectral representation.

Let $U_K\in\mathbb R^{N\times K}$ contain the lowest-frequency eigenvectors
of $\bar L_S$, where
$K=\min\{N-1,\max(k,32,\lceil k^\ast\rceil)\}$. Column-pivoted QR of
$U_K^\top$ produces an ordered sensor ranking, and the first $k$ pivots form
the retained set. The ranking and selected layer set are fixed before
validation. All compared decoders use the identical training-derived graph
and the same physical retained-sensor set.

For a standardised signal $z_{t,i}$ and observation indicator $m_i$, the model
input at time $t$ and node $i$ is

$$
h^{(0)}_{t,i}=\operatorname{MLP}([m_i z_{t,i},m_i,c_t,e_i]),
$$

where $c_t$ contains cyclic time-of-day, day-of-week and day-of-year features,
and $e_i$ contains low-frequency node features when available. From the
non-negative off-diagonal part of $I-\bar L_S$, at most the largest prescribed
number of neighbours per row are retained and row-normalised to form $A_S$.
Each graph-temporal block applies

$$
\tilde h=\operatorname{LN}\!\left(h+g\,\operatorname{MLP}(A_Sh)\right),
\qquad
h^+=\operatorname{LN}\!\left(\tilde h+
\operatorname{Transformer}_{t}(\tilde h)\right),
$$

where the temporal transformer attends along the window independently for each
node and $g$ is a learned scalar gate. The output layer predicts all missing
entries while copying observed entries unchanged. Training minimises mean
squared error only over unobserved nodes,

$$
\mathcal J(\theta)=
\frac{\sum_{t,i}(1-m_i)(\widehat z_{t,i}-z_{t,i})^2}
{\sum_{t,i}(1-m_i)}.
$$

The epoch with highest validation mean-node $R^2$ is retained. The graph-free
control sets $A_S$ absent and $e_i$ to dimension zero; the spectral-only
control retains $e_i$ but removes graph messages. The multilayer-graph model uses
both sources when the spectral calculation is tractable. Thus all neural
comparisons share the same temporal encoder, retained sensors, optimisation
schedule and data partitions. Final comparisons use decoder seeds 0--4 for
each neural variant; these seeds vary model initialization and optimization,
not the deterministic graph-spectral QR sensor ranking.

## Supplementary Note 7 | Threshold-conditioned economic and carbon scenarios

Economic effects are evaluated for a hypothetical new deployment of 1,000
candidate measurement points. The retained fraction $q$ is not set equal to
$1-\rho$; it is selected from validation after mandatory safety, regulatory,
coverage, equity and failure-reserve sites are included. Values below therefore
show the arithmetic consequences of $q=0.2$, 0.4 and 0.6, rather than predicted
removal rates for an existing network.

The FHWA Traffic Detector Handbook reports a historical annualized cost of
US$746 per lane for inductive-loop detection in a six-lane freeway station
comparison. At 800, 600 and 400 avoided lane measurement points, this gives
source-year annualized amounts of US$596,800, US$447,600 and US$298,400,
respectively. The handbook notes additional delay and fuel costs during loop
installation; these are not included here.

The 2003 EPA Inspector General report lists PM$_{2.5}$ monitor capital costs of
US$11,000--85,000 and annual operation and maintenance costs of
US$8,000--53,000, depending on monitor type. Applying those historical ranges
to the same three scenarios gives:

| Retained fraction $q$ | Avoided candidate sites | Capital range (2003 US$ million) | Annual O&M range (2003 US$ million) |
|---:|---:|---:|---:|
| 0.2 | 800 | 8.8--68.0 | 6.4--42.4 |
| 0.4 | 600 | 6.6--51.0 | 4.8--31.8 |
| 0.6 | 400 | 4.4--34.0 | 3.2--21.2 |

These values are source-year sensitivity anchors, not current procurement
quotes. A deployment-specific analysis must preserve monitor-type mix,
inflation year, labour, calibration, telemetry, land, permitting, replacement
and model-compute costs. For an existing network, the relevant benefit is
maintenance prioritisation or virtual backup rather than avoided historical
capital expenditure.

Lifecycle greenhouse-gas effects are represented as

$$
\Delta G=M(1-q)\left[g_{\rm equipment}+g_{\rm install}
+a_n(g_{\rm communication}+g_{\rm travel})\right]-g_{\rm model},
$$

where every $g$ is measured in kg CO$_2$e and $a_n$ annualises recurring terms
over the assessment horizon. A numerical carbon result requires supplier
environmental product declarations, installation energy and materials,
communication power and data volume, maintenance travel records, equipment
life and measured training/inference energy. Because these inputs differ
fundamentally among loops, PM monitors and grid instrumentation, no universal
kg CO$_2$e-per-sensor value is assigned. Any validated savings should first be
tested against reliability reserves and can be redirected to underserved
areas, calibration, mobile campaigns and failure resilience.

For every scale we report mean node $R^2$, median node $R^2$, pooled $R^2$, the fraction of reconstructed nodes with node-wise $R^2<0$, MAE and RMSE. Original-space metrics are used for physical interpretation: vehicles per 5 min for PeMS, vehicles per 15 min for WebTRIS, PM$_{2.5}$ concentration ($\mu$g m$^{-3}$), MW load and p.u. voltage.

Temporal partitions are contiguous. PeMS uses weeks 1--2/3/4 for training,
validation and testing; WebTRIS uses weeks 1--8/9--10/11--12; EPA and EEA
hourly PM$_{2.5}$ use years 2018--2022/2023/2024; TAMU and SimBench use
chronological 60%/10%/30% partitions. No random temporal shuffling is applied.
All fitted transformations and graph relations are estimated from the training
partition.

### Supplementary Tables S3-S4 | Reconstruction outcomes and evaluation metrics

The complete reconstruction tables include only analyses whose data-dependent
graph layers, layer selection and retained-sensor set were estimated from the
training partition. Each row reports the same physical retained-sensor set for
linear minimum-MSE reconstruction, the graph-free Transformer, the spectral-only
Transformer and the multilayer-graph masked Transformer. Table S3 reports mean node,
median node and pooled $R^2$, the fraction of reconstructed nodes with
$R^2<0$, and MAE/RMSE in the original physical unit. Table S4 reports pooled
$R^2$ for all four reconstruction methods. Model settings are selected from
validation data and the test block is evaluated once.

## Supplementary Note 5 | United States hourly PM$_{2.5}$ results

EPA AQS hourly PM$_{2.5}$ supplies the United States air-quality counterpart to the EEA panel. The state, regional and national scales all select the five-layer graph at the 95% energy criterion.

| Panel | Class | Scale | Scope | N | T | Best layer set | rho(0.05) | k*(0.05) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| US | Air | EPA L0 | California PM2.5 | 67 | 61,368 | L1+L2+L3+L4+L5 | 0.827 | 11.6 |
| US | Air | EPA L1 | Western US PM2.5 | 152 | 61,368 | L1+L2+L3+L4+L5 | 0.836 | 25.0 |
| US | Air | EPA L2 | United States PM2.5 | 460 | 61,368 | L1+L2+L3+L4+L5 | 0.835 | 75.8 |

## Data and code availability

All source data are from public transportation, air-quality or benchmark power-system resources: Caltrans PeMS, National Highways WebTRIS, the US Environmental Protection Agency Air Quality System, the European Environment Agency, Texas A&M ACTIVSg and SimBench. Analysis code and figure-generation scripts are maintained in the project repository. A permanent archive DOI will be added before submission.

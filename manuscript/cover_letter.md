# Cover Letter

Dear Editors,

Please consider our manuscript, **"Graph-derived compressibility guides sparse reconstruction of infrastructure sensor networks"**, for publication in a Nature Portfolio journal.

Infrastructure agencies increasingly operate dense sensor networks: freeway loop detectors, grid measurement buses and air-quality monitors. These systems improve safety and visibility, but the number of deployed sensors also determines installation cost, maintenance load, communications burden and carbon footprint. The central question of the manuscript is therefore simple and operational: how many sensors are structurally necessary to recover the state of a large infrastructure network?

We introduce **sensing compressibility**, a multilayer graph-spectral measure that quantifies the sensor-equivalent bandwidth of a network state. The graph combines five relational layers: physical or topological proximity, Pearson correlation, KSG mutual information, Granger dependence and stable temporal coupling. We then connect this spectral structure to a concrete reconstruction task by selecting retained sensors from the low-frequency graph basis and reconstructing missing nodes with a graph-guided masked temporal transformer.

The empirical evidence is organised as two parallel geographic panels. The United States panel contains PeMS traffic, TAMU power and EPA hourly PM$_{2.5}$ monitoring, each at three scales. The European panel contains UK WebTRIS traffic, EEA hourly PM$_{2.5}$ monitoring and SimBench German power grids, each at three scales. The resulting 18-scale study spans $N=67$ to $N=10,458$ sensors and $T=8,064$ to $T=61,368$ time samples.

The principal findings and validation design are:

1. Full-energy, basis-invariant spectral projectors identify strong but scale-dependent concentration across the two continental panels. In the largest PeMS field, 273.2 sensor-equivalent modes capture 95% of lifted signal energy, giving $\rho(0.05)=0.948$.
2. The temporal-stability layer raises PeMS L2 compressibility by 1.74 percentage points over the best static multilayer graph and contributes additional concentration in hourly PM$_{2.5}$ analyses satisfying the prespecified spectral-energy criterion.
3. Candidate-screened KSG mutual information preserves most full-KSG PeMS neighbours while reducing candidate evaluations by 5.5-fold at L0 and 17.6-fold at L1.
4. The reconstruction study is temporally isolated: every data-dependent graph layer, spectral bandwidth and retained-sensor set is estimated from training observations; validation selects model settings, and future test blocks are evaluated once.
5. Graph-free, spectral-only, graph-guided and linear covariance decoders are compared on identical retained sensors using node-wise and pooled $R^2$, failure-tail frequency and absolute errors in native physical units.

We believe the manuscript will interest readers working in infrastructure systems, graph signal processing, intelligent transportation, power-system monitoring, air-quality sensing and scientific machine learning. The work contributes a common quantitative language for sensor redundancy and shows when graph-derived structure transfers from spectral analysis to deployable reconstruction.

All data sources are public or derived from public benchmark systems. The manuscript includes code and data-availability statements for the analysis tables and figure-generation scripts.

Sincerely,

{Corresponding Author}

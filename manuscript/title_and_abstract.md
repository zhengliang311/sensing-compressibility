# Title and Abstract

## Title

Graph-derived compressibility guides sparse reconstruction of infrastructure sensor networks

## Short Title

Compressibility of infrastructure sensing

## Abstract

Dense sensor networks in traffic, power and air-quality systems improve operational visibility, but their installation, maintenance and data handling costs scale with deployed count. Here we introduce sensing compressibility, a graph-spectral measure of how many sensor-equivalent degrees of freedom are needed to describe a network state at a prescribed tolerance. The method combines physical topology, Pearson correlation, mutual information, Granger dependence and temporal stability in a multilayer graph operator, then uses the resulting low-frequency structure to select sensors and guide masked temporal reconstruction. We evaluate the approach on two parallel panels: nine United States traffic, power and air-quality scales and nine European traffic, air-quality and power scales, spanning $N=67$ to $N=10,458$ sensors and $T=8,064$ to $T=61,368$ time samples. Full Parseval normalization and basis-invariant spectral projectors reveal strong but scale-dependent concentration: in the largest PeMS field, 273.2 sensor-equivalent modes capture 95% of lifted signal energy, corresponding to $\rho(0.05)=0.948$, and the stable temporal layer improves this value by 1.74 percentage points over the best static graph. Candidate-screened mutual information preserves 7.55/8 and 6.44/8 full-MI top neighbours at PeMS L0 and L1 while evaluating only 18.3% and 5.7% of candidate partners. A leakage-controlled reconstruction analysis re-estimates statistical graph layers from training observations, selects retained sensors by graph-spectral QR and evaluates graph-temporal masked Transformer reconstruction on future blocks. This framework provides a conservative route from measurable infrastructure redundancy to sensor placement and state reconstruction.

## Key Result Statements

- Multilayer spectral compressibility is evaluated in 18 infrastructure scales across the United States and Europe using full-energy, basis-invariant projectors.
- The stable temporal layer contributes measurable additional concentration in PeMS L2 and in hourly PM$_{2.5}$ analyses satisfying the prespecified spectral-energy criterion.
- Screened mutual information preserves most full-KSG PeMS neighbours while reducing candidate evaluations by 5.5-fold at L0 and 17.6-fold at L1.
- Training-only sensor-placement analysis rebuilds all data-dependent graph layers before retained-sensor selection and future-block reconstruction.
- Reconstruction is reported with complementary node-wise and pooled $R^2$ measures and absolute errors in native physical units.

# Fullscale pipeline methods note: graph construction vs spectral analysis

Date: 2026-05-24

This note records the two-stage computational workflow used in the fullscale revision. It is intended for manuscript Methods, Supplementary Methods, computational reproducibility notes, and reviewer responses.

## Overview

The fullscale analysis separates two computational stages:

1. Multilayer graph/cache construction.
2. Stage 1 fullscale compressibility sweep by spectral analysis.

This separation is important because the expensive operations differ. Mutual information (MI) and Granger causality are graph-construction costs. The current Stage 1 sweep does not recompute MI or Granger; it reads cached graph layers and spends time primarily on sparse eigensolvers for large single-layer or super-Laplacian operators.

## Stage A: multilayer graph/cache construction

Purpose: build reusable multilayer graph caches for each infrastructure scale.

Input:

- Raw or processed sensor time series `X` with shape `(T, N)`.
- Spatial/topological metadata, e.g. power-grid branches, PeMS detector metadata, EPA monitor coordinates.

Output:

- One cache per system/scale, containing `X`, metadata, and graph layers such as `W_road`/`W_dist`, `W_corr`, `W_mi`, `W_gran`, and temporal-slice layers.

Main layers:

- Layer 1, physical/topological layer:
  - Power: electrical-distance KNN graph based on network shortest paths weighted by branch reactance, not Euclidean bus-coordinate distance.
  - Traffic: road-topology graph using freeway/direction/postmile adjacency, plus spatial-distance KNN when relevant.
  - Air: spatial-distance KNN graph based on monitor coordinates.
- Layer 2, Pearson layer:
  - Sparse Pearson-correlation KNN graph from sensor time series.
- Layer 3, mutual-information layer:
  - Moderate-size systems use full pairwise KSG MI followed by top-k sparsification.
  - Largest PeMS and TAMU V10k caches use physics-guided screened MI: candidate pairs are selected from domain-specific physical neighborhoods plus Pearson top-100, then the same KSG MI estimator is evaluated only on candidates.
- Layer 4, Granger layer:
  - Pairwise Granger-causality graph with max lag and significance threshold, symmetrized for the undirected spectral analysis layer.
- Layer 5, temporal-slice layer:
  - Correlation graphs over temporal windows, used for temporal/stability analysis rather than the main Stage 1 layer-subset sweep.

Main cost drivers:

- Full pairwise MI is expensive because it evaluates the KSG estimator for each target sensor against all other sensors.
- Granger causality is also expensive because it fits lagged models for many directed sensor pairs.
- Large-cache construction therefore needs checkpoints and, for the largest systems, screened MI.

Current MI audit status:

- Full pairwise MI: TAMU N1125, TAMU V2k, EPA CA, EPA US 2024, EPA US multiyear.
- Physics-guided screened MI: TAMU V10k, PeMS L0, PeMS L1, PeMS L2.
- Screened MI is not claimed as exact equivalence. It is a scalable approximation validated by PeMS L0/L1 full-MI audits.

## Stage B: Stage 1 fullscale compressibility sweep

Purpose: quantify spectral compressibility for each fullscale cache and identify which layer combinations produce the strongest compression.

Input:

- The precomputed fullscale cache from Stage A.
- Graph layers already stored in the cache.

Important point:

Stage 1 does not recompute MI, Granger, Pearson, or physical layers. It only loads the cached graph layers and performs spectral analysis.

Procedure:

For each scale:

1. Convert graph layers to sparse normalized Laplacians.
2. Evaluate layer subsets among `L1`, `L2`, `L3`, and `L4`:
   - single layers: `L1`, `L2`, `L3`, `L4`;
   - two-layer combinations;
   - three-layer combinations;
   - four-layer combination `L1+L2+L3+L4`.
3. For multilayer subsets, construct a super-Laplacian with inter-layer coupling `omega`.
4. Scan `omega = 1, 5, 10` for multilayer subsets; single-layer subsets use `omega=1` only.
5. Compute low-frequency eigenvectors/eigenvalues up to `n_modes_max`.
6. Project the sensor signal onto the spectral basis and compute cumulative spectral energy.
7. For each error tolerance `epsilon`, estimate the effective bandwidth and compressibility ratio.

Current epsilon settings:

- `epsilon = 0.05, 0.10, 0.20, 0.50`.

Current omega settings:

- `omega = 1, 5, 10` for multilayer combinations.

Main cost drivers:

- Sparse eigen-decomposition of large Laplacians and super-Laplacians.
- For large scales, a four-layer super-Laplacian can have size `4N x 4N`.
  - TAMU V10k four-layer super-Laplacian is approximately `40000 x 40000`.
  - PeMS L2 four-layer super-Laplacian is approximately `21180 x 21180`.
- Slow Stage 1 configurations are therefore not MI/Granger bottlenecks; they are spectral eigensolver bottlenecks.

Checkpoint policy:

The revised Stage 1 script uses per-configuration checkpoints. Each completed `(scale_id, layer subset, omega)` configuration is written immediately to `stage1_<scale_id>_configs.csv`. If interrupted, the script reads the existing CSV, skips completed configurations, and resumes at the next missing configuration.

This avoids losing multi-hour computations when a server disconnects or a long eigensolve task fails.

## Manuscript-ready wording

Methods wording:

"The computational workflow was separated into graph construction and spectral compression analysis. First, for each infrastructure scale we constructed a reusable multilayer graph cache containing physical/topological, Pearson-correlation, mutual-information, Granger-causality, and temporal-slice layers. Mutual-information and Granger layers were computed only during this cache-construction stage. Second, the Stage 1 fullscale sweep loaded these cached layers, formed normalized graph Laplacians and multilayer super-Laplacians for each layer subset, and estimated spectral compressibility from low-frequency eigenvectors. Thus, the Stage 1 runtime reflects sparse eigensolver costs rather than recomputation of MI or Granger causality."

Supplementary computational workflow wording:

"To make large-scale runs restartable, graph construction and spectral analysis were checkpointed separately. Large MI and Granger construction jobs used layer- or row-level checkpoints. The Stage 1 spectral sweep used per-configuration checkpoints: every completed layer-subset/inter-layer-coupling configuration was appended to the scale-specific result CSV, allowing interrupted runs to resume without repeating completed eigensolves."

Reviewer-response wording:

"We clarified that MI/Granger estimation and spectral compressibility evaluation are separate computational stages. The MI and Granger layers are precomputed once in the multilayer cache; the fullscale compressibility sweep then operates only on cached graph layers. Its dominant cost is sparse eigen-decomposition of large single-layer and multilayer Laplacians, especially for the largest super-Laplacians."

## Cautions for writing

- Do not imply that Stage 1 recomputes MI or Granger; it does not.
- Do not present screened MI as exact full-MI equivalence; present it as an empirically audited scalable approximation.
- Do not mix Layer 5 temporal-slice analysis with the main Stage 1 `L1-L4` layer-subset sweep unless explicitly discussing temporal robustness.
- When explaining runtime, distinguish graph-construction costs from spectral eigensolver costs.

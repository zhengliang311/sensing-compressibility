# Fullscale experiment and MI-method audit

Date: 2026-05-22
Project: sensing-compressibility Nature revision

This note freezes the current main fullscale experimental design and records how the mutual-information (MI) layer was constructed for each scale. It is intended as the source of truth for later manuscript, supplementary, and reviewer-response revisions.

## Scope

The current main fullscale analysis uses 3 infrastructure classes x 3 spatial scales = 9 scale experiments.

- Power: TAMU load N1125 full-year; TAMU voltage V2k full-year; TAMU voltage V10k full-year.
- Traffic: PeMS L0 D4 US-101 four-week; PeMS L1 D4 all-mainline four-week; PeMS L2 D4-D7 all-mainline four-week.
- Air: EPA CA 2024; EPA US 2024; EPA US multiyear 2018-2024.

This audit follows the recent revision discussions in the active conversation: fullscale main analysis is now 3 infrastructure classes x 3 scales; V10k and PeMS four-week caches use checkpointed screened MI for scalability; EPA and the smaller TAMU scales remain full pairwise MI unless explicitly rerun later. `history.md` is an older snapshot and does not contain the latest screened-MI/checkpoint decisions. The authoritative evidence for this audit is therefore: (i) recent conversation decisions, (ii) current cache metadata, and (iii) the scripts that generated each cache.


## Recent-conversation decisions captured here

The recent working decisions, now reflected in the cache/script audit, are:

- The main fullscale result set should be 9 scales: Power N1125/V2k/V10k; Traffic L0/L1/L2; Air EPA CA/EPA US 2024/EPA US multiyear.
- We should not rely on the old `T=2016` subset for the main analysis. Current fullscale caches use TAMU full-year 8784 hours, PeMS four weeks 8064 five-minute intervals, and EPA full daily windows.
- Full all-pairs MI was too slow for the largest settings, so V10k and PeMS four-week caches were changed to checkpointed physics-guided screened MI with tqdm/resume support.
- The screened-MI code should preserve the same MI estimator and only restrict candidate pairs before MI estimation; this is important for manuscript transparency.
- Different infrastructure classes are allowed to use different physically meaningful candidate screens: electrical-distance neighborhoods for power, road/spatial neighborhoods for traffic, and full all-pairs MI for EPA because N is modest.

## Definitions

### Full pairwise MI

In `sensingcompress/graphs/multilayer.py`, `mutual_information(X, k_neighbors=5, k=K)` uses sklearn's KSG estimator row-wise. For every target node i, it evaluates MI between node i and all other N-1 node signals, symmetrizes the dense MI score matrix, then keeps the top-K outgoing MI neighbors per row and symmetrizes again.

Therefore, "full MI" in this project means full pairwise MI scoring over all node pairs before top-K sparsification. It does not mean the saved MI graph is dense.

### Physics-guided screened MI

For the largest scales, full pairwise MI is too slow. The screened implementation computes the same sklearn KSG MI estimator only on a candidate set for each node. Candidate sets are built from domain-specific physical neighborhoods plus a data-driven Pearson screen, then the MI scores are top-K sparsified and symmetrized.

- TAMU V10k candidates: electrical-distance KNN graph 1-hop/2-hop neighbors union Pearson top-100 candidates.
- PeMS candidates: road-topology 1-hop/2-hop neighbors union spatial-distance KNN 1-hop/2-hop neighbors union Pearson top-100 candidates.

The screened method is a computational screening strategy, not a different MI estimator.

## Audited 9-scale table

| System | Scale ID | T | N | MI scoring mode | Candidate restriction | Final MI sparsification | Evidence |
|---|---:|---:|---:|---|---|---|---|
| Power | tamu_load_N1125 | 8784 | 1125 | Full pairwise KSG MI | All other N-1 nodes per target | top-4 per row, symmetrized | `scripts/path_b_tamu_cache.py`; cache has no `mi_mode`; W_mi nnz=6160, density=0.004867 |
| Power | tamu_voltage_N2000 | 8784 | 2000 | Full pairwise KSG MI | All other N-1 nodes per target | top-4 per row, symmetrized | `scripts/path_b_tamu_voltage_cache.py`; cache has no `mi_mode`; W_mi nnz=15268, density=0.003817 |
| Power | tamu_voltage_N10000 | 8784 | 10000 | Physics-guided screened KSG MI | Electrical-distance KNN 1-hop/2-hop union Pearson top-100 | top-4 per row, symmetrized | `scripts/path_b_tamu_voltage_cache_10k.py`; `mi_mode=physics_guided_screened`; W_mi nnz=78260, density=0.000783 |
| Traffic | pems_d4_us101_L0 | 8064 | 673 | Physics-guided screened KSG MI | Road topology 1-hop/2-hop union spatial KNN 1-hop/2-hop union Pearson top-100 | top-8 per row, symmetrized | `scripts/revision/pems_d4d7_multweek_cache.py`; `mi_mode=physics_guided_screened`; W_mi nnz=7496, density=0.016550 |
| Traffic | pems_d4_all_mainline_L1 | 8064 | 2291 | Physics-guided screened KSG MI | Road topology 1-hop/2-hop union spatial KNN 1-hop/2-hop union Pearson top-100 | top-8 per row, symmetrized | same PeMS revision script; W_mi nnz=26678, density=0.005083 |
| Traffic | pems_d4d7_mainline_L2 | 8064 | 5295 | Physics-guided screened KSG MI | Road topology 1-hop/2-hop union spatial KNN 1-hop/2-hop union Pearson top-100 | top-8 per row, symmetrized | same PeMS revision script; W_mi nnz=65826, density=0.002348 |
| Air | epa_ca_2024_N103 | 366 | 103 | Full pairwise KSG MI | All other N-1 nodes per target | top-8 per row, symmetrized | EPA CA cache pipeline / `epa_layer1_composite.py` pattern; cache has no `mi_mode`; W_mi nnz=1148, density=0.108210 |
| Air | epa_us_2024_N807 | 366 | 807 | Full pairwise KSG MI | All other N-1 nodes per target | top-8 per row, symmetrized | `scripts/path_b_epa_us_cache.py`; cache has no `mi_mode`; W_mi nnz=8884, density=0.013641 |
| Air | epa_us_multiyear_N689 | 2557 | 689 | Full pairwise KSG MI | All other N-1 nodes per target | top-8 per row, symmetrized | `scripts/path_b_epa_multiyear_cache.py`; cache has no `mi_mode`; W_mi nnz=7488, density=0.015773 |

## Direct answer: are EPA experiments full MI?

Yes. The three EPA experiments are still full pairwise MI experiments. Their N values are modest (103, 807, 689), so the expensive all-pairs MI layer is computationally acceptable. They are not using the physics-guided screened MI shortcut. They still save sparse MI graphs because `k=8` top-neighbor sparsification is applied after the full pairwise MI scores are computed.

## Why different systems use different neighbor screens

The candidate-screen design follows the physical meaning of each infrastructure class.

- Power systems: physical proximity is not Euclidean map distance. The relevant topology is the electrical network, and Layer 1 uses graph shortest-path distances weighted by branch reactance (`BR_X`). The V10k MI screen therefore uses electrical-distance KNN 1-hop/2-hop neighborhoods, plus Pearson top-100 to catch long-range coherent electrical responses.
- Traffic systems: physical proximity has two meanings. Road-topology neighbors capture upstream/downstream detectors on the same freeway/direction using postmile ordering. Spatial KNN neighbors capture nearby but not necessarily same-road detectors, e.g. parallel roads, ramps, and dense interchange areas. Pearson top-100 catches data-driven synchronized congestion relationships that are not purely local.
- Air-quality systems: the current EPA scales are small enough to use full pairwise MI, so no neighbor screen is necessary. Layer 1 is spatial Haversine KNN, but Layer 3 MI is all-pairs before top-8 pruning.

## Manuscript wording recommendation

Suggested Methods wording:

"For moderate-size systems, the mutual-information layer was estimated for all unordered sensor pairs using the k-nearest-neighbor Kraskov estimator implemented via `mutual_info_regression`, followed by top-K row sparsification and symmetrization. For the largest power-grid and traffic experiments, where exhaustive all-pairs MI is computationally prohibitive, we used a physics-guided screened MI layer: candidate pairs were first selected from domain-specific one- and two-hop physical neighborhoods and augmented by the top-100 Pearson-correlated sensors; the same KSG MI estimator was then evaluated only on this candidate set, followed by the same top-K sparsification."

Suggested transparency sentence:

"Screened MI changes only the candidate set on which MI is evaluated; the MI estimator and final graph-sparsification rule are otherwise unchanged."

## Cautions for revision

- Do not describe all 9 scales as using full pairwise MI. That is false for TAMU V10k and all three PeMS four-week caches.
- Do not describe all 9 scales as using screened MI. EPA and the two smaller TAMU scales remain full pairwise MI.
- In tables and captions, distinguish "MI scoring mode" from "final MI graph density".
- If reviewers ask whether screened MI biases results, the clean response is a sensitivity experiment on smaller systems where both full pairwise MI and screened MI are feasible, e.g. TAMU N1125, PeMS L0, EPA US 2024, comparing Stage-1 compressibility summaries and selected sensors.

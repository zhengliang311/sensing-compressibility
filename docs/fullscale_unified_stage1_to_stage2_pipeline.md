# Unified Fullscale Stage 1 to Stage 2 Pipeline

Date: 2026-07-11

Purpose: define the review-grade computation contract for the current
18-scale analysis and for adding future detector systems without changing the
scientific protocol.

The July 2026 contract supersedes earlier Stage 1 summaries and Stage 2 graph
priors. Legacy result files remain useful for provenance but are not final
submission evidence.

## Current scientific clarification — 2026-10-15

The current scientific definitions are in [the research plan](sensing_compressibility_research_plan_20260828.md), with execution rules in [the unified execution plan](sensing_compressibility_unified_execution_20260828.md). The July contract below is retained as historical context.

- Minimum deployment means the smallest tested prefix of a fixed placement ordering for which that budget and every larger tested budget satisfy all prespecified simultaneous service bounds. Preserve nonmonotonic points; report not identified when no passing suffix exists. This is not a global optimum over sensor subsets or an exact continuous minimum. The existing selector is unchanged.
- After failures, `n_s-f >= K` is necessary for instantaneous unique recovery of arbitrary strictly K-bandlimited signals; stable recovery also requires full column rank and adequate conditioning. It must not exclude low-budget LMMSE, Tikhonov or Transformer service evaluations. Their approximate reconstruction is assessed against the prespecified service requirements.

These clarifications do not change accepted spectral results, retained predictions, numerical tolerances or existing run identities, and do not require rerunning the completed PeMS panel.

## Contract

Every system must pass through the same chain:

```text
raw sensor data
  -> fullscale cache with X/X_raw, dates, meta and W_* graph layers
  -> Stage 1 L1-L4 exhaustive spectral sweep using full Parseval energy
     and complete eigenspace projectors
  -> targeted stable-L5 ablation
  -> chronological train/validation/test split
  -> rebuild Stage 2 L2-L5 from training data only and select the layer set
     without validation/test observations
  -> Stage1-guided GSP-QR sensor selection on the train-only collapsed graph
  -> linear/BLUE and masked ST-transformer reconstruction
  -> R2-profile, RMSE and MAE on held-out unobserved sensors
```

Stage 1 is a full-window descriptive analysis. Stage 2 is a leakage-safe
deployment analysis: dynamic graph weights, layer-set choice, normalization,
sensor selection and model fitting must not use the test segment. The test
segment is used once for final reporting. EPA and EEA hourly PM2.5 use the
matched split train=2018-2022, validation=2023 and test=2024.

### Training-only graph artifact

The executable contract is `stage2_train_only_multilayer_v1`, implemented in
`scripts/revision/stage2_train_only_prior.py`. For each scale it creates an
immutable cache under `data/stage2_train_only_graphs/<scale_id>/` containing:

- unchanged L1 physical topology;
- L2 Pearson, L3 screened MI and L4 screened Granger graphs fitted only to the
  training indices;
- L5 weekly slices for traffic and monthly slices for air and power, again
  using only training observations;
- SHA-256 digests of the training indices, training signal, graph policy and
  physical graph.

The static L1-L4 sweep and targeted stable-L5 sweep are rerun on this artifact.
The selected subset and its collapsed graph, rather than the full-window
descriptive graph, drive GSP-QR sensor selection and graph-temporal
reconstruction. Selection checkpoints are keyed by the artifact fingerprint.
Changing validation or test values therefore cannot change the graph or the
selected sites.

The checkpointed three-phase driver is:

```bash
python scripts/revision/run_stage2_train_only_prior_pipeline.py \
  --scale-id <scale_id> --phase build static l5 --n-jobs <workers>
```

`stage2_graph_regularized_reconstruction.py` and
`stage2_masked_st_transformer.py` default to `--graph-prior-contract
train_only_v1`. `legacy_full_window` exists only to reproduce historical
development results and is excluded from submission tables. Stage 2 result
files generated before this contract must be refreshed before manuscript
release.

The authoritative Stage 1 numerical tag is
`parseval_full_lifted_projector_v2`. A row can enter a headline table only when
`resolved@0.05=True`. The supra-Laplacian used to define Stage 1 compressibility
and the equal-weight collapsed sensor graph used for Stage 2 selection are
related but distinct operators; Stage 1 omega is not applied to the collapsed
graph.

## Current Systems

The authoritative registry is `configs/fullscale_systems_registry.csv`.

| Class | Scale id | T | N | Temporal scope | Data status |
|---|---|---:|---:|---|---|
| Power | `tamu_load_N1125` | 8784 | 1125 | 2016 full leap year | ACTIVSg synthetic load-derived |
| Power | `tamu_voltage_N2000` | 8784 | 2000 | 2016 full leap year | ACTIVSg AC power-flow simulation |
| Power | `tamu_voltage_N10000` | 8784 | 10000 | 2016 full leap year | ACTIVSg AC power-flow simulation |
| Traffic | `pems_d4_us101_L0` | 8064 | 673 | 2026-04-13 to 2026-05-10 | real PeMS detectors |
| Traffic | `pems_d4_all_mainline_L1` | 8064 | 2291 | 2026-04-13 to 2026-05-10 | real PeMS detectors |
| Traffic | `pems_d4d7_mainline_L2` | 8064 | 5295 | 2026-04-13 to 2026-05-10 | real PeMS detectors |
| Air | `epa_ca_2024_N103` | 366 | 103 | 2024 full leap year | real EPA AQS monitors |
| Air | `epa_us_2024_N807` | 366 | 807 | 2024 full leap year | real EPA AQS monitors |
| Air | `epa_us_multiyear_N689` | 2557 | 689 | 2018 to 2024 | real EPA AQS monitors |

The parallel European candidate set is also organized as three infrastructure
classes by three nested scales.  WebTRIS traffic is complete.  EEA hourly PM2.5
is the air-quality branch of this European nine-scale set, whereas EEA daily
PM2.5 is retained only as an EPA-aligned companion branch.

| European class | Scale ids | Temporal scope | Status |
|---|---|---|---|
| Traffic | `webtris_m25_L0`, `webtris_major_motorways_L1`, `webtris_all_active_L2` | 2024-01-01 to 2024-03-24 | complete through Stage 2, checkpoint-contract R2-profile audit and paper-ready tables/figures |
| Air | `eea_hourly_pm25_germany_L0`, `eea_hourly_pm25_west_central_europe_L1`, `eea_hourly_pm25_europe_L2` | 2018-01-01 to 2024-12-31 | complete through Stage 2, checkpoint-contract R2-profile audit and paper-ready tables/figures |
| Power | `simbench_power_*` L0/L1/L2 | full-year 15-min SimBench profiles | all three scales complete through cache, Stage 1, stable-L5, Stage 2 audit and paper-ready packaging |

## Cache Contract

Each fullscale cache must contain:

- `X`: mean-centered analysis matrix with shape `T x N`.
- `X_raw`: modeling signal matrix before train-only standardization. For PeMS
  this is `log1p(total_flow)`; for TAMU load it is MW; for TAMU voltage it is
  p.u.; for air-quality caches it should be the uncentered pollutant
  concentration matrix.
- `X_original`, or an exactly invertible transform recorded in `meta`: the
  original physical system data used for MAE/RMSE interpretation. For log1p
  traffic signals this is recovered by `expm1(X_raw)`.
- `dates`: time index or range index.
- `coords`: coordinates when spatial graph construction or mapping is needed.
- `meta`: dictionary with at least `system`, `scope`, `N`, `T`, `sampling`,
  signal unit/transform and whether the source is real or synthetic.
- `W_dist` or `W_road`: physical/topological graph.
- `W_corr`: Pearson-correlation graph.
- `W_mi`: mutual-information graph.
- `W_gran`: Granger/dynamic-dependence graph.
- `W_layer5`: temporal-stability information for stable-L5 collapse.

Cache construction is the only stage that computes Pearson, MI, Granger and
temporal-slice relations. Stage 1 and Stage 2 read cached graph layers.

## Data Preprocessing Gate

Before a cache can be marked `local` in the registry, the builder must finish a
preprocessing and availability audit:

- define the complete target time index for the analysis window before
  filtering sensors;
- record source-level unavailable or API-failed sensors explicitly, instead of
  treating them as retained missing observations;
- compute each sensor's completeness after reindexing to the complete time
  grid;
- apply a prespecified completeness threshold, usually 70% for traffic detector
  systems unless the system-specific protocol states otherwise;
- interpolate remaining missing values only after the availability and
  completeness filters have been applied;
- store both `X_raw` and mean-centered `X`, with the signal transform, physical
  units and original-data recovery rule in `meta`;
- verify that `X`, `X_raw` and every cached graph layer contain finite values;
- record an accounting identity such as
  `downloaded_or_available + unavailable_or_failed = candidate_count`.

For WebTRIS specifically, API-unavailable sites are logged to
`_failed_sites.csv`; retained `N` therefore means successfully downloaded sites
that pass the completeness filter, not all active sites listed by the WebTRIS
metadata service.

## Graph Layers

- `L1`: physical/topological graph.
  - Traffic: road-topology one/two-hop neighbours, with spatial KNN as a
    supplement for detector gaps, ramps and parallel corridors.
  - Power: electrical-distance neighbours from branch/reactance-weighted grid
    paths, plus electrical-distance KNN expansions.
  - Air: Haversine-distance KNN monitor graph.
- `L2`: absolute Pearson-correlation graph, sparsified to top-K neighbours.
- `L3`: KSG mutual-information graph.
  - Full MI is used on tractable systems.
  - Physics/topology-screened MI is used on large PeMS systems and TAMU V10k.
  - PeMS L0 and L1 have complete full-MI audits against screened MI.
- `L4`: pairwise Granger graph, BH-corrected and symmetrized.
- `L5`: temporal-stability graph, collapsed by the primary stable rule
  `mean(W_t) * persistence(W_t)`.

## Stage 1 Protocol

Stage 1 has two parts.

1. Exhaustive L1-L4 sweep:
   - Script: `scripts/revision/stage1_fullscale_sweep.py`
   - Configurations: 37 per scale.
   - Count: four singletons once, plus eleven multi-layer subsets across
     `omega in {1,5,10}`.
   - Output:
     `figures/revision/stage1_fullscale/stage1_fullscale_9scales_all_configs.csv`
     and
     `figures/revision/stage1_fullscale/stage1_fullscale_9scales_best_summary.csv`.

2. Targeted stable-L5 ablation:
   - Script: `scripts/revision/stage1_l5_ablation.py`
   - Output:
     `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_all_configs.csv`
     and
     `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv`.
   - Interpretation: this tests the temporal layer against targeted candidates.
     It is not an exhaustive search over all 31 non-empty L1-L5 subsets.

The primary Stage 1 row for Stage2-guided work is
`stage1_l5_ablation_9scales_best_summary.csv` at `epsilon=0.05` with
`layer5_collapse=stable`.

Current primary Stage 1 priors:

| Scale id | Stage 1 subset | omega | rho@0.05 | k_star@0.05 |
|---|---|---:|---:|---:|
| `tamu_load_N1125` | `L1+L2+L3+L4+L5` | 5 | 0.885511 | 128.8 |
| `tamu_voltage_N2000` | `L1+L2+L3+L4+L5` | 1 | 0.964900 | 70.2 |
| `tamu_voltage_N10000` | Withheld: certified Parseval-v2 merge pending | -- | -- | -- |
| `pems_d4_us101_L0` | `L1+L2+L3+L4+L5` | 10 | 0.949480 | 34.0 |
| `pems_d4_all_mainline_L1` | `L4` | 1 | 0.978175 | 50.0 |
| `pems_d4d7_mainline_L2` | `L4` | 1 | 0.992823 | 38.0 |
| `epa_ca_2024_N103` | `L1+L2+L3+L4+L5` | 5 | 0.840777 | 16.4 |
| `epa_us_2024_N807` | `L1+L2+L3+L4+L5` | 5 | 0.848327 | 122.4 |
| `epa_us_multiyear_N689` | `L1+L2+L3+L4+L5` | 10 | 0.857475 | 98.2 |

The former V10k development prior (`rho=0.990840`, `k_star=91.6`,
L1+L2+L3+L4+L5, omega 1) used the legacy spectral contract and must not be
reused as submission evidence. The current L1+L2+L3+L4, omega-10 SLEPc
continuation has a provisional arithmetic energy total of 82.37608784754572%
after jobs 19028 and 19029, but 10 of the 23 earlier slices still exceed the
`1e-7` residual gate. The V10k row remains withheld until the strict slice merge and subsequent
configuration certification both pass. The detailed evidence ledger is in
`docs/nature_submission_restructure_20260711.md`; the job-level operational
ledger is `docs/stage1_parseval_v2_v10k_execution_log.md`.

## Stage1-Guided Sensor Selection

Primary method: `stage1_guided_gsp_qr`.

Implementation:

- Driver logic: `scripts/revision/stage2_graph_regularized_reconstruction.py`
  and `scripts/revision/stage2_masked_st_transformer.py`.
- Graph aggregation helper:
  `scripts/revision/stage2_stage1_guided.py::aggregate_stage1_laplacian`.
- Selection solver:
  `sensingcompress.selection.gsp_optimal.select_via_laplacian`.

For each scale, the submission selector:

1. reads the training-only Stage 1 best row at `epsilon=0.05`;
2. verifies `stage2_train_only_multilayer_v1` and the graph fingerprint;
3. reconstructs the corresponding aggregate node-level Laplacian;
4. computes the smallest
   `K = max(k, min_bandwidth, ceil(stage1_k_star * stage1_k_factor))`
   graph eigenvectors;
5. applies column-pivoted QR to the transposed basis to produce an ordered
   physical sensor set;
6. stores a SHA-256 fingerprint of the retained physical-sensor set, separately
   from the training-graph fingerprint.

The selected indices are physical sensor indices, not layer-replicated indices.
Selection checkpoints live under
`figures/revision/stage2_stage1_guided/selection_checkpoints/`.

## Reconstruction Protocol

All reconstruction runs use temporal holdout and train-only normalization.

Core methods:

- `Linear/BLUE`: covariance-based linear minimum-MSE reconstruction using the
  same selected sensor set.
- `Transformer true-none`: `graph_mode=none`, `node_embedding_dim=0`.
- `Transformer spectral-only`: `graph_mode=none`, `node_embedding_dim=8`.
- `Transformer + Stage1 graph`: `graph_mode=stage1`,
  `node_embedding_dim=8`, `graph_topk=12`.

Separate the two sources of improvement with a factorial comparison:

- Decoder ablation holds the `stage1_guided_gsp_qr` sensor set fixed and
  compares Linear/BLUE, true-none, spectral-only and Stage1 graph decoders.
- Selection ablation holds the decoder fixed and compares full Stage1 QR,
  physical-only Stage1 QR (`stage1_subset_override=L1`), training-Pearson
  `gsp_qr`, `mi_greedy` and random selection.
- Every neural decoder variant uses model seeds `0,1,2,3,4` on the same
  deterministic Stage1-guided sensor set. The sensor ranking itself is computed
  once; the five replicates quantify optimization and initialization variation.
- Random-selection controls use five prespecified selection seeds and report
  this source of variation separately.
- The 18-scale primary table uses the decoder ablation. The more expensive
  selection-by-decoder factorial is run on one representative scale per
  system class and continent, with complete results in the Supplementary
  Information.

The masked ST transformer is not a dense spatial-attention model. It uses:

- observed standardized values on selected sensors;
- a binary observation mask;
- calendar/time features;
- optional Stage 1 spectral node features;
- sparse message passing over the Stage 1 graph support;
- temporal self-attention independently along each node's window.

Dense all-pairs spatial attention is intentionally excluded from the main
pipeline because it is `O(N^2)` and would be expensive for PeMS L2 and TAMU
V10k. A future extension may test Stage1-neighbourhood sparse spatial attention
as an ablation.

Final transformer checkpoints must be audit-reproducible.  In addition to the
model state and validation score, each checkpoint must store the exact
training-time `node_feat_np` and `graph_support_csr`.  Audit scripts must read
these saved objects rather than recomputing spectral embeddings or graph
supports, because eigenvector signs and bases are not uniquely defined.

## Current Stage 2 Result Files

Primary local result directory:

- `figures/revision/stage2_masked_st_transformer/`

Key analysis files:

- `stage2_masked_st_transformer_9scale_unified_long.csv`
- `stage2_masked_st_transformer_9scale_unified_summary.csv`
- `stage2_masked_st_transformer_9scale_r2_deltas.csv`
- `stage2_masked_st_transformer_pems_l5_ablation_summary.csv`

Current interpretation:

- `Transformer + Stage1 graph` improves over `Transformer true-none` in all
  nine scales.
- It also improves over `Transformer spectral-only` in all nine scales.
- It beats `Linear/BLUE` in seven of nine scales.
- The exceptions are TAMU load, where linear covariance reconstruction is
  almost exact, and EPA California, where the short daily record makes the
  nonlinear decoder unstable.
- PeMS L1 and L2 use `L4` as the primary Stage 1 prior because it is the
  spectral optimum at `epsilon=0.05`; PeMS decoder-level ablations show that
  `L4+L5` can improve nonlinear reconstruction, so L5 should be described as a
  temporal-prior diagnostic rather than forced into the Stage 1 headline.

## Metrics

Primary signal-space R2 profile:

- `mean per-node R2`: unweighted mean of R2 values computed separately for each
  unobserved sensor in the modeling signal space. This remains the strict
  legacy `R2_unsel` metric.
- `median node R2`: median of the same per-node R2 values, reporting the
  typical reconstructed sensor.
- `pooled R2`: one global R2 after pooling all held-out time-node entries,
  reporting total reconstruction-error energy relative to total baseline energy.
- `fraction R2 < 0`: proportion of reconstructed sensors whose per-node R2 is
  worse than the train-mean baseline.

Secondary original-space R2 profile:

- the same four R2 summaries are also computed after inverting the signal
  transform to the original physical unit whenever that inverse is available;
- the original-space R2 baseline is the training-set mean in original physical
  units, not the inverse transform of the signal-space mean;
- original-space R2 is reported as a physical interpretability check, while the
  signal-space R2 profile remains the main model-comparison metric when the
  model was trained on a transformed signal such as `log1p(flow)`.

Secondary metrics:

- signal-space `RMSE_unsel` and `MAE_unsel`;
- original-space `RMSE_original_unsel` and `MAE_original_unsel`.

Metric interpretation:

- R2 is computed between the true held-out signal and reconstruction after
  train-only standardization is undone, in each system's modeling signal space.
  This is correct because R2 is dimensionless and compares reconstruction error
  against the same signal-space baseline.
- Original-space R2 is also required for final audit tables, but it should not
  replace signal-space R2 in cross-method comparisons when the training signal
  is transformed. It answers a different question: how much variance in the
  physical unit is explained by the reconstruction.
- MAE/RMSE used for domain accuracy claims must be computed in original physical
  units. Traffic reports therefore need vehicles per 5 min for PeMS and
  vehicles per 15 min for WebTRIS; TAMU load uses MW; TAMU voltage uses p.u.;
  air quality uses pollutant concentration units.
- Signal-space MAE/RMSE remain useful for model diagnostics but must not be
  described as physical errors when the signal is transformed, e.g.
  `log1p(total_flow)`.
- EPA caches currently need a cache-refresh or metadata patch because the legacy
  cache stores only `X`; the audit gate requires uncentered pollutant
  concentration as `X_raw` before final original-unit MAE/RMSE claims.
- For every final Stage 2 table, run
  `scripts/revision/stage2_metric_distribution_audit.py` to write node-level
  R2, summary R2 profile metrics, probability histograms with KDE fits, and CDF
  plots with fitted cumulative curves.

Current metric-source audit:

| Branch | Current R2 signal space | Original-space MAE/RMSE source | Status |
|---|---|---|---|
| TAMU load | `X_raw=load_mw` after undoing train-only standardization | identity, MW | aligned |
| TAMU voltage | `X_raw=voltage_pu` after undoing train-only standardization | identity, p.u. | aligned |
| PeMS L0/L1/L2 | `X_raw=log1p(total_flow)` after undoing train-only standardization | `expm1(X_raw)`, vehicles per 5 min | aligned once `*_original_*` metrics are reported |
| EPA CA/US/multiyear | legacy `X` because current caches do not store `X_raw` | must be refreshed from uncentered pollutant concentrations | needs cache refresh before final original-unit MAE/RMSE claims |
| WebTRIS L0/L1/L2 | `X_raw=log1p(total_volume)` after undoing train-only standardization | `expm1(X_raw)`, vehicles per 15 min | aligned; dim-8 Stage 2 and checkpoint-contract R2-profile audit complete |
| EEA hourly PM2.5 L0/L1/L2 | `X_raw=PM2.5 concentration` after undoing train-only standardization | identity, reported PM2.5 concentration units | aligned; dim-8 Stage 2 and full R2-profile audit complete |

The American nine-scale unified table uses `node_embedding_dim=8` for both
`Transformer spectral-only` and `Transformer + Stage1 graph`, and
`node_embedding_dim=0` for `Transformer true-none`. The final WebTRIS
three-scale branch now follows the same dim-8 convention. Earlier WebTRIS L1
dim-16 screening rows are retained only as an embedding-dimension sensitivity.

Current WebTRIS three-scale Stage 2 status:

- Results directory:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8_reprofix/`.
- Detailed execution record:
  `docs/webtris_12week_execution_log.md`.
- Scales:
  L0 M25 (`N=735`), L1 major motorways (`N=3229`), and L2 all active WebTRIS
  sites passing the 70% traffic-detector completeness filter (`N=6521`).
- Stage 2 setup:
  `k_frac=0.20`, weeks 1-8 train, weeks 9-10 validation, weeks 11-12 test,
  seeds `0,1,2`, `Transformer true-none`, `Transformer spectral-only dim=8`,
  and `Transformer + Stage1 graph dim=8`.
- Stage1-guided prior:
  stable-L5 summary at epsilon `0.05`; for L2 this is
  `L1+L2+L3+L4+L5`, omega `1`.
- Headline original-space results for `Transformer + Stage1 graph` after the
  checkpoint-contract refresh:
  original pooled R2 `0.939`, `0.918`, and `0.918` for L0/L1/L2,
  with MAE `47.21`, `42.12`, and `35.18` vehicles per 15-minute bin.
- Original-space `R2<0` fractions are small for the Stage1 graph transformer:
  approximately `2.3%`, `2.6%`, and `2.0%` for L0/L1/L2.
- MAPE is stored in the CSV outputs for completeness but should not be a
  headline WebTRIS metric because near-zero traffic volumes create unstable
  percentage denominators.

Tail-node remediation policy:

- Nodes with `R2<0` must first be reported, not hidden. The required diagnostic
  output is the node-level R2 distribution plus histogram/CDF plots.
- Any second-pass reconstruction for difficult nodes must be selected using the
  validation split only. The test split may only be used once for final
  reporting.
- The primary Stage 2 pipeline does not repair test-tail nodes. It reports the
  first-pass reconstruction honestly and uses tail-node diagnostics to decide
  whether a separate `Stage2b` refinement experiment is warranted.
- Acceptable unified second-pass options are:
  1. validation-gated local graph fallback, replacing the transformer output for
     a node by a graph-neighbor weighted reconstruction only if that fallback
     improves the node's validation R2;
  2. uncertainty/variance-gated ensemble, combining transformer and linear/BLUE
     predictions with weights fitted on validation nodes;
  3. stratified sensor augmentation, adding a small number of sensors in road
     segments or graph communities whose validation tail-node fraction is high.
- Post-hoc repair based on test-node failures is not allowed in manuscript
  headline results. It may only be reported as an error-analysis diagnostic.

## Planned Parallel Supplementary Experiment Queue

The next non-US candidate systems are frozen in this order as parallel
supplementary experiments. Each must follow the same cache -> Stage 1 -> L5
ablation -> Stage1-guided selection -> Stage 2 reconstruction contract before
we decide whether it belongs in the main text, supplementary results or only the
execution record. The current purpose is to expand the candidate data pool with
large-enough real systems, especially systems with sufficient temporal samples
to support Stage 2 masked-transformer reconstruction.

1. `webtris_12week_traffic_*`
   - Status: L0/L1/L2 complete through cache construction, Stage 1, stable-L5
     ablation, Stage1-guided selection, dim-8 masked ST Transformer
     reconstruction, checkpoint-contract R2-profile audit, and paper-ready
     result packaging.
   - Purpose: European real traffic detector candidate experiment, closest to
     the PeMS pipeline.
   - Sampling: 15 min.
   - Target `T`: 8064 intervals for a 12-week window.
   - Proposed scales: L0 M25, L1 major motorway group such as M25+M1+M6+M4+M62,
     L2 all active WebTRIS sites passing completeness filters.
   - Main signal: `log1p(total_volume)` with average speed retained as optional
     auxiliary signal.
   - L1 graph: road-route adjacency ordered by route/direction and post-mile-like
     position where recoverable, plus spatial KNN as a supplement.
   - Paper-ready result directory:
     `figures/revision/paper_ready/webtris_traffic_3scale_dim8_reprofix/`.

2. `eea_hourly_pm25_2018_2024_*`
   - Status: L0/L1/L2 complete through cache construction, Stage 1 L1-L4
     sweep, stable-L5 ablation, Stage1-guided selection, dim-8 masked ST
     Transformer reconstruction, and full R2-profile audit.
   - Purpose: European air-quality branch of the European nine-scale candidate
     set.
   - Sampling: hourly.
   - Target `T`: 61,368 hourly samples from 2018-01-01 to 2024-12-31 before
     missing-data filtering.
   - Proposed scales: L0 Germany, L1 Germany + France + Benelux, L2 Europe-wide
     high-completeness PM2.5 stations.
   - Main signal: uncentered PM2.5 concentration in reported physical units
     stored as `X_raw`; `X` is only the mean-centered analysis matrix.
   - L1 graph: geographic KNN / distance graph, matching the EPA air-quality
     physical-layer substitute.
   - Split for Stage 2: train years 2018-2022, validation year 2023, test year
     2024.
   - Implementation:
     `scripts/revision/eea_pm25_hourly_cache.py` and
     `scripts/revision/run_eea_hourly_pipeline.py`.
   - Current execution record:
     `docs/eea_pm25_execution_log.md`.
   - Current Stage 1 files:
     `figures/revision/stage1_fullscale/stage1_eea_hourly_best_summary.csv`
     and
     `figures/revision/stage1_l5_ablation/stage1_l5_eea_hourly_best_summary.csv`.
   - Paper-ready result directory:
     `figures/revision/paper_ready/eea_hourly_pm25_3scale_dim8/`.

3. `simbench_power_*`
   - Purpose: non-US power-grid benchmark with explicit electrical topology.
   - Geographic scope: Germany-based SimBench benchmark grids. This is a
     European power benchmark branch, not a Europe-wide measured power-grid
     sensor network.
   - Sampling: 15-min full-year SimBench power-flow outputs.
   - Target `T`: 35,136 intervals before filtering.
   - Formal target scales after installed-package inspection:
     L0 `1-HVMV-mixed-all-0-sw` (about 1,942 buses),
     L1 `1-MVLV-rural-all-0-sw` (about 5,479 buses), and
     L2 `1-MVLV-urban-all-0-sw` (about 10,458 buses).
   - `1-EHVHVMVLV-mixed-all-0-sw` has about 37,587 buses and is recorded as a
     stress-test candidate, not the first-line formal run.
   - Main signal: bus voltage magnitude from power-flow simulation, aligned with
     the TAMU voltage branch.
   - L1 graph: electrical topology/electrical-distance KNN from grid branches.
   - Coordinates: the installed SimBench package stores GeoJSON-like bus points
     in `net.bus["geo"]`. The cache parser records these as `coords.lon` and
     `coords.lat` for visualization and optional geographic diagnostics. They
     are benchmark bus coordinates, not real measurement-station locations.
   - Earlier hourly wording was a Phase-0 placeholder. A downsampled hourly
     branch may be added later only if it is explicitly labeled as downsampled
     and kept separate from the 15-min main SimBench branch.
   - Phase 0 scripts:
     `scripts/revision/simbench_power_cache.py` and
     `scripts/revision/run_simbench_power_pipeline.py`.
   - Execution log:
     `docs/simbench_power_execution_log.md`.
   - Current registry rows and result status:
     `simbench_power_L0`, `simbench_power_L1` and `simbench_power_L2` are verified
     fullscale caches and have completed Stage 1, stable-L5, Stage 2 metric
     audit and paper-ready packaging.
   - Reproducibility commands on the compute environment:
     `python scripts/revision/simbench_power_cache.py --list-codes`, then
     `python scripts/revision/run_simbench_power_pipeline.py --phase cache --dry-run`.
   - Completed cache gates verified AC power-flow convergence, finite
     `X_raw=vm_pu`, retained bus count, electrical-distance graph connectivity,
     time-step power-flow checkpoint/resume, and checkpointed screened
     MI/Granger completion.

## Planned European Air Candidate Branches

EEA PM2.5 is the planned non-US air-quality extension. It has two independent
branches, but only the hourly branch is part of the European nine-scale main
candidate set:

1. `eea_hourly_pm25_2018_2024_*`
   - Role: European nine-scale air main branch.
   - Sampling: hourly.
   - Target `T`: approximately 61,368 hours for 2018-2024 before missing-data
     filtering.
   - Purpose: high-window-count Stage 2 validation for masked ST-transformer
     reconstruction and a non-US air-quality counterpart to EPA.
   - Stage 1: run independently because hourly temporal dynamics can change
     Pearson, MI, Granger and L5 temporal-stability layers.
   - Cache source: EEA DISCODATA SQL endpoint
     `AirQualityDataFlows.latest.Measurements`, filtering PM2.5
     (`AirPollutantCode='6001'`), using `AssessmentMethodId` as the sampling
     point, and downloading the corresponding station-level RawData parquet
     files from the official EEA E1a blob store.

2. `eea_daily_pm25_2018_2024_*`
   - Role: EPA-aligned companion branch, not counted as part of the European
     nine-scale main set.
   - Sampling: daily.
   - Target `T`: 2557 days for 2018-2024, matching the current EPA US
     multiyear temporal scope.
   - Purpose: direct EPA comparison and candidate Stage 1 air-quality
     supplementary experiment.
   - Stage 2: allowed, but use a lighter transformer configuration if the
     effective window count is small after completeness filtering.

Proposed nested scales:

| Branch | L0 | L1 | L2 |
|---|---|---|---|
| Hourly main | Germany high-completeness stations | Germany + France + Benelux high-completeness stations | Europe-wide high-completeness stations |
| Daily companion | Germany PM2.5 | Germany + France + Benelux | Europe-wide PM2.5 |

The two branches share the same conceptual L1-L5 definitions, but all graph
layers, Stage 1 summaries, Stage1-guided selections and Stage 2 metrics must be
stored under separate `scale_id`s. Manuscript comparisons should treat hourly as
the European air main evidence and daily as EPA-aligned companion evidence;
daily and hourly reconstruction metrics should not be pooled.

EEA hourly execution commands are centralized in
`scripts/revision/run_eea_hourly_pipeline.py`.  The intended order is:

```text
python scripts/revision/run_eea_hourly_pipeline.py --phase cache --dependence-max-rows 20000
python scripts/revision/run_eea_hourly_pipeline.py --phase stage1 --solver eigsh-sm
python scripts/revision/run_eea_hourly_pipeline.py --phase l5 --solver eigsh-sm
python scripts/revision/run_eea_hourly_pipeline.py --phase stage2 --device cuda
```

`--dependence-max-rows` is a computational cap for MI/Granger graph estimation
only; the cached signal matrix, Stage 1 spectral projection and Stage 2
reconstruction still use the full hourly time axis.  A run intended for final
claims should record the cap in `meta` and in the execution log.

Current EEA hourly Stage 1 result:

| Scale id | T | N | L1-L4 best subset | L1-L4 rho@0.05 | Stable-L5 best subset | Stable-L5 rho@0.05 | Delta rho | k*@0.05 after L5 |
|---|---:|---:|---|---:|---|---:|---:|---:|
| `eea_hourly_pm25_germany_L0` | 61368 | 167 | `L1+L2+L3+L4` | 0.818862 | `L1+L2+L3+L4+L5` | 0.858683 | 0.039820 | 23.6 |
| `eea_hourly_pm25_west_central_europe_L1` | 61368 | 359 | `L1+L2+L3+L4` | 0.817549 | `L1+L2+L3+L4+L5` | 0.856267 | 0.038719 | 51.6 |
| `eea_hourly_pm25_europe_L2` | 61368 | 669 | `L1+L2+L3+L4` | 0.752990 | `L1+L2+L3+L4+L5` | 0.802392 | 0.049402 | 132.2 |

Interpretation: the European hourly air branch follows the same two-stage
story as the main pipeline.  The static graph layers are complementary, because
the full L1-L4 combination dominates the best singleton layer at every spatial
scale.  The stable temporal layer then adds a consistent rho gain at every
scale without hitting the 800-mode cap, making `L1+L2+L3+L4+L5` the Stage1
prior for the EEA Stage 2 masked ST Transformer runs.

Current EEA hourly Stage 2 result, averaged over seeds 0/1/2:

| Scale id | Method | Mean node R2 | Median node R2 | Pooled R2 | Frac. R2<0 | MAE original | RMSE original |
|---|---|---:|---:|---:|---:|---:|---:|
| `eea_hourly_pm25_germany_L0` | Transformer true-none | 0.071732 | 0.075664 | 0.069042 | 0.089552 | 4.807324 | 6.966745 |
| `eea_hourly_pm25_germany_L0` | Transformer spectral-only | 0.069572 | 0.072986 | 0.066602 | 0.144279 | 4.801999 | 6.975692 |
| `eea_hourly_pm25_germany_L0` | Transformer + Stage1 graph | 0.737043 | 0.765814 | 0.730210 | 0.000000 | 2.126389 | 3.750348 |
| `eea_hourly_pm25_germany_L0` | Linear/BLUE | 0.724992 | 0.751839 | 0.722173 | 0.000000 | 2.204737 | 3.805863 |
| `eea_hourly_pm25_west_central_europe_L1` | Transformer true-none | 0.073450 | 0.077762 | 0.071743 | 0.121951 | 4.924935 | 6.968525 |
| `eea_hourly_pm25_west_central_europe_L1` | Transformer spectral-only | 0.071499 | 0.076203 | 0.070993 | 0.132404 | 4.922076 | 6.971392 |
| `eea_hourly_pm25_west_central_europe_L1` | Transformer + Stage1 graph | 0.704180 | 0.725795 | 0.694465 | 0.000000 | 2.337804 | 3.998063 |
| `eea_hourly_pm25_west_central_europe_L1` | Linear/BLUE | 0.698402 | 0.714821 | 0.691335 | 0.000000 | 2.373961 | 4.018512 |
| `eea_hourly_pm25_europe_L2` | Transformer true-none | 0.069376 | 0.083513 | 0.027429 | 0.129595 | 5.830266 | 12.400134 |
| `eea_hourly_pm25_europe_L2` | Transformer spectral-only | 0.069632 | 0.084376 | 0.022198 | 0.157632 | 5.764607 | 12.433282 |
| `eea_hourly_pm25_europe_L2` | Transformer + Stage1 graph | 0.616279 | 0.661546 | 0.300163 | 0.016199 | 3.273434 | 10.518627 |
| `eea_hourly_pm25_europe_L2` | Linear/BLUE | 0.511263 | 0.616726 | 0.201736 | 0.048598 | 3.589919 | 11.234120 |

Audit note: the final EEA Stage 2 run uses the upgraded checkpoint contract in
which each transformer checkpoint stores the exact training-time spectral node
embedding and Stage1 graph support.  Raw Stage 2 rows and the independent
metric audit agree to floating-point precision.  This closes the reproduction
gap found in the earlier checkpoint-only audit and sets the standard for
refreshing WebTRIS and any later European power branch.


Paper-ready EEA hourly outputs:

- Result directory: `figures/revision/paper_ready/eea_hourly_pm25_3scale_dim8/`.
- Main paper table: `eea_hourly_pm25_3scale_dim8_main_table.csv/.md`.
- Full audit table: `eea_hourly_pm25_3scale_dim8_full_seed_audit.csv`.
- R2 profile and tail profile: `eea_hourly_pm25_3scale_dim8_r2_profile_full.csv` and `eea_hourly_pm25_3scale_dim8_r2_tail_profile.csv`.
- Summary figures: `figures/eea_hourly_pm25_original_pooled_r2.png`, `figures/eea_hourly_pm25_original_mae.png`, `figures/eea_hourly_pm25_original_negative_fraction.png`, `figures/eea_hourly_pm25_stage1_graph_r2_profile.png`, and `figures/eea_hourly_pm25_original_r2_cdf_panel.png`.

Paper-ready interpretation: the Stage1 graph transformer is the strongest nonlinear decoder at all three EEA scales and is the strongest overall method at Europe-wide L2.  Linear/BLUE remains highly competitive at L0 and L1, indicating that smaller regional PM2.5 fields contain strong linear co-movement after filtering and interpolation.  This branch should therefore be written as a European air-quality validation and boundary case: the unified pipeline runs end-to-end, graph priors rescue the nonlinear transformer relative to no-graph variants, and the clearest graph-guided advantage appears at the Europe-wide scale.

## SimBench German Power Branch Status

SimBench is a Germany-based power-grid benchmark branch, not a real
measurement-station network. It is useful as a non-US power-system validation
because it provides physical topology, electrical parameters, bus coordinates
from benchmark geo fields, and full-year 15-min profiles. The data are
pandapower AC power-flow voltage magnitudes in p.u.; they should be described as
benchmark/simulated voltage fields rather than deployed PMU measurements.

Formal scales:

| scale_id | SimBench code | N | T | status |
|---|---|---:|---:|---|
| `simbench_power_L0` | `1-HVMV-mixed-all-0-sw` | 1942 | 35136 | complete through paper-ready package |
| `simbench_power_L1` | `1-MVLV-rural-all-0-sw` | 5479 | 35136 | complete through paper-ready package |
| `simbench_power_L2` | `1-MVLV-urban-all-0-sw` | 10458 | 35136 | complete through paper-ready package |

Stage 1 summary at epsilon=0.05:

| scale | best L1-L4 prior | rho L1-L4 | best stable-L5 prior | rho stable-L5 | k_star stable-L5 |
|---|---|---:|---|---:|---:|
| L0 | `L1+L2+L3+L4` | 0.996138 | `L1+L2+L3+L4+L5` | 0.997322 | 5.2 |
| L1 | `L1+L2+L3+L4` | 0.999087 | `L1+L2+L3+L4+L5` | 0.999270 | 4.0 |
| L2 | `L1+L2+L3+L4` | 0.999426 | `L1+L2+L3+L4+L5` | 0.999560 | 4.6 |

Stage 2 mean results over seeds 0/1/2 at k/N=0.20:

| scale | method | pooled R2 | median node R2 | mean node R2 | frac R2<0 | MAE p.u. | RMSE p.u. |
|---|---|---:|---:|---:|---:|---:|---:|
| L0 | Linear/BLUE | 0.999977 | 0.999984 | 0.999975 | 0.000000 | 0.000023 | 0.000037 |
| L0 | Transformer + Stage1 graph | 0.998624 | 0.999021 | 0.979986 | 0.003861 | 0.000180 | 0.000275 |
| L1 | Linear/BLUE | 0.999988 | 0.999992 | 0.999987 | 0.000000 | 0.000010 | 0.000016 |
| L1 | Transformer + Stage1 graph | 0.960605 | 0.967976 | -2.012696 | 0.000456 | 0.000619 | 0.000896 |
| L2 | Linear/BLUE | 0.999147 | 0.999588 | 0.999128 | 0.000000 | 0.000059 | 0.000102 |
| L2 | Transformer + Stage1 graph | 0.999828 | 0.999869 | 0.999809 | 0.000000 | 0.000029 | 0.000046 |

Interpretation: SimBench is a physical-structure positive control and boundary
case. The voltage field is highly graph-compressible and almost perfectly
linearly reconstructible, so Linear/BLUE is near the ceiling at all scales. The
Stage1 graph transformer is nonetheless the only neural decoder that approaches
that ceiling; true-none and spectral-only controls are far worse, especially at
L0/L1. At L2, the Stage1 graph transformer slightly exceeds Linear/BLUE by
pooled R2 and p.u. error. Mean per-node R2 can be misleading for low-variance
buses, so SimBench reporting should pair mean per-node R2 with median node R2,
pooled R2 and tail/CDF plots.

Paper-ready SimBench outputs:

- Result directory: `figures/revision/paper_ready/simbench_power_3scale_dim8/`.
- Main table: `simbench_power_3scale_dim8_main_table.csv/.md`.
- Full seed audit: `simbench_power_3scale_dim8_full_seed_audit.csv`.
- Stage 1 prior summaries: `simbench_power_3scale_dim8_stage1_prior_summary.csv/.md` and `simbench_power_3scale_dim8_stage1_prior_all_eps.csv`.
- R2 profile and tail profile: `simbench_power_3scale_dim8_r2_profile_full.csv`, `simbench_power_3scale_dim8_r2_profile_compact.csv/.md`, and `simbench_power_3scale_dim8_r2_tail_profile.csv/.md`.
- Summary figures: `figures/simbench_power_original_pooled_r2.png`, `figures/simbench_power_original_rmse.png`, `figures/simbench_power_original_negative_fraction.png`, `figures/simbench_power_stage1_graph_r2_profile.png`, and `figures/simbench_power_original_r2_cdf_panel.png`.
- Full audit histograms/CDFs: `audit_plots/*.png`.

## Adding a New Detector System

Use this checklist before any new system is included in manuscript claims.

1. Define scale identity.
   - Choose `system`, `scale_id`, `scope`, `N`, `T`, sampling interval and
     whether the source is real, synthetic or simulated from real exogenous
     inputs.
   - Add one row to `configs/fullscale_systems_registry.csv`.

2. Build the fullscale cache.
   - Store raw/analysis matrices as `X_raw` and `X`.
   - Store `dates`, `coords` and complete `meta`.
   - Record source unavailable/API-failed sensors and verify that available plus
     unavailable sensors equals the candidate count.
   - Apply the prespecified completeness filter before interpolation.
   - Build `W_dist` or `W_road`, `W_corr`, `W_mi`, `W_gran` and `W_layer5`.

3. Decide the MI mode before running.
   - Use full MI only when all-pairs KSG is tractable.
   - Use screened MI for large systems, but define candidate families from
     physical/topological neighbours plus Pearson candidates.
   - If the system becomes a main paper scale, run at least one full-MI audit
     on the smallest feasible scale in that domain.

4. Run Stage 1.
   - L1-L4 exhaustive sweep first.
   - Targeted stable-L5 ablation second.
   - Confirm `rho@0.05`, `k_star@0.05`, best subset, omega and whether the
     result ties or improves the L1-L4 baseline.
   - For interval-sliced spectra, reject the merge unless every retained slice
     has `relative_residual_max <= 1e-7`, matching spectral contract, matrix and
     configuration identities, contiguous non-overlapping intervals and a
     complete eigenspace-block boundary.
   - Record provisional arithmetic energy totals only in the execution ledger;
     never promote them to Stage 1 evidence fields.

5. Run Stage1-guided selection.
   - Use the Stage 1 best row at `epsilon=0.05`.
   - Generate or verify selection checkpoints for `k/N=0.20`.

6. Run Stage 2 reconstruction.
   - Formal 18-scale batches are generated by
     `scripts/revision/run_stage2_submission_18scale_batch.py`; the earlier
     nine-scale batch driver is retained only for historical reproducibility.
   - Minimum variants: Linear/BLUE, true-none transformer, spectral-only
     transformer, Stage1 graph transformer.
   - Use `node_embedding_dim=8` for spectral-only and Stage1 graph transformer
     unless a named embedding-dimension sensitivity experiment is being run.
   - Three seeds are sufficient only for computational screening. Final tables
     and figures require decoder seeds `0,1,2,3,4` for each neural variant.

7. Audit outputs.
   - Verify all rows report `selection_method`, `graph_mode`,
     `node_embedding_dim`, `stage1_subset`, `stage1_source`, `stage1_rho`,
     `stage1_k_star`, `selection_path`, `graph_fingerprint`,
     `selection_fingerprint`, `metric_inverse_transform`, signal-space
     and original-space mean/median/pooled R2, signal-space and original-space
     fraction `R2<0`, signal-space RMSE/MAE and original-space RMSE/MAE.
   - Confirm no row silently mixes `true-none` with spectral node embeddings.
   - Confirm physical-unit metrics before making domain-specific accuracy
     claims.

8. Manuscript gate.
   - A new system can enter the main evidence chain only after Stage 1
     fullscale results, Stage1-guided selection provenance, Stage 2 metrics and
     unit interpretation are all present.
   - Otherwise it should remain a supplementary or exploratory validation.
   - The Stage 1 row must use `parseval_full_lifted_projector_v2`, be resolved
     at epsilon 0.05 and exceed the rho upper bound of every unresolved
     configuration (`best_certified=True`).
   - A sliced Stage 1 row must additionally pass the fail-closed residual,
     identity, interval and eigenspace-boundary merge gates; an unmerged or
     provisional cumulative percentage is not manuscript evidence.
   - Every Stage 2 row must use `stage2_train_only_multilayer_v1` and carry the
     64-character graph and selection fingerprints. At a fixed scale and
     retention count, all decoder variants must share both fingerprints.
   - `scripts/revision/verify_submission_evidence_contract.py` must pass
     without `--allow-partial` before final tables and figures are generated.

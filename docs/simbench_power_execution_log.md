# SimBench Power Execution Log

Purpose: record the European power-grid branch under the unified Stage 1 to
Stage 2 pipeline.  This branch is intended to complete the European candidate
set after WebTRIS traffic and EEA hourly PM2.5 air quality.

## Planned Role

SimBench is treated as a non-US simulated power benchmark, analogous in role to
the TAMU voltage branch but with German benchmark grids and pandapower-native
network models.  It is not yet part of the frozen main evidence chain.  It must
first pass the same cache, Stage 1, L5, Stage 2 and audit gates as the other
branches.

The branch should be described as a Germany-based SimBench power-grid benchmark,
not as a Europe-wide measured power grid.  SimBench provides benchmark network
models with synthetic/benchmark loads and generation profiles.  The selected
data points are buses in those benchmark grids, not real deployed voltage
sensors.

## Scale Contract

The working scale ids are:

| Scale | Scale id | Intended scope | Sampling | Target T | Status |
|---|---|---|---|---:|---|
| L0 | `simbench_power_L0` | `1-HVMV-mixed-all-0-sw`, mid-scale HV/MV mixed benchmark | 15 min | 35136 | full cache, Stage 1, stable-L5 and Stage 2 audit complete |
| L1 | `simbench_power_L1` | `1-MVLV-rural-all-0-sw`, aggregate rural MV/LV benchmark | 15 min | 35136 | full cache, Stage 1, stable-L5 and Stage 2 audit complete |
| L2 | `simbench_power_L2` | `1-MVLV-urban-all-0-sw`, aggregate urban MV/LV benchmark | 15 min | 35136 | full cache, Stage 1, stable-L5, Stage 2 audit and paper-ready package complete |

The exact SimBench network codes are deliberately not hard-coded into the
manuscript.  They must be chosen after inspecting the installed SimBench package
with `scripts/revision/simbench_power_cache.py --list-codes`, then recorded
here, in the cache metadata and in `configs/fullscale_systems_registry.csv`.

The first GPU2 smoke test deliberately used small and medium networks plus
`--max-steps 24` to validate the cache contract, not to define the final
fullscale experiment.  The package inspection on 2026-06-29 showed that many
individual SimBench MV/LV examples contain only 100--250 buses, whereas the
aggregate `*-all-*` benchmarks provide the intended fullscale sizes.  Observed
candidate sizes were:

| Candidate code | Buses | Role |
|---|---:|---|
| `1-MV-rural--0-sw` | 97 | smoke-test only |
| `1-HV-mixed--0-sw` | 306 | smoke-test only |
| `1-HVMV-mixed-all-0-sw` | 1942 | formal L0 target |
| `1-MVLV-rural-all-0-sw` | 5479 | formal L1 target |
| `1-MVLV-urban-all-0-sw` | 10458 | formal L2 target |
| `1-EHVHVMVLV-mixed-all-0-sw` | 37587 | stress-test candidate, not first-line formal run |

All inspected full-year SimBench profiles have `T=35136`, corresponding to a
15-min full-year profile horizon.  Earlier `hourly/T=8760` wording was a Phase-0
placeholder and should not be used for final SimBench reporting unless an
explicit downsampling branch is created.

## Geographic Coordinates

The selected SimBench grids do not expose separate pandapower `bus_geodata` or
`line_geodata` tables in the installed package, but every inspected bus contains
a GeoJSON-like `net.bus["geo"]` point such as:

```text
{"type":"Point", "coordinates":[11.7324, 53.7271]}
```

The cache builder parses these points into `coords.lon` and `coords.lat` and
records `meta.geo_source="simbench_bus_geo"`.  These coordinates are suitable
for benchmark-map visualization and optional geographic-neighbour diagnostics.
They should not be described as real measurement-station locations.  The primary
physical layer for Stage 1 remains electrical topology/electrical-distance from
lines and transformers, because that is the causal/physical connectivity of the
power system.

## Cache Contract

Each cache must follow the repository-wide fullscale contract:

```text
X_raw, X, dates, coords, W_dist/W_road, W_corr, W_mi, W_gran, W_layer5, meta
```

- `X_raw`: bus-voltage magnitude in p.u. from pandapower AC power-flow results.
- `X`: mean-centered voltage signal used by Stage 1.
- `coords`: bus metadata, including voltage level and coordinates when
  available.
- `W_dist` / `W_road`: electrical-distance KNN graph derived from line/trafo
  topology, not Euclidean bus-coordinate distance.
- `W_corr`: Pearson-correlation graph.
- `W_mi`: screened or full KSG mutual-information graph, depending on final
  scale size.
- `W_gran`: screened Granger graph.
- `W_layer5`: temporal-stability graph slices collapsed later by stable-L5.

## Phase 0 Status

2026-06-29:

- Current local environment is missing `simbench`, `pandapower` and `pypower`.
- Added planned registry rows for `simbench_power_L0/L1/L2`.
- Added Phase-0 cache and pipeline wrappers:
  `scripts/revision/simbench_power_cache.py` and
  `scripts/revision/run_simbench_power_pipeline.py`.
- GPU2 environment `/home/erzhu419/scomp-simbench-py312` has
  `simbench==1.6.2`, `pandapower==3.4.0`, `numba`, `scikit-learn`, `joblib` and
  `tqdm`.  The original HPC `scomp-py310` environment does not yet have
  SimBench/pandapower.
- GPU2 smoke tests succeeded for `1-MV-rural--0-sw`, `1-HV-mixed--0-sw` and
  `1-HVMV-mixed-all-0-sw` at `T=24`, confirming power-flow execution, screened
  MI, screened Granger, stable-L5 cache generation and registry update.
- The cache builder now uses a time-step power-flow memmap checkpoint:
  `data/simbench/checkpoints/<scale_id>/<simbench_code>_T<tag>/*_powerflow_X.npy`
  plus done/stat files. Screened MI and Granger checkpoints are stored in the
  same code/T-specific subdirectory. Interrupted full-year cache construction
  can therefore resume from completed time steps without mixing smoke-test,
  formal and stress-test checkpoints.
- Next required action is to run the full 15-min cache on the formal L0/L1/L2
  candidates, then transfer verified caches to the HPC workspace before Stage 1:

```text
python scripts/revision/simbench_power_cache.py --list-codes
python scripts/revision/run_simbench_power_pipeline.py --phase cache --dry-run
```

Only after the three cache files pass finite-value and metadata checks should
Stage 1 be submitted.

## Phase 1 L0 Fullscale Status

2026-06-30:

- Formal L0 cache completed on GPU2 and was transferred to the HPC workspace:
  `data/path_b_cache_external/simbench_power_L0_15min_vm_pu_N1942_T35136.pkl`.
- Verified cache contract on both GPU2 and HPC:
  `X.shape=(35136, 1942)`, `X_raw.shape=(35136, 1942)`, all finite,
  `failed_powerflows=0`, `sampling=15min`, dates from
  `2016-01-01 00:00:00` to `2016-12-31 23:45:00`, and
  `meta.geo_source="simbench_bus_geo"`.
- Graph layers are present: `W_dist`, `W_road`, `W_corr`, screened `W_mi`,
  screened `W_gran`, and 12 stable-L5 slices in `W_layer5`.
- Registry row has been promoted from `planned` to `local` for
  `simbench_power_L0`.
- Stage 1 L1-L4 fullscale sweep completed on HPC Slurm job `18645`
  (`node007`, CPU-only):
  `figures/revision/stage1_fullscale/stage1_simbench_power_L0_configs.csv`.
  All 37 checkpointed configurations completed.
- Best-summary file:
  `figures/revision/stage1_fullscale/stage1_simbench_power_best_summary.csv`.
  For `epsilon` in `{0.05, 0.10, 0.20, 0.50}`, the best L0 subset is
  `L1+L2+L3+L4` with `omega=1.0`.
- L0 compression summary:
  `rho@0.05=0.996138` with `r_super=30` and `k_star=7.5`;
  `rho@0.10=0.998713` with `r_super=10` and `k_star=2.5`;
  `rho@0.20=0.999228` with `r_super=6` and `k_star=1.5`;
  `rho@0.50=0.999871` with `r_super=1` and `k_star=0.25`.
- L1 full-year cache has been started on GPU2 with power-flow checkpointing:
  PID `2694456`, log
  `logs/simbench_l1_full_cache_gpu2_20260630_111209.log`.
  Early progress showed `failed=0` and an estimated power-flow horizon of
  roughly 15-16 h at the initial speed.

## Phase 1 L0 Stage 2 Status

2026-06-30:

- Stage 2 reconstruction completed for `simbench_power_L0` on HPC `node007`
  with `k/N=0.20` (`k=388` selected buses, 1554 reconstructed buses) and
  three seeds (`0, 1, 2`).
- The selected buses were generated by `stage1_guided_gsp_qr` using the
  stable-L5 Stage 1 prior `L1+L2+L3+L4+L5`.
- Raw Stage 2 outputs:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l0_stage1_graph.csv`,
  `stage2_masked_st_transformer_simbench_l0_spectral_only.csv`, and
  `stage2_masked_st_transformer_simbench_l0_true_none.csv`.
- Unified audit outputs:
  `figures/revision/stage2_metric_diagnostics_simbench_l0/stage2_metric_distribution_summary.csv`,
  `stage2_metric_distribution_nodes.csv`, and per-method R2 histogram/CDF
  figures under `figures/revision/stage2_metric_diagnostics_simbench_l0/plots/`.
- Since SimBench voltage uses `identity_signal`, signal-space and
  original-space metrics are both in voltage p.u.

Mean over the three seeds:

| method | mean per-node R2 | median node R2 | pooled R2 | frac R2<0 | MAE p.u. | RMSE p.u. |
|---|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | 0.999975 | 0.999984 | 0.999977 | 0.000000 | 0.000023 | 0.000037 |
| Transformer + Stage1 graph | 0.979986 | 0.999021 | 0.998624 | 0.003861 | 0.000180 | 0.000275 |
| Transformer spectral-only | -16.271554 | 0.321578 | 0.186571 | 0.048692 | 0.004703 | 0.006831 |
| Transformer true-none | -14.049125 | 0.326711 | 0.201097 | 0.036465 | 0.004686 | 0.006768 |

Interpretation:

- SimBench L0 is an extreme positive-control case for voltage-field
  compressibility and linear reconstruction.  The linear covariance decoder
  nearly saturates the task.
- The Stage1 graph transformer is also accurate and stable, with pooled R2
  near 0.999 and very small p.u. error.
- The no-graph transformer baselines are poor, especially under mean per-node
  R2, showing that the masked transformer needs Stage 1 graph support to learn
  this sparse-voltage field robustly.
- This branch should be written as a European/German power benchmark and a
  strong physical-structure control, not as the main nonlinear-reconstruction
  advantage case.

## Phase 1 L1 Fullscale Status

2026-07-01:

- Formal L1 full-year cache completed on GPU2:
  `data/path_b_cache_external/simbench_power_L1_15min_vm_pu_N5479_T35136.pkl`.
  File size is about 2.95 GB.  The cache builder log reports completion in
  78092.5 s.
- The L1 cache was transferred to the HPC workspace with `rsync`, and the HPC
  registry row now points to the local cache path.
- Verified cache contract on HPC:
  `X.shape=(35136, 5479)`, `X_raw.shape=(35136, 5479)`, all finite,
  `failed_powerflows=0`, `sampling=15min`, dates from
  `2016-01-01 00:00:00` to `2016-12-31 23:45:00`, and
  all 5479 buses have parsed `lon/lat` coordinates from
  `meta.geo_source="simbench_bus_geo"`.
- Graph layers are present: `W_dist`/`W_road` with 51610 nonzeros,
  `W_corr` with 52660 nonzeros, screened `W_mi` with 52568 nonzeros,
  screened `W_gran` with 248696 nonzeros, and 12 stable-L5 slices.
- Stage 1 L1-L4 fullscale sweep completed on HPC Slurm job `18652`
  (`node007`, CPU-only, 32 CPUs requested) in 1:02:39.  All 37 checkpointed
  configurations completed:
  `figures/revision/stage1_fullscale/stage1_simbench_power_L1_configs.csv`.
- For all reported epsilon levels, the best L1-L4 subset is
  `L1+L2+L3+L4` with `omega=1.0`.  At `epsilon=0.05`,
  `rho=0.999087`, `k_star=5.0`; the best single layer is `L4` with
  `rho=0.996715`, so the multi-layer gain is `+0.002373`.
- Stable-L5 ablation completed on HPC Slurm job `18662` in 40:52, with 13
  checkpointed configurations:
  `figures/revision/stage1_l5_ablation/stage1_l5_simbench_power_L1_stable_m800_configs.csv`.
  At `epsilon=0.05`, the best subset becomes `L1+L2+L3+L4+L5` with
  `omega=1.0`, `rho=0.999270`, and `k_star=4.0`.  This stable-L5 result is
  therefore the Stage 2 graph prior for L1.
- Stage 2 reconstruction completed on HPC `node007` with `k/N=0.20`
  (`k=1096` selected buses, 4383 reconstructed buses) and three seeds
  (`0, 1, 2`):
  - `18663`: Transformer true-none, output
    `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l1_true_none.csv`.
  - `18664`: Transformer spectral-only, output
    `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l1_spectral_only.csv`.
  - `18665`: Transformer + Stage1 graph, output
    `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l1_stage1_graph.csv`.
- Unified metric audit completed on HPC Slurm job `18674` in 5:25.  Outputs:
  `figures/revision/stage2_metric_diagnostics_simbench_l1/stage2_metric_distribution_summary.csv`,
  `stage2_metric_distribution_nodes.csv`, and R2 histogram/CDF figures under
  `figures/revision/stage2_metric_diagnostics_simbench_l1/plots/`.
- Since SimBench voltage uses `identity_signal`, signal-space and
  original-space metrics are both in voltage p.u.

Mean over the three seeds:

| method | mean per-node R2 | median node R2 | pooled R2 | frac R2<0 | MAE p.u. | RMSE p.u. |
|---|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | 0.999987 | 0.999992 | 0.999988 | 0.000000 | 0.000010 | 0.000016 |
| Transformer + Stage1 graph | -2.012696 | 0.967976 | 0.960605 | 0.000456 | 0.000619 | 0.000896 |
| Transformer spectral-only | -2.373757 | 0.409080 | 0.298728 | 0.047532 | 0.002604 | 0.003789 |
| Transformer true-none | -2.273163 | 0.485025 | 0.348696 | 0.032778 | 0.002480 | 0.003654 |

Interpretation:

- SimBench L1 confirms the same physical-structure regime as L0: the voltage
  field is nearly perfectly recoverable by covariance BLUE under the selected
  sensor set.
- The Stage1 graph transformer is much stronger than true-none and
  spectral-only neural controls in median R2, pooled R2, negative-R2 fraction
  and p.u. error.  This shows that the Stage 1 graph prior is useful for the
  nonlinear decoder even when a linear physical estimator remains the ceiling.
- Mean per-node R2 is negative because a very small number of low-variance
  reconstructed buses have tiny denominators in the per-node R2 formula.  The
  median, pooled R2 and tail-distribution plots should therefore be reported
  together for this branch.
- This L1 result reinforces the manuscript framing of SimBench as a
  non-US/German power-system positive control and boundary case, not as the
  headline nonlinear reconstruction advantage case.

## Phase 1 L2 Fullscale Completion

2026-07-06 to 2026-07-08:

- Formal L2 full-year cache completed on GPU2 using the checkpointed cache
  builder:
  `data/path_b_cache_external/simbench_power_L2_15min_vm_pu_N10458_T35136.pkl`.
- Cache contract audit on HPC job `18714` passed:
  `X.shape=(35136, 10458)`, `X_raw.shape=(35136, 10458)`, all finite,
  `failed_powerflows=0`, dates from `2016-01-01 00:00:00` to
  `2016-12-31 23:45:00`, `meta.geo_source="simbench_bus_geo"`, and all graph
  layers present (`W_dist`, `W_road`, `W_corr`, screened `W_mi`, screened
  `W_gran`, and 12 `W_layer5` slices).
- Stage 1 L1-L4 fullscale sweep completed on HPC Slurm job `18716` in 1:53:43.
  All 37 checkpointed configurations completed:
  `figures/revision/stage1_fullscale/stage1_simbench_power_L2_configs.csv`.
  At `epsilon=0.05`, the best L1-L4 subset is `L1+L2+L3+L4` with
  `omega=1.0`, `rho=0.999426`, and `k_star=6.0`.
- Stable-L5 ablation completed on HPC Slurm job `18717` in 1:24:53:
  `figures/revision/stage1_l5_ablation/stage1_l5_simbench_power_L2_stable_m800_configs.csv`.
  At `epsilon=0.05`, the best prior becomes `L1+L2+L3+L4+L5` with
  `omega=10.0`, `rho=0.999560`, and `k_star=4.6`. This is the L2 Stage 2
  graph prior.
- Stage1-guided selection prewarm completed on HPC Slurm job `18722` in 9:30:
  `k=2092` selected buses, 8366 reconstructed buses, prior
  `L1+L2+L3+L4+L5`. The BLUE prewarm check gave `R2_unsel=0.999849`.
- Stage 2 reconstruction completed on HPC `node007` with three seeds:
  - `18723`: Transformer true-none, output
    `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l2_true_none.csv`.
  - `18724`: Transformer spectral-only, output
    `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l2_spectral_only.csv`.
  - `18726`: Transformer + Stage1 graph, output
    `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_simbench_l2_stage1_graph.csv`.
    The first Stage1-graph attempt (`18725`) hit CUDA OOM at batch size 2; the
    restarted job used batch size 1 only for this variant, with the same graph,
    sensor set, seeds and model dimensions.
- Unified metric audit completed on HPC Slurm job `18727` in 8:10. Outputs:
  `figures/revision/stage2_metric_diagnostics_simbench_l2/stage2_metric_distribution_summary.csv`,
  `stage2_metric_distribution_nodes.csv`, and R2 histogram/CDF figures under
  `figures/revision/stage2_metric_diagnostics_simbench_l2/plots/`.
- The node-level audit table was pulled back with a no-prefetch chunked SFTP
  transfer after ordinary SFTP repeatedly dropped the 28 MB file; local and
  remote sizes match (`27,978,723` bytes).

Mean over the three seeds:

| method | mean per-node R2 | median node R2 | pooled R2 | frac R2<0 | MAE p.u. | RMSE p.u. |
|---|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | 0.999128 | 0.999588 | 0.999147 | 0.000000 | 0.000059 | 0.000102 |
| Transformer true-none | 0.565215 | 0.563010 | 0.575110 | 0.000000 | 0.001635 | 0.002286 |
| Transformer spectral-only | 0.543710 | 0.542540 | 0.556402 | 0.000000 | 0.001696 | 0.002335 |
| Transformer + Stage1 graph | 0.999809 | 0.999869 | 0.999828 | 0.000000 | 0.000029 | 0.000046 |

Interpretation:

- L2 closes the SimBench branch and gives the strongest power-branch evidence
  for the Stage1 graph transformer: the graph-guided nonlinear decoder rises
  from about 0.56 pooled R2 in no-graph controls to 0.9998.
- Linear/BLUE remains extremely strong, but unlike L0/L1, the Stage1 graph
  transformer is slightly stronger at L2 by pooled R2 and p.u. error.
- This confirms the SimBench branch as a German benchmark power-system positive
  control: Stage 1 identifies a highly compressible physical graph structure,
  and Stage 2 shows that this graph structure is essential for the neural masked
  decoder.

## Paper-ready SimBench Three-scale Package

2026-07-08:

- Added `scripts/revision/build_simbench_power_paper_ready.py` to rebuild the
  SimBench paper-ready result package from L0/L1/L2 Stage 1, stable-L5 and
  Stage 2 audit outputs.
- Generated result directory:
  `figures/revision/paper_ready/simbench_power_3scale_dim8/`.
- Key outputs:
  - `simbench_power_3scale_dim8_main_table.csv/.md`;
  - `simbench_power_3scale_dim8_method_summary.csv`;
  - `simbench_power_3scale_dim8_seed_level_metrics.csv` and
    `simbench_power_3scale_dim8_full_seed_audit.csv`;
  - `simbench_power_3scale_dim8_stage1_prior_summary.csv/.md` and
    `simbench_power_3scale_dim8_stage1_prior_all_eps.csv`;
  - `simbench_power_3scale_dim8_r2_profile_full.csv`,
    `simbench_power_3scale_dim8_r2_profile_compact.csv/.md`, and
    `simbench_power_3scale_dim8_r2_tail_profile.csv/.md`;
  - `simbench_power_3scale_dim8_stage1_graph_gains.csv/.md`;
  - five summary figures under `figures/` and 48 audit plots under
    `audit_plots/`.
- The manuscript and supplementary draft have been updated to include SimBench
  as the third European candidate branch. The recommended wording is to call it
  a Germany-based benchmark/simulated power-grid branch, not a measured
  Europe-wide deployment.

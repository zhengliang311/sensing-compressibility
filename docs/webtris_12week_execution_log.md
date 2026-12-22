# WebTRIS 12-Week Traffic Parallel Supplementary Experiment Log

Date: 2026-06-16

Purpose: start the `webtris_12week_traffic_*` branch under the unified Stage 1
to Stage 2 pipeline. WebTRIS is a European real-traffic candidate system pool
run in parallel with the current nine-scale study. These results are not yet a
manuscript headline or final validation claim; after Stage 1 and Stage 2 are
both complete, we will decide whether each scale belongs in the main text,
supplementary results or only the execution record.

## Frozen Scale Design

Source: National Highways WebTRIS API.

Default temporal window:

- Start: 2024-01-01
- End: 2024-03-24
- Sampling: 15 min
- Target `T`: 8064 intervals

Registered scale ids:

| Scale | `scale_id` | Scope | Active sites before completeness |
|---|---|---|---:|
| L0 | `webtris_m25_L0` | M25 | 992 |
| L1 | `webtris_major_motorways_L1` | M25 + M1 + M6 + M4 + M62 | 4857 |
| L2 | `webtris_all_active_L2` | all active WebTRIS sites | 11234 |

Registry rows were added to `configs/fullscale_systems_registry.csv` with
`cache_status=planned`, so the existing Stage 1 batch runner will not include
them until the final caches are built and the rows are promoted to `local`.

## Cache Builder

Script:

```bash
python scripts/revision/webtris_12week_cache.py --scale L0
```

Implemented behavior:

- downloads WebTRIS station metadata and stores
  `data/webtris/webtris_sites.csv`;
- downloads per-site 15-min daily reports with one gzip CSV checkpoint per
  site;
- records API-unavailable sites in `_failed_sites.csv` rather than silently
  mixing them into the analysis;
- builds `X_raw=log1p(total_volume)` and mean-centered `X`;
- filters sites by completeness before graph construction;
- uses the complete 12-week 15-min index (`T=8064`), retains only downloaded
  sites with at least 70% non-missing coverage, and bidirectionally interpolates
  the remaining missing values after the availability filter;
- builds the unified cache keys:
  `X`, `X_raw`, `dates`, `coords`, `W_road`, `W_dist`, `W_corr`, `W_mi`,
  `W_gran`, `W_layer5`, `meta`;
- uses screened MI and screened Granger for scalability:
  road 1/2-hop candidates + spatial 1/2-hop candidates + Pearson top-K.

Layer mapping:

- `L1`: route/direction/chain-position road graph plus spatial KNN graph.
- `L2`: Pearson top-K graph.
- `L3`: screened KSG mutual-information graph.
- `L4`: screened Granger graph.
- `L5`: weekly temporal-stability correlation slices.

## Smoke Test

Command:

```bash
python scripts/revision/webtris_12week_cache.py \
  --scale L0 \
  --max-sites 8 \
  --weeks 1 \
  --k 3 \
  --mi-screen-k 4 \
  --granger-screen-k 4 \
  --granger-max-lag 1 \
  --mi-batch-size 4 \
  --granger-batch-size 4 \
  --n-jobs 1 \
  --sleep 0.05
```

Result:

- selected active sites before completeness: 8
- retained after completeness filtering: 5
- `T`: 672
- cache:
  `data/path_b_cache_external/webtris_m25_L0_20240101_20240107.pkl`
- cache schema check passed;
- Stage 1 `layer_laplacians()` compatibility check passed.

## Full Run Order

1. Build `webtris_m25_L0` full 12-week cache.
2. Promote the registry row to `cache_status=local` after cache validation.
3. Run Stage 1 L1-L4 sweep for L0.
4. Run targeted stable-L5 ablation for L0.
5. Run Stage1-guided selection and Stage 2 reconstruction for L0.
6. Repeat for L1, then L2.

The L2 graph construction must remain screened for MI and Granger; all-pairs
MI/Granger is not tractable at the expected 8k-11k retained-site scale.

## L0 Cache And Stage 1 Results

Date: 2026-06-16.

`webtris_m25_L0` full 12-week cache completed locally:

- candidate active WebTRIS sites before completeness filtering: 992;
- failed API site downloads: 4, recorded in
  `data/webtris/raw/m25_L0/20240101_20240324/_failed_sites.csv`;
- retained sites after completeness filtering: `N=735`;
- time points: `T=8064`;
- cache: `data/path_b_cache_external/webtris_m25_L0_20240101_20240324.pkl`;
- registry promoted to `cache_status=local`;
- all signal arrays and graph layers were checked for finite values.

A Pearson-graph robustness fix was applied before final validation: undefined
correlations from constant time windows are set to zero. This affects only
ill-defined graph edges and keeps the layer semantics unchanged.

Stage 1 L1-L4 fullscale sweep:

- output: `figures/revision/stage1_fullscale/stage1_webtris_m25_L0_configs.csv`;
- 37 configurations completed;
- best strict result at `epsilon=0.05`: `L1+L2+L3+L4`, `omega=10`,
  `rho=0.9520`, `k*=35.25`;
- best result at `epsilon=0.1`: `L1+L2+L3+L4`, `omega=5`,
  `rho=0.9888`, `k*=8.25`;
- best single layer at `epsilon=0.1`: `L2`, `rho=0.9605`.

Targeted L5 ablation:

- outputs:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_m25_L0_stable_m800_configs.csv`,
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_m25_L0_mean_m800_configs.csv`,
  and
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_m25_L0_persistence_m800_configs.csv`;
- all three collapse modes select `L1+L2+L3+L4+L5` as the best subset;
- at `epsilon=0.05`, `rho` improves from `0.9520` to `0.9665`
  (`k*` decreases from `35.25` to `24.6`);
- at `epsilon=0.1`, `rho` improves from `0.9888` to about `0.9910-0.9913`
  (`k*` decreases from `8.25` to about `6.4-6.6`).

Preliminary interpretation: the European WebTRIS L0 traffic system follows the
same compressibility pattern as the US traffic systems: the full static
multilayer graph dominates single layers, and the weekly temporal layer provides
a small but consistent additional gain, especially under stricter
reconstruction-error tolerance. This remains a parallel supplementary result
until Stage 2 reconstruction has been run and compared against the existing
nine-scale systems.

## L1 Cache Result

Date: 2026-06-17.

`webtris_major_motorways_L1` full 12-week cache completed locally:

- scope: M25 + M1 + M6 + M4 + M62 active WebTRIS sites;
- candidate active sites before completeness filtering: 4857;
- failed API site downloads: 130, recorded in
  `data/webtris/raw/major_motorways_L1/20240101_20240324/_failed_sites.csv`;
- retained sites after completeness filtering: `N=3229`;
- time points: `T=8064`;
- cache: `data/path_b_cache_external/webtris_major_motorways_L1_20240101_20240324.pkl`;
- cache size: about 411.5 MB;
- registry promoted to `cache_status=local`;
- all signal arrays and graph layers were checked for finite values.

Completeness accounting:

- active candidate sites: 4857;
- successfully downloaded site files: 4727;
- API-failed sites recorded in `_failed_sites.csv`: 130;
- accounting check: `4727 + 130 = 4857`, so every active candidate site is
  either downloaded or explicitly marked API-unavailable;
- final retained matrix: downloaded sites with at least 70% coverage after
  reindexing to the complete 12-week 15-min grid, giving `X.shape=(8064,3229)`.

Stage 1 L1-L4 fullscale sweep:

- output:
  `figures/revision/stage1_fullscale/stage1_webtris_major_motorways_L1_configs.csv`;
- 37 configurations completed without timeout;
- best strict result at `epsilon=0.05`: `L1+L2+L3+L4`, `omega=1`,
  `rho=0.9847`, `k*=49.5`;
- best result at `epsilon=0.1`: `L1+L2+L3+L4`, `omega=1`,
  `rho=0.9954`, `k*=14.75`;
- best single layer at `epsilon=0.05`: `L4`, `rho=0.9786`;
- multilayer increment over the best singleton at `epsilon=0.05`: `+0.0060`
  (`+0.6` percentage points).

Targeted stable-L5 ablation:

- output:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_major_motorways_L1_stable_m800_configs.csv`;
- best strict result at `epsilon=0.05`: `L1+L2+L3+L4+L5`, `omega=1`,
  `rho=0.9898`, `k*=32.8`;
- best result at `epsilon=0.1`: `L1+L2+L3+L4+L5`, `omega=1`,
  `rho=0.9969`, `k*=10.0`;
- stable L5 improves the L1-L4 optimum by `+0.0052` in `rho@0.05` and reduces
  the strict effective bandwidth from `49.5` to `32.8` sensor equivalents.

Preliminary interpretation: WebTRIS L1 is strongly compressible at a much
larger European traffic scale than WebTRIS L0. The dynamic layer `L4` is already
very strong, but the stable temporal layer still adds measurable strict-tolerance
gain. The candidate is therefore ready for Stage1-guided sensor selection and
Stage 2 reconstruction; manuscript inclusion should wait for the reconstruction
comparison because current project strategy prioritizes systems that support
strong two-stage evidence, not Stage 1 alone.

## L1 Stage1-Guided Selection Diagnostic

Date: 2026-06-17.

The WebTRIS L1 Stage1-guided GSP-QR selector was run at `k/N=0.20` using the
stable-L5 Stage 1 prior:

- split for the standalone linear diagnostic:
  train weeks 1--8, test weeks 11--12;
- retained scale: `N=3229`, `T=8064`;
- selected sensors: `k=646` (`k/N=0.2001`);
- Stage 1 prior: `L1+L2+L3+L4+L5`, `omega=1`, `rho@0.05=0.9898`,
  `k*=32.8`;
- Stage1-guided QR eigenspace size used for selection: `K=646`
  (`max(k, ceil(k*))`, with `k` dominating);
- selection checkpoint:
  `figures/revision/stage2_stage1_guided/selection_checkpoints/webtris_major_motorways_L1_20240101_20240324__week__train_weeks_1_2_3_4_5_6_7_8_test_weeks_11_12__stage1graph__K646__collapsestable__L1_L2_L3_L4_L5.npz`;
- output row:
  `figures/revision/stage2_stage1_guided/stage2_stage1_guided_diagnostics.csv`.

The covariance-based linear/BLUE diagnostic was poor under this strict temporal
holdout (`R2_unsel=-3.61`, `R2_all=-2.69`). This should be interpreted as a
baseline generalization failure of the linear covariance reconstruction on this
12-week UK motorway split, not as a failure of Stage 1 compressibility. It makes
the nonlinear masked ST-transformer comparison especially important: WebTRIS L1
should enter manuscript consideration only if the Stage1-guided transformer
shows clear gains over both the linear/BLUE and true-none transformer baselines.

Transformer readiness checks passed:

- transformer split: train weeks 1--8, validation weeks 9--10, test weeks
  11--12;
- loaded Stage 1 prior: `L1+L2+L3+L4+L5`, `omega=1`;
- aggregate Stage 1 graph shape: `3229 x 3229`, `633879` nonzero entries;
- sparse graph support for message passing with `graph_topk=16`: `51664`
  nonzero entries.

## L1 Masked ST-Transformer Deployment

Date: 2026-06-17.

The WebTRIS L1 masked ST-transformer comparison was deployed to the HPC through
the traffic-building GPU2 gateway and scheduled on `node007`.

Remote run directory:

- `/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris-l1`

Remote audit before launch:

- cache path:
  `data/path_b_cache_external/webtris_major_motorways_L1_20240101_20240324.pkl`;
- audited matrix: `X.shape=(8064,3229)`, all finite;
- Stage 1 prior loaded from
  `figures/revision/stage1_l5_ablation/stage1_l5_ablation_best_summary.csv`;
- best strict prior for this scale: `L1+L2+L3+L4+L5`, `omega=1`,
  `rho@0.05=0.989842`, `k*=32.8`;
- transformer split: train weeks 1--8, validation weeks 9--10, test weeks
  11--12;
- PyTorch audit inside the allocation: `torch=2.5.1+cu121`,
  `cuda_available=True`.

Submitted SLURM job:

- job name: `scomp_webtris_l1`;
- initial job id `18551` requested `gpu:3` but stayed pending because of the
  account/queue `QOSMaxGRESPerUser` limit; it was cancelled before running;
- active resubmitted job id: `18554`, requested `gpu:1` with sequential variant
  execution;
- launcher:
  `scripts/revision/launch_stage2_masked_st_transformer_webtris_l1_node007.sh`;
- planned variants, all using `stage1_guided_gsp_qr` selected sensors at
  `k/N=0.20`:
  `true_none` (`graph_mode=none`, `node_embedding_dim=0`),
  `spectral_only` (`graph_mode=none`, `node_embedding_dim=16`), and
  `stage1_graph` (`graph_mode=stage1`, `node_embedding_dim=16`);
- seeds: `0--2`;
- output target:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l1.csv`.
- remote log examples:
  `logs/stage2_masked_st_transformer_webtris_l1__true_none.log` and
  `logs/slurm_scomp_webtris_l1_18554.out`.

Runtime check after launch:

- job `18554` entered `RUNNING` on `node007`;
- first active variant: `true_none`;
- the run reused the Stage1-guided selection checkpoint with 646 selected
  sensors;
- early training log reached epoch 5 for seed 0, with validation
  `R2_unsel` improving to about `0.435`;
- `nvidia-smi` is not available in the node shell, but the audit confirmed
  `torch.cuda.is_available()=True` and the training process is using
  `device=cuda`.

Completion status:

- the three transformer variants completed and wrote one shard each;
- SLURM marked the job `FAILED` after `05:16:25` because the launcher hit a
  shell cleanup bug (`pids[@]: unbound variable`) after all variants had
  finished; no training shard was lost;
- the launcher was patched to guard the final wait loop when `PARALLEL_JOBS=1`;
- the three shards were manually combined on the remote side and pulled back to
  the local result file:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l1.csv`.

Preliminary held-out Stage 2 results over three seeds:

- true-none transformer (`graph_mode=none`, `node_embedding_dim=0`):
  mean validation `R2_unsel=0.486`, mean test `R2_unsel=-7.406`,
  mean test `MAE=0.342`, mean test `RMSE=0.671`;
- spectral-only transformer (`graph_mode=none`, `node_embedding_dim=16`):
  mean validation `R2_unsel=0.465`, mean test `R2_unsel=-8.914`,
  mean test `MAE=0.306`, mean test `RMSE=0.638`;
- Stage1-graph transformer (`graph_mode=stage1`, `node_embedding_dim=16`):
  mean validation `R2_unsel=0.944`, mean test `R2_unsel=-2.382`,
  mean test `MAE=0.146`, mean test `RMSE=0.396`;
- linear/BLUE reference under the same selection has mean test
  `R2_unsel=-3.613`, `MAE=0.250`, `RMSE=0.592`.

Interpretation: the Stage1 graph prior is strongly beneficial relative to both
true-none and spectral-only transformer baselines, and it also improves test
R2 relative to the linear/BLUE reference. However, the absolute held-out test
R2 remains negative under the strict weeks 11--12 temporal holdout. WebTRIS L1
therefore supports the mechanistic value of the Stage1 graph prior, but should
not yet be promoted as a clean reconstruction headline without further checks
on distribution shift, normalization/metric scale, and possibly an easier
rolling-week or seasonal split.

## L1 Selection And Metric Audit

Date: 2026-06-18.

The Stage1-guided selection checkpoint was audited against the WebTRIS cache:

- selected sensors: `646 / 3229` (`k/N=0.2001`);
- checkpoint method: `stage1_guided_gsp_qr`;
- Stage 1 prior: `stable_l5`, `epsilon=0.05`,
  `L1+L2+L3+L4+L5`, `omega=1`, `rho@0.05=0.989842`;
- eigenspace bandwidth used for QR selection: `K=646`; the requested sensing
  budget dominates the strict spectral bandwidth (`k*=32.8`);
- no duplicate or out-of-range selected indices were found.

Route-level selection is approximately proportional to the retained sensor
population:

- M1: `202 / 995` selected (`20.3%`);
- M25: `143 / 733` selected (`19.5%`);
- M4: `109 / 586` selected (`18.6%`);
- M6: `112 / 541` selected (`20.7%`);
- M62: `80 / 374` selected (`21.4%`).

Directional coverage is also broadly balanced on the major directional
carriageways. The main caution is M25: selected detectors cover only about
`46--59%` of the parsed chain-position span on the CW/ACW groups, while M1,
M4, M6, and M62 selected detectors cover about `96--100%` of their route spans.
This does not invalidate the QR selection because the method optimizes spectral
coverage rather than geographic stratification, but a map-level figure or a
stratified-coverage sensitivity check would be prudent before using WebTRIS L1
as a manuscript example.

Raw graph-strength diagnostics show that selected nodes are not simply the
highest-degree or highest-correlation nodes. Their average strengths are close
to or below the population mean across most layers. This is expected for QR
pivoting on low-frequency graph modes: the goal is basis coverage and numerical
conditioning, not graph centrality.

The negative mean per-node test R2 was further diagnosed. For the same held-out
weeks 11--12, the linear/BLUE baseline has:

- mean per-node R2: `-3.61`;
- median per-node R2: `0.968`;
- pooled R2 over all unselected entries: `0.712`;
- fraction of unselected nodes with negative R2: `5.0%`.

Thus the negative mean R2 is driven by a small number of difficult/low-energy
detectors under a strict per-node averaging convention. It should not be read as
global reconstruction failure.

Checkpoint-level transformer re-inference confirmed the same pattern:

- true-none transformer: mean per-node R2 `-7.406`, pooled R2 `0.629`,
  median per-node R2 `0.834`;
- spectral-only transformer: mean per-node R2 `-8.914`, pooled R2 `0.665`,
  median per-node R2 `0.877`;
- Stage1-graph transformer: mean per-node R2 `-2.382`, pooled R2 `0.871`,
  median per-node R2 `0.984`, with only about `2.5%` of unselected nodes having
  negative R2.

The Stage1 graph prior therefore materially improves both average error and
global reconstruction quality. The remaining issue is the metric convention and
tail-node behavior, not a failure of the Stage1-guided graph prior itself.

Metric-unit audit:

- `X_raw` is `log1p(total_volume)`;
- reported `test_mae_unsel` and `test_rmse_unsel` are therefore in log1p-flow
  units, not vehicles per 15 minutes;
- the cache metadata did not originally set `log1p=True`, so the automatic
  physical-unit columns were NaN;
- the Stage 2 metric helper was patched to detect `log1p(...)` in the `signal`
  metadata, and the WebTRIS cache builder was patched to write
  `metric=total_volume` and `log1p=True` for future caches.

The diagnostic physical-unit estimates from saved checkpoints, after applying
`expm1`, are:

- true-none transformer: mean MAE about `110` vehicles/15-min and RMSE about
  `175` vehicles/15-min;
- spectral-only transformer: mean MAE about `102` vehicles/15-min and RMSE
  about `167` vehicles/15-min;
- Stage1-graph transformer: mean MAE about `39` vehicles/15-min and RMSE about
  `97` vehicles/15-min.

Alignment with the current nine-scale US pipeline:

- aligned: `stage1_guided_gsp_qr` sensor selection, `k/N=0.20`, stable-L5
  Stage 1 graph prior, masked ST-transformer architecture, train/validation/test
  temporal holdout, seeds `0--2`, `window=48`, `train_stride=24`,
  `eval_stride=48`, `d_model=64`, `n_layers=2`, `n_heads=4`, `epochs=30`;
- difference to fix for strict apples-to-apples comparison: WebTRIS L1 used
  `node_embedding_dim=16`, while the nine-scale unified summary used
  `node_embedding_dim=8` for spectral-only and Stage1-graph variants;
- interpretation: the WebTRIS result is methodologically aligned but not yet a
  perfectly matched benchmark row. A one-off WebTRIS rerun with
  `node_embedding_dim=8` is recommended before formal cross-system comparison.

Metric-policy update:

- future Stage 2 rows must report the full R2 profile: mean per-node R2, median
  node R2, pooled R2, and fraction of reconstructed nodes with R2 below zero;
- the R2 profile must be reported in both signal space and original physical
  space. For WebTRIS, signal space is `log1p(total_volume)`, while original
  space is vehicles per 15-minute bin recovered with `expm1`;
- future Stage 2 rows must report both signal-space error and original-space
  MAE/RMSE. For WebTRIS, original-space error means vehicles per 15-minute bin
  obtained by `expm1(log1p(total_volume))`;
- WebTRIS L1 should therefore be rerun or at least re-audited with
  `scripts/revision/stage2_metric_distribution_audit.py` after the
  `node_embedding_dim=8` matched run is complete.

Interpretation rule fixed before results are known: WebTRIS L1 remains a
parallel supplementary candidate until the held-out Stage 2 comparison is
complete. It should be promoted into the main manuscript only if the nonlinear
reconstruction evidence is strong and internally consistent across seeds and
metrics.

## L1 Dim-8 Matched Stage 2 Run

Date: 2026-06-20.

The WebTRIS L1 masked ST-transformer experiment was rerun with
`node_embedding_dim=8` for the spectral-only and Stage1-graph variants, matching
the current American nine-scale Stage 2 setting. The run used the latest unified
pipeline and the generic WebTRIS node007 launcher.

Remote output:

- HPC root:
  `/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris`;
- Slurm job: `18572`, completed with exit code `0:0`;
- final CSV:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l1_dim8.csv`;
- local pulled CSV:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l1_dim8.csv`;
- local node-level audit:
  `figures/revision/stage2_metric_diagnostics_webtris_l1_dim8/`.

The run contains three seeds for each method:

- `Transformer true-none`: `graph_mode=none`, `node_embedding_dim=0`;
- `Transformer spectral-only`: `graph_mode=none`, `node_embedding_dim=8`;
- `Transformer + Stage1 graph`: `graph_mode=stage1`,
  `node_embedding_dim=8`.

Three-seed mean audit results:

| Method | Signal mean R2 | Signal median R2 | Signal pooled R2 | Signal frac R2<0 | Original mean R2 | Original median R2 | Original pooled R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | -3.614 | 0.968 | 0.712 | 0.0499 | -0.275 | 0.961 | 0.621 | 0.0883 | 69.85 | 213.44 |
| Transformer true-none | -7.406 | 0.834 | 0.629 | 0.0262 | 0.384 | 0.791 | 0.744 | 0.0310 | 110.39 | 175.00 |
| Transformer spectral-only dim=8 | -8.677 | 0.869 | 0.658 | 0.0289 | 0.367 | 0.837 | 0.783 | 0.0319 | 98.62 | 161.59 |
| Transformer + Stage1 graph dim=8 | -2.746 | 0.982 | 0.870 | 0.0253 | 0.860 | 0.981 | 0.918 | 0.0261 | 42.57 | 99.48 |

Interpretation:

- The matched dim-8 run confirms that the Stage1 graph prior is the dominant
  contributor. It greatly improves pooled R2 and original-unit MAE/RMSE relative
  to both true-none and spectral-only variants.
- The negative signal-space mean per-node R2 persists because a small tail of
  low-energy or distribution-shifted detectors has very poor per-node R2. The
  median and pooled metrics show that most reconstructed detectors and the
  total reconstruction energy are strong.
- Compared with the earlier dim-16 screening run, dim=16 is slightly better for
  the Stage1-graph variant, but the difference is small: signal pooled R2 is
  effectively unchanged, while MAE/RMSE improve by only a few vehicles per
  15-minute bin. Therefore dim=8 should be used as the matched headline result,
  and dim=16 should be treated as an embedding-dimension sensitivity.

Generated local analysis files:

- `stage2_masked_st_transformer_webtris_l1_dim8_summary.csv`;
- `stage2_masked_st_transformer_webtris_l1_dim8_vs_dim16.csv`;
- `stage2_metric_diagnostics_webtris_l1_dim8/stage2_metric_distribution_summary.csv`;
- `stage2_metric_diagnostics_webtris_l1_dim8/stage2_metric_distribution_nodes.csv`;
- signal-space and original-space R2 histogram/CDF plots under
  `stage2_metric_diagnostics_webtris_l1_dim8/plots/`.

## L0 Dim-8 Matched Stage 2 Run

Date: 2026-06-20.

The WebTRIS L0 masked ST-transformer experiment was run with the same matched
`node_embedding_dim=8` protocol as WebTRIS L1 and the American nine-scale Stage
2 setting.

Remote output:

- HPC root:
  `/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris`;
- Slurm job: `18575`, completed with exit code `0:0`;
- local pulled CSV:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l0_dim8.csv`;
- local node-level audit:
  `figures/revision/stage2_metric_diagnostics_webtris_l0_dim8/`;
- paper-ready archive:
  `figures/revision/paper_ready/webtris_l0_dim8/`.

System and prior:

- Scale id: `webtris_m25_L0`;
- scope: M25 active WebTRIS sites;
- signal: `log1p(total_volume)`;
- original unit: vehicles per 15-minute bin;
- shape: `T=8064`, `N=735`;
- selected sensors: `k=147`, approximately 20%;
- reconstructed sensors: `N-k=588`;
- Stage 1 prior: `L1+L2+L3+L4+L5`, stable L5, `omega=10`.

Three-seed mean audit results:

| Method | Signal mean R2 | Signal median R2 | Signal pooled R2 | Signal frac R2<0 | Original mean R2 | Original median R2 | Original pooled R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | -17.403 | 0.971 | 0.858 | 4.3% | -101.748 | 0.979 | -32.948 | 7.3% | 61.37 | 2401.83 |
| Transformer true-none | -45.098 | 0.810 | 0.632 | 2.8% | 0.768 | 0.853 | 0.813 | 2.8% | 103.69 | 178.11 |
| Transformer spectral-only dim=8 | -43.096 | 0.798 | 0.618 | 2.6% | 0.757 | 0.840 | 0.801 | 2.6% | 108.45 | 183.92 |
| Transformer + Stage1 graph dim=8 | -23.121 | 0.972 | 0.906 | 2.7% | 0.895 | 0.976 | 0.936 | 2.3% | 49.31 | 104.09 |

Interpretation:

- The M25 L0 result is a strong positive case for the Stage1-guided graph
  prior. The Stage1 graph transformer gives the best pooled R2 in both signal
  and original spaces and the lowest original-unit MAE/RMSE among the neural
  variants.
- Linear/BLUE has a high median R2 but an extreme original-space pooled failure,
  indicating sensitivity to a small number of high-volume detector errors.
- Mean per-node R2 remains negative in signal space because a small hard tail of
  detectors has very poor single-node R2. The WebTRIS branch should therefore
  continue to report the full R2 profile rather than a single aggregate.

## L2 Cache Construction Status

Date: 2026-06-20.

The WebTRIS L2 cache is not yet available locally or on the HPC. Registry row:

- scale id: `webtris_all_active_L2`;
- cache path:
  `data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl`;
- status before this step: `planned`;
- candidate site count before completeness filtering: `11234` active sites.

Attempted direct HPC construction on node007:

- jobs `18576` and `18577` failed immediately because the HPC conda environment
  lacked `joblib`;
- `joblib 1.5.3` was uploaded into the HPC conda environment and verified;
- job `18578` then failed at WebTRIS API access because SSL verification failed
  under the HPC network;
- job `18579`, launched with explicit `--insecure-ssl`, still failed because
  the HPC network returned an HTML authentication page instead of JSON:
  `Authentication is required`.

Conclusion: WebTRIS raw data cannot be downloaded directly from the HPC because
external API traffic is intercepted by the campus/HPC network gateway. The
scientifically clean workaround is to build or download the L2 cache on a host
that can access WebTRIS, then upload the completed cache to the HPC for Stage 1
and Stage 2.

GPU2 fallback:

- host: traffic-building GPU2;
- remote root: `/home/erzhu419/sensing-compressibility-webtris`;
- Python:
  `/home/erzhu419/resac_envs/resac-jax-535-py310-final/bin/python`;
- installed missing runtime packages in that environment:
  `scikit-learn 1.7.2`, `joblib 1.5.3`, `networkx 3.4.2`;
- WebTRIS API access from GPU2 was verified to return JSON.

The first GPU2 attempt used `page_size=7`, which was incorrect for L2 because
it split one 12-week site report into more than one thousand API pages. That
process was stopped after one site and restarted with `page_size=10000`.

Initial GPU2 L2 cache job:

- PID: `2483215`;
- log: `logs/webtris_l2_cache_gpu2_20260620_220526.log`;
- command:
  `webtris_12week_cache.py --scale L2 --start 2024-01-01 --weeks 12 --min-completeness 0.9 --n-jobs 16 --download-jobs 16 --download-batch-size 64 --page-size 10000 --sleep 0.02 --insecure-ssl`;
- status at first check: running; raw files increased from 1 to 24 within about
  the first minute of the corrected parallel run; no failed-site CSV was present
  at that check.

Correction on 2026-06-21:

- The initial L2 job used `--min-completeness 0.9`, which is stricter than the
  traffic-detector preprocessing rule used for WebTRIS L0/L1 and PeMS.
- WebTRIS L0 and L1 cache metadata both record `min_completeness=0.7`.
- The PeMS multweek cache script also uses `--completeness 0.70` by default.
- Therefore WebTRIS L2 must use `min_completeness=0.7` for a consistent traffic
  branch. The `0.9` L2 cache and graph checkpoints were backed up under
  `minc0p9_backup`, and the main L2 cache path was cleared before the corrected
  run.

Corrected GPU2 L2 cache job:

- PID: `3154822`;
- log: `logs/webtris_l2_cache_minc0p7_gpu2_20260621_143305.log`;
- command:
  `webtris_12week_cache.py --scale L2 --start 2024-01-01 --weeks 12 --min-completeness 0.7 --n-jobs 16 --download-jobs 16 --download-batch-size 64 --page-size 10000 --sleep 0.02 --insecure-ssl`;
- raw reports are reused from the completed download; failed WebTRIS sites are
  retried and relogged for the corrected run.

Next actions after the corrected GPU2 cache completes:

1. Pull or transfer
   `data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl`.
2. Update the registry row from `planned` to `local` with the final `N`.
3. Run WebTRIS L2 Stage 1 fullscale sweep and stable-L5 ablation.
4. Run Stage1-guided dim-8 Stage 2 transformer variants.
5. Audit with the unified signal/original R2 profile and original-unit MAE/RMSE.

Completion update on 2026-06-22:

- Corrected GPU2 L2 cache job `3154822` completed and the process is no longer running.
- Final corrected L2 cache:
  `data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl`.
- Remote file size on GPU2 and local pulled file size: `872,413,793` bytes
  (`832.0 MB`).
- Final matrix: `T=8064`, `N=6521`, all finite values.
- Metadata confirms `min_completeness=0.7`.
- Raw WebTRIS report files retained on GPU2: `10655`; failed-site records: `579`.
- Graph/checkpoint directory retained on GPU2:
  `data/webtris/checkpoints/all_active_L2/20240101_20240324`, `87 MB`,
  `13049` files.
- Layer keys in the local cache are complete:
  `W_road`, `W_dist`, `W_corr`, `W_mi`, `W_gran`, `W_layer5`.

The registry row was updated from `planned/TBD` to `local/N=6521`. The next
pipeline step is to transfer this corrected cache to the HPC workspace and run
WebTRIS L2 Stage 1 fullscale sweep, stable-L5 ablation, Stage1-guided sensor
selection, and dim-8 masked ST transformer reconstruction.

## L2 Stage 1 Fullscale and Stable-L5 Results

Date pulled locally: 2026-06-23.

Run location and job metadata:

- HPC workspace: `/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris`;
- Slurm job: `18580` on `node007`;
- state: `COMPLETED`, elapsed `03:25:58`, exit code `0:0`;
- local logs:
  `logs/webtris_l2_stage1/slurm_stage1_webtris_l2_18580.out` and
  `logs/webtris_l2_stage1/stage1_webtris_l2_20260622_153128.log`.

Input cache:

- scale id: `webtris_all_active_L2`;
- cache: `data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl`;
- system: UK WebTRIS all active sites;
- sampling: 15 minutes;
- time span: 2024-01-01 to 2024-03-24;
- final matrix: `T=8064`, `N=6521`;
- preprocessing: traffic-branch completeness threshold `min_completeness=0.7`;
- graph layers in cache: `W_road`, `W_dist`, `W_corr`, `W_mi`, `W_gran`, `W_layer5`.

Pulled result files:

- fullscale configs:
  `figures/revision/stage1_fullscale/stage1_webtris_all_active_L2_configs.csv`;
- fullscale all-config summary:
  `figures/revision/stage1_fullscale/stage1_fullscale_webtris_l2_all_configs.csv`;
- fullscale best summary:
  `figures/revision/stage1_fullscale/stage1_fullscale_webtris_l2_best_summary.csv`;
- stable-L5 configs:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_all_active_L2_stable_m800_configs.csv`;
- stable-L5 all-config summary:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_l2_stable_all_configs.csv`;
- stable-L5 best summary:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_l2_stable_best_summary.csv`.

Stage 1 fullscale sweep completed all `37/37` L1-L4 configurations. Best
fullscale L1-L4 results:

| epsilon | best subset | omega | rho | k* | best single | delta rho |
|---:|---|---:|---:|---:|---|---:|
| 0.05 | L1+L2+L3+L4 | 1 | 0.992678 | 47.75 | L4 | 0.007706 |
| 0.10 | L1+L2+L3+L4 | 1 | 0.998045 | 12.75 | L4 | 0.002185 |
| 0.20 | L2+L3+L4 | 1 | 0.999949 | 0.333 | L4 | 0.000102 |
| 0.50 | L1+L2+L3+L4 | 1 | 0.999962 | 0.250 | L4 | 0.000115 |

Stable-L5 targeted ablation completed all `19/19` configurations. Best
stable-L5 results:

| epsilon | best subset | omega | rho | k* | delta rho vs L1-L4 baseline |
|---:|---|---:|---:|---:|---:|
| 0.05 | L1+L2+L3+L4+L5 | 1 | 0.993774 | 40.60 | 0.001096 |
| 0.10 | L1+L2+L3+L4 | 1 | 0.998045 | 12.75 | 0.000000 |
| 0.20 | L2+L3+L4+L5 | 1 | 0.999962 | 0.250 | 0.000013 |
| 0.50 | L1+L2+L3+L4+L5 | 1 | 0.999969 | 0.200 | 0.000008 |

Stable-L5 temporal-layer diagnostics:

- adjacent-slice Jaccard mean: `0.361455`;
- all-pair Jaccard mean: `0.337074`;
- mean edge persistence: `0.232650`.

Interpretation for manuscript drafting:

- WebTRIS L2 gives a large European traffic system with `N=6521` detectors and
  12 weeks of 15-minute data. This substantially strengthens the Europe traffic
  branch beyond the M25 and major-motorway scales.
- The static L1-L4 multilayer graph already captures strong compressible
  structure at this national-scale traffic scope. The best L1-L4 configuration
  is usually the full static stack, especially at stricter epsilon values.
- The stable temporal layer L5 is scientifically useful but not the dominant
  source of compressibility. It gives a small positive gain at epsilon `0.05`
  and tiny gains at looser thresholds, consistent with the paper narrative that
  temporal stability refines, rather than replaces, the spatial/statistical/
  causal graph structure.
- These results support using the stable-L5 best summary as the Stage1 graph
  prior source for the next Stage2 step. For WebTRIS L2, the Stage1-guided
  reconstruction prior should therefore be selected from
  `stage1_l5_webtris_l2_stable_best_summary.csv`, while retaining the L1-L4
  fullscale summary as the baseline evidence for multigraph compressibility.

## L2 Stage 2 Masked ST Transformer and Three-Scale Audit

Date pulled and audited locally: 2026-06-23.

HPC run metadata:

- Slurm job: `18601` on `node007`;
- state: `COMPLETED`, elapsed `01:51:03`, exit code `0:0`;
- scale id: `webtris_all_active_L2`;
- model family: dim-8 masked ST Transformer;
- seeds: `0`, `1`, `2`;
- selected sensors: `k=1304`, approximately 20% of `N=6521`;
- reconstructed sensors: `5217`;
- split: weeks 1-8 train, weeks 9-10 validation, weeks 11-12 test;
- Stage1 prior: stable-L5, epsilon `0.05`,
  `L1+L2+L3+L4+L5`, omega `1`.

Pulled Stage 2 files:

- combined Stage 2 CSV:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l2_dim8.csv`;
- shards:
  `figures/revision/stage2_masked_st_transformer/shards/webtris_l2_dim8__true_none.csv`,
  `webtris_l2_dim8__spectral_only.csv`,
  and `webtris_l2_dim8__stage1_graph.csv`;
- logs:
  `logs/webtris_l2_stage2/slurm_stage2_webtris_l2_dim8_18601.out`
  and the three variant logs;
- Stage1-guided selection checkpoint:
  `figures/revision/stage2_masked_st_transformer/selection_checkpoints/webtris_all_active_L2_20240101_20240324__week_val__train_weeks_1-8_val_weeks_9-10_test_weeks_11-12__stage1graph__K1304__collapsestable__L1_L2_L3_L4_L5.npz`;
- nine model checkpoints under
  `figures/revision/stage2_masked_st_transformer/model_checkpoints/`.

Unified metric audit:

- L2 audit directory:
  `figures/revision/stage2_metric_diagnostics_webtris_l2_dim8/`;
- summary rows: `12`;
- node-level rows: `62604`;
- plots: signal/original per-node R2 histograms and CDFs under
  `figures/revision/stage2_metric_diagnostics_webtris_l2_dim8/plots/`.

WebTRIS L2 three-seed mean audit:

| Method | Signal pooled R2 | Signal median R2 | Signal frac R2<0 | Original pooled R2 | Original median R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Linear/BLUE | 0.598 | 0.902 | 0.081 | -3.406 | 0.814 | 0.191 | 105.05 | 622.06 |
| Transformer true-none | 0.692 | 0.852 | 0.025 | 0.759 | 0.795 | 0.027 | 85.63 | 144.93 |
| Transformer spectral-only dim=8 | 0.714 | 0.878 | 0.027 | 0.789 | 0.833 | 0.028 | 78.20 | 136.13 |
| Transformer + Stage1 graph dim=8 | 0.870 | 0.971 | 0.020 | 0.918 | 0.974 | 0.020 | 35.24 | 84.71 |

Three-scale WebTRIS paper-ready outputs:

- seed-level metrics:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_seed_level_metrics.csv`;
- method-level summary:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_method_summary.csv`;
- compact manuscript-facing table:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_compact_table.csv`;
- Markdown preview:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_compact_table.md`.

Three-scale interpretation:

- Across L0, L1, and L2, the Stage1 graph transformer gives the best original
  pooled R2 and the lowest original-unit MAE/RMSE among the neural variants.
- The advantage persists as the traffic system expands from the M25 scale
  (`N=735`) to major motorways (`N=3229`) and all active WebTRIS sites
  (`N=6521`), supporting the cross-scale actionability of the Stage1 graph
  prior.
- MAPE is retained in the CSV outputs for completeness but should not be used
  as a headline metric for WebTRIS because many detector-time entries have very
  small or zero traffic volumes, making percentage denominators unstable.

Additional paper-ready metric outputs:

- full seed-level audit:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_full_seed_audit.csv`;
- full R2 profile with seed-mean and seed-std columns:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_r2_profile_full.csv`;
- compact R2 profile:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_r2_profile_compact.csv`
  and `.md`;
- R2 negative-tail and lower-quantile profile:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_r2_tail_profile.csv`
  and `.md`;
- Stage1 graph gain table against Linear/BLUE, Transformer true-none, and
  Transformer spectral-only:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_stage1_graph_gains.csv`
  and `.md`;
- narrative analysis:
  `figures/revision/paper_ready/webtris_traffic_3scale_dim8/webtris_traffic_3scale_dim8_analysis.md`.

Metric interpretation to carry into the manuscript:

- `mean per-node R2`, `median node R2`, and `pooled R2` answer different
  questions and should be reported together. The mean per-node R2 treats every
  reconstructed detector equally and is intentionally sensitive to hard
  low-variance tails; the median node R2 describes a typical detector; the
  pooled R2 is the system-level energy-weighted reconstruction quality.
- The negative mean per-node R2 values seen in WebTRIS signal space are driven
  by a small hard tail of low-energy or low-variance detectors. They do not
  contradict the high median and pooled R2 values; instead, they justify the
  full R2-profile reporting strategy.
- For the Stage1 graph transformer, original-space `R2<0` fractions remain
  small across scale: about `2.3%` at L0, `2.6%` at L1, and `2.0%` at L2.
  This is a useful robustness statement because it quantifies the fraction of
  reconstructed detectors still worse than the train-mean baseline.
- In original physical units, Stage1 graph transformer achieves original pooled
  R2 of `0.936`, `0.918`, and `0.918` for L0/L1/L2, with MAE
  `49.31`, `42.57`, and `35.24` vehicles per 15-minute bin. This is the
  cleanest headline result for the European traffic branch.

## Three-Scale Stage 2 Checkpoint-Contract Refresh

Date pulled and audited locally: 2026-06-29.

Reason for refresh:

- The earlier WebTRIS Stage 2 rows were valid immediate test results, but the
  transformer checkpoints stored only model weights and validation metadata.
- The final audit contract now requires every transformer checkpoint to store
  the exact training-time spectral node embedding (`node_feat_np`) and Stage1
  graph support (`graph_support_csr`).  This avoids any ambiguity from
  recomputing eigenvectors during audit.

HPC run metadata:

- Slurm Stage 2 job: `18638` on `node007`;
- Stage 2 log:
  `logs/webtris_stage2_reprofix_3scale_srun_20260628_231701.log`;
- Slurm audit job: `18639` on `node007`;
- audit log:
  `logs/webtris_metric_audit_reprofix_srun_20260629_081201.log`;
- resource policy: `gpu:2`, `parallel_jobs=2`;
- three scales were run sequentially, with true-none, spectral-only and
  Stage1 graph variants run as shards within each scale;
- stable-L5 prior file:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_traffic_3scale_best_summary.csv`;
- all-config file:
  `figures/revision/stage1_l5_ablation/stage1_l5_webtris_traffic_3scale_all_configs.csv`.

Pulled refresh files:

- Stage 2 CSVs:
  `figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_webtris_l0_dim8_reprofix.csv`,
  `stage2_masked_st_transformer_webtris_l1_dim8_reprofix.csv`, and
  `stage2_masked_st_transformer_webtris_l2_dim8_reprofix.csv`;
- audit directory:
  `figures/revision/stage2_metric_diagnostics_webtris_dim8_reprofix/`;
- audit outputs:
  `stage2_metric_distribution_summary.csv` with `36` rows,
  `stage2_metric_distribution_nodes.csv` with `100656` node rows, and
  signal/original R2 histogram/CDF plots for every scale-method pair.

Reproducibility check:

- The raw Stage 2 CSV rows and the independent metric audit agree to
  floating-point precision.
- Maximum absolute deltas for nonlinear mean/median/pooled R2 were
  `7.1e-15`, `1.1e-16` and `0.0`, respectively.
- Nonlinear original-space pooled R2, MAE and RMSE deltas were exactly zero.
- All Linear/BLUE R2, MAE and RMSE deltas were exactly zero.

Checkpoint-refresh Stage1 graph summary, averaged over seeds 0/1/2:

| Scale | Original pooled R2 | Original mean node R2 | Original median node R2 | Original frac R2<0 | MAE vehicles/15min | RMSE vehicles/15min |
|---|---:|---:|---:|---:|---:|---:|
| L0 M25 | 0.938570 | 0.897166 | 0.979139 | 0.023243 | 47.210596 | 102.164575 |
| L1 major motorways | 0.918436 | 0.861096 | 0.981337 | 0.025810 | 42.115058 | 99.015612 |
| L2 all active sites | 0.918281 | 0.853055 | 0.974545 | 0.019935 | 35.175762 | 84.712034 |

Full method-level original-space audit, averaged over seeds 0/1/2:

| Scale | Method | Original pooled R2 | MAE vehicles/15min | RMSE vehicles/15min | Original frac R2<0 |
|---|---|---:|---:|---:|---:|
| L0 M25 | Linear/BLUE | -32.940595 | 61.364876 | 2401.559418 | 0.073129 |
| L0 M25 | Transformer true-none | 0.813305 | 103.693990 | 178.113299 | 0.027778 |
| L0 M25 | Transformer spectral-only | 0.815959 | 102.069921 | 176.833538 | 0.027778 |
| L0 M25 | Transformer + Stage1 graph | 0.938570 | 47.210596 | 102.164575 | 0.023243 |
| L1 major motorways | Linear/BLUE | 0.621097 | 69.841534 | 213.412698 | 0.087882 |
| L1 major motorways | Transformer true-none | 0.743849 | 110.386886 | 174.997326 | 0.030972 |
| L1 major motorways | Transformer spectral-only | 0.783799 | 97.905364 | 161.143667 | 0.031746 |
| L1 major motorways | Transformer + Stage1 graph | 0.918436 | 42.115058 | 99.015612 | 0.025810 |
| L2 all active sites | Linear/BLUE | -3.399168 | 105.045478 | 621.544171 | 0.190723 |
| L2 all active sites | Transformer true-none | 0.758519 | 85.634784 | 144.929649 | 0.027283 |
| L2 all active sites | Transformer spectral-only | 0.788762 | 78.204612 | 136.132961 | 0.027922 |
| L2 all active sites | Transformer + Stage1 graph | 0.918281 | 35.175762 | 84.712034 | 0.019935 |

Interpretation update:

- The refresh preserves the previous WebTRIS conclusion while making the result
  audit-reproducible.  `Transformer + Stage1 graph` remains the strongest
  method across all three European traffic scales in original pooled R2 and
  original-unit MAE/RMSE.
- The result is now aligned with the EEA hourly checkpoint protocol and can be
  used as the final European traffic branch unless later paper formatting
  requires only a subset of the tables or plots.

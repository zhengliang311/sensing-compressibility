# L5 temporal layer and Stage1-guided Stage2 execution manual

Project: sensing-compressibility Nature revision

Purpose: freeze the upgraded experimental plan that separates spectral
compressibility, temporal stability, and deployable reconstruction. This manual
is the source of truth for the next revision steps.

## Core scientific upgrade

The revised story should not claim that spectral compressibility and sensor
reconstruction are equivalent. The evidence chain is:

1. Stage 1 static multilayer compressibility: do signals concentrate in a small
   number of low-frequency modes of the L1-L4 graph operator?
2. L5 temporal stability: are the relevant correlation structures stable across
   months, weeks, or years?
3. Stage 2 actionability: can a small set of observed sensors reconstruct held-
   out sensors on future time periods?

This distinction is essential for explaining why systems such as TAMU voltage
V10k can be strongly spectrally compressible in Stage 1 but weak under strict
temporal-holdout BLUE reconstruction in Stage 2.

## Current baseline to preserve

- Fullscale Stage 1 currently uses nine scales and four static relational
  layers only: L1 physical/topological, L2 Pearson, L3 mutual information, and
  L4 Granger.
- The current Stage 1 sweep searches 37 configurations: four single layers plus
  eleven multilayer subsets at omega in {1, 5, 10}.
- L5 is present in the caches as `W_layer5`, but is not part of the current
  fullscale Stage 1 main sweep.
- Stage 2 currently uses strict temporal holdout with MI-greedy, Pearson-GSP QR,
  and random baselines, followed by covariance BLUE reconstruction.

## L5 definition

L5 is a list of time-slice Pearson graphs, not a single ordinary adjacency
matrix. Current caches contain:

- TAMU load/V2k/V10k: 12 slices.
- PeMS L0/L1/L2: 4 weekly slices.
- EPA CA and EPA US 2024: 12 monthly slices.
- EPA US multiyear: 84 monthly slices.

The first ablation uses a collapsed stability-weighted L5:

```text
W_L5_stable(i,j) = mean_t W_t(i,j) * persistence_t(i,j)
```

where persistence is the fraction of slices in which an edge is present. This
keeps edges that are both strong and temporally recurrent.

## Targeted L5 Stage 1.5 ablation

Do not begin with the full five-layer combinatorial sweep. The complete five-
layer search would create 83 configurations per scale and is not the most
diagnostic first step.

For each scale, run these targeted configurations:

1. `L5` alone.
2. The current best L1-L4 subset at each epsilon.
3. Current best L1-L4 subset plus L5.
4. `L2+L5`.
5. `L1+L2+L5`.
6. `L1+L2+L3+L4+L5`.

Record `rho`, `k_star`, and `r_super` at epsilon in {0.05, 0.10, 0.20, 0.50}.
Also record temporal-stability diagnostics for the raw L5 slices:

- mean adjacent-slice edge Jaccard;
- mean all-pair edge Jaccard;
- mean edge persistence;
- fraction of persistent edges.

Primary comparison:

```text
delta_rho_L5 = rho(best_L1-L4 + L5) - rho(best_L1-L4)
```

## L5 method-space decision

Status as of 2026-06-08:

The L5 temporal layer has a larger possible method space than the four variants
already run. To keep the Nature revision focused and defensible, the current
paper should distinguish implemented evidence from deferred extensions.

Implemented and completed:

1. `stable collapsed L5`: the primary five-layer result, defined as
   `mean_t(W_t) * persistence_t`. It keeps temporally recurrent edges that are
   also strong on average.
2. `mean collapsed L5`: sensitivity analysis using the unweighted mean of
   temporal-slice graphs.
3. `persistence collapsed L5`: sensitivity analysis using edge recurrence
   frequency only.
4. `full temporal-block L5`: extended validation that keeps each temporal slice
   as an independent supra-Laplacian block.

Deferred candidates, not part of the current main revision unless later needed:

1. Time-vertex/inter-slice-coupled L5:
   `blockdiag(L_1, ..., L_m) + tau * L_time \otimes I_N`. This explicitly
   links the same sensor across adjacent time slices, but introduces a new
   coupling parameter `tau`, increases computational cost, and shifts the story
   from a five-layer sensing graph to a dynamic time-vertex graph.
2. Recency- or decay-weighted L5:
   `sum_t alpha_t W_t`, with larger weights on recent slices. This may help
   online prediction, but cross-system comparability is weaker because PeMS,
   TAMU, and EPA use different temporal units and horizons.
3. Seasonal/regime-specific L5: separate temporal graphs for regimes such as
   summer/winter, weekday/weekend, or load regimes. This is scientifically useful
   for robustness and distribution-shift analysis, especially EPA US 2024, but
   should be treated as a Stage 2 robustness/case-study extension rather than
   the Stage 1 main graph definition.

Manuscript decision:

- The main paper should present a five-layer sensing graph with stable collapsed
  L5 as the primary temporal-stability layer.
- Mean and persistence collapsed L5 should be reported as sensitivity checks.
- Full temporal-block L5 should be reported as an extended validation showing
  that temporally resolved graph structure carries additional compressible
  information.
- Time-vertex, recency-weighted, and regime-specific L5 should be mentioned only
  as future extensions or optional supplementary analyses if reviewers ask for
  more dynamic modeling.
## Stage1-guided Stage2 selection

After the L5 ablation, add a Stage2 selector that uses the Stage 1 operator
instead of relying only on Pearson GSP:

```text
stage1_guided_gsp_qr
```

First implementation should use a node-level aggregated Laplacian from the
Stage 1 best subset rather than the full layer-replicated super-Laplacian. This
keeps selected indices directly interpretable as physical sensors.

The GSP bandlimit should be tied to Stage 1:

```text
K in {0.5, 1, 2, 4} * k_star_Stage1(epsilon)
```

with epsilon in {0.05, 0.10, 0.20}. This asks whether the Stage 1 spectral
bandwidth can guide real sensor placement.

## Stage1-guided reconstruction

After Stage1-guided selection, add graph-regularized reconstruction:

```text
min_x ||P_S x - y_S||^2 + lambda x^T L_stage1 x
```

This directly tests whether the Stage 1 smoothness prior can close the gap
between spectral compressibility and temporal-holdout reconstruction.

Lambda must be selected without peeking at the final test block:

- PeMS: weeks 1-2 train, week 3 validation, week 4 test.
- TAMU: first 60% train, next 10% validation, final 30% test.
- EPA 2024: non-summer train split internally for validation, summer test.
- EPA multiyear: train years split internally for validation, 2023-2024 test.

## Diagnostic systems before full expansion

Run first on five systems:

1. TAMU load N1125: positive control.
2. TAMU voltage V10k: main failure/gap case.
3. PeMS L1: MI overfitting/generalization-gap case.
4. PeMS L2: large traffic positive case.
5. EPA US 2024: seasonal distribution-shift case.

Only after these diagnostics are interpretable should we expand to all nine
scales.

## Execution order

1. Create checkpointed `stage1_l5_ablation.py`.
2. Test locally on EPA CA, TAMU load, and PeMS L0 with a small mode budget.
3. Run all nine scales on server if the small tests pass.
4. Summarize L5 ablation results and update manuscript wording.
5. Implement `stage1_guided_gsp_qr` in Stage 2.
6. Run five diagnostic systems.
7. Implement graph-regularized reconstruction.
8. Decide whether to refresh all Stage 2 figures or present the new diagnostics
   as an explanatory Extended Data/Supplementary section.

## Current execution status

Status as of 2026-06-06:

- Phase 0 baseline freeze completed.
- Baseline freeze document: `docs/baseline_freeze_20260606.md`.
- Baseline file manifest: `docs/baseline_freeze_manifest_20260606.csv`.
- Targeted L5 ablation script created:
  `scripts/revision/stage1_l5_ablation.py`.
- Syntax/import smoke check passed by compiling the script to an external
  temporary pyc file.
- Dry-run on `epa_ca_2024_N103` passed and listed the targeted L5
  configurations without starting spectral eigensolves.
- The first 80-mode smoke test was useful only as a workflow check. Its rho
  values should not be interpreted because a low mode cap can truncate
  `r_star`.
- The script now records `cap_hit@epsilon` and isolates checkpoint files by
  collapse mode and `n_modes_max`.
- The interpretable 800-mode smoke test on EPA CA, TAMU load, and PeMS L0
  completed with no cap hits. L5 produced positive rho increments over the
  frozen best L1-L4 baseline:
  - EPA CA: delta rho = +0.047 at epsilon 0.05.
  - TAMU load: delta rho = +0.030 at epsilon 0.05.
  - PeMS L0: delta rho = +0.014 at epsilon 0.05.
- Full nine-scale L5 ablation was deployed to GPU2 on 2026-06-06:
  - Server: `ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn`.
  - Remote project: `/home/erzhu419/sensing-compressibility-v10k`.
  - Python: `/home/erzhu419/miniconda3/envs/csbapr/bin/python`.
  - PID: `1481436`.
  - Log: `logs/stage1_l5_ablation_9scales_20260606_165611.log`.
  - Output directory: `figures/revision/stage1_l5_ablation/`.
  - Command: `taskset -c 0-15 ... stage1_l5_ablation.py --n-modes-max 800 --summary-prefix stage1_l5_ablation_9scales`.
  - First progress check confirmed the task was running and had written the
    TAMU load L5-alone checkpoint.
- Full nine-scale L5 ablation completed on GPU2 and was pulled back locally on
  2026-06-07:
  - `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_all_configs.csv`
  - `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv`
  - No `cap_hit@epsilon` flags were raised.
  - At epsilon 0.05, L5 increments over the frozen best L1-L4 baseline were:
    EPA CA +0.047, EPA US multiyear +0.040, EPA US 2024 +0.036,
    TAMU load +0.030, PeMS L0 +0.014, TAMU V2k +0.010,
    TAMU V10k +0.003, PeMS L1 +0.000, PeMS L2 +0.000.
- L5 sensitivity runs for collapsed `mean` and `persistence` were started on
  GPU2 on 2026-06-07:
  - Mean PID: `1623902`; log:
    `logs/stage1_l5_ablation_9scales_mean_20260607_091252.log`.
  - Persistence PID: `1623904`; log:
    `logs/stage1_l5_ablation_9scales_persistence_20260607_091252.log`.
  - Both use `n_modes_max=800` and write isolated files under
    `figures/revision/stage1_l5_ablation/`.
- Full temporal-block L5 extended-validation script was created:
  `scripts/revision/stage1_l5_temporal_block_ablation.py`.
  - The script keeps each `W_layer5` slice as an independent supra-Laplacian
    block and reports both `rho` and `k_star=r_star/block_count`.
  - Remote dry-run on EPA CA passed.
  - A GPU2 wrapper was queued to start the nine-scale temporal-block run only
    after the mean and persistence jobs finish:
    wrapper PID `1631038`, log
    `logs/stage1_l5_temporal_blocks_9scales_wrapper_20260607_092434.log`.
  - The queued command uses `--n-modes-max 800 --include-all-static
    --summary-prefix stage1_l5_temporal_blocks_9scales`.

## Completed L5 sensitivity and temporal-block results

Status as of 2026-06-08:

- Collapsed `mean` and `persistence` sensitivity runs completed on GPU2 and were
  pulled back locally.
- Full temporal-block L5 extended validation completed on GPU2 with `exit=0`
  and was pulled back locally.
- Comparison summary written to
  `figures/revision/stage1_l5_ablation/stage1_l5_sensitivity_temporal_block_comparison.csv`.
- Detailed analysis note written to
  `docs/stage1_l5_sensitivity_temporal_block_analysis.md`.

Key numerical conclusions:

- At epsilon 0.05, stable collapsed L5 improves over frozen L1-L4 in seven of
  nine scales. The increments are strongest for EPA CA (+0.047), EPA US
  multiyear (+0.040), EPA US 2024 (+0.036), and TAMU load (+0.030). PeMS L1 and
  PeMS L2 remain effectively unchanged because L4 already dominates their static
  Stage 1 baseline.
- `stable`, `mean`, and `persistence` collapsed L5 give the same scientific
  conclusion. The maximum absolute rho disagreement is 0.0060
  between stable and mean, and 0.0062 between stable and
  persistence.
- Temporal-block L5 gives larger increments, including EPA US multiyear +0.173,
  EPA US 2024 +0.132, and TAMU load +0.112 at epsilon 0.05. This supports the
  claim that temporally resolved graph structure carries additional compressible
  information.
- Temporal-block is an extended validation, not the main Stage 1 headline,
  because its supra-graph block count differs by system: 8 blocks for PeMS, 16
  blocks for TAMU/EPA 2024, and 88 blocks for EPA multiyear.

Manuscript decision:

- Use stable collapsed L5 as the primary L5 result.
- Use mean and persistence as sensitivity checks.
- Use full temporal-block as an extended validation with explicit block-count
  normalization.
- Do not claim that L5 fixes Stage 2 reconstruction. The correct claim is that
  L5 strengthens temporal-stability evidence within Stage 1 and motivates the
  next Stage1-guided Stage2 reconstruction tests.

Next recommended local smoke command:

```bash
python scripts/revision/stage1_l5_ablation.py \
  --scale-id epa_ca_2024_N103 \
  --scale-id tamu_load_N1125 \
  --scale-id pems_d4_us101_L0 \
  --n-modes-max 80 \
  --summary-prefix stage1_l5_ablation_smoke
```

Next full nine-scale command, after smoke results are scientifically sensible:

```bash
python scripts/revision/stage1_l5_ablation.py \
  --n-modes-max 800 \
  --summary-prefix stage1_l5_ablation_9scales
```

## Manuscript consequences

The main paper should use the following sharper language:

- Stage 1 measures static spectral compressibility.
- L5 measures temporal stability of graph structure.
- Stage 2 measures deployable reconstruction under temporal holdout.
- High Stage 1 compressibility is necessary but not sufficient for high Stage 2
  reconstruction.
- The gap between Stage 1 and Stage 2 is scientifically meaningful, not a failed
  result.


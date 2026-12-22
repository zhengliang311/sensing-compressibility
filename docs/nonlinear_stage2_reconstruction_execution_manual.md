# Nonlinear Stage 2 Reconstruction Execution Manual

Created: 2026-06-10

Purpose: define a controlled, review-grade route for testing nonlinear Stage 2
decoders after the fullscale Stage 1, Stage1-guided selection, graph-only
reconstruction, and hybrid graph reconstruction experiments.

This manual covers two candidate nonlinear reconstruction families:

1. SAGCRN-style graph neural reconstruction.
2. Masked spatio-temporal transformer reconstruction.

The goal is not to replace the current Stage 1 evidence chain. The goal is to
test whether nonlinear spatio-temporal decoders can close the remaining gap
between spectral compressibility and deployable temporal-holdout reconstruction.

## Scientific Position

Current evidence supports the following hierarchy:

- Stage 1: multilayer spectral analysis reveals compressible structure across
  sensor systems.
- Stage 2 baseline: train-only covariance linear-MMSE/kriging tests deployable
  reconstruction under temporal holdout.
- Stage1-guided selection: Stage 1 graph structure can improve key-sensor
  placement in selected systems, especially traffic.
- Graph-only reconstruction: Stage 1 graph priors can rescue some covariance
  failures but can damage strong covariance cases.
- Hybrid graph reconstruction: anchoring the graph prior to the covariance
  estimator is the safest linear extension.
- Nonlinear decoders: needed only after the above chain is frozen, and should be
  presented as an advanced decoder/stress-test, not as the definition of
  sensing compressibility.

The central hypothesis for this phase is:

> Stage 1 identifies the relational and spectral structure that a nonlinear
> decoder should use. A nonlinear decoder should not merely learn from raw time
> series; it should be guided by L1-L5 and by the Stage 1-selected graph
> bandwidth, layer subset, and sensor set.

## Required Inputs

Use only train-built or pre-registered inputs for model training and selection.
Do not leak validation or test data into graphs, normalization, selection, or
hyperparameter search.

Core files:

- `configs/fullscale_systems_registry.csv`
- Stage 1 L5 summary:
  `figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv`
- Stage1-guided selection checkpoints:
  `figures/revision/stage2_stage1_guided/selection_checkpoints/`
- Stage 2 baseline split results:
  `figures/revision/stage2_fullscale_split/`
- Graph-only diagnostics:
  `figures/revision/stage2_graph_regularized/`
- Hybrid graph diagnostics:
  `figures/revision/stage2_hybrid_graph/`

Initial nonlinear pilot systems:

| System | Reason | Priority |
|---|---|---|
| PeMS L1 | Stage1-guided selection helps; current reconstruction mixed | High |
| PeMS L2 | Large-scale traffic validation; strong spatial-temporal signal | High |
| TAMU V10k | Core gap: strong Stage 1 compressibility, weak linear reconstruction | High |
| EPA US 2024 | Seasonal extrapolation stress case; risk of overfitting due to T=366 | Medium |
| TAMU load | Positive control; nonlinear decoder must not degrade near-perfect linear reconstruction | Medium |

Do not begin with all nine scales. Start with the five diagnostic systems above.

## Common Experimental Protocol

All nonlinear experiments must use the same held-out structure as the current
Stage 2 revision:

- PeMS: week 1-2 train, week 3 validation, week 4 test.
- TAMU: chronological 60% train, 10% validation, 30% test.
- EPA 2024: winter/spring train, fall validation, summer test.

For every scale:

1. Fit normalization statistics on train only.
2. Build or load allowed graph layers from train-only/frozen cache metadata.
3. Select sensors using the same Stage 2 selected sets:
   - `stage1_guided_gsp_qr`
   - `gsp_qr`
   - `mi_greedy`
   - optionally random seeds as a baseline
4. Train the nonlinear decoder with artificial masks only inside the train
   block.
5. Choose hyperparameters by validation unselected-node performance only.
6. Evaluate once on test.
7. Report the same metrics as Stage 2:
   - `R2_unsel_test`
   - `R2_all_test`
   - MAE/RMSE/MAPE as secondary diagnostics
   - training time, inference time, parameter count

Masking must match the deployable sensor-placement setting:

- Primary mask: node-block masking. A subset of sensors is observed for all time
  steps; the rest are missing for all time steps.
- Secondary mask: mixed node-block plus random point dropout for robustness.
- Do not use random point masking as the only training task; it is easier than
  sensor placement and can overstate performance.

## Route A: SAGCRN-Style Multilayer Graph Neural Reconstruction

### Concept

The PDF method uses a Self-Attention Graph Convolution Reconstruction Network
with:

- diffusion graph convolution for spatial propagation,
- diagonally masked self-attention for temporal imputation,
- two cascaded spatio-temporal imputation blocks,
- adaptive fusion of the two imputation stages.

For this paper, the useful component is the reconstruction network. The black-box
sensor-placement optimizer is not the first priority because we already have
Stage1-guided sensor selection.

### Adaptation To L1-L5

Replace the single adjacency matrix with a multilayer graph bank:

| Layer | Meaning | Use in SAGCRN-style decoder |
|---|---|---|
| L1 | physical/topological graph | diffusion support |
| L2 | Pearson graph | statistical support |
| L3 | mutual information graph | nonlinear dependence support |
| L4 | Granger/dynamic direction graph | directed diffusion support |
| L5 | temporal-stability graph | stability and time-regime support |

Recommended propagation operator:

```text
H_out = sum_l sum_k theta_{l,k}^{fwd} P_l^k H
      + sum_l sum_k theta_{l,k}^{bwd} (P_l^T)^k H
```

where `l` indexes L1-L5 and `k` is diffusion order.

For undirected layers, forward and backward terms can share weights. For L4,
keep directionality if available.

### Stage 1 Guidance

Stage 1 should enter the model in four ways:

1. Layer subset prior:
   Use the Stage 1 best subset at epsilon = 0.05 as the default graph bank.
   Run ablations with `L1-L4`, `L1-L5`, and best-subset-only.

2. Spectral node embeddings:
   Compute low-frequency eigenvectors of the Stage 1 aggregate graph and append
   them as node embeddings.

3. Sensor selection:
   Use Stage1-guided selected sensors as the primary observed set. Compare with
   GSP-QR and MI-greedy to separate selection gains from decoder gains.

4. Graph smoothness auxiliary loss:
   Add a small loss term on reconstructed states:

```text
loss = mse_missing + beta * x_hat^T L_stage1 x_hat
```

Select `beta` on validation only.

### Minimum Implementation

Create:

- `scripts/revision/stage2_sagcrn_decoder.py`
- `sensingcompress/nn/sagcrn.py`
- `figures/revision/stage2_sagcrn/`

The first implementation should be compact:

- 1-2 diffusion graph convolution layers.
- 1 temporal self-attention block.
- one imputation refinement head.
- optional second STI block only after smoke tests pass.

Avoid starting with the full PDF architecture; it is too much surface area.

### Hyperparameters

Initial pilot grid:

| Parameter | Values |
|---|---|
| hidden_dim | 32, 64 |
| diffusion_order | 1, 2 |
| attention_heads | 2, 4 |
| window_length | 24, 48, 96 for PeMS; 24, 168 for TAMU; 30, 90 for EPA |
| dropout | 0.1 |
| beta_graph_loss | 0, 1e-4, 1e-3 |
| learning_rate | 1e-3 |
| batch_size | memory-dependent |

Early stopping:

- patience = 20 validation epochs
- max epochs = 200 for pilot
- save best validation checkpoint

### Route A Success Criteria

At k/N = 0.20, the model is worth expanding if:

- PeMS L1 or L2 improves over linear/hybrid by at least 0.03 R2.
- TAMU V10k improves over hybrid by at least 0.05 R2 or crosses zero reliably.
- TAMU load is not degraded by more than 0.01 R2 relative to linear.
- EPA US 2024 improves without unstable validation-test divergence.

If only PeMS improves, position this route as traffic-specific evidence.
If TAMU V10k improves, position it as evidence that nonlinear decoders close the
spectral-to-operational gap.

## Route B: Masked Spatio-Temporal Transformer

### Concept

This route treats sensor placement as a masked multivariate time-series
reconstruction problem. It is closest to the earlier Plan A. The core input is:

```text
observed values + binary mask + time embeddings + node embeddings + graph bias
```

The decoder reconstructs the permanently masked sensor channels.

Relevant open-source families include:

- SAITS-style diagonally masked self-attention for time-series imputation.
- SPIN-style sparse spatio-temporal graph attention.
- GRIN-style graph recurrent imputation as a useful GNN baseline.

For this paper, SPIN-like graph masked attention is the best conceptual match.
SAITS is a strong implementation starting point but needs graph bias to use
L1-L5 properly.

### Adaptation To L1-L5

There are three levels of integration:

Level 1: node embeddings

- Append Stage 1 spectral embeddings to each node.
- Add train-only statistical features if needed.

Level 2: attention bias

- Use L1-L5 adjacency weights or graph distances as attention biases:

```text
attention_score(i,j,t,s) += b_l * graph_bias_l(i,j)
```

Level 3: sparse graph attention

- Restrict spatial attention to neighbors from L1-L5 candidate edges.
- Include one-hop/two-hop graph neighborhoods and Stage1-guided KNN edges.

Recommended pilot: start with Level 1 + Level 2. Move to Level 3 after the
basic model works.

### Stage 1 Guidance

Use Stage 1 outputs as:

- graph bias matrices,
- spectral positional embeddings,
- sensor selection masks,
- graph regularization loss,
- model comparison strata by compressibility level.

The key paper claim to test:

> Stage 1 is not merely a diagnostic; it supplies the graph priors and spectral
> coordinates needed by a nonlinear imputation decoder.

### Minimum Implementation

Create:

- `scripts/revision/stage2_masked_st_transformer.py`
- `sensingcompress/nn/masked_st_transformer.py`
- `figures/revision/stage2_masked_st_transformer/`

Pilot model:

- windowed input tensor: `(batch, window, N, F)`
- binary observed mask with node-block missingness
- time-of-day/day-of-week embeddings
- node embeddings from Stage 1 eigenvectors
- transformer encoder over time with graph-biased spatial mixing
- reconstruction head for all nodes

For PeMS L2 and TAMU V10k, use sub-batching over nodes or graph neighborhoods
if full N is too large.

### Hyperparameters

Initial pilot grid:

| Parameter | Values |
|---|---|
| d_model | 64, 128 |
| n_layers | 2 |
| n_heads | 4 |
| window_length | 48, 96 for PeMS; 168 for TAMU; 90 for EPA |
| node_embedding_dim | 16, 32 |
| graph_bias | none, Stage1 aggregate, L1-L5 weighted |
| mask_training | node-block, node-block+point-dropout |
| learning_rate | 1e-3, 3e-4 |
| dropout | 0.1 |

Early stopping and checkpointing same as Route A.

### Route B Success Criteria

Route B is worth expanding if:

- It outperforms hybrid on PeMS L1/L2 under week-4 holdout.
- It improves V10k enough to show that nonlinear temporal dynamics help where
  covariance rank is high.
- It does not require test-specific masks or future leakage.
- It remains stable across at least two random seeds.

If performance is good only under random point masking, do not use it for the
paper's sensor-placement claim.

## Comparison Matrix

| Dimension | SAGCRN-style GNN | Masked ST Transformer |
|---|---|---|
| Best fit | graph diffusion and local propagation | long-range temporal dependency |
| Natural use of L1-L5 | strong | moderate to strong with attention bias |
| Implementation risk | medium | medium-high |
| Scale risk | high for N=10000 if full graph | high for full attention |
| Interpretability | better via layer weights and diffusion order | better via attention/graph bias ablation |
| Best first target | PeMS L1/L2, TAMU V10k | PeMS L1/L2, TAMU V10k |
| Main danger | overfitting and architecture sprawl | leakage and excessive compute |

Recommended ordering:

1. Route B minimal masked transformer on PeMS L1.
2. Route A compact multilayer SAGCRN on PeMS L1.
3. Pick the stronger one for PeMS L2 and TAMU V10k.
4. Only then run EPA US 2024 and TAMU load controls.

## Execution Phases

### Phase N0: Freeze Current Linear/Hybrid Evidence

Before nonlinear runs:

1. Let `stage2_hybrid_graph` finish.
2. Pull results locally.
3. Write a short analysis comparing:
   - linear-MMSE/kriging,
   - graph-only,
   - hybrid.
4. Commit the current state.

Do not mix nonlinear results into current Stage 2 tables until this freeze is
complete.

### Phase N1: Data Adapters And Masks

Implement shared utilities:

- train/val/test split loader,
- window generator,
- node-block mask generator,
- selected-sensor mask loader,
- Stage 1 graph-bank loader,
- Stage 1 spectral embedding loader,
- metric writer with CSV checkpointing.

Output directory:

- `figures/revision/stage2_nonlinear_common/`

Validation checks:

- no test time indices used in training,
- no test selected-sensor performance used for hyperparameters,
- masks match selected sensors exactly at evaluation.

### Phase N2: Route B Minimal Pilot

Implementation status as of 2026-06-10:

- Implemented a local controlled model rather than importing an external
  repository wholesale:
  `sensingcompress/nn/masked_st_transformer.py`.
- Implemented the experiment driver:
  `scripts/revision/stage2_masked_st_transformer.py`.
- The driver uses the same Stage 2 discipline as the linear/hybrid
  experiments: train-only normalization, chronological or seasonal/week
  train/validation/test splits, fixed selected sensors, checkpointed
  validation model selection, and test-once reporting.
- The pilot supports `graph-mode=none` and `graph-mode=stage1`, so the
  comparison directly tests whether Stage 1 graph structure helps the
  nonlinear decoder beyond temporal masking alone.
- A one-epoch local smoke run on `epa_ca_2024_N103` passed. This smoke result
  is only an engineering check, not a scientific result.
- Formal Route B pilot should start after the current hybrid graph
  reconstruction evidence is frozen, or when a GPU is available without
  interfering with other running GPU jobs.
- Added a guarded server launcher:
  `scripts/revision/launch_stage2_masked_st_transformer_pems_l1_when_ready.sh`.
  It waits for `stage2_hybrid_graph_reconstruction.py` to finish, then waits
  for GPU compute processes to clear, and only then runs the PeMS L1
  `graph-mode=none` and `graph-mode=stage1` pilot sequentially.
- On GPU2, this waiter was launched on 2026-06-10 with PID recorded in
  `logs/stage2_masked_st_transformer_pems_l1_wait.pid`; the first log is
  `logs/stage2_masked_st_transformer_pems_l1_wait_20260610_163440.log`.
- After user approval to run on GPU2 concurrently, added and deployed:
  `scripts/revision/launch_stage2_masked_st_transformer_pems_l1_parallel_now.sh`.
  The previous waiter was stopped, and the two PeMS L1 pilots were launched in
  parallel on 2026-06-10:
  `graph-mode=none` on GPU 0 and `graph-mode=stage1` on GPU 1.
  Outputs are intentionally separated to avoid concurrent CSV writes:
  `stage2_masked_st_transformer_pems_l1_pilot_graph_none.csv` and
  `stage2_masked_st_transformer_pems_l1_pilot_graph_stage1.csv`.
- After user requested moving the two pilots to the HPC node007 through GPU2,
  added:
  `scripts/revision/launch_stage2_masked_st_transformer_pems_l1_hpc_node007.sh`
  and
  `scripts/revision/deploy_stage2_masked_st_transformer_to_hpc_via_gpu2.py`.
  The deploy helper stores no passwords; it reads `GPU2_PASSWORD` and
  `HPC_PASSWORD` from the environment, stops duplicate GPU2 nonlinear pilots if
  possible, opens the GPU2-to-HPC-to-node007 SSH path, uploads the minimal PeMS
  L1 bundle, and starts the two graph modes on separate node007 GPUs. The first
  deployment attempt on 2026-06-10 was blocked before any file transfer because
  GPU2 closed new SSH sessions at the banner stage.

Update after the first completed PeMS L1 nonlinear row:

- GPU2 produced one complete PeMS L1 result for each graph mode at
  `k/N ~= 0.20`, `selection_method=stage1_guided_gsp_qr`, `seed=0`.
- The initial evidence is strong:
  - linear/BLUE baseline: test R2 = 0.4772
  - hybrid graph-regularized linear reconstruction: test R2 = 0.5436
  - masked ST transformer without Stage 1 graph: test R2 = 0.7601
  - masked ST transformer with Stage 1 graph: test R2 = 0.8643
- Interpretation: the nonlinear temporal decoder closes much of the Stage 2
  reconstruction gap, and the Stage 1 graph prior adds a large additional
  gain. This is promising but not yet a final claim because only PeMS L1 seed 0
  has fully landed.

The next experiments must therefore keep the causal chain explicit:

1. `linear/BLUE`: old statistical reconstruction baseline.
2. `hybrid_graph_regularized`: linear reconstruction plus Stage 1 graph
   regularization.
3. `masked_st_transformer_none`: nonlinear masked temporal reconstruction
   without Stage 1 graph support.
4. `masked_st_transformer_stage1`: nonlinear masked temporal reconstruction
   with Stage 1 graph support.

The primary scientific question is:

> Does the graph compressibility discovered in Stage 1 provide an actionable
> prior for sensor placement and nonlinear state reconstruction?

The answer should be established by a staged validation plan, not by expanding
all combinations immediately.

Seed policy:

- Use three neural seeds (`0, 1, 2`) for screening and feasibility decisions.
- Use at least five neural seeds (`0, 1, 2, 3, 4`) for any result that supports
  a main-text claim about nonlinear reconstruction.
- If the standard deviation is larger than 0.03 R2, or if the ranking between
  `graph-mode=none` and `graph-mode=stage1` changes across seeds, expand the
  headline systems to ten seeds.
- Deterministic methods such as `linear/BLUE`, hybrid graph regularization, and
  `stage1_guided_gsp_qr` do not need neural seeds, but random baselines should
  use at least 30 random repeats when included in final figures.

Run:

- PeMS L1
- one selection method: `stage1_guided_gsp_qr`
- k/N = 0.20
- two seeds
- graph bias off vs Stage1 aggregate graph bias

Decision:

- If graph bias improves validation and test, expand to GSP/MI selections.
- If graph bias hurts, keep transformer as temporal-only baseline.

### Phase N2a: PeMS L1 Stability Completion

Purpose:

- Confirm that the strong PeMS L1 result is not a seed-0 accident.

Run:

- system: `pems_d4_all_mainline_L1`
- selection: `stage1_guided_gsp_qr`
- k/N: `0.20`
- screening seeds: `0, 1, 2`
- final-report seeds: `0, 1, 2, 3, 4`
- decoder modes:
  - `graph-mode=none`
  - `graph-mode=stage1`

Report:

- mean +/- standard deviation over seeds,
- validation R2,
- test R2 on unselected sensors,
- delta relative to linear/BLUE and hybrid graph-regularized baselines.

Proceed only if:

- `masked_st_transformer_stage1` consistently beats
  `masked_st_transformer_none`, or
- the difference is small but both nonlinear models consistently beat linear
  and hybrid baselines.

### Phase N2b: Five-System Diagnostic Expansion

Purpose:

- Test whether the PeMS L1 result generalizes across system type, scale, and
  extrapolation difficulty before spending compute on the full matrix.

Run the four reconstruction families under one fixed selection protocol:

- selection: `stage1_guided_gsp_qr`
- k/N: `0.20`
- screening seeds for nonlinear models: `0, 1, 2`
- final-report seeds for nonlinear models: `0, 1, 2, 3, 4`

Systems:

- `tamu_load_N1125`: positive control; new nonlinear methods should not damage
  an already easy reconstruction case.
- `tamu_voltage_N10000`: large-scale power-system stress case where old Stage 2
  reconstruction was weak.
- `pems_d4_all_mainline_L1`: already promising traffic case; use as stability
  anchor.
- `pems_d4d7_mainline_L2`: larger traffic scale; tests whether the nonlinear
  Stage 1 prior scales.
- `epa_us_2024_N807`: seasonal extrapolation case; likely a method-boundary
  diagnostic.

Decision:

- If Stage1-graph transformer is consistently strongest or near-strongest,
  promote it to the main Stage 2 upgrade.
- If nonlinear helps but Stage1 graph helps only in traffic, frame the graph
  prior as system-dependent and keep linear/hybrid results as boundary
  evidence.
- If TAMU load degrades, revise the method to select between linear and
  nonlinear decoders by validation score rather than forcing one decoder.

### Phase N2c: Budget Sweep

Purpose:

- Test whether the nonlinear Stage 1 prior remains useful under lower sensor
  budgets.

Initial systems:

- `pems_d4_all_mainline_L1`
- `pems_d4d7_mainline_L2`
- `tamu_voltage_N10000`

Budgets:

- k/N = `0.05, 0.10, 0.20`

Use the same four reconstruction families. Keep nonlinear seeds to at least
three for final reporting.

### Phase N2d: Selection-Method Ablation

Purpose:

- Show that the selected detector positions are scientifically justified, not
  merely convenient inputs to the transformer.

Initial systems:

- `pems_d4_all_mainline_L1`
- `pems_d4d7_mainline_L2`

Selection methods:

- random
- `mi_greedy`
- Pearson-graph `gsp_qr`
- `stage1_guided_gsp_qr`

Decoder:

- at minimum `masked_st_transformer_stage1`,
- optionally also `masked_st_transformer_none` if compute allows.

Decision:

- If `stage1_guided_gsp_qr` wins or is consistently competitive while using a
  test-blind graph prior, it becomes the main sensor-placement method.
- If another selector wins for a specific system, report it as a boundary case
  and use the result to separate "graph prior for decoding" from "graph prior
  for placement."

### Phase N3: Route A Minimal Pilot

Run:

- PeMS L1
- one selection method: `stage1_guided_gsp_qr`
- k/N = 0.20
- L4-only vs Stage1 best subset vs L1-L5

Decision:

- If L1-L5 or Stage1 best subset improves over L4-only, keep it as evidence
  that Stage 1 graph structure helps neural decoding.

### Phase N4: Diagnostic Expansion

For the stronger route:

Systems:

- PeMS L1
- PeMS L2
- TAMU V10k
- EPA US 2024
- TAMU load

Methods:

- `stage1_guided_gsp_qr`
- `gsp_qr`
- `mi_greedy`

k/N:

- 0.05
- 0.10
- 0.20

Seeds:

- 3 seeds for final diagnostic

### Phase N5: Paper Decision

Use nonlinear results in the paper only if they add a clear story:

Strong positive:

- Nonlinear decoder improves PeMS and V10k while preserving TAMU load.
- Include as a main or Extended Data figure: "From compressibility to nonlinear
  reconstructability."

Mixed positive:

- Improves only traffic.
- Include as Extended Data or supplementary; describe as domain-specific
  operational extension.

Negative:

- No stable improvement over hybrid.
- Do not bury it. Use it to argue that current paper responsibly separates
  spectral compressibility from deployable reconstruction.

## Reporting Template

Every nonlinear result table should include:

- `scale_id`
- `selection_method`
- `k`
- `k_frac`
- `decoder`
- `graph_input`
- `stage1_subset`
- `stage1_epsilon`
- `seed`
- `val_R2_unsel`
- `test_R2_unsel`
- `test_MAE`
- `test_RMSE`
- `test_MAPE`
- `linear_baseline_R2`
- `hybrid_baseline_R2`
- `delta_vs_linear`
- `delta_vs_hybrid`
- `epochs`
- `best_epoch`
- `train_seconds`
- `inference_seconds`
- `params`

## Manuscript Language Guardrails

Avoid:

- "Stage 1 guarantees reconstruction."
- "The nonlinear model proves universal deployability."
- "L5 solves temporal shift."

Use:

- "Stage 1 supplies relational priors for decoder design."
- "Nonlinear decoders test whether the remaining operational gap is algorithmic."
- "L5 improves temporal stability of graph priors, but full temporal dynamics
  require an explicit temporal decoder."

Preferred narrative:

> The linear and hybrid experiments define the operational boundary of
> covariance-based reconstruction. We then test whether this boundary is
> algorithmic by giving nonlinear decoders the same Stage-1-discovered graph
> priors. Improvements under this protocol indicate that multilayer
> compressibility can guide both sensor placement and decoder design, while
> failures define genuine limits of sparse sensing under distribution shift.

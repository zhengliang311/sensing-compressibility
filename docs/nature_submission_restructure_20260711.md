# Nature-style manuscript architecture and evidence contract

## Central question and contribution

The paper should ask a single question: across heterogeneous infrastructure
systems, how many spatial measurements are needed to preserve the observable
network state, which relations create that redundancy, and when can the
resulting structure support reliable placement and reconstruction on future
data?

This framing accommodates both sensing scarcity and local redundancy. It does
not equate predictability with dispensability: regulatory, safety-critical and
reliability-reserve sensors remain mandatory.

The four contributions are:

1. A multilayer projector measure combining physical topology, linear and
   nonlinear dependence, lagged dependence and temporal stability.
2. Matched United States and European replications across traffic, power and
   air quality, with three scales per system.
3. A link from description to action through graph-spectral QR selection and
   graph-temporal masked reconstruction.
4. Explicit boundary conditions separating nonlinear graph gains from regimes
   in which covariance reconstruction reaches a linear ceiling.

## Code-to-text findings

| Component | Finding | Publication action |
| --- | --- | --- |
| 18 scale data definitions | Current registry and synthesis tables agree | Retain; exclude daily EPA and early nine-scale files from the submission bundle |
| Stage 1 layers | Layer definitions agree with cache construction | Retain after numerical refresh |
| Spectral energy | Legacy runs normalized by energy in the truncated eigenspace | Refresh with full lifted-signal Parseval energy |
| Basis invariance | Legacy thresholding used individual eigenvectors | Evaluate thresholds only at complete near-degenerate eigenspace boundaries |
| Stage 1 versus Stage 2 graph | Stage 1 uses a coupled supra-Laplacian; Stage 2 uses an equal-weight collapsed graph | Describe as related but distinct operators |
| Stage 2 split | Standardization and model fitting are train-only | Retain |
| EPA versus EEA split | EPA used generic fractions; EEA used 2018-2022/2023/2024 | Use the matched annual split for both |
| Stage 2 prior | L2-L5 were loaded from full-window caches | Rebuild and select the Stage 2 graph from training data only |
| Sensor selection | QR pivoting is implemented as stated | Recompute after the train-only graph refresh |
| Nonlinear model | Temporal self-attention plus sparse graph message passing | Call it a graph-temporal masked transformer, not full spatial self-attention |
| Large-N spectral control | Node features are zeroed above the eigensolver limit | Label as a zero-embedding control or compute scalable positional features |
| Metrics | Three R2 summaries, negative tail, MAE and RMSE are implemented in both spaces | Headline original-space pooled R2 and physical-unit errors |
| Legacy transfer/robustness | Early short caches, full-window covariance and old selection | Historical only; rerun under the current contract |
| Cost and carbon | Existing constants are not sufficiently sourced and spectral rho was treated as removable fraction | Replace with threshold-conditioned scenarios |

## Numerical refresh status

Ten stable-L5 Stage 1 scales currently pass the publication evidence check at
epsilon 0.05. Every row uses full lifted-signal Parseval energy, terminates at a
complete eigenspace-block boundary and certifies its optimum against unresolved
configurations.

| Scale group | Scale | rho(0.05) | k-star | Best layer set | omega |
| --- | --- | ---: | ---: | --- | ---: |
| US traffic | PeMS L2 | 0.948404 | 273.2 | L1+L2+L3+L4+L5 | 10 |
| US air | EPA L0 | 0.826866 | 11.6 | L1+L2+L3+L4+L5 | 5 |
| US air | EPA L1 | 0.835526 | 25.0 | L1+L2+L3+L4+L5 | 10 |
| US air | EPA L2 | 0.835217 | 75.8 | L1+L2+L3+L4+L5 | 10 |
| EU air | EEA L0 | 0.858683 | 23.6 | L1+L2+L3+L4+L5 | 5 |
| EU air | EEA L1 | 0.856267 | 51.6 | L1+L2+L3+L4+L5 | 10 |
| EU air | EEA L2 | 0.802392 | 132.2 | L1+L2+L3+L4+L5 | 5 |
| EU power | SimBench L0 | 0.996910 | 6.0 | L1+L2+L3+L4+L5 | 1 |
| EU power | SimBench L1 | 0.999197 | 4.4 | L1+L2+L3+L4+L5 | 1 |
| EU power | SimBench L2 | 0.999522 | 5.0 | L1+L2+L3+L4+L5 | 5 |

PeMS L2's best static graph has rho 0.930973 and k-star 365.5, so the stable
temporal layer increases rho by 0.017432. PeMS L0/L1 static results are
certified at rho 0.935736 and 0.922196, while WebTRIS L0/L1 static results are
certified at 0.951701 and 0.950062. Their stable-L5 results remain outside the
final table until the queued jobs pass the same evidence check. The historical
PeMS L2 Granger-only value rho 0.992823 and k-star 38 is excluded because it
used truncated-eigenspace energy normalization.

For WebTRIS L2, the 3,200-mode all-four-layer results are resolved at rho
0.905996 (omega 5) and 0.909216 (omega 10); omega 1 remains unresolved but has
an upper bound of 0.877319. Twelve three-layer configurations retain an upper
bound of 0.918213 from the 1,600-mode sweep and are therefore being extended to
3,200 modes before a final best configuration is reported. The historical
k-star 40.6 is excluded.

### TAMU V10k Parseval-v2 execution ledger (2026-08-28)

The all-four-layer, omega-10 V10k spectrum remains an in-progress certification,
not a manuscript result. Slurm job 19028 completed interval `[1.075, 1.0765625]`
in 08:34:53 with exit code `0:0`. It returned 58 eigenpairs, added
0.3476594 percentage points of Parseval energy and had
`relative_residual_max=1.6910981266258903e-08`, below the `1e-7` quality gate.
The canonical slice prefix is
`figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/all4_w10_10750000_10765625_diag_r1`;
the complete local execution log is `logs/s1slepcslice_19028.out`.

The arithmetic diagnostic after adding this slice is 81.69157023%, leaving
13.30842977 percentage points to the 95% target. This value is explicitly
provisional: 10 of the 23 earlier continuation slices exceed the per-slice
`1e-7` residual gate, so the strict merge remains blocked. Neither
81.69157023% nor a compression ratio derived from it may enter a manuscript
table, figure or claim. A certified value is released only after every retained
slice passes the residual, identity, interval-contiguity and complete-boundary
checks and the fail-closed merger succeeds.

The synchronized evidence hashes are: JSON
`442f02e4c91645fd825744ec119bf18e99f6405bd2c06596b1b5f823ff0f01df`,
NPZ `f47deb0f426083aec20632fcaa4fe7ae9a158a5633abc14d2d9978c0a4e07298`,
time log `6109d63164296698788853db651bad8fb246a13abc94eaeae1b8e96fccb110dd`
and complete Slurm stdout
`c7640be92ed12f027b84a4ddca23c6abcfc7f0a8741108edf98854150813d903`.

The next and only active V10k job at the 2026-08-28 10:45 +08:00 snapshot is
Slurm job 19029. It covers `[1.0765625, 1.0796875]` under the unique prefix
`all4_w10_10765625_10796875_seq_r1`, is running on node007 with 1 task,
12 CPUs and 64 GiB, and has emitted its first heartbeat and
`slepc_setup_start`. It has no result yet and contributes nothing to the
provisional total. The complete job ledger and legacy-slice recertification
queue are maintained in `docs/stage1_parseval_v2_v10k_execution_log.md`.

Training-only graph artifacts have been generated remotely for PeMS L0/L1/L2
and the remaining United States scales. Exact-file local verification is
complete for PeMS L1, PeMS L2 and TAMU load; large remaining artifacts stay on
the compute host until file-level transfer succeeds. Fingerprints bind the
training indices, training signal, graph policy and source cache. The PeMS L2
artifact contains 4,032 training samples and has fingerprint
`131c673145b64b0107ce472b4bffbb183e69642f295248860a9b6be1bffe9f56`.
Training-only Stage 1 selection is complete locally for PeMS L0 and queued for
PeMS L1/L2. European graph artifacts are generated in a separate continental
root and cannot reuse full-window L2-L5.

The merge step for large spectral jobs is deterministic: rows are keyed by
scale, layer subset and omega; the largest computed eigenspace is retained;
mixed spectral contracts and conflicting equal-mode duplicates are rejected;
and the standard Stage 1 certification is rerun after merging. Applying this
rule to the currently available WebTRIS L2 shards correctly fails closed because
the best resolved rho, 0.909216, is below the remaining unresolved upper bound,
0.918213.

## Main-text order

1. Introduction: sensing scarcity and local redundancy can coexist.
2. A two-stage test: structural compressibility followed by future-block
   reconstruction.
3. Low-dimensional structure across systems and scales.
4. Graph structure guides placement and reconstruction.
5. Transfer and failure resilience delimit deployability.
6. Constrained network design and scenario-based cost/carbon implications.
7. Discussion: limits, synthetic-grid scope, local extremes and reserves.

The main Methods should contain only the data panels and splits, five graph
layers, supra-Laplacian and projector energy, train-only Stage 2 graph, QR
selection, graph-temporal decoder, metrics and uncertainty. Preprocessing,
screened MI, solver details, complete layer sweeps, architecture, seed results,
node tails, transfer, resilience and scenario assumptions belong in the
Supplementary Information.

## Main figures

The current three synthesis plots are numerical screening views rather than
submission figures. Figure 1 is a long category bar chart without physical
context; Figure 2 repeats three bar summaries; Figure 3 clips the colour scale
at zero while annotating very large negative Linear/BLUE values. They are useful
for checking values but should not be retained as the final visual narrative.
Final figures are generated only after the Parseval-v2 and train-only Stage 2
refresh, from versioned source tables.

**Figure 1 | One question, two stages, two continental replications.** Show the
dense-to-retained sensing concept, the Stage 1 to Stage 2 link, US and Europe
locator maps, synthetic power-grid insets labelled as benchmarks, and an N-T
data-footprint plot.

**Figure 2 | Multilayer structure and compressibility.** Use parallel US and
Europe dot matrices for L1-L5 membership and marginal gain, corrected rho versus
N with k-star labels, paired L5 gains and screened/full-MI validation. Encode
system class by colour and continent by shape.

**Figure 3 | Placement and reconstruction in physical space.** Use one traffic,
one air and one power example per continent. Plot all sites lightly, retained
sites strongly, representative true/reconstructed traces and a common retained
fraction versus pooled-R2 panel. Put the complete 18-map atlas in Extended Data.

**Figure 4 | What the Stage 1 graph contributes.** Show paired gains over
true-none and spectral-only controls, comparison with Linear/BLUE, node-wise R2
CDFs, L5 ablation and explicit markers where scalable spectral embeddings are
absent.

**Figure 5 | Transfer, failure and deployment envelope.** Show leave-one-domain-
out transfer, random and targeted failure curves, adaptive reselection, cost and
carbon intervals per 1,000 planned sites, and the constrained design rule. Do
not use the legacy May 2026 transfer files.

Main Table 1 should summarize the six systems, with L0-L2 ranges for N, T,
corrected rho and pooled R2. The 18-row Stage 1, Stage 2 and all-method tables
should move to Extended Data and Supplementary tables.

## Transfer and resilience experiments

Separate two transfer questions. Selection-rule transfer learns an invariant
retention score from source domains using topology, graph leverage, local
variability, temporal stability and missingness, then ranks sites in a held-out
PeMS district or WebTRIS motorway group without target outcomes. Decoder transfer
pretrains on source domains and evaluates zero-shot and 1%, 5% and 10% target
fine-tuning. Both use leave-one-domain-out folds, five seeds, fixed 10%, 20% and
30% retained fractions, and compare native train-only QR, physical spacing,
degree and random selection. A transfer claim requires improvement in every
held-out fold, not only on average.

For resilience, start from a train-only selected set and remove 0%, 5%, 10%, 20%
and 30% of retained sensors under independent random failure, highest-leverage
failure, highest-degree failure, a contiguous geographic outage and persistent
communication dropout. Compare frozen reconstruction with adaptive constrained
QR on surviving candidates. Report pooled R2, physical RMSE, worst-decile node
error, area under the resilience curve and the failure rate at which a
prespecified service threshold is crossed.

## Economic and carbon scenarios

Economic value must be conditioned on operational accuracy, not spectral rho
alone. For M planned sites, let q be the smallest retained fraction satisfying
the validation threshold plus a mandatory reserve. The avoidable count is at
most M(1-q), after excluding legally required, safety-critical, equity and
boundary sites.

$$
\Delta C=M(1-q)(C_{capex}+a_n C_{opex})-C_{model},
$$

where a_n is the annuity factor. Carbon uses the same structure with embodied
equipment, installation, communications, computing and maintenance travel. Use
supplier environmental declarations or an explicit life-cycle inventory; do
not assign one universal kg-CO2 value to a loop, PM monitor or PMU.

Report low/central/high intervals per 1,000 planned sites. The FHWA Traffic
Detector Handbook reports a source-year annualized cost of US$746 per lane for
inductive-loop detection in its six-lane comparison. A 2003 US EPA Inspector
General report gives PM2.5 monitor capital costs of US$11,000-85,000 and annual
operation costs of US$8,000-53,000, depending on instrument type. These are
sensitivity anchors, must be inflation-adjusted transparently and are not current
procurement quotations.

For existing networks, interpret compressibility as maintenance prioritization
and virtual backup rather than automatic removal. For new networks, combine
mandatory anchors, equity and coverage constraints, graph-selected sites and a
failure reserve. Reinvest savings in underserved areas, mobile campaigns,
calibration and resilience.

## Design rule for a new city

1. Operate a dense pilot or temporary/mobile campaign for 6-12 months.
2. Construct physical and train-only statistical layers with explicit quality
   thresholds.
3. Estimate projector bandwidth at several tolerances and test seasonal/event
   stability.
4. Run constrained QR while forcing regulatory, safety, equity, boundary and
   high-risk sites into the set.
5. Choose retained fraction from a validation service curve, not directly from
   rho.
6. Test random and targeted failures and add reserve until the service threshold
   is met.
7. Re-estimate after drift, land-use change or network expansion.

## Verified literature additions

1. De Domenico, M., Nicosia, V., Arenas, A. & Latora, V. Structural reducibility
   of multilayer networks. *Nature Communications* **6**, 6864 (2015).
   https://doi.org/10.1038/ncomms7864
2. Gao, J., Barzel, B. & Barabasi, A.-L. Universal resilience patterns in complex
   networks. *Nature* **530**, 307-312 (2016).
   https://doi.org/10.1038/nature16948
3. Zhang, Z., Ghavasieh, A., Zhang, J. & De Domenico, M. Coarse-graining network
   flow through statistical physics and machine learning. *Nature Communications*
   **16**, 1605 (2025). https://doi.org/10.1038/s41467-025-56034-2
4. Zhai, Z.-M., Stern, B. D. & Lai, Y.-C. Bridging known and unknown dynamics by
   transformer-based machine-learning inference from sparse observations.
   *Nature Communications* **16**, 8053 (2025).
   https://doi.org/10.1038/s41467-025-63019-8
5. Bashan, N. F., Li, W. & Wang, Q. R. Dynamics of PM2.5 and network activity
   during extreme pollution events. *npj Climate and Atmospheric Science* **7**,
   171 (2024). https://doi.org/10.1038/s41612-024-00716-z
6. Ren, Y. et al. Predicting commuter flows in spatial networks using a radiation
   model based on temporal ranges. *Nature Communications* **5**, 5347 (2014).
   https://doi.org/10.1038/ncomms6347
7. Williams, E. Environmental effects of information and communications
   technologies. *Nature* **479**, 354-358 (2011).
   https://doi.org/10.1038/nature10682
8. Schmitz, S. & von Schneidemesser, E. Harness low-cost sensors for the targeted
   assessment of policy. *npj Climate and Atmospheric Science* **8**, 360 (2025).
   https://doi.org/10.1038/s41612-025-01200-y
9. Zhang, F. et al. Flexible, super-resolution skin with in-sensor
   hyperdimensional computing for real-time pressure field perception.
   *Science Advances* **12** (2026).
   https://doi.org/10.1126/sciadv.aee4065

These references support the framing; they do not validate this paper's
numerical claims.

## Final release gates

- Every Stage 1 headline row uses `parseval_full_lifted_projector_v2` and has
  `resolved@0.05=True`.
- Every interval-sliced Stage 1 row is merged fail-closed: each retained slice
  has `relative_residual_max <= 1e-7`, matching spectral/matrix identities,
  contiguous non-overlapping coverage and a complete eigenspace-block boundary.
- Provisional arithmetic energy sums are execution diagnostics only and cannot
  populate a manuscript table, figure or claim.
- Stage 2 L2-L5 layers, subset choice and sensor selection are train-only.
- EPA and EEA use the matched annual split.
- Compared methods share selected sensors, test period and inverse transform.
- Every plotted value resolves to a source CSV and seed-level result.
- Transfer and resilience use current full-scale data and current selection.
- Economic and carbon intervals have auditable source-year assumptions.

# Round 6 Pre-Execution Tier-L Code Audit

## 1. Executive Summary & Verdict

**AUDIT_VERDICT: PASS_NO_P0**

| Audit item | Result |
|---|---|
| Base commit | `6b938431` |
| Audited HEAD | `d6c580d36bdae616f7b4fac03597823a79cb50b9` |
| Changed files | 11/11 expected files |
| Diff size | 2,808 insertions, 115 deletions |
| P0 blocking issues | **0** |
| P1 high-priority issues | **7** |
| P2 observations | **4** |
| Selected synthetic pytest checks | **36 passed, 6 deselected** |
| Hardcoded credentials introduced | None found |
| Immutable historical artifacts modified | None |
| Real-data experiments launched | None |
| Remote operations | None |

**Decision:** The prescribed Round 6 development diagnostics and synthetic remote engineering qualification can proceed, subject to the existing execution authorization. The combined eight-family L0–L2 scientific scale-out should remain on hold.

The most consequential finding is a **reproduced dense-versus-sparse parity failure on discrete count signals**. I also reproduced a CSR covariance integration failure, an incorrect first-hit classification when combining zero-inclusive outcomes with positive grids, and a transfer fold accepting overlapping evaluation labels.

These issues affect the subsequent scientific scale-out. None prevents the currently prescribed development-only diagnostics or synthetic engineering benchmark from executing with their appropriate configurations.

The Round 5 staged-release distinction is supported by `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md:12-22,29-34`.

---

## 2. P0 Blocking Issues

**None identified.**

I found no demonstrated locked-window access in the prescribed materializations, no new hardcoded credentials, no historical artifact modifications, and no unavoidable remote memory-exhaustion condition on the stated servers.

The identified P1 issues must be resolved or explicitly accounted for before using the affected paths for scientific confirmation.

---

## 3. P1 High-Priority Issues

### P1-01 — The canonical budget grid is implemented but remains disconnected from the execution paths

**Evidence**

- `sensingcompress/v2/scaling_protocol.py:23-54`
- `sensingcompress/v2/placement.py:247-258`
- `sensingcompress/v2/phase2c_controls.py:826-840,1034-1039,1129-1131`
- `scripts/v2/run_phase2c_prescale_diagnostics.py:82-92`
- `scripts/v2/benchmark_phase2c_d4_and_l2.py:309-314,418-420`
- `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md:16`

The standalone `canonical_budget_grid` implementation is mathematically correct. Its production callers still calculate budgets using the nominal site population and ceiling rounding.

| Path | Current calculation |
|---|---|
| Canonical scaling protocol | `floor(frac × N_candidates)` plus absolute anchors |
| Existing covariance CV | `ceil(frac × N_total)` |
| New standardized CV | `ceil(frac × N_total)` |
| Mechanistic and Q3 runner | `ceil(frac × N_total)` |
| D4 diagnostic | `ceil(0.20 × N_total)` |
| Production L2 benchmark | `ceil(frac × N_total)`, clipped to capacity |

A repository-wide caller search found no production invocation of `canonical_budget_grid`.

Consequently, the original denominator discrepancy and percentage-grid floor effect remain possible if the diagnostic outputs are subsequently treated as canonical scaling observations.

**Required resolution:** Preserve historical-budget diagnostics where direct Round 5 comparability is intended. Wire the canonical grid into the scientific scaling execution path and explicitly identify the budget convention in its outputs.

### P1-02 — Zero-inclusive first-hit extraction can silently shift the observed sensor count

**Evidence**

- `sensingcompress/v2/scaling_protocol.py:45-52,67-81,97-98,111-121,329-344`
- `tests/test_v2_phase2c_scaling_and_exposure.py:146-160`

The extractor explicitly supports a zero-sensor climatology observation. The canonical scaling grid stores zero separately from its positive budgets.

The extractor returns an index relative to its supplied grid. The evaluator subsequently interprets that index relative to the positive-only grid.

**Independent synthetic reproduction**

| Quantity | Result |
|---|---:|
| Extraction grid | `[0, 5, 10, 20, 30, 40, 50, 70]` |
| Actual first passing budget | 5 |
| Returned `hit_index` | 1 |
| Evaluator's positive-grid interpretation | **10** |

A successful zero-sensor observation can similarly become a positive-budget hit. A first hit at the final positive budget can instead produce an invalid index.

The existing unit tests verify each interface separately and miss their composition.

**Required resolution:** Represent climatology independently throughout scaling, and derive or validate the positive-grid event index from the actual first-hit budget before fitting.

### P1-03 — Transfer isolation and the historical exposure ledger are not enforced together

**Evidence**

- `sensingcompress/v2/scaling_protocol.py:310-326,388-415`
- `sensingcompress/v2/exposure_ledger.py:111-156`
- `tests/test_v2_phase2c_scaling_and_exposure.py:51-88,281-305,331-345`
- `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_Round5_Review.md:97-100`

The designated `l0l1_to_l2` split correctly rejects training observations explicitly tagged `is_l2_derived_thinning=True`.

However:

- Missing thinning metadata defaults to `False`.
- LOPO, leave-provider-out and leave-domain-out partition exclusively by their respective labels.
- The evaluator never invokes the physical-gauge crosswalk or checks evaluation-label overlap.
- The exposure ledger remains independent of model fitting.

I supplied two synthetic records with different providers but the same parent, alias component and evaluation label. Both were explicitly marked L2-derived.

The evaluator accepted the following leave-provider-out folds.

```text
held_out=0  train_indices=[1]  test_indices=[0]
held_out=1  train_indices=[0]  test_indices=[1]
```

This establishes an executable isolation gap. It does not establish that real confirmation labels have already been reused.

**Required resolution:** Apply the existing physical-component and evaluation-label checks to assembled transfer folds. Require explicit thinning provenance for the scientific extrapolation panel and keep L2-derived observations in the designated evaluation partition.

### P1-04 — Dense-versus-sparse parity fails on supported discrete count data

**Evidence**

- `sensingcompress/v2/representation.py:20-26,60-72,121-134,142-178,204-221,224-242`
- `scripts/v2/benchmark_phase2c_d4_and_l2.py:375-409,430-466`
- `tests/test_v2_phase2c_sparse_production.py:13-37,75-85`
- `scripts/v2/materialize_phase2a_canaries.py:87-100,145-166`

**This is the strongest newly reproduced numerical finding.**

The sparse implementation computes correlations using blocked matrix products, while the dense reference computes the entire correlation matrix. Neighbor membership is subsequently determined using `np.argpartition`.

With continuous, non-tied signals, this works to machine precision. Discrete observations can produce mathematically tied or nearly tied correlations at the neighbor-selection boundary.

The project explicitly supports vehicle-count observations, making this a relevant input class.

I tested an independent synthetic panel using 100 sites, 120 training observations, 32 validation observations, Poisson counts, seed 123, and the default sparse block size. All 100 sites satisfied the support criterion.

| Layer | Maximum absolute Laplacian difference |
|---|---:|
| Physical | 0 |
| Pearson | `3.61e-16` |
| Nonlinear MI | 0 |
| Lagged | `1.36e-15` |
| Stability | **`2.354408e-2`** |

The discrepancy propagated into placement and validation.

| Output | Dense-versus-sparse result |
|---|---|
| `P2_phys` order | Exact |
| `P2_std` order | **Different at zero-based positions 64 and 65** |
| `P2_phys` maximum RMSE difference | `3.3360e-7` |
| `P2_std` maximum RMSE difference | `3.1064e-7` |

I traced the stability discrepancy to a concrete neighbor-selection boundary. For chronological block zero, site 99, competing neighbors 62 and 95 received the following correlations.

```text
Dense   [0.25819888974716110, 0.25819888974716120]
Sparse  [0.25819888974716120, 0.25819888974716115]
```

The numerical perturbation is approximately one floating-point unit. The resulting top-eight membership changes discretely.

A separate synthetic count panel containing repeated signals also produced a lagged-layer difference of `0.03564285`.

**Required resolution:** Establish a shared deterministic rule for tied and numerically indistinguishable neighbor scores in the dense and sparse constructions. Extend parity tests to discrete count observations and verify downstream orders and service scores.

The previously reported continuous synthetic parity remains valid within its tested input class.

### P1-05 — The production covariance interface cannot consume the new CSR representation

**Evidence**

- `sensingcompress/v2/representation.py:505-517`
- `sensingcompress/v2/placement.py:54-73`
- `sensingcompress/v2/phase2c_controls.py:1003-1009,1030-1033`
- `sensingcompress/v2/phase2a.py:85-98`
- `scripts/v2/benchmark_phase2c_d4_and_l2.py:286-293,317-350,397-406`
- `tests/test_v2_phase2c_sparse_production.py:75-85`

The sparse representation returns a CSR `L`. The production covariance implementation builds its regularized prior using:

```python
prior = graph + beta * np.eye(len(graph))
```

SciPy sparse matrices reject `len(graph)`.

I fitted an actual synthetic `fit_representation(..., sparse_graph_layers=True)` object and supplied its `L` to `placement.fit_covariance` with the benchmark's fixed `precision_raw` parameters.

**Reproduced result**

```text
TypeError: sparse array length is ambiguous; use getnnz() or shape[0]
```

Every graph-based fusion reaches this operation. Pure Ledoit–Wolf returns earlier and therefore avoids the exception.

The benchmark succeeds because it implements a private `_sparse_fusion` routine. The normal Phase 2C mechanism remains on the dense representation path.

There is also a qualification-coverage gap. `_production` constructs an equal-weight graph, resolves `K_std`, fits one covariance, computes one physical order and replays one service score. It omits adaptive weight-selection fitting, the complete representation controls and Q3 threshold decisions.

The Round 5 qualification requirement explicitly includes decision parity through Q3, as recorded in `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md:22`.

**Required resolution:** Use a shared CSR-compatible covariance implementation in the scientific caller and benchmark. Exercise the complete representation-to-placement interface and include Q3 decision parity in the qualification evidence.

### P1-06 — Q3 residuals can be matched to different achieved budgets

**Evidence**

- `sensingcompress/v2/phase2c_controls.py:254-271,275-311,375-399,430-435,472-492`
- `tests/test_v2_phase2c_controls.py:363-378`
- `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_release_probes.py:129-136,157-164`
- `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_Round5_Review.md:93`

The new envelope policies combine residual vectors by their array positions.

The Round 5 release probe explicitly requires every calibration origin's achieved budget grid to equal the final grid before making these comparisons.

The production implementation does not perform that check.

For example, the following grids are reachable when historical support is smaller than current support.

```text
Requested budgets            [1, 3, 7]
Historical achieved budgets  [1, 3, 3]
Final achieved budgets       [1, 3, 7]
```

The third historical residual represents three sensors but contributes to the seven-sensor envelope.

`_distinct` prevents repeated current budgets from being scored twice. It does not align historical residuals across origins.

The latest-three, all-six and delete-one arithmetic is correct when the grids match.

**Required resolution:** For the present comparison, reject mismatched achieved grids or explicitly align residuals by achieved count before computing envelopes. Preserve the original origin identifiers during alignment.

### P1-07 — Full-size L2 qualification can be skipped successfully on machines with ample RAM

**Evidence**

- `scripts/v2/benchmark_phase2c_d4_and_l2.py:548-570,586-590,609-614`
- `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/03_stream_c_report.md:5-18,30`

The sparse production workspace estimator is:

\[
M_{\mathrm{estimate}}
=
8\max(5N^2+NT,\;5NT).
\]

At the requested dimensions:

\[
T=35{,}136,\qquad N=10{,}458,
\]

the estimate is **13.6887 GiB**.

The default `--max-ram-gb` is **12 GiB**.

Therefore, the full-size case is classified as `skipped` before worker execution, including on gpu2 or an HPC node with hundreds of gigabytes available.

The CLI raises a failing exit only for rows marked `failed`. A report containing entirely skipped rows can exit successfully.

**Required resolution:** Supply a suitable explicit RAM allowance for the remote qualification and require the target row to report `status="ok"`, complete stage coverage and `restart_exact_match=True` before accepting it.

An unsupported or skipped target configuration must remain unqualified.

---

## 4. P2 Minor / Polish Observations

### P2-01 — Unobserved hazard steps receive an influential implicit prior

**Evidence:** `sensingcompress/v2/scaling_protocol.py:207-231` and `tests/test_v2_phase2c_scaling_and_exposure.py:181-190`.

When a held-out grid contains more steps than every training grid, Path A pads the missing intercepts with zeros.

With a zero covariate contribution, each unseen step acquires a conditional hazard of 0.5.

I fitted four identical, entirely right-censored training observations at `N=100`.

| Prediction grid | Predicted achievability |
|---|---:|
| `N=100`, seven positive budgets | 38.08% |
| `N=221`, ten positive budgets | **92.26%** |

The ridge optimization and probability normalization are correct. The extrapolated tail is dominated by the implicit prior.

Record the number of unseen hazard steps and examine this sensitivity when interpreting small-fold extrapolation.

### P2-02 — The diagnostic runner omits the direct recency-equivalence evidence

**Evidence**

- `sensingcompress/v2/phase2c_controls.py:541-559,1082-1090`
- `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_release_probes.py:202-211`

The runner retains aggregate budget-sufficiency statistics. It discards the per-query bounds, effective-budget comparisons and median-layout equivalence comparisons required to reproduce the original recency diagnosis.

Identical aggregate false-feasible and false-abstention counts do not establish identical decisions.

Retaining compact equality counts would resolve this without increasing output size materially.

### P2-03 — Alternate split roots rely on upstream provenance

**Evidence**

- `scripts/v2/run_phase2c_prescale_diagnostics.py:32-39,47-51,64-77,101-108`
- `scripts/v2/run_phase2c_l0_controls.py:38-61`
- `scripts/v2/materialize_phase2c_controls.py:363-390`
- `scripts/v2/materialize_phase2b_canaries.py:35-39,60-72`

The prescribed Phase 2C materializer enforces the development calendars. The runner's alternate-root selection checks for the presence of `train.npz` and trusts the supplied split directory.

The USGS Phase 2B and Phase 2C materializations share the same panel identifier, despite the later deterministic duplicate-resolution revision.

Use the existing Phase 2C split manifests and declared window metadata when choosing alternate roots. The default materializations have the correct development boundaries.

### P2-04 — Stage telemetry records cumulative peaks and boundary samples

**Evidence**

- `scripts/v2/benchmark_phase2c_d4_and_l2.py:192-223,470-490,493-521`
- `sensingcompress/v2/receipts.py:27-34,100-122`

The progress record contains current RSS at stage boundaries and the cumulative process high-water mark.

It cannot independently establish the maximum transient allocation of a later stage when an earlier stage has already established a higher peak.

The current field names correctly describe these semantics. Interpret them accordingly when comparing stage costs.

---

## 5. Remote L2 Memory & Linux Portability Assessment

### 5.1 Explicit memory calculation

For \(T=35{,}136\) and \(N=10{,}458\):

| Allocation | Size |
|---|---:|
| One float64 \(T\times N\) panel | 2.738 GiB |
| One Boolean \(T\times N\) mask | 0.342 GiB |
| One float64 \(N\times N\) matrix | 0.815 GiB |
| One uint8 \(T\times N\) histogram table | 0.342 GiB |
| One float64 \(512\times N\) correlation block | 0.040 GiB |
| One float64 \(T\times512\) normalization block | 0.134 GiB |
| Ten dense graph matrices | 8.149 GiB |

The sparse graph construction successfully removes the original ten-matrix graph storage requirement.

### 5.2 Estimated working memory by stage

The following estimates describe the synthetic sparse `production-l2` worker's principal arrays. They exclude Python, BLAS, allocator fragmentation and operating-system overhead.

| Stage | Estimated principal arrays | Evidence |
|---|---:|---|
| Training, filling and observed-scale calculation | **11.64 GiB** | `phase2a.py:34-50`, `data_loading.py:112-135` |
| Standardization | 11.29 GiB | `representation.py:13-17`, `benchmark_phase2c_d4_and_l2.py:321-325` |
| Sparse Pearson and lag construction | Approximately 5.9–6.4 GiB | `representation.py:142-178,192-242` |
| Histogram MI | Approximately 3.1 GiB plus sparse structures and bounded workspace | `representation.py:75-95,192-201` |
| Dense spectral fallback | Approximately 4.4 GiB plus solver workspace | `representation.py:386-407` |
| Ledoit–Wolf covariance | Approximately 4.37 GiB | `placement.py:19-31` |
| Precision fusion | Approximately 4.1 GiB plus sparse prior and library workspace | `placement.py:41-46`, `benchmark_phase2c_d4_and_l2.py:286-293` |
| Schur placement and compaction | Approximately 3.0–3.3 GiB | `placement.py:449-468,491-516` |
| Cold restart | Separate scoring process | `benchmark_phase2c_d4_and_l2.py:354-372,501-521` |

The stages execute sequentially. Their individual estimates should not be summed.

**The principal avoidable memory spike occurs during training-window preparation.**

At `sensingcompress/v2/data_loading.py:112-115`:

```python
diff = np.where(valid, Y - mean, 0.)
```

During this operation, the raw panel, filled panel, subtraction temporary and output can coexist alongside training masks.

The corresponding allocation is approximately:

\[
4(2.73773)+2(0.34222)=11.63536\ \text{GiB}.
\]

`representation.py:17` similarly creates a subtraction temporary while producing the standardized array.

A bounded column-block calculation for observed variance and standardization would reduce these peaks without changing the estimator.

### 5.3 Remote capacity judgment

| Environment | Assessment |
|---|---|
| Local 12 GiB allowance | Insufficient under the current preflight estimator |
| gpu2, 500 GB RAM | Adequate for one synthetic sparse production worker |
| HPC, 256 GB RAM | Adequate for one synthetic sparse production worker |
| HPC, 512 GB RAM | Adequate for one synthetic sparse production worker |

**P0 memory-exhaustion hazard:** None identified for an adequately allocated single sparse worker.

**P1 intrinsic memory-exhaustion hazard:** None demonstrated on the stated server capacities.

**P1 qualification hazard:** Present. The default allowance skips the target configuration, and the reduced benchmark does not establish the complete production fitter's resource requirements.

For the synthetic full-size qualification, an explicit **32 GiB worker allocation** with a matching benchmark allowance is a reasonable initial engineering configuration. This recommendation is based on allocation analysis. Actual full-horizon peak RSS remains unmeasured.

The dense parity mode deserves separate treatment. `scripts/v2/benchmark_phase2c_d4_and_l2.py:415-437` retains the full training panel, fitted arrays, inner training arrays and holdout while constructing both dense and sparse graphs. These retained panels alone account for approximately **13.35 GiB** at full dimensions, before dense graph intermediates.

Keep dense parity qualification at moderate sizes as originally specified.

### 5.4 Adaptive eigensolver

**Correct.**

`representation.py:380-440` implements the following behavior:

- Deterministic ARPACK initialization.
- Energy normalization against the entire training signal.
- Adaptive bandwidth expansion.
- Dense decomposition when the requested sparse basis becomes inefficient.
- Explicit reporting of a binding `k_max`.
- No silent acceptance of an insufficient capped basis.

For `N=10,458`, a high-rank signal can follow the sequence `512 → 768 → dense decomposition`.

For an EPA-like `N=1,160`, the default initial request already exceeds the sparse-efficiency criterion and selects the full decomposition. A bandwidth of 921 is therefore representable.

The synthetic adaptive-growth test passed, including the deliberately binding cap at 18 modes.

Evidence: `tests/test_v2_phase2c_sparse_production.py:56-72`.

### 5.5 Worker termination and Linux portability

**The implementation is suitable for Linux execution by static inspection.**

- Repository-relative root resolution is used in `scripts/v2/run_phase2c_prescale_diagnostics.py:15-22` and `scripts/v2/benchmark_phase2c_d4_and_l2.py:21-27`.
- The worker is a module-level callable, with explicit `spawn` and guarded entry at `scripts/v2/benchmark_phase2c_d4_and_l2.py:470-484,507-510,617-618`.
- Linux memory detection accounts for `/proc`, cgroup v1 and cgroup v2 at `scripts/v2/benchmark_phase2c_d4_and_l2.py:141-189`.
- Progress JSON uses a temporary file followed by replacement before and after each stage at `scripts/v2/benchmark_phase2c_d4_and_l2.py:198-223`.
- The surviving parent records the actual exit code or POSIX signal at `scripts/v2/benchmark_phase2c_d4_and_l2.py:510-521`.

`faulthandler.enable()` is present at line 471. Its traceback output goes to stderr. It cannot produce a traceback for an uncatchable `SIGKILL` or guarantee a final worker-side flush following kernel termination. The last atomically replaced progress record and surviving parent's exit-code handling provide the relevant crash evidence.

The abrupt-exit regression is correctly designed at `tests/test_v2_phase2c_sparse_production.py:131-143`. I inspected it without executing its filesystem-writing subprocess test.

---

## 6. Verification Checks Run

### 6.1 Mathematical and mechanistic checks

| Component | Assessment | Evidence |
|---|---|---|
| Canonical grid | Correct standalone implementation, deterministic decimal rounding and deduplication | `scaling_protocol.py:23-54` |
| Nonmonotone first-hit and sustained-hit extraction | Correct on a consistent input grid | `scaling_protocol.py:67-82` |
| Path A likelihood | Correct risk sets and normalized survival distribution | `scaling_protocol.py:203-232` |
| Path B censoring | Correct left, interval and right censoring with stable tail subtraction | `scaling_protocol.py:235-296` |
| Fold-local standardization | Correct | `scaling_protocol.py:142-172,403-415` |
| Three null comparators | All fit inside outer training partitions | `scaling_protocol.py:299-307,403-410` |
| Unknown group effects | Pooled to zero | `scaling_protocol.py:153-164` |
| Historical exposure statuses | All six requested rulings present | `exposure_ledger.py:12-33` |
| Physical alias propagation | Transitive strictest-embargo propagation is correct | `exposure_ledger.py:60-130` |
| Quantity harmonization | TAMU and SimBench/FeederBW guards are correct | `exposure_ledger.py:36-57` |
| Future-row invariance | Genuine value, timestamp, ID and coverage perturbations | `exposure_ledger.py:159-247` |
| Standardized CV | Fold-local scaling, equal-site scoring, correct nonnegative floor | `placement.py:179-244`, `phase2c_controls.py:826-843` |
| Legacy raw CV | Existing physical-unit calculation preserved | `placement.py:191-217` |
| Q3 recency and deletion | Correct valid-origin indexing on aligned grids | `phase2c_controls.py:254-272,472-493` |
| Common-success paired excess | Correct intersection by layout and epsilon | `phase2c_controls.py:496-513` |
| Directed factorial | Independent placement/decoder crossing at fixed nonzero fusion | `phase2c_controls.py:710-770` |
| Physical-only bandwidth | Genuine single-layer calculation | `phase2c_controls.py:630-634,1003-1009` |
| Rewiring diagnostics | Acceptance, turnover and strength shift computed directly | `phase2c_controls.py:567-627` |
| Variance falsification | Supported-scale permutation with fixed covariance and validation population | `phase2c_controls.py:55-110` |
| D4 legacy variants | Original five- and six-variant tuples preserved | `transformer_d4.py:14-21,286-289` |
| D4 signed head | Correct centered unit-sum formulation | `transformer_d4.py:114-132` |
| Matched random support | Exact per-row cardinality and fallback preservation | `transformer_d4.py:46-68,134-142` |
| FeederBW alignment | Shared grouped sentinel split, common support and retained-site layout | `run_phase2c_prescale_diagnostics.py:56-120` |
| Sparse graph storage | Five CSR graphs, bounded correlation and MI workspace | `representation.py:142-262` |

### 6.2 Independent synthetic results

| Check | Result |
|---|---|
| Selected pytest suite | **36 passed, 0 failed, 6 deselected**, 19.91 s, exit 0 |
| Continuous synthetic parity, `N=80`, `T=240` | Zero discrepancies |
| Maximum continuous Laplacian difference | `4.58e-16` |
| Maximum continuous covariance difference | `4.61e-15` |
| Maximum continuous retention difference | `1.67e-15` |
| Continuous `P2_phys` and `P2_std` placement | Both exact |
| Discrete synthetic parity | **Failed**, as detailed in P1-04 |
| CSR production covariance | **TypeError reproduced**, as detailed in P1-05 |
| Zero-inclusive first-hit integration | **Incorrect count reproduced**, as detailed in P1-02 |
| Physical alias transfer isolation | **Overlapping fold accepted**, as detailed in P1-03 |
| DataFrame future perturbation | Clean builder passed, deliberately leaky builder caught |
| Signed-head maximum row-sum error | `1.19e-7` |
| Signed and masked head outputs and gradients | All finite |
| Sentinel-input and future-input gradients | Exactly zero in the independent probe |

The independent D4 mask probe produced the following identical support diagnostics.

| Variant | Constrained sentinel fraction | Mean accessible sites | Fallback count |
|---|---:|---:|---:|
| Topology constrained | 2/3 | 2.0 | 1 |
| Matched random mask | 2/3 | 2.0 | 1 |

### 6.3 Sealed-window and hygiene findings

The ledger matches all requested designations at `sensingcompress/v2/exposure_ledger.py:12-27`.

| Window | Recorded status |
|---|---|
| FeederBW Nov 2024–Mar 2025 | `DEV_ONLY` |
| EPA F3 2022 | `DEV_EXPOSED` |
| EPA 2023–2024 | `SEALED_ELIGIBLE` |
| USGS HUC-05 2023–2024 | `SEALED_ELIGIBLE` |
| LamaH-CE 2016–2017 | `CONDITIONAL_SEALED` |
| NOAA GHCNh E1 | `STRICT_BLIND_SEALED` |

The Phase 2C materializer restricts USGS validation through December 2022, LamaH validation through December 2015 and FeederBW validation through October 2024. See `scripts/v2/materialize_phase2b_canaries.py:35-39` and `scripts/v2/materialize_phase2c_controls.py:363-370`.

The new diagnostic script reads materialized training and validation partitions through `scripts/v2/run_phase2c_prescale_diagnostics.py:47-51,64,101-112`. I found no direct locked-window reader in the changed scripts.

The added-line credential scans and source inspection found **zero hardcoded credentials, authentication tokens or private keys** in the audited diff.

The historical-path diff returned no changed files under batches 001–005.

The working tree already contained a modification to `workflow/loop_active.json`. It is outside the audited commit range and was left untouched.

### 6.4 Exact read-only verification commands

The commands below were executed from the requested repository root. Python bytecode generation and pytest's cache provider were disabled. Filesystem-writing integration tests were deliberately excluded.

<details>
<summary>Git scope, source inspection, protocol comparison and hygiene commands</summary>

```powershell
git rev-parse HEAD; git diff --stat 6b938431..HEAD; git --no-optional-locks status --short --untracked-files=no; rg --files -g AGENTS.md -g '*tier*w*' -g '*Tier*W*'

Get-ChildItem -Name; Get-ChildItem -Name workflow\03_diagnosis; rg --files -g '*.md' -g '*.json' workflow | rg 'batch_00[56]|phase2c|tier_w' | Select-Object -First 120; git diff --unified=0 6b938431..HEAD | rg -i '^\+[^+].*(password|credential|access.key|auth.token|secret|bearer |api.key|private.key|ssh-|https?://|[a-z]:[\\/])'

git grep -n "^" HEAD -- scripts/v2/benchmark_phase2c_d4_and_l2.py scripts/v2/run_phase2c_prescale_diagnostics.py sensingcompress/v2/exposure_ledger.py sensingcompress/v2/phase2c_controls.py sensingcompress/v2/placement.py sensingcompress/v2/representation.py sensingcompress/v2/scaling_protocol.py sensingcompress/v2/transformer_d4.py tests/test_v2_phase2c_*py

rg -n "^" workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/03_web_diagnosis.md workflow/03_diagnosis/batch_006_phase2c_prescale_hardening -g '0[1-3]*.md' -g '03_web_diagnosis.md'

git grep -n "^" HEAD -- scripts/v2/run_phase2c_l0_controls.py scripts/v2/materialize_phase2c_controls.py sensingcompress/v2/phase2a.py sensingcompress/v2/data_loading.py sensingcompress/v2/receipts.py sensingcompress/v2/decoders.py workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_Round5_Review.md

Get-Content pyproject.toml; git ls-files "*conftest.py"; Get-Command python; Test-Path .venv\Scripts\python.exe; git diff 6b938431..HEAD -- sensingcompress/v2/placement.py sensingcompress/v2/transformer_d4.py; rg -n 'CALENDARS|2015|2022|2025|train.end|test.locked|SPLITS|WINDOW|val.end|W_phys_directed' scripts/v2/materialize_phase2b_canaries.py scripts/v2/materialize_phase2c_controls.py sensingcompress/v2/data_loading.py

python -B -c "from importlib.util import find_spec as f; print([k for k in 'numpy scipy pandas networkx pytest torch threadpoolctl pyarrow'.split() if not f(k)])"; .\.venv\Scripts\python.exe -B -c "from importlib.util import find_spec as f; print([k for k in 'numpy scipy pandas networkx pytest torch threadpoolctl pyarrow'.split() if not f(k)])"; rg -n '^' scripts/v2/materialize_phase2b_canaries.py | Select-Object -First 74; git grep -n -E 'sparse_graph_layers|sparse_basis_and_bandwidth|canonical_budget_grid|is_l2_derived_thinning|validate_panel_harmonization|check_transfer_split_leakage|evaluate_scaling_protocol' HEAD -- scripts/v2 sensingcompress/v2

rg -n '^' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_release_probes.py | Select-Object -Skip 121 -First 103; git diff --unified=0 6b938431..HEAD | rg '^\+.*([a-zA-Z0-9_/-]{36,}|(?i:passwd|token|authorization|login|keyfile|auth[_-]|ghp_|sk-|AKIA))'; git diff --name-only 6b938431..HEAD -- 'workflow/03_diagnosis/batch_00[1-5]*'; rg -n 'shared|phase|[Aa]uthori|[Pp]roduct|Q3|[Ss]hadow|^#' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md

rg -n '^' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md | Select-Object -First 26; rg -n 'W_phys|sym|weighted|_routing\(|_distance|np.exp\(' scripts/v2/materialize_phase2b_canaries.py scripts/v2/materialize_dev_splits.py; rg -n '(USGS|FEEDER|LAMAH|default=|label =|modes)' scripts/v2/materialize_phase2c_controls.py; git diff 6b938431..HEAD -- sensingcompress/v2/phase2c_controls.py | rg -n '^-|^@@'

git grep -n -E 'weighted_spectral_qr|\.U_raw|\.energy\b|\.orders\(|\.choose_weights\(|\.fit_representation\(' HEAD -- sensingcompress/v2 scripts/v2; rg -n 'val_end|train_end|USGS.*(invalid|determin)|invalid.*USGS|n_supported|capacity' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/phase2c_l0_controls_summary.md | Select-Object -First 18; rg -n '^(class |def |#)|^ *return' sensingcompress/v2/prior_forecast.py

rg -n '^' scripts/v2/run_phase2a_canaries.py | Select-Object -First 65; rg -n 'L2|historical|tier|P0|P1|status|memory|silent' workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/04_codex_pre_exec_audit_prompt.md | Select-Object -First 40; rg -n 'FeederBW|LamaH|USGS|EPA|budget' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/phase2c_l0_controls_summary.md | Select-Object -First 18
```

</details>

<details>
<summary>Selected synthetic pytest command</summary>

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'; .\.venv\Scripts\python.exe -B -m pytest -q -s -p no:cacheprovider tests/test_v2_phase2c_scaling_and_exposure.py tests/test_v2_phase2c_prescale_mechanisms.py tests/test_v2_phase2c_sparse_production.py -k "not tmp_path and not retained_series and not runner and not production_l2_restart and not parity_includes and not abrupt_worker and not signed_head and not matched_random_mask"
```

Observed terminal result:

```text
....................................
36 passed, 6 deselected in 19.91s
```

</details>

<details>
<summary>First-hit, hazard, transfer isolation, CSR integration and continuous-parity probes</summary>

```powershell
.\.venv\Scripts\python.exe -B -c "import numpy as np
from sensingcompress.v2 import scaling_protocol as s, placement as p, representation as r
from scripts.v2 import benchmark_phase2c_d4_and_l2 as b
g=s.canonical_budget_grid(100)
x=g['effective_budgets']
o=s.extract_first_hit_outcome([0]+x,[1]+[.4]*len(x),.5,1)
row=s._observation(dict(g,**o),'first_hit')
print('hit',o['first_hit_budget'],s._row_grid(row)[row['hit_index']])
m=s.DiscreteFirstHitHazardModel().fit([dict(g,hit_index=None)]*4)
print(m.alpha_,m.predict([g,s.canonical_budget_grid(221)]))
rows=[dict(g,provider=i,parent_group='same',alias_component='g',hit_index=i,evaluation_labels=['x'],is_l2_derived_thinning=True,level='L2') for i in range(2)]
print(s.evaluate_scaling_protocol(rows,'loprovider')['folds'])
with b.threadpool_limits(1):
 t,v=b._panel(80,240)
 f=b.phase2a._prefix(t,240)
 fit=r.fit_representation(f.filled,t.W_phys,np.full(5,.2),0,mu=f.center,sd=f.sd,sparse_graph_layers=True)
 try: p.fit_covariance(f.z,fit.L,b.FUSION)
 except Exception as e: print(type(e).__name__,e)
 q=b._Progress(None,dict(n=80,train_rows=240,max_budget_frac=.70,stages={}))
 q.flush=lambda:None
 b._parity(q)
 print(q.row['discrepancies'],q.row['max_abs_laplacian_diff'],q.row['max_abs_covariance_diff'],q.row['retention_max_abs_diff'],[v['order_exact_match'] for v in q.row['placements'].values()])"
```

The progress object's disk flush was disabled only in the in-memory probe so that the parity computation could run without creating files.

</details>

<details>
<summary>D4 forward, backward, masking and causal-gradient probe</summary>

```powershell
.\.venv\Scripts\python.exe -B -c "import torch as t, numpy as np
from sensingcompress.v2 import transformer_d4 as d
t.set_num_threads(1)
t.manual_seed(42)
L=np.zeros((9,9))
L[range(7),range(1,8)]=-1
S,H=[0,3,7],[1,4,8]
z=t.randn(24,9,requires_grad=True)
live=t.ones_like(z,dtype=t.bool)
live[6:12,S]=False
for v in [d.SIGNED_READOUT,d.TOPOLOGY_CONSTRAINED,d.MATCHED_RANDOM_MASK]:
 m=d.CausalGraphTemporalTransformer(L+L.T,S,v)
 y=m(z,live)[:,H]
 y[:12].square().sum().backward()
 print(v,m.sentinel_support(H),m.spatial_weights().sum(1).sub(1).abs().max().item())
 assert t.isfinite(y).all() and all(t.isfinite(a.grad).all() for a in m.parameters())
 assert z.grad[:,H].count_nonzero()==z.grad[12:].count_nonzero()==0
 z.grad.zero_()"
```

</details>

<details>
<summary>Future-row invariance and discrete-signal sparse parity probes</summary>

```powershell
.\.venv\Scripts\python.exe -B -c "from sensingcompress.v2 import exposure_ledger as e, representation as r
import numpy as np, pandas as pd
from scipy import sparse
from threadpoolctl import threadpool_limits
d=pd.DataFrame(dict(station_id=['A','B']*5,y=np.arange(10.)),index=pd.date_range('2020-01-01',periods=10))
print(e.verify_future_row_invariance(lambda x,t:dict(y=x.loc[:t].y.to_numpy()),d,d.index[4]).keys())
try: e.verify_future_row_invariance(lambda x,t:dict(y=x.y.to_numpy()),d,d.index[4])
except AssertionError as err: print(err)
with threadpool_limits(1):
 a=np.random.default_rng(123)
 n=100
 W=sparse.diags([1.,1.],[-1,1],shape=(n,n),format='csr')
 for Y in (a.poisson(.2,(120,n)),a.normal(size=(120,n))):
  Y[:,2::10]=Y[:,1::10]
  Y[:,0]=0
  z=r.standardize_window(Y)
  print(Y.dtype,[np.max(abs(m-s.toarray())) for m,s in zip(r.layers(z,W),r.sparse_layers(z,W,block_size=17))])"

.\.venv\Scripts\python.exe -B -c "from scripts.v2 import benchmark_phase2c_d4_and_l2 as b
import numpy as np
with b.threadpool_limits(1):
 t,v=b._panel(100,120)
 y=np.random.default_rng(123).poisson(.2,(152,100)).astype(float)
 t.y,v.y=y[:120],y[120:]
 t.mask,v.mask=np.isfinite(t.y),np.isfinite(v.y)
 f=b.phase2a._prefix(t,120)
 pool,h,_=b._layout(f,.7)
 d=b.rep.layers(f.z,t.W_phys)
 s=b.rep.sparse_layers(f.z,t.W_phys)
 print('supported',f.support.sum(),'diff',[float(abs(x-y.toarray()).max()) for x,y in zip(d,s)])
 q=b._Progress(None,dict(stages={}))
 q.flush=lambda:None
 def run(l): return b._parity_path(l,np.full(5,.2),f,v,pool,h,[5,10,20,30,50,70],q).results['placements'][1]
 a,c=run(d),run(s)
 for k in a:
  print(k,np.flatnonzero(a[k][0]!=c[k][0]),np.max(abs(a[k][1]-c[k][1])))"; rg -n -i 'count|flow|volume|webtris|pems' scripts/v2/materialize_phase2a_canaries.py | Select-Object -First 30

.\.venv\Scripts\python.exe -B -c "import numpy as np
from sensingcompress.v2 import representation as r
from threadpoolctl import threadpool_limits
with threadpool_limits(1):
 z=r.standardize_window(np.random.default_rng(123).poisson(.2,(120,100)).astype(float))
 for i,x in enumerate(np.array_split(z,5)):
  u=r._unit_columns(x)
  a=u.T@u
  v=r._unit_rows(x,99)
  b=np.vstack([v[:99]@v.T,v[99:]@v.T])
  m=r._neighbors(a.copy(),8)^r._neighbors(b.copy(),8)
  for j in np.flatnonzero(m.any(1))[:3]: print(i,j,np.flatnonzero(m[j]),a[j,m[j]].tolist(),b[j,m[j]].tolist())"
```

</details>

<details>
<summary>Additional independent source-review commands</summary>

```powershell
rg -n '^' sensingcompress/v2/scaling_protocol.py sensingcompress/v2/exposure_ledger.py --no-heading --no-filename; rg --files workflow | rg 'batch_005|batch_006'

rg -n '^' --no-filename sensingcompress/v2/exposure_ledger.py | Select-Object -First 58; rg -n '^' sensingcompress/v2/scaling_protocol.py | Select-Object -Last 36; rg -n '^' tests/test_v2_phase2c_scaling_and_exposure.py; rg -n '^' workflow/03_diagnosis -g '01_stream_a_scaling_exposure_prompt.md' --no-filename

rg -n -i 'thinn|leak|censor|alias|expos|harmon|guard|prior|anchor|hit|floor|hazard|L2.*train|transfer' workflow/03_diagnosis -g 'Phase2C_Round5_Review.md' --no-filename; rg -n 'is_l2_derived_thinning|evaluate_scaling_protocol|AliasCrosswalk|verify_future_row_invariance|canonical_budget_grid|validate_panel_harmonization' sensingcompress scripts tests -g '!test_v2_phase2c_scaling_and_exposure.py'

git diff 6b938431..HEAD -- sensingcompress/v2/placement.py sensingcompress/v2/transformer_d4.py; rg -n '^' scripts/v2/run_phase2c_prescale_diagnostics.py; rg --files workflow | rg 'batch_00[56]' | Select-Object -First 90

rg -n '^' sensingcompress/v2/phase2c_controls.py

rg -n '^' sensingcompress/v2/phase2c_controls.py | Select-Object -Skip 358 -First 490; Get-Content -Encoding UTF8 workflow/03_diagnosis/batch_006*/02_stream_b_mechanisms_d4_prompt.md

rg -n '^' sensingcompress/v2/placement.py | Select-Object -First 350; rg -n '^' sensingcompress/v2/phase2a.py | Select-Object -First 266; rg -n '^' scripts/v2/run_phase2c_l0_controls.py | Select-Object -First 122

rg -n '^' sensingcompress/v2/transformer_d4.py; rg -n 'latest|paired|delete|block|excess|activity|envelope' workflow/03_diagnosis -g Phase2C_release_probes.py; rg -n 'DATA =|PHASE2B|class Window|class Training|lamah_ce_L0_q|feederbw_4ch|usgs_huc05|def load_training|def load_validation|202[0-5]|201[4567]' sensingcompress/v2/data_loading.py scripts/v2/materialize_phase2c_controls.py

rg -n '^' scripts/v2/materialize_phase2c_controls.py | Select-Object -First 196; rg -n '^' sensingcompress/v2/receipts.py; rg -n '^' tests/test_v2_phase2c_prescale_mechanisms.py; rg -n '^' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_release_probes.py | Select-Object -Skip 114 -First 110

rg -n 'capacity|capped|replay.*budget' tests/test_v2_phase2c*py -g '*.py'; rg -n 'capacity|capped|replay.*budget' tests -g 'test_v2_phase2c*.py'; rg -n '201[4567]|202[012345]|val.end|train.end' scripts/v2/materialize_phase2b_canaries.py scripts/v2/materialize_phase2c_controls.py; rg -n 'capacity|capped|aligned|origins|directed|signed' workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/web_attachments/Phase2C_Round5_Review.md

rg -n '^' tests/test_v2_phase2c_controls.py | Select-Object -Skip 356 -First 62; rg -n '^' scripts/v2/materialize_phase2c_controls.py | Select-Object -Skip 332 -First 98; rg -n '^' sensingcompress/v2/data_loading.py | Select-Object -Skip 159 -First 58; rg -n '^' sensingcompress/v2/representation.py | Select-String -Pattern 'def directed_routing' -Context 0,28; rg -n 'directed|W_phys|distance|weighted|exp\(' scripts/v2/materialize_phase2b_canaries.py

rg -n 'policy|method|point_forecasts|option_b|layout_selection|budget_sufficiency|period|scores' scripts/v2/run_phase2c_l0_controls.py; rg -n 'usgs_huc05_L0_q|train.npz|val.npz|2023|2024' scripts/v2 -g '*usgs*.py' | Select-Object -First 54; rg -n '^' workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/02_stream_b_report.md | Select-Object -First 59

rg -n "^" sensingcompress/v2/representation.py

rg -n "^" scripts/v2/benchmark_phase2c_d4_and_l2.py tests/test_v2_phase2c_sparse_production.py

rg -n "^" scripts/v2/benchmark_phase2c_d4_and_l2.py | Select-Object -Skip 110 -First 307

rg -n -A 55 "^def (ledoit_wolf|_inverse|_fused|a_optimal|_prefix|_service|_curve|window_stats|causal_fill|write|peak_rss_mb)" sensingcompress/v2/placement.py sensingcompress/v2/phase2a.py sensingcompress/v2/data_loading.py sensingcompress/v2/receipts.py

rg -n -A 32 "^def (trailing_gaps|_schur_order|_refit)" sensingcompress/v2/data_loading.py sensingcompress/v2/placement.py sensingcompress/v2/phase2a.py; rg -n "sparse_graph_layers|production-l2|P1-07|sparse-parity" scripts/v2 sensingcompress/v2 workflow -g "*.py" -g "*.md" | Select-Object -First 90

rg -n "^" workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/ -g "03_stream_c*.md"; rg -n -A 25 "class _Residual|def compact" sensingcompress/v2/placement.py

rg -n "fit_representation\(|\.basis\.L|\.basis\.energy|\.energy\[|def conditional_predict" sensingcompress/v2 scripts/v2

rg -n "^" sensingcompress/v2/phase2c_controls.py | Select-Object -Skip 994 -First 50; rg -n -A 39 "^def conditional_predict" sensingcompress/v2/decoders.py
```

One wildcard-based search was rejected by the Windows `rg` invocation, and broad test-directory searches encountered unrelated inaccessible temporary directories. The relevant tracked files were subsequently inspected directly by filename and through `git grep`.

</details>

### Verification boundaries

- No files were edited or created as audit deliverables.
- No real-data training, scoring or benchmark experiments were launched.
- No Scheduleurm, SSH, SCP or GPU operations were performed.
- The six deselected tests include filesystem-writing integration and restart checks, plus the two optimizer-based D4 tests. Forward and backward D4 behavior was independently checked in memory.
- The reported historical 4.23 GiB measurement comes from the Stream C report. Full-horizon RAM figures in this audit are analytical estimates.
- Linux portability and crash recovery received source-level review. Live Linux, CUDA and full-dimension qualification remain pending.

**Final disposition:** Proceed with the bounded Round 6 engineering and development diagnostics under existing authority. Prioritize the reproduced sparse parity failure and CSR covariance integration failure before accepting production-scale scientific equivalence. Keep the combined L0–L2 launch pending resolution of the seven P1 findings.

AUDIT_VERDICT: PASS_NO_P0
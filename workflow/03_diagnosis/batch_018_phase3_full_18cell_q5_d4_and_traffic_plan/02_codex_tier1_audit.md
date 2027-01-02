# Tier-L Forensic Audit — Round 18

**Verdict: `FAIL_P0_FOUND` — five blocking issues.**

I inspected all 13 additions, totaling 3,924 lines, at commit `a7b8b6c29abb6471391e5098b3e47056214f3703`, against [ROADMAP Phase 5](workflow/ROADMAP.md#L156) and the [Round 18 handoff](workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/01_handoff.md).

The implementation preserves the frozen scientific baseline and passes all requested offline tests. However, the current implementation cannot support the specified full-portfolio scientific claims or authorize Tier 3B unsealing.

## 1. Frozen baseline and offline tests

| Check | Result |
|---|---|
| Newly added files | 13/13 |
| Historical scientific modules changed | 0 |
| Historical Phase 2D configurations changed | 0 |
| Historical scientific diff bytes | **0** |
| Filtered `git diff --exit-code` | 0 |
| Offline tests passed | **81** |
| Failed / errors / skipped | 0 / 0 / 0 |
| Test duration | 40.54 seconds |
| Pytest exit code | 0 |

The requested baseline command returned nine additions within its specified directory scope. Excluding those nine files produced an empty diff. The remaining four additions are the three test modules and the WebTRIS configuration.

I executed the requested pytest suite with bytecode and pytest cache generation disabled. No project files were modified. No remote jobs, real outcome reads, or acquisition requests were performed.

## 2. P0 — Blocking findings

### P0-01 — Q5 uses a different covariance model from the handoff

[phase3_fault_robustness.py:220–250](sensingcompress/v2/phase3_fault_robustness.py#L220)

The implementation constructs a normalized physical Laplacian and fits one covariance using fixed parameters.

```python
L = laplacian(train.W_phys, normed=True).tocsr()
cov = pl.fit_covariance(fit.z, L if sparse_layers else L.toarray(),
                        params or DEFAULT_PARAMS).std
```

That covariance controls placement, leverage ranking and D1 reconstruction.

The handoff requires an adaptive multilayer Laplacian and decoupled placement/decoder covariance selection. The frozen implementation already provides these operations in [phase2a.py:73–123](sensingcompress/v2/phase2a.py#L73).

Additionally, lines 137–164 restrict adaptive spectral fitting to QR and substitute physical-only modes for large sparse panels.

**Impact:** The planned Q5 experiments would evaluate a materially different estimator and placement design.

**Required correction:** Reuse the frozen training-only model-selection and refitting semantics, retaining distinct placement and decoder covariances.

### P0-02 — Q5 evaluation footprints are not reliably held out

[phase3_fault_robustness.py:92–134](sensingcompress/v2/phase3_fault_robustness.py#L92)

The implementation alternates center indices and subsequently measures membership overlap. It never attempts to eliminate avoidable cross-partition overlap.

Independent, in-memory probes reproduced the following.

| Synthetic network | Observed behavior |
|---|---|
| 60-node path | 2 overlapping sites despite feasible disjoint neighborhoods |
| 10,458-node path | Median coverage 6.01%, radius 314 |
| 10,458 geographic sites using the supplied test distribution | 34.39% of evaluation membership also covered by design footprints |
| 59-node path plus one isolated node | Isolated center receives two unreachable members |

The hop selector accepts the first radius reaching 6% coverage. On the 10,458-node path, radius 522 would achieve approximately 10%, consistent with the handoff.

The tests at [test_phase3_fault_robustness.py:124–166](tests/test_phase3_fault_robustness.py#L124) permit the weaker behavior.

**Impact:** P5 can optimize against sites subsequently represented as held-out geographical failures. Disconnected components can also produce physically meaningless outage footprints.

**Required correction:** Enforce feasible design/evaluation separation, calibrate coverage toward the specified range, and exclude infinite-distance members.

### P0-03 — Tier 3B can consume the blind window with incomplete frozen decoders

[phase3_tier3_webtris_spec.json:39–45](configs/phase3_tier3_webtris_spec.json#L39)  
[phase3_tier3_webtris_custody.py:241–317](sensingcompress/v2/phase3_tier3_webtris_custody.py#L241)

The specification declares only D1. The freeze stores covariance arrays, graph information, placement orders and forecasts. The scorer reconstructs using `conditional_predict`.

There is no frozen D3 model or `D4_signed_readout` checkpoint acquisition, verification or scoring.

The authorization logic at lines 544–584 can nevertheless approve release.

Handoff §2.3 explicitly requires all three decoder families.

**Impact:** A successful five-event release could irreversibly consume the clean confirmation window while omitting required scientific endpoints.

**Required correction:** Include the required frozen D3 and signed-D4 states in the release design and verify their completeness before acquisition.

### P0-04 — Offline path isolation and directory sealing are incomplete

[phase3_tier3_webtris_custody.py:104–128](sensingcompress/v2/phase3_tier3_webtris_custody.py#L104)

Socket-event rejection is correctly implemented for both offline roles. Filesystem enforcement is substantially weaker.

Independent synthetic audit-event probes returned:

| Read path | Freeze | Score |
|---|---|---|
| `val.npz` | Denied | Allowed |
| `tier3b_eval_raw/eval_webtris_all_active_L2.npz` | Denied | Allowed |
| `tier3b_evaluation.json` | Denied | Allowed |
| `test.npz` | Allowed | Allowed |
| `unrelated/train.npz` | Allowed | Allowed |

The scorer has no filesystem restriction. Moreover, `_authorized` reads the supplied authorization path before establishing that it contains valid authorization material.

The acquisition code at lines 704–741 applies `0444` to individual POSIX files but never applies the required `0555` seal to the completed raw directory.

The existing hook test at [test_phase3_tier3_webtris.py:90–100](tests/test_phase3_tier3_webtris.py#L90) checks forbidden paths only during freeze.

**Required correction:** Restrict each role to its legitimate inputs and apply the specified directory sealing after acquisition.

### P0-05 — WebTRIS acquisition requests four unauthorized UTC slots

[phase3_tier3_webtris_custody.py:575–579,659–693](sensingcompress/v2/phase3_tier3_webtris_custody.py#L575)

The registry authorization declares a source beginning at `2024-04-01T00:00:00Z`.

The actual acquisition requests the entire London-local date of April 1. Under BST, its first four intervals begin on March 31 UTC.

`response.json()` receives and decodes those records before `normalize_site` discards them.

I independently exercised the frozen registry validator.

| Declared source start | Registry result |
|---|---|
| `2024-04-01T00:00:00Z` | Accepted |
| `2024-04-01T00:00:00+01:00` | Rejected |

The second request raises `Source exceeds permitted local or UTC window`, consistent with [phase2d_registry.py:187–216](sensingcompress/v2/phase2d_registry.py#L187).

The final materialized calendar is correct. The acquisition source extent exceeds the authorized interval.

**Required correction:** Resolve the source-boundary discrepancy before release, preserving the existing 8,732-slot scientific window.

## 3. P1 — Important findings

| ID | Finding | Evidence |
|---|---|---|
| P1-01 | FeederBW grouping is enforced, but Q5 uses the final training graph for sentinel stratification. Frozen Phase 2C and the new D4 runner use the earliest origin-specific weather graph. Identical cohorts are therefore unverified. | [Q5:81–89](sensingcompress/v2/phase3_fault_robustness.py#L81), [D4 runner:274–278](scripts/v2/run_phase3_decoders_d4.py#L274) |
| P1-02 | Random outages use `20261231 + 1009*s + round(100*p)` instead of the specified `20261231+s`. Pairing across methods remains correct. The test asserts the changed seed rule. | [Q5:262–266](sensingcompress/v2/phase3_fault_robustness.py#L262), [test:215–221](tests/test_phase3_fault_robustness.py#L215) |
| P1-03 | The temporal suite admits 17 of 18 core panels. PeMS L2 is absent, and the frozen registry authorizes District 4 only. The suite also refits training policies and supplies D1 alone, omitting required D3 reconstruction. | [Temporal runner:23–31,82–111](scripts/v2/run_phase3_robustness_temporal.py#L23) |
| P1-04 | The release grant binds authorization to the specification and freeze receipt, but its declared meaning covers overlap review only. Tier-L/Tier-W approval and correspondence with the historical Stage 3A training artifacts remain external, unchecked dependencies. | [Specification:34–38](configs/phase3_tier3_webtris_spec.json#L34), [custody:507–584](sensingcompress/v2/phase3_tier3_webtris_custody.py#L507) |
| P1-05 | The high-dimensional primal D3 branch uses dense FP64 Cholesky. The prescribed preconditioned CG path with `rtol=1e-8` is absent. | [Scalable decoder:357–405](sensingcompress/v2/phase3_d4_scalable.py#L357) |
| P1-06 | The roadmap’s `<400 MB` whole-model VRAM target is already exceeded by D4 spatial weights and bias at the maximum canonical budget. | [Scalable decoder:90–101](sensingcompress/v2/phase3_d4_scalable.py#L90) |
| P1-07 | The L2 extractor counts all canonical curves but exports only four placements. It silently omits `P2_std__true_std_cv`, which the frozen writer emits. Historical primary L2 summaries contain 15 curves per panel, while this extractor retains 12. | [Extractor:25,70–92,121–126](scripts/v2/extract_phase3_l2_summary.py#L25), [frozen writer:1430–1436](sensingcompress/v2/phase2c_controls.py#L1430) |
| P1-08 | Descriptor verification accepts a self-consistent alternative export when its canonical digest differs from the archived ledger. The independent ledger check runs only when the supplied digest already matches. | [Extractor:37–52](scripts/v2/extract_phase3_l2_summary.py#L37) |
| P1-09 | Q5 produces eight within-panel robust-versus-reference deltas. The required across-28-panel paired win matrices are absent. | [Q5:351–368](sensingcompress/v2/phase3_fault_robustness.py#L351) |
| P1-10 | Q5 `--skip-existing` verifies the output receipt and request configuration but does not identify the actual training or validation inputs. Rematerializing splits at the same path can silently reuse stale results. | [Q5 runner:30–44](scripts/v2/run_phase3_fault_robustness.py#L30) |

## 4. P2 — Minor findings

**P2-01 — Missing PeMS extension designation.**  
[materialize_phase3_pems_l2.py:62–73](scripts/v2/materialize_phase3_pems_l2.py#L62) does not explicitly mark the resulting panel as the post-Stage-3B extension required by ROADMAP line 161. The historical primary confirmation score remains untouched.

**P2-02 — PeMS boundary availability accounting.**  
[run_phase3_robustness_temporal.py:99–108](scripts/v2/run_phase3_robustness_temporal.py#L99) pads 96 unauthorized intervals with NaNs. They subsequently enter the availability denominator as scheduled missing observations. Even complete authorized coverage consequently reports only 95.24% availability over the padded week.

## 5. Verified correct behavior

### Validation separation and custody

| Requirement | Assessment |
|---|---|
| Q5 training-only fitting before `val.npz` | PASS |
| Placement orders and leverage rankings finalized before validation | PASS |
| FeederBW group exclusion | PASS |
| Paired random masks independent of validation | PASS |
| PeMS future-dated file rejection for supported filenames | PASS |
| PeMS invariance verification before writing splits | PASS |
| WebTRIS `access == "sealed"` | PASS |
| UTC partition `2880 + 2880 + 2972 = 8732` | PASS |
| BST conversion and ambiguous/nonexistent time detection | PASS |
| Negative in-window traffic rejection | PASS |
| Required authorization JSON for both acquisition and scoring | PASS |
| Exclusive scoring reservation | PASS |
| Five-event journal ordering | PASS |
| Temporal exposure-role and approved-purpose rejection | PASS |
| Mandatory `strict_confirmation_eligible: false` | PASS |

The scoring lock uses exclusive file creation through the frozen [write_json implementation](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L299). Acquisition independently reserves its directory with `exist_ok=False`.

For PeMS, `_inventory` precedes every station-table read. The frozen `_panel` implementation executes `verify_panel_builder_invariance` before the first split write.

### Mathematical equivalence

The scalable D4 implementation correctly preserves the tested architecture, initialization sequence, causal windows, missingness features, spatial readout, loss and early-stopping behavior.

The sparse D2 and primal/dual D3 implementations are algebraically equivalent to the frozen reference for the supported runner inputs. Moving graph smoothing onto the coefficient matrix is valid by linearity.

The parity tests cover all seven Option A variants plus the matched-random-mask variant on both dense and CSR graphs. Forward outputs, gradients, trained weights and validation RMSE use the required \(10^{-6}\) threshold. Individual prediction comparisons use \(10^{-5}\).

For Q5, defining

\[
A=\Sigma_{SS}^{-1},
\qquad B=\Sigma_{:,S}A,
\]

the leave-one-out posterior trace increase is exactly

\[
\Delta_j=\frac{B_{:,j}^{\mathsf T}WB_{:,j}}{A_{jj}}
\]

for positive-definite retained covariance. The implementation computes this expression correctly.

Independent numerical probes confirmed:

- Empty retained sets return climatology.
- Complete removal of retained sensors reaches the empty-set prediction path.
- Exactly singular covariance raises `LinAlgError`.
- Near-singular covariance exhibits floating-point sensitivity. At correlation \(1-10^{-14}\), theoretically equal contributions evaluated as approximately \(1.9984\times10^{-14}\) and \(2.0299\times10^{-14}\).

The latter establishes a numerical limitation of inversion-based ranking. I found no evidence that the project's regularized production covariances actually reach this pathological condition.

## 6. L2 memory and computational safety

At \(N=10{,}458,\ T=35{,}136,\ b=5{,}229\), the principal allocations are:

| Allocation | Size |
|---|---:|
| One dense FP64 \(N\times N\) matrix | 0.815 GiB |
| Seven initial P5 scenario residual matrices | 5.13 GiB |
| D4 spatial parameters plus bias | 417.21 MiB |
| D4 retained standardized series plus Boolean mask | 876.07 MiB |
| Lagged D3 primal Gram matrix | 3.26 GiB |
| Lagged D3 right-hand sides | 2.44 GiB |
| D3 Gram plus RHS | **5.70 GiB** |

The following computational risks remain.

- **Q5:** Dense covariance, MI matrices and scenario residuals persist even when sparse layers are enabled. The spectral implementation can promote a wide partial eigensolve to a full dense solve. The streamed medoid calculation still performs quadratic aggregate distance work.
- **D4 runner:** `selection_cohort` invokes frozen all-pairs distances and complete greedy coverage ordering. The covariance fit also allocates multiple dense matrices.
- **Tier 3 custody:** `_hazards` materializes full pairwise distances, then recomputes them through `disjoint_hazards`. Placement and calibration retain additional dense covariance and scenario matrices.
- **D3:** The CLI accepts an 80% budget. At the specified stress dimensions, that would require **13.04 GiB** for the Gram and RHS alone, exceeding the 11 GB device limit. This fraction lies outside the planned canonical schedule.

The retained-series CPU fallback at [phase3_d4_scalable.py:117–127](sensingcompress/v2/phase3_d4_scalable.py#L117) is appropriate and preserves the input data without subsampling.

**No deterministic 180 GB host-memory failure or 11 GB GPU failure was established at the three scheduled D4 fractions.** The synthetic CPU tests do not qualify production CUDA memory, runtime or the full 28-panel input contract. The actual SimBench training calendar contains 17,472 rows and therefore takes the dual D3 branch at 50%.

## 7. Release decision

Keep Tier 3B sealed. Correct the five blocking findings before the scientific sweep and release review. Preserve the existing frozen modules and historical receipts through additive corrections.

The primary scientific risk is the combination of a changed Q5 estimator, compromised geographical holdout separation and a blind-release implementation capable of completing with missing decoder endpoints.

## Structured verdict

```text
P0-01  Q5 adaptive multilayer and decoupled covariance omitted
P0-02  Avoidable hazard overlap and unreachable outage members
P0-03  Incomplete Tier 3 frozen decoder portfolio
P0-04  Incomplete offline path isolation and directory sealing
P0-05  WebTRIS acquisition exceeds authorized UTC source extent

P1-01  FeederBW sentinel graph mismatch
P1-02  Outage seed schedule differs from handoff
P1-03  Temporal portfolio and decoder coverage incomplete
P1-04  External release prerequisites insufficiently bound
P1-05  Required high-dimensional CG solver absent
P1-06  D4 VRAM target exceeded
P1-07  Canonical L2 placement curves omitted
P1-08  Descriptor ledger verification conditional
P1-09  Across-panel paired win matrices absent
P1-10  Q5 resume can reuse stale split results

P2-01  PeMS post-Stage-3B extension label missing
P2-02  PeMS excluded boundary counted as unavailable

OFFLINE_TESTS_PASSED: 81
OFFLINE_TESTS_FAILED: 0
PYTEST_EXIT_CODE: 0
FROZEN_BASELINE_DIFF_BYTES: 0
P0_COUNT: 5
P1_COUNT: 10
P2_COUNT: 2
TIER1_VERDICT: FAIL_P0_FOUND
```
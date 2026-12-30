# Round 15 — Independent Tier-L Re-Audit

**Verdict — FAIL_HAS_P0**

All ten requested files were reviewed line-by-line against the initial audit, Fix Cycle 1 requirements, preregistration, historical implementations and authorized DEV receipts.

**One P0, two P1 and one P2 remain open.** The most consequential finding is a newly reproduced false-positive directed-mechanism verdict on a weighted forest with spatially identical evaluation signals.

Keep Tier 2 sealed. Correct the blocking mechanism defect before accepting Fix Cycle 1.

## 1. Immutability and sealed-data boundary

| Verification | Independent result |
|---|---|
| Current HEAD | `8a97776e` |
| Existing implementation against `47bedea2` | 2,845 files, **0 diff bytes** |
| Existing implementation against `745e96da` | 2,830 files, **0 modification bytes** |
| `phase2d_adapter.py` against `80c9343b` | **0 diff bytes** |
| Registry implementation and JSON against `47bedea2` | **0 diff bytes** |
| Historical batches 001–014 | 593 tracked files, **0 diff bytes against HEAD** |
| Staged changes | None |
| Round 15 additions | All ten present, untracked |
| Registry, specification and preregistration commitments | Exact matches |
| Historical Stage 3B archive commitment | Exact match |
| Authorized DEV receipts | 5/5 verified |
| Saved LamaH clearance report | Identical to regenerated static inspection |

The two previously identified workflow-state files, `workflow/loop_active.json` and `workflow/loop_state_code.json`, retain their existing modifications. The remaining tracked working-tree diff is empty.

The registry implementation and JSON underwent authorized historical revisions between `80c9343b` and `47bedea2`. Their current versions match the applicable later baseline.

Confirmed `access = "sealed"` and `release_id = "phase2d_tier2_hydrology_v1"`.

No files were edited. No network requests, provider queries, remote submissions or Tier 2/3 observation accesses occurred.

## 2. Blocking finding

### P0-01 — The corrected topology test can still produce a false-positive full mechanism verdict

**Status — OPEN. Original operator mismatch corrected, scientific failure reproduced.**

Evidence — [harness.py L574–657](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L574), [L699–717](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L699), [L774–804](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L774), [preregistration L63–67](docs/phase2d_tier2_hydrology_preregistration_v1.md#L63).

The requested mathematical implementation is correct:

- Symmetrized and matched-rewired Q1 use the same normalized Laplacian.
- Component-wise eigenpairs are merged globally with fractional boundary ties.
- `k_eff` includes the prescribed positive-mode allocation.
- Chung forward and reversed Q1 remain separate diagnostics.
- Both supplied counterexamples pass their regression tests.

| Existing regression | Empirical probability | Mechanism |
|---|---:|---|
| Isolated gauge | 1 | Failed |
| Identical-signal weighted forest | 16/26 | Failed |

However, an independent weighted-forest counterexample defeats the **entire decision rule**.

### Independent reproduction

I constructed two 64-gauge paths using the project's distance-based exponential weighting convention. The synthetic training panel contains 1,461 days of independently generated gauge signals, standardized to matching means and standard deviations. The 731 evaluation days have exactly identical discharge at every gauge.

I used the actual `_freeze_panel()`, sentinel rotations, P2 installation orders, covariance estimation, 25 rewires, directed scoring and paired uncertainty implementation. No reconstruction scores were supplied manually.

The essential fixture is reproducible from the following construction.

```python
rng = np.random.default_rng(123)
x = rng.uniform([40, -92], [41, -91], (64, 2))
coords = np.stack(
    [x, x + rng.uniform(-.05, .05, x.shape)], axis=1
).reshape(128, 2)

xyz = hydro.e1._unit_vectors(coords[:, ::-1])
d = 2 * 6371.0088 * np.arcsin(
    np.linalg.norm(np.diff(xyz, axis=0), axis=1) / 2
)
weights = np.exp(-d / 50)
weights[63] = 0
w = sparse.diags(weights, 1, format="csr").T.tocsr()

yf = 10 + rng.normal(size=(1461, 128))
train_y = (yf - yf.mean(0)) / yf.std(0) + 10
eval_y = np.tile(10 + np.sin(np.arange(731))[:, None], (1, 128))
```

The fixture uses station IDs `1000`–`1127`, complete observation masks, the verifier's synthetic adapter and `w + w.T` as the symmetric adjacency.

**Reproduced results**

| Quantity | Result |
|---|---:|
| Maximum spatial discharge difference | **0** |
| Successfully mixed rewires | 25/25 |
| Minimum turnover | 52.38% |
| `n_zero` | 2 |
| `n_isolated` | 0 |
| `k_eff` | 15 |
| Symmetrized Q1 | 0.996502 |
| Maximum matched-rewired Q1 | 0.990787 |
| Topology empirical probability | **1/26** |
| Downstream Chung Q1 | 0.987544 |
| Reversed Chung Q1 | 0.987544 |
| **Final mechanism verdict** | **PASSED** |

Both reconstruction services produced the following results.

| Control | NRMSE | Downstream improvement |
|---|---:|---:|
| Downstream | 0.365782 | — |
| Reversed | 0.373421 | **2.046%** |
| Matched-rewired mean | 0.612454 | **40.276%** |
| Covariance-only | 0.706911 | **48.256%** |

Adding independent Gaussian noise with standard deviation 0.1 to every evaluation gauge-day also produced `passed=True`, \(p=1/26\), and approximately 1.98% downstream improvement over reversal.

Neither synthetic process contains directional propagation.

### Why the correction remains insufficient

For a connected component of a symmetric normalized Laplacian, its zero eigenvector is proportional to the square root of the weighted degree vector. The retained energy of a spatially constant signal therefore depends on weighted degrees.

The rewiring algorithm preserves ordinary degrees and the weight multiset. Individual weighted degrees can change.

In the reproduced example, the **zero modes alone** retain 0.995559 of the observed signal energy, exceeding the maximum corresponding null retention of 0.989240. Increasing `k_eff` preserves this effect.

The directed reconstruction comparison can independently favor one orientation when reconstructing a common spatial signal. Combining these criteria consequently permits a directional claim without directional propagation.

As a diagnostic, removing the daily spatial common component from the noisy fixture changed its topology probability from \(1/26\) to \(18/26\).

**Required correction**

Prospectively resolve the common-signal confounding in the mechanism estimand. Evaluate topology on spatially varying information and establish whether directional reconstruction contributes beyond common-signal predictability. Any predictive adjustment must respect installed-input availability and held-target separation.

Add both reproduced fixtures as full-decision regression tests. An exact-equality guard alone would leave the noisy counterexample unresolved.

The proposed statistical correction requires a prospective Tier-W ruling before discovery. The counterexample establishes a failure mode without estimating its frequency on CONUS.

## 3. Important findings

### P1-03 — Provider snapshot equality does not enforce the observation vintage

**Status — PARTIALLY CLOSED**

Evidence — [spec.py L374–402](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L374), [L416–465](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L416), [L507–510](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L507).

The shared provider snapshot, USGS quality precedence and revision ranking are implemented correctly. The requested `10 rev1` and `30 rev2` example returns exactly 30 ft³/s equivalent.

The implementation never compares a dated revision with the declared snapshot.

I reproduced the following case using production normalization with an explicit site-status manifest.

| Field | Value |
|---|---|
| Provider snapshot | 2025-01-01 00:00 UTC |
| Earlier Approved revision | 2024-12-31, 10 ft³/s |
| Later Approved revision | 2025-06-01, 30 ft³/s |
| Returned observation | **30 ft³/s** |

A single post-snapshot revision was also accepted.

This contradicts [preregistration L29–31](docs/phase2d_tier2_hydrology_preregistration_v1.md#L29), which requires a new prospective release for later revisions.

**Correction:** Reject dated revisions newer than the registered snapshot, including singleton records. Reject provider snapshots later than acquisition completion.

### P1-08 — Publication failure can destroy the only committed evaluation

**Status — NEW**

Evidence — [runner.py L613–628](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L613), [custody.py L99–105](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L99), [L130–167](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L130).

The original expiry defect is corrected. A separate post-commit failure remains.

After `job.finish()` successfully commits the evaluation digest, `os.replace()` executes inside the `else` branch. An `OSError` there bypasses the failure handler. The unconditional `finally` then removes the pending result.

I exercised the actual runner control flow and journal replay using an in-memory filesystem substitute.

| Scenario | Journal terminal state | Evaluation files remaining |
|---|---|---|
| Successful publication | Completed | `evaluation.json` |
| Expiry before writing | Failed | None |
| Expiry at completion | Failed | None |
| **Atomic replacement raises OSError** | **Completed** | **None** |

The last case leaves an immutable completed attempt with a committed evaluation digest and no recoverable evaluation bytes. The registered recovery rule prohibits another scoring attempt.

A related failure occurs if journal-directory `fsync` raises after the journal replacement has already succeeded.

**Correction:** Make the pending result read-only before commitment. Preserve committed result bytes if publication fails, and permit completion of publication from those verified bytes without rescoring. Continue removing uncommitted results on expiry.

## 4. Reporting and reproducibility

### P2-01 — Rotation-specific random placement remains inconsistent during G3 replay

**Status — PARTIALLY CLOSED**

Evidence — [runner.py L348–354](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L348), [harness.py L132–158](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L132), [phase2a.py L127–138](sensingcompress/v2/phase2a.py#L127).

Final installation orders correctly use `20261223 + r`. Warmup and six calibration origins still call the historical `_rank()` function, which uses `20261223` for every rotation.

Independent synthetic CONUS execution confirmed the discrepancy.

| Rotation | Correct final order | Correct replay orders |
|---|---|---:|
| 0 | Yes | 7/7 |
| 1 | Yes | 0/7 |
| 2 | Yes | 0/7 |

All 14 mismatched orders reproduced the historical common seed.

An in-memory correction changed 2 of 252 effective-budget decisions in rotation 1 and 6 of 252 in rotation 2. The primary rotation-zero decision remained unchanged.

**Correction:** Apply the registered rotation seed to each origin's eligible candidate pool before computing predictions and realized calibration errors. Extend the regression beyond final orders.

## 5. Closure assessment of all eleven original findings

| Finding | Assessment | Evidence |
|---|---|---|
| P0-01 | **Open** | New identical-signal forest passes the full mechanism verdict |
| P0-02 | **Closed** | External receipt, grant, attestation, journal and complete chronology enforced |
| P1-01 | **Closed** | Both expiry scenarios fail without residual output |
| P1-02 | **Closed** | Preserved array and canonical metadata commitments verified |
| P1-03 | **Partial** | Revision selection correct, prospective vintage cutoff absent |
| P1-04 | **Closed** | Station-keyed alignment, aliases and geographic labeling verified |
| P1-05 | **Closed** | Observed-only response regressions verified |
| P1-06 | **Closed statically** | Seven files parse under Python 3.10 grammar, streaming digest restored |
| P1-07 | **Closed computationally** | Exact component fusion and shared operator construction verified |
| P2-01 | **Partial** | Calibration and warmup retain common seed |
| P2-02 | **Closed** | Original Stage 3B physical archive commitment enforced |

P1-08 is an additional finding introduced by the publication correction.

### Independent positive verification

- **Custody chronology.** Synthetic journal replay rejected all nine adjacent chronological inversions and both forbidden equalities. All permitted equalities passed.
- **LamaH projection.** An in-memory sanitization round trip preserved all 18 synthetic NPZ members and the canonical remaining metadata. All four requested tampering cases were rejected.
- **LamaH exposure.** Static inspection reproduced the saved report exactly, including 230/230 dated gap members without post-cutoff payload parsing, 874 retained gauges and `pending_Tier-W`.
- **Component spectra and covariance.** An independent 128-node weighted-forest comparison produced maximum absolute Q1 discrepancy \(1.39\times10^{-17}\) and covariance discrepancy \(2.22\times10^{-16}\).
- **Operator reuse.** The paired-mask regression confirmed exactly 26 symmetric and two Chung operator constructions, with corresponding fused covariances.
- **Lag regressions.** The registered 50% missing-response regression passed. An additional high-dimensional observed-only comparison agreed with direct solutions within \(1.67\times10^{-14}\).
- **Stage 3B archive.** The production equality check matches the [Batch 008 ledger, line 15](workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_remote_artifact_sha256.txt#L15) exactly.

## 6. Independent execution evidence

Local runtime was Python 3.13.12. All computations used generated signals or authorized local DEV summaries.

| Check | Result |
|---|---:|
| Python 3.10 syntax checks | 7/7 |
| Directly executed filesystem-independent tests | **37/37 passed** |
| Five-panel in-memory freeze and scoring | Passed |
| Primary nominal/scored targets | 72/72 |
| G3 action rows | 3,780 |
| Escalated declarations | 185 |
| Ordinary declarations | 920 |
| Abstentions | 2,675 |
| Complete-block queries | 90,720 |
| Usable synchronized bootstrap draws | 1,000/1,000 |
| Synthetic CONUS matched rewires | 25/25 |

These results independently reproduce the numerical rehearsal totals reported by Fix Cycle 1.

The filesystem-writing pytest cases and native POSIX deployment were outside this read-only execution.

## 7. Linux Python 3.10.14 and CONUS qualification

Three issues deserve attention before the planned Scheduleurm qualification.

**Native POSIX isolation coverage.** The end-to-end fixture at [tests L292–295](tests/test_v2_phase2d_tier2_hydrology.py#L292) unconditionally overrides `_nonroot` and `_readonly`, including on Linux. The synthetic rehearsal also bypasses production staging. A successful remote pytest run alone would leave strict isolation unverified. Exercise the actual non-root `0444`/`0555` staging path separately.

**CONUS freeze cost.** The corrected lag regression performs a separate ridge solve for each incomplete held target at [harness L471–478](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L471). At CONUS scale, 24 directed design cells and 778 held gauges permit up to 18,672 individual incomplete-target solves. Include representative missing training responses in the timing fixture. A fully observed synthetic panel bypasses this cost.

**Rewiring feasibility.** The authorized DEV manifest confirms 7,780 gauges, 6,653 edges, 1,127 components and a largest component of 2,253 gauges. Each seed generates 266,120 global proposals and requires at least 3,327 changed edges. Cross-component proposals are discarded. Measure actual turnover across all 25 seeds using authorized DEV geometry. The small synthetic mixing result cannot establish CONUS feasibility.

No inevitable CONUS memory failure or remaining Python 3.11-only standard-library dependency was established. Native Python 3.10.14 execution, peak memory and production-scale turnover remain unqualified.

## 8. Release decision

**Fix Cycle 1 is not cleared for Tier-W submission.**

The primary scaling-transfer calculations and G3 accounting remain substantially correct. The directed-mechanism interpretation requires correction, alongside observation-vintage enforcement, preservation of committed publication bytes and consistent replay seeds.

I recommend resolving these four findings before treating the planned remote qualification as release evidence. No change to the frozen Stage 3B coefficients, primary hierarchy, G3 acceptance criteria or adverse-result stopping rule is warranted.

```text
AUDIT_VERDICT: FAIL_HAS_P0
OPEN_P0_COUNT: 1
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 1
IMMUTABLE_FILES_UNTOUCHED: YES
SEALED_DATA_BOUNDARY_INTACT: YES
```
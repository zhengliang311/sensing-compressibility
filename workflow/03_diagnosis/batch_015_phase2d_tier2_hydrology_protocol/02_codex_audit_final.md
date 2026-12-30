# Round 15 — Final Independent Forensic Audit

**Verdict — FAIL_HAS_P0**

All ten requested files were reviewed line-by-line against the preceding audit, Fix Cycle 2 requirements, preregistration and protected historical implementations.

**One P0 and two P1 findings remain open.** The rotation-seed defect is closed. Both readiness improvements are implemented.

The decisive result is a newly reproduced false-positive directed-mechanism verdict on **spatially identical evaluation flows**, obtained by changing only the synthetic training climatology.

Tier 2 should remain sealed.

## 1. Immutability and sealed-data boundary

| Verification | Independent result |
|---|---|
| Current HEAD | `8a97776e` |
| Protected implementation against `47bedea2` | 2,845 files, **0 diff bytes** |
| Original implementation against `745e96da` | 2,830 files, **0 modification bytes** |
| `phase2d_adapter.py` against `80c9343b` | **0 diff bytes** |
| Registry implementation and JSON against `47bedea2` | **0 diff bytes** |
| Historical batches 001–014 | 593 tracked files, **0 diff bytes** |
| Staged changes | None |
| Round 15 files | All ten present, untracked |
| Authorized DEV receipts | 5/5 verified |
| Saved LamaH clearance report | Exact agreement with regenerated static inspection |

The two previously documented workflow-state modifications remain. Nine untracked historical workflow sidecars are present. No protected tracked files have changed.

The registry implementation and JSON contain authorized historical revisions between `80c9343b` and `47bedea2`. Their current versions match the applicable later baseline.

### Verified commitments

| Commitment | SHA-256 |
|---|---|
| Registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Tier 2 specification | `33c04af7adff0a4358547f4756ec05a29a236df06372e876fe96fbdf52832c98` |
| Preregistration | `5824aed6e344a10344fbd060177623f9705cc45629b6340a72647ebd71a8bbed` |
| Stage 3B scientific freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Stage 3B physical archive | `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` |

All commitments match. The physical archive commitment agrees with the original Batch 008 ledger, line 15.

Confirmed `access == "sealed"` and `release_id == "phase2d_tier2_hydrology_v1"`.

The LamaH static clearance evidence reproduces 230/230 dated gap members without post-cutoff payload parsing, 874 retained gauges and `pending_Tier-W`.

**No files were edited. No network requests, provider queries, remote submissions or Tier 2/3 observation accesses occurred.**

## 2. P0-01 — Directed-mechanism identification remains invalid

**Status — OPEN. The prescribed mathematical implementation is correct. The scientific failure remains reproducible.**

Evidence — [harness L616–656](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L616), [L692–755](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L692), [L783–849](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L783), [preregistration L63–73](docs/phase2d_tier2_hydrology_preregistration_v1.md#L63).

### 2.1 Mathematical implementation

The following corrections are implemented correctly.

- Daily cross-sectional demeaning uses observed, supported gauges exclusively.
- Missing and unsupported entries receive zero residuals.
- Positive-mode projections exclude eigenvalues at or below \(10^{-10}\).
- Isolated gauges retain eigenvalue 1.
- Global mode ordering, fractional boundary ties and positive-energy normalization follow the specification.
- Residual or positive-mode energy at or below \(10^{-12}\) prevents a pass.
- `common_mode_only` uses exclusively contemporaneous installed observations.
- All four required comparators participate in the decision, with the improvement requirement applied to one common service.

Independent numerical verification produced the following results.

| Check | Result |
|---|---:|
| Maximum spatial Q1 discrepancy against independent dense decomposition | \(2.50\times10^{-16}\) |
| Maximum positive-mode/zero-mode inner product | \(4.05\times10^{-16}\) |
| Installed-only comparator cells checked | 24/24 |
| Maximum comparator score discrepancy under held-target perturbation | 0 |
| Individual comparator margin tests | 8/8 passed |

I found **zero held-target leakage** in the common-mode predictor.

### 2.2 Independent reproduction of both previous counterexamples

I independently rebuilt the seed-123, 128-gauge, two-path weighted forest from `02_codex_audit.md`, using actual `_freeze_panel()`, placement, covariance estimation, all 25 rewires, directed reconstruction and paired uncertainty.

| Evaluation signal | Spatial Q1 | Topology p | Downstream NRMSE | Common NRMSE | Mechanism |
|---|---:|---:|---:|---:|---|
| Identical | Undefined | Undefined | 0.365782 | ≈0 | Rejected |
| Identical + IID noise | 0.102586 | 18/26 | 0.380684 | 0.103925 | Rejected |
| Traveling wave | 0.992788 | 1/26 | 0.239107 | 0.393490 | Passed |

Both original counterexamples now fail correctly. The positive propagation fixture passes as reported.

### 2.3 New blocking counterexample — heterogeneous training climatology

The current negative fixtures impose identical training means and standard deviations across gauges. That assumption conceals a remaining failure.

I retained the original graph, station IDs, training innovations, evaluation signals, rotations, placements, covariance procedure, rewiring seeds and scoring implementation.

The only change is the training mean at each gauge. In the [weighted-forest fixture, L1239–1263](tests/test_v2_phase2d_tier2_hydrology.py#L1239), replace the training construction at line 1248 with the following in-memory construction.

```python
j = np.arange(128) % 64
train_z = (yf - yf.mean(0)) / yf.std(0)
train_y = (10 - 2 * np.exp(-j / 32)) + train_z
```

Keep the original evaluation arrays unchanged.

```python
common = np.tile(
    10 + np.sin(np.arange(731))[:, None], (1, 128)
)
noisy = common + rng.normal(0, .1, common.shape)
```

The first evaluation panel has exactly zero spatial discharge differences on every day.

**Both evaluations pass the entire directed-mechanism decision.**

| Quantity | Identical flows | Identical + IID noise |
|---|---:|---:|
| Successfully mixed rewires | 25/25 | 25/25 |
| Minimum turnover | 52.38% | 52.38% |
| Spatial Q1 | 0.992744 | 0.958042 |
| Maximum matched spatial Q1 | 0.441498 | 0.426997 |
| Topology empirical p | **1/26** | **1/26** |
| Downstream NRMSE | **0.587625** | **0.596888** |
| Reversed NRMSE | 0.638272 | 0.646867 |
| Matched-rewired NRMSE | 1.037871 | 1.043018 |
| Covariance-only NRMSE | 1.211047 | 1.215780 |
| Common-mode NRMSE | 0.826072 | 0.832978 |
| **Final mechanism verdict** | **PASSED** | **PASSED** |

Both reconstruction services give the displayed values.

The identical-flow case improves approximately 7.94% over reversal and 28.87% over the installed common-mode comparator. All 1,000 bootstrap draws and both basin deletions favor downstream reconstruction over the common-mode comparator.

A further missing-mask variant also passed, with spatial Q1 of 0.948777 and \(p=1/26\).

### 2.4 Why the correction fails

Write

\[
a_j=\exp[-(j\bmod64)/32].
\]

The training means and standard deviations in this fixture satisfy

\[
\mu_j=10-2a_j,\qquad \sigma_j=1.
\]

The evaluation discharge is

\[
y_{tj}=10+\sin(t)
\]

at every gauge. Standardization therefore produces

\[
z_{tj}=\sin(t)+2a_j.
\]

Daily cross-sectional demeaning leaves

\[
z^\perp_{tj}=2(a_j-\bar a).
\]

This residual is a fixed spatial pattern inherited entirely from the training climatology. It contains no temporal propagation and no contemporaneous differences in physical discharge.

The positive-mode projection retains that smooth spatial pattern. The installed standardized-mean comparator also inherits the climatological mismatch when it transforms its predictions back into discharge units.

An installed-only mean in physical discharge units would reconstruct this particular evaluation signal exactly.

### 2.5 Independent synchronous common-driver counterexample

The problem also occurs without changing the original training panel.

Using the original fixture, I evaluated

```python
j = np.arange(128) % 64
t = np.arange(731)[:, None]
y = 10 + np.exp(-j / 32) * np.sin(t)
```

All gauges respond to one simultaneous scalar process. There is no propagation delay.

| Quantity | Result |
|---|---:|
| Spatial Q1 | 0.992744 |
| Maximum matched spatial Q1 | 0.441498 |
| Topology empirical p | **1/26** |
| Downstream NRMSE | **0.161382** |
| Reversed NRMSE | 0.181420 |
| Matched-rewired NRMSE | 0.295716 |
| Covariance-only NRMSE | 0.347045 |
| Common-mode NRMSE | 0.291979 |
| **Final mechanism verdict** | **PASSED** |

Replacing the sinusoid with a temporally independent Gaussian scalar also produced a full pass.

### Required correction

The existing rule establishes an instantaneous reconstruction advantage under the specified controls. Interpreting that advantage as evidence of directional propagation remains unjustified.

Before discovery, Tier-W should resolve the estimand prospectively.

- Retain the instantaneous result as a predictive comparison.
- Require independent directional evidence for a propagation claim, accounting for spatially heterogeneous common responses and training-to-evaluation climatological changes.
- Add the heterogeneous-climatology and synchronous common-driver fixtures as full-decision regressions.

The existing lagged diagnostics provide a starting point for that decision. Their mere presence does not resolve the identification problem because they currently have no influence on `passed`.

No estimate of the prevalence of this failure on actual CONUS observations is possible from these synthetic examples.

## 3. P1-03 — Revision cutoff remains incomplete

**Status — PARTIALLY CLOSED.**

Evidence — [spec L374–407](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L374), [L464–515](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L464), [custody L71–86](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L71), [runner L605–609](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L605).

The originally reported cases are corrected.

Using an explicit site-status manifest and snapshot `2025-01-01T00:00:00Z`, independent production normalization returned the following results.

| Revision scenario | Result |
|---|---|
| `2024-12-31` paired with `2025-06-01` | Rejected |
| Singleton `2025-06-01` | Rejected |
| Singleton `2025-06-01T12:00:00Z` | Rejected |
| Later revision in discarded quality tier | Rejected |
| Later revision attached to missing observation | Rejected |
| Revision exactly equal to snapshot | Accepted |
| UTC-offset timestamp one second beyond snapshot | Rejected |

The acquisition chronology also works correctly. Snapshot equality was accepted, and each of USGS, Hub'Eau and LamaH was rejected independently when its snapshot exceeded acquisition completion by one second.

### Remaining defect

The cutoff uses a narrower timestamp classification than revision selection.

At line 514:

```python
if re.match(r"\d{4}-\d{2}-\d{2}", label) and _revision_key(label)[1] > snapshot:
```

The registered contract covers ISO datetime revisions. The implementation's own `_revision_key()` recognizes the unambiguous basic ISO timestamp `20250601T120000Z` as 1 June 2025, 12:00 UTC.

The cutoff regular expression skips it.

I independently reproduced both failures on Python 3.13.12.

| Records | Expected | Actual |
|---|---|---|
| Earlier 10 ft³/s plus `20250601T120000Z` at 30 ft³/s | Reject | **30 ft³/s accepted** |
| Singleton `20250601T120000Z` at 30 ft³/s | Reject | **30 ft³/s accepted** |

This is a timestamp that the project's ranking implementation recognizes and selects.

**Correction:** Apply the same dated-revision classification to cutoff enforcement and revision ranking. Alternatively, explicitly reject unsupported datetime representations before selection. Include paired and singleton compact ISO timestamps in the regression.

## 4. P1-08 — Committed evaluation bytes can still be destroyed

**Status — PARTIALLY CLOSED.**

Evidence — [custody L233–293](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L233), [runner L597–630](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L597), [tests L466–536](tests/test_v2_phase2d_tier2_hydrology.py#L466).

I exercised the actual evaluation publication control flow, journal commitment, replay and recovery helper using an in-memory filesystem substitute with injected I/O failures.

### 4.1 Requested failure scenarios

| Scenario | Journal | Remaining result | Assessment |
|---|---|---|---|
| Successful publication | Completed | Final, `0444` | Correct |
| Expiry at commitment | Failed | None | Correct |
| Final `os.replace` raises `OSError` | Completed | Temporary, `0444` | Correct |
| Recovery of matching committed bytes | Completed | Final, `0444` | Correct |
| Recovery using mismatched bytes | Completed | Rejected | Correct |
| Journal-directory `fsync` raises `OSError` | Completed | Final, `0444` | Correct |

The temporary result was verified as `0444` before `job.finish()`. Recovery preserved the committed digest and required exactly one total scoring invocation.

The requested publication-failure and directory-synchronization corrections work.

### 4.2 Remaining post-commit failure

The journal commits its terminal transition at custody line 256.

```python
os.replace(pending, self.path)
```

The directory synchronization error is now handled. However, the unconditional cleanup at lines 266–268 can still raise after successful replacement.

```python
finally:
    pending.unlink(missing_ok=True)
    lock.unlink()
```

I injected an `OSError` exclusively during removal of the completed journal's lock.

The journal replacement had already succeeded. The exception prevented `job.finish()` from returning, so the runner never reached `committed = True`.

The runner then deleted the only committed evaluation bytes.

**Independent reproduction**

| Quantity | Result |
|---|---|
| Journal terminal state after replay | **Completed** |
| Committed evaluation digest | Present |
| `evaluation.json.tmp` | **Absent** |
| `evaluation.json` | **Absent** |
| Scoring invocations | 1 |
| Recovery helper | Failed, missing committed bytes |

The attempted failure transition also encountered the remaining journal lock.

This reproduces the original P1-08 consequence through a different post-commit exception.

**Correction:** Ensure that cleanup errors after successful journal replacement cannot cause the runner to classify the completed transition as uncommitted. Preserve committed evaluation bytes whenever terminal replay confirms their digest. Add the lock-removal failure to the existing publication regression.

## 5. P2-01 — Rotation-specific random placement

**Status — CLOSED.**

Evidence — [harness L132–174](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L132), [runner L348–365](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L348), [tests L1124–1141](tests/test_v2_phase2d_tier2_hydrology.py#L1124).

I independently traced the actual ranking orders consumed by calibration forecasts and realized-error calculations, including a gauge that acquires training support during calibration.

| Rotation | Seed | Warmup | Calibration | Final freeze |
|---|---:|---:|---:|---:|
| 0 | 20261223 | 1/1 | 6/6 | 1/1 |
| 1 | 20261224 | 1/1 | 6/6 | 1/1 |
| 2 | 20261225 | 1/1 | 6/6 | 1/1 |

**All 24 orders matched independently generated eligible-pool permutations.**

The rotation-specific override occurs before prediction and realized calibration error computation. Nested prefixes are preserved. The specification and preregistration agree.

## 6. Readiness improvements

### 6.1 Grouped missing-mask ridge regression — verified

Evidence — [harness L455–492](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L455), [tests L1096–1121](tests/test_v2_phase2d_tier2_hydrology.py#L1096).

The implementation groups held targets by identical response observation masks, shares complete-response solves, retains observed-only fitting and assigns zero coefficients to entirely missing responses.

I compared its coefficients against independently constructed, target-by-target augmented least-squares solutions.

| Installed sites | Design columns | Shared solves | Maximum absolute error |
|---:|---:|---:|---:|
| 5 | 10 | 3 | \(6.11\times10^{-16}\) |
| 45 | 90 | 3 | \(5.23\times10^{-15}\) |

Both comparisons satisfy the requested \(10^{-13}\) tolerance. The high-dimensional case exercises the dual formulation.

**The grouped solve is correct.**

### 6.2 Native non-root POSIX isolation — verified statically

Evidence — [tests L299–317](tests/test_v2_phase2d_tier2_hydrology.py#L299), [L362–408](tests/test_v2_phase2d_tier2_hydrology.py#L362), [custody L296–331](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L296).

The new test correctly:

- Executes both freeze and evaluation through the CLI.
- Leaves `_nonroot` and `_readonly` unmodified on non-root POSIX.
- Applies real `0444` file permissions and `0555` staging-directory permissions.
- Supplies an external acquisition receipt.
- Checks both isolation receipts, the effective user ID and completed journal states.

The remaining fixture substitutions concern synthetic coefficients, DEV identities, Git state and controlled timestamps. They do not bypass the native permission checks.

**The test design satisfies the requested isolation coverage.**

The test skips under Windows and root. A non-root Linux `gpu2` execution remains necessary for native qualification. The repository's `pyproject.toml` also declares Python `>=3.11`, so the proposed Python 3.10.14 environment requires explicit runtime qualification.

## 7. Independent execution evidence

Local execution used Windows Python 3.13.12 with bytecode writing disabled.

| Check | Independent result |
|---|---:|
| Python 3.10 grammar parsing | 7/7 passed |
| Directly executed filesystem-independent test cases | **45/45 passed** |
| Five-panel synthetic rehearsal using in-memory storage | Passed |
| Primary nominal/scored targets | 72/72 |
| Secondary targets | 108 |
| G3 action rows | 3,780 |
| Escalated declarations | 174 |
| Ordinary declarations | 926 |
| Abstentions | 2,680 |
| Complete-block queries | 90,720 |
| Usable synchronized bootstrap draws | 1,000/1,000 |
| Synthetic CONUS matched rewires | 25/25 |
| Synthetic journal transitions | Correct five-event sequence |

The independent rehearsal reproduces the Fix Cycle 2 numerical totals.

The full reported `608 passed, 1 skipped` pytest run was not repeated because its filesystem-writing fixtures are outside this read-only audit. Native Linux execution, production-scale CONUS runtime, peak memory and actual geometry-based rewiring turnover remain unqualified.

## 8. Final closure assessment

| Finding | Final assessment |
|---|---|
| P0-01 | **OPEN** — Full false-positive verdict reproduced under heterogeneous training climatology and synchronous common forcing |
| P1-03 | **OPEN** — Recognized basic ISO datetime revisions bypass the snapshot cutoff |
| P1-08 | **OPEN** — Post-commit journal cleanup failure can destroy committed evaluation bytes |
| P2-01 | **CLOSED** — All 24 rotation-specific orders verified |
| Grouped missing-mask regression | **CLOSED** — Independent numerical equivalence verified |
| Native POSIX isolation test | **IMPLEMENTED** — Native execution pending |

No additional independent P0/P1 finding outside these three unresolved categories was established.

**Fix Cycle 2 is not cleared for Tier-W acceptance.** Resolve the mechanism-identification failure and the two remaining custody defects while preserving the frozen Stage 3B model, primary hierarchy, G3 criteria and adverse-result stopping rule.

```text
AUDIT_VERDICT: FAIL_HAS_P0
OPEN_P0_COUNT: 1
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 0
IMMUTABLE_FILES_UNTOUCHED: YES
SEALED_DATA_BOUNDARY_INTACT: YES
```
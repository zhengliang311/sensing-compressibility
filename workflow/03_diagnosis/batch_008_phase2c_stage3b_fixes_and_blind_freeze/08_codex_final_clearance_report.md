# Round 8 Tier-L Final Clearance Audit

**Verdict — FAIL_BLOCKER.** All mandatory Cycle 2 reproduction tests passed. Two additional P1 defects remain reproducible in the public service-projection and Stage 3B training paths. I found no remaining P0 blocker.

## 1. Independent offline verification

| Verification | Result |
|---|---|
| Branch | `main` |
| HEAD | `932003a95f594db1ae4953b609c7f16255e73364` |
| Reviewed range | `9dd524a3..932003a9` |
| Cycle 2 delta | 5 files, +392/−57 |
| Python / PyArrow | 3.13.12 / 23.0.1 |
| BLAS | Single-threaded |
| Complete 13-module pytest suite | **559 passed, 18 deselected, 0 failed, 0 skipped** |
| Pytest exit / runtime | **0 / 265.31 seconds** |
| Round 7 Tier-W probes | **Exit 0** |
| `git diff --check` | **Exit 0** |

## 2. Remaining P1 findings

### P1-01 — A standardized training scale still permits physical-error substitution

[scaling_protocol.py:128–164](sensingcompress/v2/scaling_protocol.py#L128)

The prescribed labelled and unlabelled physical-only challenges now pass. However, the new rejection condition requires both standardized fields to be absent.

I reproduced a remaining failure using production-generated synthetic TAMU records. I combined the native rotation descriptor with the default unlabelled physical projection of its corresponding canonical curve. This restored `standardized_baseline_scale` without supplying standardized observations.

The public helper accepted standardized reprojection. Both outcome sets subsequently scored under the **same externally committed freeze**.

| Standardized outcome | Canonical | Reprojected |
|---|---:|---:|
| Estimable targets | 3 | 3 |
| Zero-budget hits | 0 | **3** |
| Numerically scored targets | 3 | **0** |

The frozen identities remained identical. Only the error arrays differed.

**Required correction.** When an unlabelled record contains generic `errors`, require actual `standardized_errors` before standardized projection. Preserve descriptor-only projection and correctly labelled standardized records.

### P1-02 — An unestimable lower-panel rotation aborts Stage 3B freezing

[scaling_protocol.py:1073](sensingcompress/v2/scaling_protocol.py#L1073) · [First-hit extraction](sensingcompress/v2/scaling_protocol.py#L670)

The requested L2 target-side correction works correctly. The corresponding training-side path remains incomplete.

I constructed nested synthetic EEA L0/L1/L2 panels with zero observed validation sentinel cells in L1 rotation 1. The mechanistic producer and service splitter correctly marked that rotation unestimable.

Passing their unmodified outputs into `export_frozen_predictions_suite()` produced:

```text
ValueError: Each budget needs a finite error and threshold
```

| Challenge | Result |
|---|---:|
| Training records per requested slice | 6 |
| Estimable training records per slice | 5 |
| Successful slices with unmodified producer output | **0/12** |
| Successful slices after diagnostic exclusion of unavailable rows | **12/12** |
| L2 validation opens | 0 |

This case is reachable because the [Stage 3A materializer](scripts/v2/materialize_stage3a_hpc.py#L146) determines eligibility from training observations.

**Required correction.** Preserve all training identities for split and exposure verification, exclude explicitly unestimable observations before first-hit extraction, and report their indices and denominators. Reject genuinely empty training slices explicitly.

## 3. Mandatory Cycle 2 challenges

### P0-01 — Closed

I replaced the committed synthetic validation archive with sevenfold-scaled 2023 observations, separately updated its manifest commitment, and independently withdrew the panel from the active manifest.

| Prescale mode | Replaced archive | Changed commitment | Withdrawn panel | Authorized |
|---|---|---|---|---|
| `mechanistic` | Rejected | Rejected | Rejected | Passed |
| `option-a-d4` | Rejected | Rejected | Rejected | Passed |
| `grouped-d4-canary` | Rejected | Rejected | Rejected | Passed |
| `d4-diagnostics` | Rejected | Rejected | Rejected | Passed |

All 12 rejection cases produced **zero `_validation()` calls**. Archive replacement required one digest read per mode. Withdrawal and commitment mismatch produced zero validation-file opens.

### P1-01 — Original reproduction closed

| Challenge | Result |
|---|---:|
| Labelled physical-only reprojection rejected | 15/15 |
| Unlabelled physical-only reprojection rejected | 15/15 |
| Canonical physical projection | 15/15 |
| Canonical standardized projection | 15/15 |

The additional descriptor-join failure remains open.

### P1-02 — Original target-side reproduction closed

| Quantity | Missing rotation 1 | All rotations missing |
|---|---:|---:|
| `n_targets` | 3 | 3 |
| `n_unestimable` | 1 | 3 |
| `n_estimable` | 2 | 0 |
| `n_scored` | 2 | 0 |
| Unestimable indices | `[1]` | `[0,1,2]` |
| Scored indices | `[0,2]` | `[]` |

No `TypeError` occurred. Missing outcomes retained their identities and were excluded from censoring. All ten models reported the correct denominators. The completely unavailable slice returned null loss summaries and serialized successfully.

### P2-01 — Closed

The independent TAMU fixture reproduced the ordering discrepancy between `bus_0, bus_10, bus_11` and matrix-order `bus_0, bus_2, bus_3`.

- Authorized Option A passed all three rotations.
- Grouped D4 canary and D4 diagnostics passed.
- All five D4 outputs preserved the committed sentinel identities and installation prefixes.
- All **16/16** altered membership, duplicate candidate, held-site and installation-order challenges were rejected with **zero validation-file opens**.

## 4. Cycle 1 regression verification

| Regression challenge | Independent result |
|---|---|
| Nested EEA L0/L1/L2 rehearsal | 146 / 368 / 725 sites |
| Raw roster / novel targets | 1,960 / 357 |
| Held / candidate sites per rotation | 73 / 652 |
| Prior-site overlap | **0/219** |
| Blind validation opens | **0** |
| Descriptor, prediction and evaluation identities | **36/36 matched** |
| Externally committed scoring | **12/12 slices, 10 models each** |
| Post-freeze identity alterations | **8/8 rejected** |
| Registered `c_sigma` absolute difference | **0.0** |
| Common-size-prior null maximum prediction gap | **0.0** |
| Q3 reversal — infeasible / underbudget / earlier-only / false feasible | **0 / 0 / 1 / 1** |
| USGS OGC retry accounting | **2 pages, 3 attempts** |
| USGS resumed acquisition | **0 pages, 0 attempts** |
| Invalid cached units and excluded dates | Rejected |

## 5. Clearance decision

| Activity | Decision |
|---|---|
| Stage 3B roster and crosswalk preparation | GO |
| Blind L2 descriptor export | GO |
| Definitive roster lock | HOLD pending P1 resolution |
| Real-cohort blinded rehearsal | HOLD |
| Definitive L2 SHA-256 prediction freeze | **HOLD** |
| Stage 3C L2 evaluation | **HOLD** pending remediation, committed external freeze and Tier-W delta verification |
| Phase 2D | **STRICTLY SEALED** |

The next remediation can remain confined to service projection and training-side estimability handling in `scaling_protocol.py`, with regression tests for the two demonstrated failures.

**Audit boundaries.** All execution was offline using disposable synthetic fixtures outside the checkout. No repository edits, commits, network requests, SSH connections, scheduler operations or real sealed-data access occurred. The pre-existing workflow changes remained untouched.

AUDIT_VERDICT: FAIL_BLOCKER
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
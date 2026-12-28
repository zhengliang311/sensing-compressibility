# Round 10 — Tier-L Post-Fix Forensic Re-Audit

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 0
PHASE2D_DATA_ACCESS: SEALED
```

**Fix Cycle 1 closes five of seven findings.** All 319 requested tests pass. Independent synthetic probes identified two remaining P1 defects, including a G3 calibration inconsistency that can reverse the decision outcome.

| Audit reference | Verified value |
|---|---|
| HEAD | `f3a71fb93f7027f9dc3307b153051b6c4c8a7c8d` |
| Local environment | Python 3.13.12, PyArrow 23.0.1 |
| Repository modifications | None |
| External downloads | 0 |
| Real `val.npz` files opened | 0 |

## 1. Finding closure

| Finding | Status | Independent verification |
|---|---|---|
| P0-01 | **CLOSED** | Archived ready transitions, immutable custody, terminal history and recovery chronology pass. |
| P1-01 | **CLOSED** | Primary digest binding enforced. Both production parity receipts verified. |
| P1-02 | **CLOSED** | Both exact CDF ties and neighboring non-ties behave correctly. |
| P1-03 | **OPEN** | Exact coordinate tolerance can incorrectly reject valid reports. |
| P1-04 | **OPEN** | Final grids are validated, but noncanonical calibration grids remain admissible. |
| P2-01 | **CLOSED** | Seven-method frontiers, equal-field aggregation and undefined rates verified. |
| P2-02 | **CLOSED** | Corrected `phase2b.py` included in all 16 frozen-file comparisons. |

## 2. Remaining findings

### P1-03 — Inclusive coordinate tolerance incorrectly rejects valid reports

[phase2d_e1_harness.py:192](sensingcompress/v2/phase2d_e1_harness.py#L192) constructs floating-point coordinate bounds directly.

Two normalized synthetic FM12 reports sharing `Station_ID=AS000000001` reproduced the defect using both documented coordinate spellings.

```text
Registered latitude   -34.999
Reported latitude     -34.998
Exact decimal offset   0.001
Computed upper bound  -34.998000000000005
ValueError: Report coordinates disagree with registered physical epoch; relocation reconciliation required
```

The reverse direction also fails.

| Coordinate difference | Observed result |
|---|---|
| 0.0009° | Accepted |
| 0.001° at the reproduced boundary | Incorrectly rejected |
| 0.0011° | Rejected |
| 0.01° and 13° | Rejected |
| Partial, NaN or infinite | Rejected |

**Required correction:** Apply numerical tolerance to the absolute coordinate differences while retaining finite-coordinate enforcement. Add the demonstrated three-decimal regression case.

### P1-04 — Noncanonical calibration budgets can reverse G3 acceptance

[freeze_g3_policies, line 489](sensingcompress/v2/phase2d_e1_harness.py#L489) validates the final budget grid. The six individual calibration records retain independently supplied `budgets`.

The underlying [budget alignment](sensingcompress/v2/phase2c_controls.py#L268) accepts partial matches across origins. Consequently, a mismatched origin can lose calibration support at particular budgets without invalidating the freeze.

I reproduced this with `N=300`, `C=270`, holding every numerical input fixed and changing only the first calibration period's budget labels.

```text
Canonical C-grid
[1,2,5,10,13,20,27,40,54,81,135,189]

Noncanonical N-grid
[1,2,5,10,15,20,30,40,60,90,150,210]
```

Both freezes and subsequent evaluations were accepted.

| Synthetic G3 result | Six canonical origins | One N-based origin |
|---|---:|---:|
| Option B declarations | 3,240 | 3,888 |
| Achievable queries | 3,888 | 3,888 |
| Success coverage | 0.833333 | 1.000000 |
| False-abstention rate | 0.166667 | 0.000000 |
| Delete-one stability | True | True |
| **G3 passed** | **False** | **True** |

The synthetic decision reverses despite identical measurement and forecast arrays.

**Required correction:** Validate every calibration origin's budget grid against the registered rotation capacity before policy fitting. Add mixed-grid rejection tests.

## 3. Frozen scientific and historical integrity

All requested Git comparisons passed. Baseline and HEAD file existence were independently verified.

```text
745e96da..HEAD  16/16   diff bytes=0  exit=0
283c62d4..HEAD 471/471  diff bytes=0  exit=0
d5759e8a..HEAD    1/1   diff bytes=0  exit=0

Tracked working-tree diffs for all three groups: 0 bytes
Round 10 tracked working-tree diff: 0 bytes
```

Historical file counts by batch:

```text
001–009: [27, 46, 54, 71, 76, 45, 74, 47, 31]
```

The exposure registry and all 16 real frozen scientific files remain unchanged.

## 4. Successful independent probes

### P0-01 — Release lifecycle

[Registry implementation](sensingcompress/v2/phase2d_registry.py#L391)

```text
ready -> ready      True  immutable fields=13  identical=True
ready -> completed  True  immutable fields=13  identical=True
ready -> failed     True  immutable fields=13  identical=True

Valid synthetic manifests: 8/8 accepted
Invalid synthetic manifests: 44/44 raised ValueError
```

All 26 individual immutable-field mutations across both terminal transitions were rejected. Prior terminal mutations, non-trailing ready records, invalid failure details and premature recoveries were also rejected.

```text
Recovery start earlier: ValueError
Recovery start equal: ValueError
Attestation earlier: ValueError
Attestation exactly at predecessor start, later scoring: True
```

Exact chronology error:

```text
Recovery must follow its predecessor's score start
```

### P1-01 — Primary freeze binding and parity

The [adapter](sensingcompress/v2/phase2d_adapter.py#L200) and [CLI](scripts/v2/verify_phase2d_preregistration.py#L99) enforce the required production default.

```text
Default synthetic digest: ValueError
None / empty / 63-hex / 65-hex / non-hex: ValueError
Synthetic CLI without explicit opt-in: rejected
Synthetic CLI with explicit opt-in: passed
```

The primary digest agrees with the Round 8 freeze summary, Round 9 verification ledger and Round 10 specification.

```text
80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde
```

| Receipt field | [GPU2 v2](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt_v2.json) | [GPU1 original](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt.json) |
|---|---:|---:|
| Status | passed | passed |
| Model-target pairs | 1,800 | 1,800 |
| Log probabilities | 0.0 | 1.7763568394002505e-15 |
| Probabilities | 0.0 | 1.1102230246251565e-16 |
| No-hit probability | 0.0 | 0.0 |
| Achievability | 0.0 | 0.0 |
| Expected log budget | 0.0 | 8.881784197001252e-16 |
| NPZ access | blocked | blocked |
| NPZ files opened | 0 | 0 |

The local Scheduleurm queue independently confirmed:

```text
t49808 node=gpu2 status=done exit_code=0
launcher exit-status sentinel recorded rc=0
is_production_primary_freeze=true
```

The recorded command used the default primary digest without an override. The earlier GPU1 chained task `t49801` exited `1` during retrospective verification. Its primary arithmetic receipt remains valid.

### P1-02 — Discrete quantiles

Exact independent outputs:

```text
C=380, eps_ratio=0.25
F(10)=0.04999999999999994
{'lower': 10.0, 'upper': None, 'open_tail': True}

F(5)=0.9500
{'lower': 1.0, 'upper': 5.0, 'open_tail': False}

F(5)=0.9499
{'lower': 1.0, 'upper': None, 'open_tail': True}

F(5)=0.9501
{'lower': 1.0, 'upper': 5.0, 'open_tail': False}

F(10)=0.0499
{'lower': 19.0, 'upper': None, 'open_tail': True}
```

### P2-01 — G3 frontier reporting

The canonical final grids passed at capacities `270, 271, 340, 380`, with maximum budgets `189, 189, 238, 266`. Both freezing and evaluation rejected all six tested invalid final grids.

```text
Frontier lengths: [7, 7, 7, 7]
```

Independent unequal-denominator replay:

```text
ff_rate=0.0
fa_rate=0.05555555555555555
success_coverage=0.9444444444444443
declarations=3564
achievable=3780
```

Undefined-denominator probe:

```text
ff_rate=None
fa_rate=None
success_coverage=None
all_variables_feasible=False
```

## 5. Mandatory live verification

### Registry and specification

Both complete local JSON outputs matched their archived GPU2 receipts exactly.

```text
check-registry exit=0
status=ok
entry_count=15
rejected_strict_requests=10
registry_sha256=ea1c02657514215b0dfbafa21f8d232b0d41a1d9c7ce764f5e2936d2c1b94e53

check-e1-spec exit=0
status=passed
access=sealed
spec_sha256=767c5c33e8621fb1482f83b2d44898c522cc038070f14abac3ad873d76b395b4
document_sha256=036ede2cd75a7f136972695f2cf46eccc54f7c88b0e1f69a89e8d588e184ba41
upstream_release_verified=true
synthetic_eligible=300
training_ticks=11688
evaluation_ticks=8768
synthetic_infeasibility=infeasible_insufficient_common_sites
eligible_count=0
```

All four NOAA GHCNh v1.1.0 documentation pins remain unchanged and agree with the original documentation brief and preregistration.

[Exact registry JSON](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/check_registry_receipt.json) · [Exact E1 JSON and four NOAA digests](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/check_e1_spec_receipt.json)

### Pytest

Local execution used single-threaded BLAS, the prescribed PyArrow `PYTHONPATH`, disabled plugin autoload, disabled bytecode generation and disabled pytest caching.

```text
........................................................................ [ 22%]
........................................................................ [ 45%]
........................................................................ [ 67%]
........................................................................ [ 90%]
...............................                                          [100%]
319 passed in 40.29s
pytest exit=0
```

[Archived GPU2 Linux Python 3.10 receipt](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/linux_py310_pytest.txt):

```text
319 passed in 18.73s
```

The fix report's 362-test count includes the additional 43 Stage 3C regression tests.

## 6. Sealed gate and evidence limitations

```text
Repository filenames examined: 136872
Directory traversal errors: 0
Australian station-year files identified: 0
Round 10 result files: 7
Latest WebTRIS raw filename date: 20240324
Latest PeMS raw filename date: 20260510
External downloads during audit: 0
Locked observational data accessed during audit: 0
Real val.npz files opened: 0
```

No evidence of prohibited Round 10 acquisition was identified. The production prediction suite remained remote. Production parity was verified through retained receipts, digest agreement and Scheduleurm execution records. Historical filesystem evidence cannot establish the absence of every possible past read.

## Final disposition

**The P0 blocker is closed. Two P1 corrections remain necessary before full Tier-L closure.** Preserve the existing Stage 3B freeze, Stage 3C results and exposure registry. Keep Phase 2D observational access sealed.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 0
FULL_FIX_CYCLE_CLOSURE: NO
PHASE2D_DATA_ACCESS: SEALED
```


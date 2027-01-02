# Tier-L forensic audit — `2488d782`

**Verdict: PASS_NO_P0.** Both original P1 defects and both original P2 findings are closed in the implementation. The v1.1 custody amendment preserves the frozen scientific rules. One additional P2 numerical parity exception was independently reproduced.

All **210 offline tests passed**, with exit code **0**.

## 1. Frozen baseline and specification

| Verification | Result |
|---|---:|
| Frozen scientific modules, 18 files | 0 diff bytes |
| Phase 2D specifications and registry, 3 files | 0 diff bytes |
| Historical batches 001–017, 662 tracked files | 0 diff bytes |
| **Combined frozen baseline, 683 files** | **0 diff bytes** |
| WebTRIS specification against `0b7b380e` | 0 diff bytes |
| Canonical specification SHA-256 | Unchanged |
| Specification access | `sealed` |
| Expected implementation and test files changed | 6/6 |
| Unexpected changes outside batch 018 | 0 |

The remaining nine additions are batch 018 review materials, verification attachments, correction records and the release authorization record.

The verified canonical specification SHA-256 is:

```text
027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224
```

## 2. P1-01 and P2-02 — D2 numerical stability

**Both original findings are closed.**

I independently executed the Tier-W fixtures against the updated `_tikhonov()` implementation.

| Synthetic chain | First-row prediction under both masks | Maximum change | Warnings |
|---|---|---:|---:|
| `[1e-10, 1e-12, 1.0]` | `[0.9949386814, -2.573503e-08]` | 0.0 | 0 |
| `[1.0, 1e-14, 1.0]` | `[0.9999999999999951, 0.0]` | 0.0 | 0 |

All predictions were finite and bounded.

| Additional verification | Maximum absolute error |
|---|---:|
| Random-mask prefix, combinatorial Laplacian | 0.0 |
| Random-mask prefix, normalized Laplacian | 2.220446e-16 |
| Checked-in connected frozen-decoder parity | 4.214407e-13 |
| Checked-in disconnected frozen-decoder parity | 6.643575e-13 |

Independent execution tracing of [the recovery tests](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/tests/test_phase3_d4_scalable.py#L521) confirmed:

- Initial weak-edge pruning genuinely executed.
- Both deliberately corrupted dense solutions triggered rejection through their respective gain and residual checks, followed by stronger pruning and successful sparse recovery.
- A genuine dense `lstsq` solution was accepted for the failed row while preserving the successful sparse row.
- Both ill-conditioned Schur completion and deliberately corrupted completion triggered direct recovery.

### New P2 finding — absolute parity tolerance

The requested `1e-12` parity bound does not hold for every supported well-conditioned input.

Using the connected graph from [the existing parity test](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/tests/test_phase3_d4_scalable.py#L595), with the same regularization and sensor ordering:

```python
mask = [[False, True, False, False, False],
        [True,  True, True,  True,  True]]

z = [[0., 1.2, 0., 0., 0.],
     [1., 1.,  1., 1., 1.]]
```

| Quantity | Result |
|---|---:|
| Frozen decoder, row 0 target 10 | 2.3698101189762784 |
| Updated decoder, row 0 target 10 | 2.3698101189773455 |
| Previous revision parity error | 9.383605e-13 |
| Updated revision parity error | **1.067146e-12** |
| Updated prefix change | 2.220446e-16 |
| Schur condition number | 30.23 |

This is a reproducible floating-point tolerance exceedance. The original later-mask instability remains resolved. I classify it as **P2**, with no demonstrated empirical score impact.

## 3. P1-02 and P2-01 — raw-reader integrity

**Both findings are closed.**

All independently executed reader probes produced the required outcomes.

| Probe | Actual outcome |
|---|---|
| Daily slot `96` | `ValueError` |
| Daily slot `-1` | `ValueError` |
| Missing second site report | `ValueError` identifying `webtris::22` |
| Wrong-window `1999-12-31` report | `ValueError` |
| Genuine blank in-window volume | Accepted as `NaN` |
| Two matching in-window reports | `ValueError` |
| DEV and target reports together | Correct target selected in both filename orders |
| Missing EPA annual archive | `FileNotFoundError`, including with inactive-site opt-in |
| Missing EPA site under default settings | `ValueError` |
| Explicit EPA inactive-site opt-in | Accepted with exact provenance |

The persisted EPA manifest correctly distinguished the absent site `epa::06-001-0022` from the present but entirely blank site `epa::06-001-0033`. Both had zero observed measurements.

## 4. Tier 3B amendment v1.1

**Syntactic-only verification passed.**

The complete custody diff changes exactly four existing functions and adds one helper.

| Function | Verified change |
|---|---|
| `_interval` | Ending syntax and bin-containment validation |
| `_http_telemetry` | New aggregate counter initialization |
| `_reports` | Request, retry, status, page and empty-response counting |
| `_fetch_site` | Telemetry forwarding and one-argument mock compatibility |
| `acquire` | Aggregate telemetry and UTC timestamp persistence |

The other **43 existing functions remain source-identical**.

### Interval and calendar verification

I independently exercised all 86,496 slot/ending combinations covering offsets `0..900` across all 96 slots, 190 adjacent out-of-bin combinations, and all 86,401 ending-only second positions from `00:00:00` through `24:00:00`.

All matched the written amendment, including the permitted ending-only offsets `840` and `899`, midnight conventions, truncated DEV endings and invalid-time rejection.

The guarded synthetic replay also passed.

| Calendar evidence | Verified result |
|---|---:|
| Synthetic wire rows | 8,736 |
| Pre-UTC BST rows discarded | 4 |
| Excluded payload lookups | 0 |
| Excluded CSV records | 0 |
| Retained UTC rows | 8,732 |
| Operational blocks | 2,880 + 2,880 + 2,972 |

The four discarded timestamps were precisely `2024-03-31T23:00`, `23:15`, `23:30` and `23:45 UTC`.

`london_to_utc`, `_authorized`, `_offline`, POSIX `0444/0555` sealing, Tier 3 placements, decoder selection and scoring logic remain unchanged.

### Request telemetry

The actual synthetic `custody_audit.json` contained the expected aggregate counters.

| Field | Verified value |
|---|---:|
| `http_requests_total` | 8 |
| `http_retries_total` | 3 |
| `pages_fetched_total` | 3 |
| `empty_204_sites` | 3 |
| HTTP 200 / 204 / 503 | 4 / 1 / 1 |
| Connection or timeout errors | 2 |

UTC start and finish timestamps were valid and ordered. No response bodies or excluded-row values appeared in the audit. One-argument `_reports` mocks worked correctly.

**New Tier-W custody source pin, LF-normalized SHA-256:**

```text
9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c
```

## 5. Full offline Phase 3 execution

Executed with the project virtual environment using Python 3.11.15 and `python -B -m pytest`, with repository cache writes disabled.

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Australia export | 8 | 0 | 0 |
| D4 scalable | 56 | 0 | 0 |
| Fault robustness | 21 | 0 | 0 |
| Robustness windows | 52 | 0 | 0 |
| Tier 3 WebTRIS | 73 | 0 | 0 |
| **Total** | **210** | **0** | **0** |

**Exit code 0. Elapsed time 60.23 seconds.**

## Audit boundaries

HEAD remained `2488d782ba51a87688de410568592d7155efa5b7`. Pre-existing modified and untracked workflow files were preserved. No repository files were modified by this audit. Temporary synthetic fixtures were removed.

No SSH, HPC, online WebTRIS access or empirical recomputation occurred. Historical D2 score reconciliation and the full empirical 18-panel source audit remain outside this verification. This verdict establishes code-level closure and amendment integrity, without granting renewed acquisition authorization.

## Required structured verdict

```text
FROZEN_BASELINE_DIFF_BYTES_VS_8852264C: 0
SPEC_SHA256_UNCHANGED: true
CUSTODY_PY_LF_SHA256: 9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c
P1_01_CLOSED: YES
P1_02_CLOSED: YES
V1_1_SYNTACTIC_ONLY_VERIFIED: YES
OFFLINE_TESTS_PASSED: 210
OFFLINE_TESTS_FAILED: 0
OFFLINE_TESTS_SKIPPED: 0
P0_COUNT: 0
P1_COUNT: 0
P2_COUNT: 1
TIER1_V1_1_VERDICT: PASS_NO_P0
```


# Round 6 Final Tier-L Clearance

**PASS.** Both P0 findings and all seven P1 findings are closed within the requested verification scope.

Verified commit `48ee1b08` against `349c550c`, covering 12 changed files, 1,269 insertions and 273 deletions.

## 1. P0 clearance

| Finding | Status | Independent verification |
|---|---|---|
| P0-01 | **Closed** | Protocols 4 and 5 passed guarded-buffer tests with zero signal or graph buffer reads. Unsupported payloads returned `unresolved_requires_static_metadata`. No full `pickle.load` fallback. |
| P0-02 | **Closed** | Five calendar counterexamples passed with zero prohibited file opens or out-of-window flow conversions. April 27 midnight correctly entered validation. Inclusive training cutoff was `2026-04-26 23:55:00`. |

Source reviewed in [audit_hpc_aliases_and_exposure.py](./scripts/v2/audit_hpc_aliases_and_exposure.py), lines 126–218, 257–319 and 322–389.

## 2. P1 clearance

| Finding | Status | Independently verified result |
|---|---|---|
| P1-02 | **Closed** | Explicit-index and record-only losses matched exactly. Inconsistent outcome metadata was rejected. |
| P1-04 | **Closed** | Zero placement differences for both policies at both requested block sizes. |
| P1-06 | **Closed** | Seven-sensor replay and Option B upper bounds remained bit-identical after the capped three-sensor perturbation. |
| P1-08 | **Closed** | All four producer registry formats and five fallback fields passed. Missing registries returned `unknown_missing_station_ids`. |
| P1-09 | **Closed** | Exact synthetic cohort intersections were 2/2, 1/3 and 2/4. Exposure was confined to 2022. The 2023–2024 window remained `SEALED_ELIGIBLE`. |
| P1-10 | **Closed** | Production eligibility retained the varying 3,629/4,032 station and rejected the 3,628-observation, constant and singleton stations. |
| P1-11 | **Closed** | Simulated `StringDtype` constructor incompatibility produced `unreadable_pandas_compat`, preserved the error and allowed subsequent panels to succeed. |

### Numerical counterexamples

| Quantity | Verified result |
|---|---:|
| Hazard loss, both interfaces | 0.17835033241478027 |
| AFT loss, both interfaces | 0.026809696825200412 |
| `P2_phys` placement differences, blocks 17/512 | 0/70, 0/70 |
| `P2_std` placement differences, blocks 17/512 | 0/70, 0/70 |
| Maximum placement-service RMSE difference | 6.94e-18 |
| Seven-sensor replay, before/after | 1.530586 / 1.530586 |
| Replay Option B upper, before/after | 1.473164 / 1.473164 |

The three-sensor replay changed from `2.700914` to `14.669614`, confirming that the perturbation genuinely affected the intended observation.

## 3. Minor fixes and hygiene

- **Passed** — positional Series date extraction, JSON `null` and malformed sidecar handling.
- **Passed** — zero-panel exit codes were `0` for flexible mode, `1` with `--require-found`, and `1` for the simulated default HPC root.
- **Zero** introduced credentials or secret literals identified across all 1,269 added lines.
- **Zero** changes to `batch_001` through `batch_005`.

## 4. Verification boundaries

The selective reader reconstructs the complete permitted `coords` DataFrame, including precomputed EPA/EEA completeness and gap metadata. I confirmed that these fields are read but unused by the audit. Guarded measurement and derived-graph buffers remained untouched.

Verification used local source inspection and in-memory synthetic fixtures. Actual HPC compatibility and real cohort counts remain unverified. I did not rerun the reported 270-test suite, modify files, contact remote servers or execute real-data experiments.

**Release recommendation:** Proceed with the scoped HPC metadata audit. No further corrective patch is required for the nine reviewed findings.

AUDIT_VERDICT: PASS_NO_P0  
OPEN_P1_COUNT: 0


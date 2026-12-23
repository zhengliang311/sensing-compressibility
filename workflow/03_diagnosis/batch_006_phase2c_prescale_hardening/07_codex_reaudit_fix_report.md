**All 2 P0 findings, 7 open P1 findings and 3 minor findings are closed in synthetic verification.**

### Verification results

| Test suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Three Round 6 files | 98 | 0 | 0 |
| Full offline v2 suite | 270 | 0 | 0 |

Both runs exited successfully. All 236 existing tests passed, alongside 34 new regression cases. The full suite deselected nine tests under `-k "not real"`.

### Counterexample results

| Finding | Verified result |
|---|---|
| P0-01 | Zero guarded signal or graph buffer reads under pickle protocols 4 and 5. Unsupported payloads returned `unresolved_requires_static_metadata`. |
| P0-02 | Zero prohibited file opens. April 13/27/28 produced 1 training and 2 validation rows. April 13/27 produced 1 and 1. |
| P1-02 | Identical record-only and explicit-index losses of `0.17835033241478027` for hazard and `0.026809696825200412` for AFT. |
| P1-04 | **0/70 placement differences** for both policies at block sizes 17 and 512. Maximum RMSE difference `6.94e-18`. |
| P1-06 | Seven-sensor replay `1.530586` and Option B upper bound `1.473164` remained byte-identical after perturbing the capped three-sensor error. |
| P1-08 | Two identical EPA registries yielded two shared components and two propagated L0 exposures. Missing IDs returned `unknown_missing_station_ids`. |
| P1-09 | Synthetic prospective cohort intersections were 2/2, 1/3 and 2/4 for L0, L1 and L2. Both 2024 caches remained `SEALED_ELIGIBLE`. |
| P1-10 | Only the varying station with 3,629/4,032 training observations qualified. The 3,628-observation and constant stations were excluded. |
| P1-11 | Simulated `StringDtype` incompatibility returned `unreadable_pandas_compat` with the original error and reader guidance. Subsequent panels passed. |

All three minor regressions passed, including Series date indexing, invalid JSON sidecars and strict zero-panel exit handling.

### Deliverable

[Round 6 closure report](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/07_codex_reaudit_fix_report.md)

### Verification boundaries

The replay regression uses the repository’s seed-4 river fixture because the audit omitted its generating parameters. Nine selected legacy tests used temporary synthetic splits. Archived split integrity and actual HPC compatibility remain unverified.

No remote jobs, real-data experiments, locked confirmation windows or `batch_001`–`batch_005` artifacts were touched.


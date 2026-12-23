**All seven P1 findings and both actionable P2 findings are fixed.** Deterministic regression tests were added for every audit counterexample.

### Verification

| Test suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Three Round 6 files | 63 | 0 | 0 |
| Full offline v2 suite | 235 | 0 | 0 |
| Inline audit verification | 1 | 0 | 0 |

All commands exited successfully. The full suite included nine deselections under `-k "not real"`.

### Counterexample results

| Finding | Verified result |
|---|---|
| P1-01 | Canonical and legacy curves emitted separately, including anchors beyond legacy caps. |
| P1-02 | First hit correctly maps to budget 5, positive index 0. |
| P1-03 | Leaking provider fold rejected. All four transfer schemes enforce isolation. |
| P1-04 | Maximum layer difference `1.36e-15`, zero placement flips, zero RMSE difference. |
| P1-05 | CSR covariance difference `1.28e-15`. All 48 Q3 decisions matched. |
| P1-06 | No cross-budget contamination. Missing origins explicitly recorded. |
| P1-07 | The 13.6887 GiB case correctly fails strict qualification under a 12 GiB allowance. |
| P2-01 | Three extrapolated steps recorded. Achievability changes from 38.08% to 49.57%. |
| P2-02 | Direct bound, decision and layout comparison counters verified. |

Chunked training preparation matched the original numerical formula exactly, with maximum absolute difference `0.0`.

### Modified files

- `sensingcompress/v2/` — `scaling_protocol.py`, `exposure_ledger.py`, `representation.py`, `placement.py`, `phase2c_controls.py`, `data_loading.py`, `phase2a.py`
- `scripts/v2/` — `benchmark_phase2c_d4_and_l2.py`, `run_phase2c_prescale_diagnostics.py`
- `tests/` — all three requested Round 6 regression files.

### Verification boundaries

Nine selected legacy tests normally read archived development splits. I used temporary synthetic fixtures matching their expected dimensions, calendars and coverage to maintain the synthetic-only restriction. Archived split integrity therefore remains unverified.

Full-scale RAM consumption remains unmeasured. Sparse parity now requires at least eight training rows for chronological selection and calibration.

No locked payloads, historical diagnosis batches, real-data experiments, remote connections or Scheduleurm jobs were touched. The pre-existing workflow changes remain untouched.


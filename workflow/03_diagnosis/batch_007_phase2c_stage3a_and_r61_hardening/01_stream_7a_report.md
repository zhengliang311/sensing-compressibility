Implemented both Round 6.1 fixes within the **three-file whitelist**.

### Verification

| Suite | Passed | Failed | Skipped | Deselected |
|---|---:|---:|---:|---:|
| Scaling and exposure | 81 | 0 | 0 | 0 |
| Full offline v2 | 284 | 1 | 0 | 9 |

### Numerical results

The new regularized count- and interval-aware hazard produced the following forecasts for 9,000 candidates after training on the eight specified networks.

| Synthetic law | Target budget | Predicted probability |
|---|---:|---:|
| Constant count | 20 | **0.99999824** |
| Floor-rounded 20% | 1,800 | 0.99987901 |
| Continuous 25% | 2,700 | 0.99723412 |
| Sublinear \(2\sqrt{N}\) | 450 | 0.9999999999999987 |
| Floor-rounded 70% | 6,300 | 0.99999870 |

Astra Pro’s counterexample improved from `P(20) = 0.0067` to **`0.9999982395272285`**. The new `P(first positive)` is `4.42 × 10⁻⁷⁸`.

The budget ceiling, positive-grid `floor_hit`, exposure guards, canonical identity separation, four null comparators, byte-identical prediction freeze, tamper detection, and scoring without refitting all passed.

### Remaining issues

- **Full-suite blocker.** [The existing mechanism test](tests/test_v2_phase2c_prescale_mechanisms.py#L491) requires budget 20 for 20 candidates. The mandatory 70% ceiling requires 14. I independently verified the 14-sensor RMSE as `0.8571393009931851`. Updating that conflicting test requires authorization beyond your whitelist.
- The existing TAMU audit script still retries mixed quantities under one ladder ID. The corrected guard rejects that retry.
- Additional sensitivity testing found that an unrounded 20% threshold can forecast the next grid point when training fractions fall between integer counts. The canonical floor-rounded law passes.

Only the three authorized files changed. Verification used temporary synthetic fixtures. No remote jobs, real-data jobs, locked windows, or batch artifacts were modified.

**Full verification closure remains pending the conflicting test update.**
**All seven audit findings are closed within the requested scope.** Both P0 blockers, both P1 integrity gaps and all three P2 items have been fixed.

### Verification

| Check | Result |
|---|---:|
| Round 1 tests | 41/41 passed |
| Round 2 tests | 42/42 passed |
| Combined pytest | **83/83 passed** |
| Split SHA-256 verification | 18/18 matched |
| End-to-end runtime | **380.993 s, exit 0** |
| Independent Stage B+C restart | Both exit 0 |
| Sealed artifacts | 168/168 matched |
| CSV reconciliation | 28 files, 6,581 rows, 101,695 fields |
| Discrepancies / NaN / Inf | **0 / 0 / 0** |
| EPA Laplacian maximum difference | **0.0** |

All 101,647 non-runtime fields remained identical after restart.

### PeMS obs100

Physical RMSE at 472 requested installations.

| Rotation | Effective budget | Unguarded | Suppression only | Guarded primary |
|---|---:|---:|---:|---:|
| 0 | 312 | 38.7379 | 21.4685 | **19.0822** |
| 1 | 311 | 78.2394 | 21.1365 | **19.8741** |
| 2 | 309 | 183.3770 | 24.7938 | **22.2321** |

The guarded primary fit selected covariance weight 0.15. Both diagnostic controls retained the original 0.40 weight. All original sentinels and adverse diagnostic results were preserved.

### EPA prospective parity

The training-only 20% criterion selected **1,160 sites**, including 687 historical members. The historical residual-gap filter would reduce this to 816 sites.

| Metric | Historical | Prospective |
|---|---:|---:|
| Adaptive bandwidth K | 523 | 921 |
| Adaptive retention | 0.93592 | 0.91792 |
| Equal-weight retention | 0.93362 | 0.92152 |
| P2_phys RMSE | 3.63685 | 3.92195 |
| P2_std RMSE | 3.47882 | 3.85813 |
| MI RMSE | 3.73379 | 3.95110 |
| Legacy QR RMSE | 3.87213 | 4.05506 |
| Random RMSE | 3.78788 | 4.06483 |

The prospective cohort and graph were frozen before accessing 2022 observations. Historical panels retain their disclosed membership limitations.

Round 1, legacy directories and locked final test windows remained untouched.

**Regenerated artifacts**

[Summary](./workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/round2_summary.md) · [Execution record](./workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/execution.json) · [EPA parity](./workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/prospective_cutoff_parity.csv) · [PeMS diagnostic](./workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/pems_support_diagnostic.csv)


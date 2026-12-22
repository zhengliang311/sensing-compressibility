**Phase 2B pre-flight polish is complete.** All three P1 findings passed synthetic verification.

| Finding | Before | After |
|---|---|---|
| P1-01 | Unsupported 5/101 site weighted 1 | Weight 0, common-target CV enabled |
| P1-02 | MW and kW selected different sensors | Identical placement orders |
| P1-03 | Stale-spike second moment 94.1 | 1.832 with the cap, zero after support exclusion |

Added grouped transformer-bank rotations, directed routing, achieved-width RMSE, equal-site standardized RMSE, and expanded boundary thresholds.

**Verification**

- 90 synthetic tests passed, including all 78 existing tests.
- Exactly 17 real-data tests deselected.
- Zero transformer-bank leakage and zero signed restart drift.
- All five Python files passed compilation and Python 3.10 AST checks.

I selected a 36-step maximum carry limit to keep the spike counterexample below 2.0. D4 verification used fixed, untrained weights. No real-data execution, model training, SSH, or Scheduleurm activity occurred.

[English verification report](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/astra_pre2b_polish_report.md) · [New synthetic tests](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/tests/test_v2_phase2b_polish.py)


**Round 7 Fix Stream A is complete.** All nine assigned audit defects have been addressed on `r7-fix-a`, including the exposure and audit portion of P1-06.

### Verification

| Check | Result |
|---|---:|
| Focused scaling and exposure suite | 114 passed |
| Full offline synthetic suite | **349 passed, 0 failed, 0 skipped** |
| Deselected tests | 18 |
| `git diff --check` | Passed |
| Modified files | Exactly 6 whitelisted files |

Both test runs exited successfully. The full suite used an existing locally cached PyArrow package. No network, SSH, scheduler, or real sealed data access occurred.

### P1-01 — Synthetic recovery

Results for the requested eight training networks and target \(C=9000\).

| Generating law | Expected budget | Predicted probability |
|---|---:|---:|
| Constant 20 | 20 | 0.9999376643874857 |
| floor(0.20C) | 1,800 | 0.999999998561984 |
| Continuous 0.20C | 1,800 | 0.9997408106523225 |
| Continuous 0.25C | 2,700 | 1.0 |
| floor(0.70C) | 6,300 | 1.0 |
| Continuous 0.70C | 6,300 | 0.9996969168376689 |
| 2√C | 450 | 1.0 |
| C^0.75 | 1,800 | 0.9999698180639129 |

All eight laws also passed on the original heterogeneous training panel.

The continuous 70% case correctly produced seven observed hits and one right-censored observation at \(C=786\). The constant-count case assigned only \(5.6442\times10^{-210}\) probability to the first positive budget.

### Other fixes

- **P1-02–04:** Response exclusion, forbidden predictor rejection, complete frozen evaluation identity, and frozen absolute-threshold scoring.
- **P1-05–07:** Exposure-status enforcement, canonical station identities, asymmetric alias resolution, network-specific electrical bus IDs, and shared panel harmonization.
- **P2-04–05:** Historical-test deselection and explicit strict-confirmation and eigenvalue-aware rotation regressions.

**Modeling assumption:** Size-only extrapolation uses bounded elasticity between constant-count and proportional scaling, with parameter regularization and interval-censored likelihood. The reported probabilities establish synthetic recovery. Empirical calibration remains untested.

The working tree contains only the six authorized modifications. No commit was created.
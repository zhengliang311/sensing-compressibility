**All five P1 defects are fixed** on branch `r7-final-a`.

| Defect | Result |
|---|---|
| P1-03 | Native evaluation identity normalized before fitting and verified at scoring. |
| P1-06 | Legacy USGS and WebTRIS identifiers correctly detect transfer overlap. |
| P1-07 | Mixed TAMU MW/pu ladders rejected across all requested identification fields. |
| P1-08/09 | Orthogonal deflation and Rayleigh–Ritz refinement recover missing positive eigenmodes. |
| P1-14 | Empty routing correctly marks physical bandwidth and rewiring unavailable. |

### Numerical verification

The 61-node, six-tributary river tree produced:

| Metric | Dense | Partial / CSR |
|---|---:|---:|
| First positive multiplicity | 5 | 5 |
| K95 | 6 | 6 |
| K_optw | 3 | 3 |
| K_std | 5 | 5 |
| K_phys_only | 6 | 6 |
| Rank-6 retention | 0.9799351341185403 | 0.9799351341185404 |

**Absolute retention difference = 1.11 × 10⁻¹⁶**, below the required 10⁻¹². CSR boundary residual was 6.24 × 10⁻¹⁶.

The regression uses the reported topology with seeded synthetic runoff because the audit omitted its original signal-generation recipe.

### Test results

- Targeted suite — **197 passed**
- Full offline suite — **416 passed, 0 failed, 0 skipped, 18 deselected**
- PyArrow 23.0.1 loaded from the local cache.
- Both 1,600-node sparse regressions passed.
- `git diff --check` passed. Exactly seven whitelisted files modified.

No network, SSH, scheduler or real sealed data access occurred. The separate P0 blockers remain outside this stream.
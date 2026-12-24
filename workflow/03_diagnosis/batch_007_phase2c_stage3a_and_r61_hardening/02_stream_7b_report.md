Implemented **R6.1-P1-03, P1-04 and P1-05** across the nine whitelisted files. Stream 7A files and archived batches remain unchanged.

### Verification

| Test suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Targeted Phase 2C tests | 42 | 0 | 0 |
| Full offline v2 suite | 280 | 0 | 0 |

The full suite used the requested `-k "not real"` selector, with nine tests deselected. Historical development fixtures came from the existing local checkout through a temporary test directory.

### Exact spectral counterexample

The 1,600-node graph exercised the partial `eigsh` branch with 512 requested modes.

| Solver or basis | Resolved K95 | Validation retention |
|---|---:|---:|
| Dense `eigh` | 4 | 0.9999999999999998 |
| Partial `eigsh` | 4 | 0.9999999999999977 |
| `[u, v]` | 2 | 0.9999999999999958 |
| `[v, u]` | 2 | 0.9999999999999958 |

All four satisfy the requested `1e-12` tolerance. The near-degenerate graph also passed, with a maximum projector difference of `3.38e-14`.

### Implementation status

- Both canonical RMSE curves and their training baselines are exported, including zero-budget climatology.
- Dense and CSR scientific runners passed synthetic parity checks across CV, placement, service curves and Q3 decisions.
- The seven-variant grouped D4 canary supports matched D1/D3 comparisons, CPU/CUDA pairing, subset RMSE and signed-weight diagnostics.

**Canary verification:** All 126 synthetic CPU fits completed using three seeds, both budgets and the 80-epoch limit. Seventeen of 42 synthetic LamaH fits reached the epoch cap.

CUDA parity remains unverified because the local PyTorch installation is CPU-only. No remote jobs, real-data experiments or locked confirmation windows were accessed.


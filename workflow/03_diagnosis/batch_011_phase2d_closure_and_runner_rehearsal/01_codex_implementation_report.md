**Round 11 implementation completed. All five Tier-W counterexample groups were rejected with `ValueError`. Both reporting refinements are incorporated.**

`PHASE2D_DATA_ACCESS: SEALED`

### Closure results

| Condition | Implementation | Verification |
|---|---|---|
| P1-01 | Registry pinning, station normalization, exact purpose, training allowlist and atomic multi-unit journal | Passed |
| P1-02 | Complete provenance schema, alias reconciliation, ancillary handling and pre-QC duplicate detection | Passed |
| P1-03 | External forecast binding, shared climatology and target-mask verification | Passed |
| P1-04 | Frozen installation commitments and realized budget validation across all 38 blocks | Passed |
| P1-05 | Distance-constrained rewiring, exact outage intersections and equal rotation weighting | Passed |
| P2-01 / P2-02 | Descriptive Level-2 prior scoring and modern product-vintage framing | Incorporated |

### Verification

**457 tests passed, 0 failed**, in 1,138.49 seconds.

- Registry and E1 specification CLI checks passed.
- All eight Python files passed Python 3.10 AST compatibility checks. Runtime testing used Python 3.13.12.
- The 300-site synthetic lifecycle completed with 108 scored targets, 1,000 usable bootstrap replicates and 15 spatial deletions.
- The 299-site terminal stop, hidden-future byte invariance, concurrent reservation, stale journal rejection, technical recovery and completed-evaluation replay rejection passed.

The synthetic transfer and G1–G4 decisions were negative. All 25 rewiring seeds had insufficient mixing, leaving coupling comparisons unresolved. These outcomes were preserved.

### Updated commitments

| Object | SHA-256 |
|---|---|
| Registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Specification | `53c9b2334c552da8a9f029ffa5b363796d8bd53d296ea1236786ab74f0e9f211` |
| Preregistration | `920226488ab91002f734f9bd0fd4ee4e92ba523195dcc7a59ae46d4ea7d2751b` |

### Changed files

Exactly the eleven whitelisted files were used.

- `sensingcompress/v2/` — `phase2d_registry.py`, `phase2d_e1_harness.py`, `phase2d_runner.py` (new)
- `configs/` — `phase2d_exposure_registry.json`, `phase2d_e1_australia_spec.json`
- `docs/` — `phase2d_e1_australia_preregistration_v1.md`
- `scripts/v2/` — `verify_phase2d_preregistration.py`, `run_phase2d_e1_runner.py` (new)
- `tests/` — `test_v2_phase2d_registry.py`, `test_v2_phase2d_protocol.py`, `test_v2_phase2d_runner_rehearsal.py` (new)

### Preservation and limitations

Git confirmed empty diffs for all 16 frozen scientific files, the adapter, and all 497 tracked historical files through batch 010. The archived GPU2 parity receipt retains its `0.0` maximum error. All four NOAA documentation pins remain unchanged.

No downloads, real Australian station data, real validation NPZ reads or remote dispatches occurred. Cross-host reservation was rehearsed locally using competing processes. Independent release review and actual remote isolation verification remain pending.


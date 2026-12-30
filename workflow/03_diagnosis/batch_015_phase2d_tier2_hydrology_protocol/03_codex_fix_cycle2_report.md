## Round 15 Fix Cycle 2 — PASSED

All four findings and both readiness improvements are implemented. **608 tests passed, 1 skipped, 0 failed.** Tier 2 remains sealed, with zero network, provider, or Tier-2/3 data access.

### Findings resolved

| Finding | Resolution |
|---|---|
| P0-01 | Spatially demeaned positive-mode Q1 and installed-only common-mode comparator |
| P1-03 | Dated revision cutoff and provider acquisition chronology enforced |
| P1-08 | Read-only committed evaluation bytes preserved and recoverable without rescoring |
| P2-01 | Rotation-specific random seeds applied throughout warmup, six calibration origins and final freeze |
| CONUS readiness | Grouped missing-mask ridge solves verified within \(10^{-13}\) |
| Linux readiness | Native non-root POSIX isolation regression added |

### Full-pipeline mechanism regressions

Both audit counterexamples now fail correctly. The positive propagation fixture passes.

| Synthetic signal | Topology p | Downstream NRMSE | Common-mode NRMSE | Verdict |
|---|---:|---:|---:|---|
| Identical | Undefined | 0.365782 | ≈0 | Rejected |
| Identical + IID noise | 18/26 | 0.380684 | 0.103925 | Rejected |
| Downstream traveling wave | 1/26 | 0.239107 | 0.393490 | **Passed** |

The traveling wave beats all four required comparators on both services.

### Mandatory verification

| Command | Exit | Result |
|---|---:|---|
| `check-spec` | 0 | Sealed, 72 primary targets |
| `check-registry-bindings` | 0 | Five DEV receipts verified |
| `check-lamah-clearance --out-json …` | 0 | 230/230 gap members verified, pending Tier-W |
| `run-synthetic-rehearsal` | 0 | 72/72 scored, 25 rewires, 1,000/1,000 bootstrap draws |
| Four-file offline pytest | 0 | **608 passed, 1 skipped in 1,101.54 s** |
| `check-registry` | 0 | 15 registry entries |
| `check-e1-spec` | 0 | Historical specification verified |
| `git diff --stat` | 0 | Only two pre-existing workflow modifications |

The synthetic rehearsal produced 3,780 G3 action rows, 174 escalated declarations and 90,720 complete-block queries.

### Updated SHA-256 pins

**Specification**
```text
33c04af7adff0a4358547f4756ec05a29a236df06372e876fe96fbdf52832c98
```

**Preregistration**
```text
5824aed6e344a10344fbd060177623f9705cc45629b6340a72647ebd71a8bbed
```

### Immutability and remaining qualification

Eight of the ten authorized files required edits. The runner CLI and existing LamaH clearance report remain unchanged.

- Zero changed bytes against the protected historical implementation baselines.
- Zero changed bytes across all 593 tracked files in batches 001–014.
- Zero staged changes.
- Both pre-existing workflow modifications remain identical to their starting diff.

All seven Python files passed Python 3.10 syntax checks. Execution used Windows Python 3.13.12. The single skipped test is the native non-root POSIX isolation test, which still requires Linux execution. Production-scale CONUS performance remains unmeasured.

**Ready for independent Tier-L re-audit.** Tier-W clearance remains pending.
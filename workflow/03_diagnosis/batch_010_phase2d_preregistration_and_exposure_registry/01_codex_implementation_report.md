## Round 10 implementation report

**All 10 whitelisted files created. 212 tests passed in 42.83 seconds. Zero bytes of frozen Stage 3B/3C code changed.**

| Deliverable | Status |
|---|---|
| R10-P1-01 — Positive exposure registry | Implemented and verified across 15 entries |
| Stage 3C reporting sidecar | Verified against all seven source reports |
| R10-P1-02 — E1 Australia protocol | Implemented, including G1–G4 and Level 1 scoring |
| Prediction-only adapter | Synthetic parity passed across 1,800 model-target pairs |
| Archived Stage 3B parity | Pending access to the complete frozen suite |
| Phase 2D data access | **SEALED** |

### Created files

- [Exposure registry](configs/phase2d_exposure_registry.json)
- [E1 Australia specification](configs/phase2d_e1_australia_spec.json)
- [Preregistration document](docs/phase2d_e1_australia_preregistration_v1.md)
- [Registry enforcement](sensingcompress/v2/phase2d_registry.py)
- [Frozen prediction adapter](sensingcompress/v2/phase2d_adapter.py)
- [E1 evaluation harness](sensingcompress/v2/phase2d_e1_harness.py)
- [Verification CLI](scripts/v2/verify_phase2d_preregistration.py)
- [Registry tests](tests/test_v2_phase2d_registry.py)
- [Protocol tests](tests/test_v2_phase2d_protocol.py)
- [Stage 3C reporting sidecar](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c_reporting_sidecar.json)

### SHA-256 digests

| Artifact | SHA-256 |
|---|---|
| Registry | `ea1c02657514215b0dfbafa21f8d232b0d41a1d9c7ce764f5e2936d2c1b94e53` |
| E1 specification | `b8497b371ce54e9294de3058cd33bdfc900aee27701dc73e53f9da325dfcc287` |
| Preregistration document | `210ed1a9eafa4cd0b12b7f971ff18ddcd6f3c14d9181ba3bf3b1461bac02f146` |
| Stage 3C sidecar | `271b4bd7b5812a4bde110086bdee8e3acc7574a7b84b7cdb8cc19b42b097400b` |
| Synthetic frozen suite | `f1b74856778edbaa884e2050cccfa6a3b9acad8853dd7632bd675b78760284bb` |

### Verification

- Registry tests — **79 passed**
- Protocol tests — **90 passed**
- Existing Stage 3C regression tests — **43 passed**
- Synthetic adapter maximum absolute error — **0.0** across all five numerical outputs, including censored tails.
- Requested Git comparison and working-tree comparison — both empty, exit 0.
- External network access, NOAA acquisition and real validation reads — **zero**.

### Remaining verification

The complete production frozen suite is documented on GPU2 and was unavailable locally. Its required digest remains pinned at `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`. Production parity remains unverified.

The NOAA upstream release and documentation digest also remain unverified under the offline constraint. The local extraction contract is explicitly defined.

**Verdict — R10-P1-01 resolved. R10-P1-02 implemented with production verification pending. Phase 2D remains sealed.**


Implemented **`phase2d_tier2_hydrology_v1`** across exactly ten new files, covering all seven Round 14 requirements.

- **Existing files modified by this work:** 0
- **Frozen-file diff:** 0 bytes
- **Tier 2 / Tier 3 data access:** None
- **Release status:** Sealed

The two pre-existing workflow state changes were left untouched.

### Verification

| Check | Exit | Result |
|---|---:|---|
| `check-spec` | 0 | Passed, both digests pinned |
| `check-registry-bindings` | 0 | All five panels matched |
| `check-lamah-clearance` | 0 | 230/230 dated gap records verified |
| `run-synthetic-rehearsal` | 0 | Passed |
| Exact requested pytest command | 4 | Referenced test file absent |
| New hydrology tests | 0 | 31 passed |
| Existing offline regressions | 0 | 546 passed, 3 deselected |
| Frozen-file immutability check | 0 | Empty output |
| Australia `check-registry` | 0 | Passed |
| Australia `check-e1-spec` | 0 | Passed |

The requested `test_v2_phase2d_preregistration.py` exists in neither HEAD nor the specified baseline. I used the actual protocol, registry and runner tests instead. Three sidecar tests were excluded because they require receipts outside the authorized batches.

### Synthetic rehearsal

All 72 primary and 108 secondary targets were exercised. The rehearsal reconciled 3,780 action rows, including 181 escalated declarations, against 90,720 complete-block queries. All 25 matched rewiring seeds and 1,000 bootstrap replicates were exercised successfully.

### Deliverables

- [Locked specification](configs/phase2d_tier2_hydrology_spec.json)
- [Preregistration document](docs/phase2d_tier2_hydrology_preregistration_v1.md)
- [LamaH exposure clearance report](workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json)
- [Synthetic verification tests](tests/test_v2_phase2d_tier2_hydrology.py)

**Next decision:** Independent Tier-W review, including final LamaH clearance. Production POSIX isolation remains unverified on this Windows host. No production freeze or evaluation was launched.

The stopping rule is committed. After a valid custodian-verified hydrology readout, proceed directly to `paper-writing-relay` regardless of sign. Tier 3 remains sealed.
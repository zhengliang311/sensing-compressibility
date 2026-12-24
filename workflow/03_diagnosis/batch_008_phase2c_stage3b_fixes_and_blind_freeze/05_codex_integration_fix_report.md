## Round 8 Cycle 1 — Remediation complete

All **1 P0, 5 P1 and §4/§5 audit cleanups** have been addressed and verified offline. The working tree is ready for Neon review.

### Verification results

| Check | Result |
|---|---:|
| Complete 13-module synthetic suite | **551 passed** |
| Failed / skipped | **0 / 0** |
| Real-data tests deselected | 18 |
| Suite runtime | 147.68 s |
| PyArrow | 23.0.1 |
| BLAS threads | 1 |
| Round 7 Tier-W probes | **Exit 0** |
| `git diff --check` | **Exit 0** |

### Findings resolved

| Finding | Resolution |
|---|---|
| P0-01 | Both runners enforce development eligibility, roster integrity, external freeze verification and training-derived design matching before L2 validation access. |
| P1-01 | Production evaluation consumes committed rotations. MI and deterministic random placements cover all three rotations. |
| P1-02 | Canonical metadata, physical held-target membership, descriptor expansion, outcome construction and frozen identity binding are integrated. |
| P1-03 | Dual-service projection, strict slice alignment, multi-slice freezing and scoring without refitting are implemented. |
| P1-04 | `c_sigma` uses registered variance concentration. `scale_cv` remains separate. |
| P1-05 | Added the matched common-size-prior comparator, bringing the total to ten models. The eight-row censored challenge produced exactly zero difference. |
| §4 | USGS cache dates and units are validated. OGC receipts retain both response pages and HTTP attempts. |
| §5 | Q3 reversal errors form a disjoint partition. Training-only season and horizon diagnostics are recorded. |

### End-to-end synthetic rehearsal

The actual producer-to-scoring chain passed with **12 prediction slices, 36 target records and 10 models per slice**.

- Zero validation-file opens during roster construction and descriptor export.
- Zero prior-use overlap across all three novel sentinel rotations.
- Matching held, candidate and supported identities, installation orders, `c_sigma` and `d_eff`.
- Byte-identical freezes after hidden validation perturbation.
- Successful authorized mechanistic, D4 and controls execution.
- Rejection of incomplete authorization, sealed panels, incorrect digests, mismatched services and altered frozen identities.
- Zero changed scientific fields on controls restart.

The Round 7 standardized positive control also scored successfully, while physical-service substitution remained rejected.

### Edited files

| File | Changes |
|---|---|
| `sensingcompress/v2/exposure_ledger.py` | Eligibility and physical membership |
| `sensingcompress/v2/scaling_protocol.py` | Service projection, expansion, freeze suites, scoring and comparator |
| `sensingcompress/v2/phase2c_controls.py` | Committed rotations, canonical descriptors, placements and Q3 |
| `scripts/v2/build_stage3b_roster_and_crosswalk.py` | Canonical metadata and committed assignments |
| `scripts/v2/export_stage3b_descriptors.py` | Shared descriptor generation and variance concentration |
| `scripts/v2/run_phase2c_prescale_diagnostics.py` | Guarded mechanistic and D4 evaluation |
| `scripts/v2/run_phase2c_l0_controls.py` | Authorization, sealed-design verification and restart enforcement |
| `scripts/v2/acquire_phase2b_usgs_l0.py` | Cache observation validation |
| `scripts/v2/acquire_stage3a_hydrology.py` | HTTP attempt accounting |
| `tests/test_v2_stage3b_roster_and_freeze.py` | End-to-end rehearsal and rejection coverage |
| `tests/test_v2_phase2c_scaling_and_exposure.py` | Service, digest, identity and comparator regressions |
| `tests/test_v2_phase2c_controls.py` | Rotation, placement and temporal diagnostics |
| `tests/test_v2_stage3a_materializers.py` | Cache and retry-accounting regressions |

### Scope and remaining decision

The existing isolated `--stage fit --allow-l2` training-only behavior is preserved for replay compatibility. Such a fit cannot access L2 validation without full authorization and a matching committed design. Descriptive and retrospective panels retain separately committed ordinary rotations.

All edits remain unstaged on `main` at `1b25843a`. No commit was created. Pre-existing workflow changes were preserved. No remote services, real observations or production experiments were accessed.

**Next decision:** Neon review of the verified working-tree changes. The definitive Stage 3B freeze and real Stage 3C evaluation remain pending.


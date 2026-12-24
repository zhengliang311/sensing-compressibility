Implemented Stage 3A in exactly three new files. No existing files were modified.

| File | Implementation |
|---|---|
| [materialize_stage3a_hpc.py](scripts/v2/materialize_stage3a_hpc.py) | F1–F6 cutoff-only materialization, quantity-specific ladders, full training-artifact invariance checks and SHA-256 receipts. |
| [acquire_stage3a_hydrology.py](scripts/v2/acquire_stage3a_hydrology.py) | F7–F8 keyless acquisition, pagination guards, unit conversions, resumable downloads, gauge deduplication and directed routing. |
| [test_v2_stage3a_materializers.py](tests/test_v2_stage3a_materializers.py) | 30 deterministic offline regression tests. |

**CLI flags**

- HPC — `--family`, `--work-root`, `--out-root`, `--pandas3-python`, `--verify-invariance` (enabled by default).
- Hydrology — `--source`, `--data-root`, `--splits-root`, `--max-sites`, `--resume`.

**Final verification**

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Stage 3A | 30 | 0 | 0 |
| Full offline v2 (`-k "not real"`) | 300 | 0 | 0 |

Both runs exited successfully. The full suite deselected nine real-data tests and used the existing local development archive and cached PyArrow dependency.

**Limitations:** Live provider schemas and HPC execution remain unverified. EStreams rejects unrestricted remote discharge archives and supports cutoff-qualified members or staged chronological CSVs. Hydrology retains the existing Phase 2B 70% training-coverage criterion.

No live network calls, SSH connections, Scheduleurm submissions, or locked confirmation-window access occurred.


Implemented all four requested files.

| File | Function |
|---|---|
| [acquire_phase2b_usgs_l0.py](scripts/v2/acquire_phase2b_usgs_l0.py) | Cutoff-only discovery, resumable daily downloads, NLDI topology reduction and provenance audit |
| [acquire_phase2b_feederbw.py](scripts/v2/acquire_phase2b_feederbw.py) | Resumable Zenodo downloads, exact MD5 verification and bounded Parquet inspection |
| [audit_phase2b_lamah_ce.py](scripts/v2/audit_phase2b_lamah_ce.py) | Streaming archive audit, directed routing, sentinel detection and development-only coverage |
| [test_v2_phase2b_acquirers.py](tests/test_v2_phase2b_acquirers.py) | Offline synthetic regression tests |

**Verification passed.**

- Requested pytest suites — **26 passed in 9.95 seconds**.
- `py_compile` — all four files passed.
- Python 3.10 AST compatibility — all four files passed.
- Zero real downloads, real-data processing or remote submissions.

**Workspace status.** Only the four requested files were added. Two pre-existing untracked workflow Markdown files remain untouched. No temporary artifacts remain.

**Validation boundary.** Tests ran locally under Python 3.13.12 using cached PyArrow. Linux Python 3.10.14 runtime compatibility and live upstream responses remain unverified.


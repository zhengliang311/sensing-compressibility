## Round 11 Tier-L closure

All three fixes are implemented. **Local verification passed.** The P1 implementation awaits live POSIX permission-denial evidence from the `gpu2` rehearsal.

| Finding | Resolution |
|---|---|
| `RUNNER_PHYSICAL_ISOLATION` | Added pre-reservation access probes, standalone isolation receipts, journal evidence, and exact post-extraction scoring timestamps. |
| `ANNUAL_TAIL_COORDINATE_CHECK` | Every normalized row undergoes epoch-coordinate reconciliation before cutoff filtering. All four PSV/Parquet counterexamples pass. |
| `SPATIAL_DELETION_REPORTING` | Added per-rotation removals, distinct held-site counts, effective-deletion flags and summary counts. Primary decisions and bootstrap calculations remain unchanged. |

The synthetic geometry independently confirmed **15 cells, 13 effective deletions and 2 unchanged cells**.

### Modified files

Exactly seven files were edited.

- `sensingcompress/v2/phase2d_registry.py`
- `sensingcompress/v2/phase2d_e1_harness.py`
- `sensingcompress/v2/phase2d_runner.py`
- `scripts/v2/run_phase2d_e1_runner.py`
- `tests/test_v2_phase2d_registry.py`
- `tests/test_v2_phase2d_protocol.py`
- `tests/test_v2_phase2d_runner_rehearsal.py`

### Verification receipts

| Check | Result |
|---|---:|
| Frozen Stage 3B files against `745e96da` | 16/16 — 0 diff bytes |
| Adapter against `80c9343b` | 0 diff bytes |
| Historical batches against `54aef870` | 497/497 — 0 diff bytes |
| Configs, docs and preregistration verifier | 0 diff bytes |
| Python 3.10 syntax compatibility | 7/7 passed |
| `check-registry` | PASS — exit 0 |
| `check-e1-spec` | PASS — exit 0 |

All three pinned SHA-256 digests remain unchanged.

```text
Registry  cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977
Spec      7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca
Document  0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903
```

### Exact pytest output

**Mandatory three-file suite — exit 0**

```text
........................................................................ [ 15%]
........................................................................ [ 30%]
........................................................................ [ 46%]
........................................................................ [ 61%]
........................................................................ [ 77%]
........................................................................ [ 92%]
..................................                                       [100%]
466 passed in 53.19s
```

**Focused regression tests — exit 0**

```text
.........                                                                [100%]
9 passed in 14.99s
```

A separate single-station subprocess check with cohort selection and model fitting stubbed confirmed byte-identical `freeze_manifest.json` and `freeze_receipt.json` after hidden-future mutation, despite different process identities and isolation receipts.

### Remaining verification

The Windows worktree retains two pre-existing changes in `workflow/loop_active.json` and `workflow/loop_state_code.json`. Both were left untouched.

The full 300-site rehearsal and live `chmod 0o000` proof remain pending on Linux `gpu2`. No remote jobs were submitted, no external datasets were downloaded, and no real `val.npz` files were inspected.

**`PHASE2D_DATA_ACCESS: SEALED`**
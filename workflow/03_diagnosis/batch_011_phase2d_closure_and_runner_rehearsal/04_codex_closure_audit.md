# Round 11 Tier-L Closure Audit

**Verdict — PASS_NO_P0. All three previously open findings are closed.**

The audited implementation is `765c27cceb02ee813fa0f387e933b71a85b3748d`. The subsequent receipt commit is `e54b30dcafe98cfcf1b4f6f6866ce3b70355af72`.

The verification was read-only. No repository files were modified, no external data was downloaded, no real `val.npz` files were opened, and no remote jobs were submitted.

## 1. Immutability and digest stability

**PASS.** Independent Git comparisons against both commits, the index and the working tree produced the following results.

| Protected files | Baseline | Verified | Git diff bytes |
|---|---|---:|---:|
| Frozen Stage 3B scientific files | `745e96da` | 16/16 | 0 |
| Production adapter | `80c9343b` | 1/1 | 0 |
| Historical batches 001–010 | `54aef870` | 497/497 | 0 |
| Registry, specification, preregistration and verifier | `f596c257` | 4/4 | 0 |
| **Total** | | **518/518** | **0** |

All four groups also had zero intervening commits touching their protected paths. Independent content comparisons identified only existing Windows line-ending conversions in 11 scientific files and 55 historical files.

### Offline verifier results

Both commands exited successfully.

| Command | Exit | Archived Linux receipt comparison |
|---|---:|---|
| `check-registry` | 0 | Exact 503-byte match with LF output |
| `check-e1-spec` | 0 | Exact 960-byte match with LF output |

All three commitments were independently confirmed.

```text
Registry  cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977
Spec      7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca
Document  0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903
Access    sealed
```

Native Windows stdout adds 17 and 21 carriage-return bytes respectively. With Linux line endings, both outputs match the archived receipts byte-for-byte.

## 2. RUNNER_PHYSICAL_ISOLATION — CLOSED

### OS-level isolation

The [training isolation implementation](sensingcompress/v2/phase2d_runner.py#L369) correctly:

- Rejects non-training station-year objects and unexpected directory entries.
- Rejects readable forbidden files and directories before journal reservation.
- Distinguishes absent paths from permission-denied paths.
- Checks directory traversal after listing permission is denied.
- Retains process-specific permission evidence separately from deterministic forecast artifacts.

The [CLI implementation](scripts/v2/run_phase2d_e1_runner.py#L40) correctly restricts the repeatable `--verify-inaccessible-path` option to training.

### Linux permission evidence

The committed [POSIX isolation receipt](workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/posix_physical_isolation_receipt.json) satisfies every requested condition.

| Evidence | Verified value |
|---|---|
| Git HEAD | `765c27cceb02ee813fa0f387e933b71a85b3748d` |
| Stage 3B freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Platform | Linux |
| UID / EUID / GID | 1000 / 1000 / 1000 |
| Training PID | 117377 |
| Evaluation directory mode | `0o0` |
| Permission error | `13` |
| Probe status | `permission_denied` |
| Readable evaluation rejected | `true` |
| OS permission denial verified | `true` |
| All probed paths inaccessible | `true` |
| Can read outcomes | `false` |

The independently recomputed canonical isolation receipt digest matches exactly.

```text
78a9f677fbfd212cf05034d6778b1458a1a0b577d2e0058eea0632c1e902eb13
```

The probe timestamp also falls within the recorded Scheduleurm task execution interval.

### Scheduleurm and production parity

The local Scheduleurm queue independently corroborates the [t49964 summary](workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/t49964_scheduleurm_summary.json).

| Property | Verified result |
|---|---:|
| Task | `t49964` |
| Node | `gpu2` |
| State | `done` |
| Exit code | 0 |
| Allocated CPU cores | 1 |
| Peak RAM | 1,573 MB |
| Peak VRAM | 0 MB |
| Duration | 642.3 s |
| MKL / OpenBLAS / OMP threads | 1 / 1 / 1 |
| Linux Python 3.10 pytest | **472 passed in 630.08 s** |

The recorded command uses the production adapter's default freeze commitment.

The [production parity receipt](workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/stage3b_primary_adapter_parity_receipt_r11_v3.json) confirms:

- 1,800 model-target pairs.
- Maximum absolute error **0.0** across all five numerical fields.
- `is_production_primary_freeze: true`.
- `npz_access: blocked`.
- `npz_files_opened: 0`.

### Scoring chronology

The [runner](sensingcompress/v2/phase2d_runner.py#L488) and [registry](sensingcompress/v2/phase2d_registry.py#L432) correctly implement the requested reservation-to-completion transition.

An independent in-memory journal exercise produced:

```text
Ready                 score_start absent
Pre-scoring failure   score_start absent
Completed
  first_outcome_access_at  2026-12-20T12:30:00Z
  score_start              2026-12-20T12:30:02Z
  scoring_started_at       2026-12-20T12:30:02Z
  ended_at                 2026-12-20T12:30:03Z
```

The completed rehearsal satisfies the exact required relationship.

```text
first_outcome_access_at < score_start
                        == scoring_started_at
                        <= ended_at
```

The archived Linux suite also exercises the 300-site permission-denied rehearsal, hidden-future mutation, deterministic freeze artifacts, pre-scoring failure and technical recovery.

**The original P1 closure requirement is satisfied.**

## 3. ANNUAL_TAIL_COORDINATE_CHECK — CLOSED

The [station-year reader](sensingcompress/v2/phase2d_runner.py#L181) now calls [epoch-coordinate reconciliation](sensingcompress/v2/phase2d_e1_harness.py#L202) before applying the final alignment cutoff.

I independently constructed PSV and Parquet buffers with complete provenance columns, missing measurements, valid source commitments, registered longitude 132° and reported longitude 145°.

| Role | Timestamp | Format | Result |
|---|---|---|---|
| Train | `2021-12-31T22:00:00Z` | PSV | Rejected |
| Train | `2021-12-31T22:00:00Z` | Parquet | Rejected |
| Eval | `2024-12-31T22:00:00Z` | PSV | Rejected |
| Eval | `2024-12-31T22:00:00Z` | Parquet | Rejected |

All four raised the exact requested exception.

```text
ValueError: Report coordinates disagree with registered physical epoch; relocation reconciliation required
```

All four matching-coordinate controls at 132° passed reconciliation and produced empty aligned observations, confirming that valid annual-tail rows remain excluded from scoring.

**Independent reproduction — 4/4 counterexamples rejected, 4/4 controls correct.**

## 4. SPATIAL_DELETION_REPORTING — CLOSED

The [spatial uncertainty implementation](sensingcompress/v2/phase2d_e1_harness.py#L1307) correctly reports all four requested fields.

Independent reconstruction of the 300-site rehearsal geometry and synthetic uncertainty calculation confirmed every per-rotation removal vector.

| Property | Verified result |
|---|---:|
| Physical sites | 300 |
| Held sites per rotation | 30 |
| Distinct held sites | 90 |
| Total spatial cells | 15 |
| Effective deletion cells | 13 |
| Unchanged cells | 2 |
| Correct per-cell removal vectors | 15/15 |

The two unchanged cells are exactly:

```text
(25, -7)  [0, 0, 0]
(28, -7)  [0, 0, 0]
```

The independently verified summary is:

```json
{
  "total_cells": 15,
  "effective_deletion_cells": 13,
  "unchanged_cells": 2
}
```

A separate reduced-availability exercise retained only 26 of 30 supported sites per rotation. Both unchanged cells correctly returned `usable=False` and `macro=None`. With full availability, both returned the nominal macro score.

The primary decision and bootstrap calculations remain unchanged.

## 5. Local pytest and sealed-gate integrity

### Local fast pytest

The exact requested four-file selection and exclusion expression were executed with bytecode writing and pytest caching disabled.

```text
470 passed, 2 deselected in 56.59s
Exit code: 0
```

The two deselected tests are covered by the archived [472-test Linux execution](workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/linux_py310_full_pytest_v3.txt).

### Sealed access

Independent non-rehearsal CLI probes instrumented the input, journal, extraction and scoring functions to detect premature invocation.

```text
train  ValueError: PHASE2D_DATA_ACCESS: SEALED
eval   ValueError: PHASE2D_DATA_ACCESS: SEALED

Premature calls: 0
```

The repository inventory covered:

- 136,906 workspace files, including ignored directories, with zero traversal errors.
- 21,702 unique historical Git paths.
- 153 ZIP member names and 1,160 readable TAR member names.

**Zero identifiable real E1 Australian inventories, GHCNh station-year observations or Phase 2D locked outcome artifacts were found.** Existing historical datasets with overlapping dates correspond to explicitly registered legacy exposure categories.

The final repository status matches the initial status, including the pre-existing workflow modifications and untracked files.

## 6. Evidence limitations

- Linux execution was verified through committed receipts, test assertions and the independent local scheduler record. No remote rerun was performed.
- Physical denial is demonstrated for the supplied synthetic evaluation paths. The registry retains the explicitly requested compatibility with earlier timestamp records.
- A synthetic report-write failure after scoring also leaves `score_start` absent. Consequently, its absence on a failed attempt alone cannot establish that scoring never began. The requested successful-run and pre-scoring-failure behavior is correct.
- The repository scan establishes absence of identifiable outcome artifacts within the available evidence. Two older truncated result archives and several synthetic placeholder archives prevent an unconditional assertion about every archived byte.

These boundaries do not reopen the three findings under the specified closure criteria.

## 7. Final disposition

**Round 11 Tier-L fix-cycle closure is confirmed.** The frozen scientific baseline, production adapter, historical archive and preregistration commitments remain intact. Real Phase 2D acquisition remains unauthorized.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 0
RUNNER_PHYSICAL_ISOLATION: CLOSED
ANNUAL_TAIL_COORDINATE_CHECK: CLOSED
SPATIAL_DELETION_REPORTING: CLOSED
FULL_FIX_CYCLE_CLOSURE: YES
PHASE2D_DATA_ACCESS: SEALED
```
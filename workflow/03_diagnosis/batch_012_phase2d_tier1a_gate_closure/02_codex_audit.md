# Round 12 — Independent Tier-L Forensic Audit

**Verdict: PASS_NO_P0. All four Round 11 findings are closed.**

Audited HEAD `b3b1a9e5` against implementation commit `22cea1e6`. No open P0, P1 or P2 findings were identified.

## 1. Protected-scope immutability

| Protected scope | Baseline | Verified files | Git diff bytes |
|---|---|---:|---:|
| Frozen Stage 3B | `745e96da` | 16/16 | 0 |
| Phase 2D adapter | `80c9343b` | 1/1 | 0 |
| Preregistration commitments | `819404e3` | 4/4 | 0 |
| Configurations, documentation and verifier | `819404e3` | 288/288 | 0 |
| Historical batches 001–011 | `819404e3` | 523/523 | 0 |

The adapter's LF-normalized SHA-256 matches the complete supplied digest. All three scientific commitment digests match their pins.

Both preregistration commands exited `0`. Direct LF output matched the archived Linux receipts byte-for-byte, at 503 and 960 bytes respectively. Native Windows output differed only in CRLF line endings.

## 2. Independent adversarial reproduction

| Finding | Result | Independently verified evidence |
|---|---|---|
| `R12-P1-A` | **CLOSED** | All six ungranted dispatch combinations denied. Train-only authority rejected through CLI and API before journal construction, input access or evaluation-directory inspection. Invalid grants and all five freeze-binding mutations rejected. Separate Tier 1C authorization succeeded with unchanged scientific commitments. Replay denied. |
| `R12-P1-B` | **CLOSED** | Every requested duplicate-column ordering, identical duplicate, blank or padded name, malformed PSV width, nested/binary Arrow field and duplicate JSONL key rejected with valid source-byte digests. Exact-width empty tokens passed. Alias and annual-tail coordinate conflicts remained rejected. |
| `R12-P2-A` | **CLOSED** | Independently observed the chained `ready → ready` transition on disk before scoring. Pre-extraction failure retained no scoring marker. Post-scoring write failure retained the exact marker. Successful completion bound the actual evaluation-file digest. |
| `R12-P2-B` | **CLOSED** | Independently reconstructed the intended neighbor mask and Gaussian weights. Both layouts retained the original median-bandwidth calculation. |

### Numerical graph reproduction

| Measurement | Regular layout | Stress layout |
|---|---:|---:|
| Intended edges | 1,340 | 1,246 |
| Positive edges | 1,340 | 1,238 |
| Missing edges | 0 | 8 |
| Isolated sites | 0 | 1 |
| Components | 1 | 2 |
| Support matches | True | False |

The stress layout returned `unresolved_numerical_graph_underflow`, with empty `trials` and `bases`. Rewiring was never invoked.

## 3. Execution evidence

All six [archived Round 12 receipts](workflow/03_diagnosis/batch_012_phase2d_tier1a_gate_closure/results/) were inspected and reconciled against local Scheduleurm metadata.

| Verification | Result |
|---|---|
| Scheduleurm `t49976` | `gpu2`, completed, exit `0` |
| Linux Python 3.10 full rehearsal | **564/564 passed**, 651.66 s |
| Heavy Parquet rehearsals | Both 299-site and 300-site tests included |
| BLAS configuration | MKL, OpenBLAS and OMP all set to 1 |
| Primary Stage 3B parity | 1,800 pairs, maximum absolute error `0.0` |
| NPZ files opened by parity verification | 0 |
| Live strict POSIX isolation | EUID 1000, sentinel mode `000`, errno 13, absent evaluation mount, read-only training directory |
| Local fast pytest | **562 passed, 2 deselected**, 98.90 s, exit `0` |

The archived isolation receipt digest independently matched. Runtime code and tests have zero diff bytes against the remote rehearsal commit.

## 4. Sealed-gate integrity

The workspace and Git-history investigation covered 136,924 workspace files, 21,719 distinct historical paths and all 207 locally available commit objects.

**Zero real E1 Australian inventories, station-year observations or locked Phase 2D outcomes were identified.**

Both non-rehearsal CLI invocations independently exited `1` with `PHASE2D_DATA_ACCESS: SEALED`.

### Verification boundaries

- The local grant lifecycle used compact synthetic fixtures. Full-scale rehearsal evidence comes from the archived Linux execution.
- Windows prevented native symlink creation. The non-root Linux regression suite covers symlink rejection. Strict POSIX mode rejects writable training directories, while non-strict synthetic rehearsals intentionally permit them.
- The archive search covered observable entries. Two unrelated historical bundles and two partial test ZIPs had incomplete listings.
- No repository files were modified, external data downloaded, remote jobs submitted or real `val.npz` files inspected.

**Round 12 offline closure is complete.** Tier 1A acquisition and Tier 1C evaluation remain sealed pending their separate authorization decisions.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 0
R12_P1_A: CLOSED
R12_P1_B: CLOSED
R12_P2_A: CLOSED
R12_P2_B: CLOSED
FULL_FIX_CYCLE_CLOSURE: YES
PHASE2D_DATA_ACCESS: SEALED
```
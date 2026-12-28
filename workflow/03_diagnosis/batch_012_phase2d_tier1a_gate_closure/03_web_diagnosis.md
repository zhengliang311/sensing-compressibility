01_handoff(20261228-071916).md文档05_plan_fidelity_and_integrity_audit(20261228-071916).md文档round12_tier1a_gate_closure_receipts.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: a830287099e35c6a4af1abe55514c5d4b92f748d | verified: https://github.com/zhengliang311/sensing-compressibility/commit/a830287099e35c6a4af1abe55514c5d4b92f748d]

Please conduct a concise, adversarial **Round 12 (Round 11.1) Pre-Tier-1A Delta Closure Audit** on `https://github.com/zhengliang311/sensing-compressibility` (`main`, single pre-training code revision `22cea1e60c60847fdbf8e40b478050bca3a67b71`, handoff pushed at `a830287099e35c6a4af1abe55514c5d4b92f748d`), replying strictly in **English**.

Attached are:
1. `01_handoff.md` (concise delta summary of the 7 modified runner/registry/harness/test files, closure of `R12-P1-A`, `R12-P1-B`, `R12-P2-A`, `R12-P2-B`, `gpu2` `t49976` evidence, and Tier 1A train-only authorization request).
2. `05_plan_fidelity_and_integrity_audit.md` (plan-vs-implementation audit & zero-diff protected baselines).
3. `round12_tier1a_gate_closure_receipts.zip` (`8.5 KB`: Tier-L Codex `02_codex_audit.md` achieving `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`, plus all 6 `gpu2` `t49976` receipts including `posix_strict_isolation_and_grant_receipt_r12.json`, `stage3b_primary_adapter_parity_receipt_r12.json`, and `linux_py310_full_pytest_r12.txt`).

Key verified closures on `22cea1e6` / `a8302870`:
- **Zero-Diff Protected Scope**: `0` diff bytes across all `16/16` frozen Stage 3B files (`745e96da`), `phase2d_adapter.py` (`80c9343b`, re-verified `0.0` across `1,800` pairs, `npz_files_opened = 0`), all `4/4` preregistration commitment files (`REGISTRY_SHA256 = cd94ff8c...`, `SPEC_SHA256 = 7eb69863...`, `DOCUMENT_SHA256 = 0c878b55...`, `access = "sealed"`), and all `523/523` tracked historical files (`batch_001`–`batch_011` @ `819404e3`).
- **`R12-P1-A` (CLOSED)**: `Dispatch.verify` keeps `SPEC["access"] == "sealed"` permanently immutable and denies ALL 6 ungranted `(sealed | tier1a_train_only | unknown) × (train | eval)` dispatch pairs. Production requires external `--custodian-authority-json`, `--stage-grant-json`, and `--expected-stage-grant-sha256` outside stage/output dirs; Tier 1A authority (`authorized_grants.eval = null`) rejects `--role eval` via CLI & API before journal construction, input manifest read, or eval-dir listing even when a completed training freeze & valid attestation exist; Tier 1C eval succeeds on **100% identical scientific commitments** after verifying all 5 Tier 1B freeze bindings, and replay is denied. `_verify_train_physical_isolation(tmp, ())` raises `ValueError`; strict POSIX enforces non-root `euid != 0`, flat regular-file read-only `train_dir`, absent eval mount, and denied inert sentinel (`errno = 13`).
- **`R12-P1-B` (CLOSED)**: Width-checked `csv.reader`, Arrow `schema_arrow` uniqueness + scalar/non-binary type check, and duplicate-key-rejecting JSONL reader validate physical schemas BEFORE dict conversion; all `Round11_TierW_Checks.py` PSV/Parquet duplicate-column & malformed-width counterexamples now fail closed with `ValueError` under valid source-byte digests, while exact-width empty tokens `""` pass and alias/annual-tail checks remain enforced.
- **`R12-P2-A` & `R12-P2-B` (CLOSED)**: Atomic `CrossHostReleaseJournal.record_scoring_start` writes a chained `ready -> ready (with score_start)` transition on disk BEFORE `_score`, retains `score_start` across post-scoring write failures, omits it on pre-extraction failures, and binds `evaluation_sha256` on completion. `verify_graph_numerical_support` audits `(adj > 0)` vs intended symmetrized `8-NN` mask without bandwidth adaptation (`1,340/1,340` regular; `8` missing / `1` isolated / `unresolved_numerical_graph_underflow` on the 299-dense + 1-remote stress layout).
- **`gpu2` Linux Python 3.10 (`t49976`, `rc=0`)**: **`564/564` passed** (`651.66s`) + live non-root Linux (`uid=euid=gid=1000`) strict-POSIX & custodian-grant receipt (`tier1a_grant_denied_eval_before_journal = true`, `writable_train_dir_denied_under_strict_posix = true`, `train_dir_readonly_verified = true`, `os_permission_denied_verified = true`).

Please output a clear, machine-readable final disposition:
- `VERDICT: milestone_passed | needs_revision`
- `P0_COUNT: <int>`, `P1_COUNT: <int>`, `P2_COUNT: <int>`
- `PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED | SEALED` (authorizing ONLY remote `gpu2` `NOAA GHCNh v1.1.0` Australia `by-year/2018..2021` census, flat read-only staging, external Tier 1A custodian grant, and `--role train` execution up to the Tier 1B stop/freeze gate — ZERO `2022–2024` discovery/listing/download/mount!)
- `PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED` (confirmed sealed pending independent Tier 1B freeze audit!).

纯文本

`VERDICT: milestone_passed
P0_COUNT: 0
P1_COUNT: 0
P2_COUNT: 1
R12_P1_A: CLOSED
R12_P1_B: CLOSED
R12_P2_A: CLOSED
R12_P2_B: CLOSED
PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED
PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED`

**Round 12 passes the pre-training release gate.** I authorize Tier 1A under the operational constraints below. No additional offline review round is required before acquisition.

## 1. Independent closure verification

I reviewed the [audited implementation](https://github.com/zhengliang311/sensing-compressibility/commit/22cea1e60c60847fdbf8e40b478050bca3a67b71), [published handoff](https://github.com/zhengliang311/sensing-compressibility/commit/a830287099e35c6a4af1abe55514c5d4b92f748d), both attached documents and all eight ZIP members.

| Finding | Independent adjudication |
| --- | --- |
| Protected baselines | PASS — seven implementation/test files, +834/−80, protected paths unchanged |
| R12-P1-A | CLOSED — default denial, role-specific grants, five freeze bindings and replay rejection |
| R12-P1-B | CLOSED — original duplicate-column and malformed-width counterexamples rejected |
| R12-P2-A | CLOSED — durable scoring-start transition, failure chronology and completed-output digest |
| R12-P2-B | CLOSED — 1,340/1,340 regular edges retained, eight missing stress edges correctly unresolved |
| Independent Linux regression | **562 passed, 2 heavy rehearsals deselected** |
| Archived gpu2 execution | PASS — 564/564, 1,800 production-parity pairs, zero NPZ opens |

Both preregistration verification commands reproduced the archived receipts byte-for-byte. The physical-isolation digest independently matched db8d1f28….

The full remote rehearsal and production adapter replay were verified through committed evidence. I did not independently rerun those two heavyweight operations.

## 2. One nonblocking P2

**P2-01 — Arrow binary-type coverage.** Under PyArrow 25.0.1, I reproduced acceptance of binary_view and dictionary-encoded binary longitude values through the [physical schema reader](https://github.com/zhengliang311/sensing-compressibility/blob/a830287099e35c6a4af1abe55514c5d4b92f748d/sensingcompress/v2/phase2d_runner.py#L272-L291). Ordinary binary columns were correctly rejected.

This does not reopen the original P1-B counterexamples. Require the external acquisition census to reject these additional binary representations before issuing the training grant. Preserve the audited scientific revision.

## 3. Binding Tier 1A authorization

Authorize execution on **gpu2 through scheduleurm, preferably pinned to 22cea1e6**, subject to these constraints:

1. **Acquisition.** NOAA GHCNh v1.1.0 Australian AS station-year partitions for **2018–2021 exclusively**. Reconcile all expected station-years and distinguish transfer failures from genuine absence.
2. **Physical isolation.** Use a genuinely read-only mount. I verified experimentally that a 0555 directory can still contain writable files. Require nonwritable individual files, non-root execution, absent evaluation mount and denied inert sentinel.
3. **External custody.** Keep SPEC["access"] == "sealed" immutable. Independently record the authority digest, approved command, input-manifest digest and scheduler identity. Require authorized_grants.eval = null.
4. **Absolute future-window prohibition.** Zero 2022–2024 discovery, listing, metadata retrieval, downloading or mounting.

## 4. Mandatory Tier 1B stop

| Training outcome | Binding action |
| --- | --- |
| Incomplete acquisition census | Technical stop |
| Fewer than 300 eligible common sites | Archive infeasibility receipt and terminate E1 |
| At least 300 eligible common sites | Freeze forecasts, archive custody evidence and **stop for independent Tier 1B review** |

Tier 1C requires a separate affirmative authorization following verification of the external freeze. All other locked confirmation windows remain sealed.

Round12_TierW_Probes.py contains my independently executed receipt checks and synthetic staging probes.

**Final ruling — GO for Tier 1A training only. Tier 1C remains strictly sealed.**

Round12_TierW_Probes.py

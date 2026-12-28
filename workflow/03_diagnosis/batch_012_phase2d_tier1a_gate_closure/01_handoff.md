# Round 12 Tier-W Pre-Tier-1A Final Closure Handoff — All 2 P1s & 2 P2s Closed on Single Immutable Revision (Tier 1A `2018–2021` Train-Only Authorization Request)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Unchanged Protected Baselines (`0` diff bytes verified)**:
  - Frozen Stage 3B Scientific Files (`745e96da`): **`16/16` files, `0` diff bytes**
  - Production Stage 3B Adapter (`80c9343b`, `phase2d_adapter.py`, LF SHA-256 `0f894804...`): **`1/1` file, `0` diff bytes**
  - Preregistration Commitments (`819404e3`, registry/spec/doc/verifier): **`4/4` files, `0` diff bytes** (`REGISTRY_SHA256 = cd94ff8c...`, `SPEC_SHA256 = 7eb69863...`, `DOCUMENT_SHA256 = 0c878b55...`, `access = "sealed"`)
  - Historical Archive (`batch_001`–`batch_011` @ `819404e3`): **`523/523` tracked files, `0` diff bytes**
- **Round 12 Audited Pre-Training Code SHA**: `22cea1e60c60847fdbf8e40b478050bca3a67b71` (receipts committed at `b3b1a9e550f70f22bedcfeec310233346439f30c`)
- **Independent Tier-L Forensic Closure (`02_codex_audit.md`, Codex `gpt-6.3-astra @ ultra`, `read-only`)**:
  - **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P0_COUNT: 0`**, **`OPEN_P1_COUNT: 0`**, **`OPEN_P2_COUNT: 0`**, **`R12_P1_A: CLOSED`**, **`R12_P1_B: CLOSED`**, **`R12_P2_A: CLOSED`**, **`R12_P2_B: CLOSED`**, **`FULL_FIX_CYCLE_CLOSURE: YES`**
- **Current Data-Access State**: **`PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: SEALED`**, **`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED`** (ZERO real NOAA GHCNh inventories, observations, or Phase 2D locked outcomes downloaded or opened).

---

## 1. Concise Delta Summary — Single Pre-Training Revision (`22cea1e6`, 7 Files Only)

Per your Round 11 review (`Round11_TierW_Review.md` §§4–6), we closed BOTH remaining P1 release conditions (`R12-P1-A`, `R12-P1-B`) AND BOTH pre-training P2 cautions (`R12-P2-A`, `R12-P2-B`) in **one single reviewed offline revision** touching ONLY 7 runner/registry/harness/test files (`sensingcompress/v2/{phase2d_registry,phase2d_e1_harness,phase2d_runner}.py`, `scripts/v2/run_phase2d_e1_runner.py`, `tests/test_v2_phase2d_{registry,protocol,runner_rehearsal}.py`), while leaving Stage 3B, `phase2d_adapter.py`, all 3 preregistration SHA-256 commitments (`access: "sealed"`), and all historical batches `0` bytes changed:

1. **`R12-P1-A` — Default-Deny External Custodian Stage Grants & Non-Empty Strict POSIX Isolation (CLOSED)**:
   - `Dispatch.verify` keeps `SPEC["access"] == "sealed"` permanently immutable and **denies ALL 6 ungranted `(sealed | tier1a_train_only | unknown) × (train | eval)` dispatch combinations**.
   - Production runs require external `--custodian-authority-json`, `--stage-grant-json`, and `--expected-stage-grant-sha256` located outside stage/output directories; `authority["authorized_grants"][role]` must anchor the exact grant SHA-256 outside the job's CLI arguments!
   - **Verified Tier-1A-denies-eval proof**: Even when a valid completed training freeze and valid pre-score attestation already exist, passing a Tier 1A authority (`authorized_grants={"train": sha, "eval": null}`) + train grant to `--role eval` fails closed via BOTH CLI and runner API **before journal construction, input manifest access, or eval-dir listing**.
   - **Invariant scientific commitments across Tier 1A -> 1B -> 1C**: Grant evidence is recorded on each stage's journal attempt without modifying `commitments` (`code_ref`, `spec_sha256`, `registry_sha256`, `document_sha256`, `stage3b`, `environment`). A separate Tier 1C eval grant (bound to exact `forecast_sha256`, `freeze_receipt_sha256`, `train_attempt_id`, `train_journal_sha256`, `stage3b_freeze_sha256`) authorizes synthetic evaluation on the exact same scientific commitments, and replay is denied.
   - **Non-empty strict POSIX isolation**: `_verify_train_physical_isolation(tmp, ())` now raises `ValueError` unconditionally; symlinks/subdirectories inside `train_dir` are rejected; strict POSIX mode (automatic for Linux production) enforces non-root `euid != 0`, read-only flat `train_dir`, an absent eval mount (`status: "absent"`), and a denied **inert** sentinel (`status: "permission_denied"`, `errno = 13`). Rehearsal paths are barred from residing inside the repo root.
2. **`R12-P1-B` — Pre-Dictionary Unique Physical Schema, Exact PSV Row Width & Arrow Type Validation (CLOSED)**:
   - Replaced `csv.DictReader` with width-checked `csv.reader(..., delimiter="|")` validating non-blank, unpadded, strictly unique physical column names BEFORE dict conversion and enforcing exact `len(row) == len(header)` on EVERY row including annual tails (preserving valid explicit empty tokens `""`).
   - Parquet validates `pq.ParquetFile(...).schema_arrow` for unique non-blank physical column names and scalar non-binary types BEFORE row extraction; JSONL rejects duplicate/blank keys via `object_pairs_hook`.
   - Every counterexample from `Round11_TierW_Checks.py` (duplicate `temperature` `[5,40]`, `[40,5]`, `[5,5]`, duplicate `Station_ID` in both orders, PSV 1 field short & 1 field extra, nested/binary Arrow columns) is now rejected with `ValueError` under valid source-byte digests, while co-present alias and annual-tail coordinate rejections remain intact.
3. **`R12-P2-A` — Durable Pre-Scoring Chronology & Output Digest Binding (CLOSED)**:
   - Added atomic `CrossHostReleaseJournal.record_scoring_start(...)` writing a chained `ready -> ready (with score_start)` transition on disk immediately BEFORE `_score(...)`, and bound `evaluation_sha256` on `completed` finalization. Pre-extraction failure retains no `score_start`; post-scoring write failure durably retains `score_start`; completion binds exact `evaluation_sha256`.
4. **`R12-P2-B` — Numerical Gaussian Graph Support Audit (CLOSED)**:
   - Added `verify_graph_numerical_support(...)` comparing `(adj > 0)` against the exact intended symmetrized `k`-NN neighbor mask without altering median bandwidth. Regular 300-site layout retains `1,340/1,340` edges (`min_degree=8`, `n_components=1`, `support_matches_intended_mask=True`); uneven 299-dense + 1-remote stress layout reports `1,246` intended vs `1,238` positive (`missing_numerical_edges=8`, `isolated_site_count=1`, `n_components=2`) and returns `status="unresolved_numerical_graph_underflow"` with empty `trials`/`bases`.

---

## 2. Remote Linux Python 3.10 (`gpu2` `t49976`) & Local Verification Receipts

- **`gpu2` Scheduleurm Task `t49976`** (`csbapr-gpu-py310`, `rc=0`, `665.0s`, `peak_ram=976 MB`, `peak_vram=0 MB`, `cpu_cores=1`, single-threaded BLAS, clean git checkout `22cea1e6`):
  - `check_registry_receipt.json` (`503` B exact match, `cd94ff8c...`) & `check_e1_spec_receipt.json` (`960` B exact match, `7eb69863...`, `0c878b55...`, `access: "sealed"`).
  - `stage3b_primary_adapter_parity_receipt_r12.json`: Default-bound production replay on `108 MB` Stage 3B freeze (`80baa188...`) — **`max_abs_error = 0.0`** across `1,800` pairs and all 5 fields (`is_production_primary_freeze = true`, `npz_access = "blocked"`, `npz_files_opened = 0`).
  - `posix_strict_isolation_and_grant_receipt_r12.json` (`db8d1f28...`): Live non-root Linux (`uid=euid=gid=1000`, PID `225122`) CLI proof against production Stage 3B freeze confirming `tier1a_grant_denied_eval_before_journal = true`, `writable_train_dir_denied_under_strict_posix = true`, `train_dir_readonly_verified = true` (`chmod 0o555`), `os_permission_denied_verified = true` (`inert_sentinel` `mode_octal = "0o0"`, `errno = 13`), `absent_eval_mount` (`status = "absent"`), and `can_read_outcomes = false`.
  - `linux_py310_full_pytest_r12.txt`: **`564 passed in 651.66s (0:10:51)`** (all 92 new Round 12 tests + full 299-site & 300-site Parquet isolated rehearsals!).
- **Local Windows Python 3.13 (`PyArrow 23.0.1`)**: **`562 passed, 2 deselected in 98.90s`** (`exit 0`).

---

## 3. Explicit Tier-W Staged Authorization Requested

Please audit the attached dossier, compact receipts zip (`round12_tier1a_gate_closure_receipts.zip`), and pushed repository (`22cea1e6` / `b3b1a9e5` + this handoff commit) and provide your formal staged release verdict:

1. **Closure of `R12-P1-A`, `R12-P1-B`, `R12-P2-A`, and `R12-P2-B`**: Do you confirm **`VERDICT: milestone_passed`**, **`P0_COUNT: 0`**, **`P1_COUNT: 0`**, **`P2_COUNT: 0`**?
2. **Staged Authorization for Tier 1A ONLY (`PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED`)**:
   - **Authorized scope (Tier 1A ONLY)**: On `gpu2` via `scheduleurm` under single immutable code revision `22cea1e6` (or this doc-only handoff commit with identical `sensingcompress/v2` + `scripts/v2` + `configs/` + `docs/` tree!), execute custodian enumeration & acquisition strictly of **NOAA GHCNh v1.1.0 Australian `AS` annual partitions for `2018–2021` ONLY** (zero `2022–2024` discovery, listing, metadata, downloads, or mounts; zero period-of-record files; full acquisition completeness census distinguishing failed transfer vs genuinely absent file), stage as a flat read-only `0o555` directory of regular files, issue the external `phase2d_custodian_authority_v1` (`authorized_grants: {"train": "<sha>", "eval": null}`) + `tier1a_train_only` grant outside stage/output dirs, and run `run_phase2d_e1_runner.py --role train` under non-root `uid=1000` with an absent eval mount and `chmod 0o000` inert sentinel.
   - **Mandatory Tier 1B Stop Gate**: If eligible common sites `< 300` (on a complete census), archive `infeasibility_receipt.json` and terminate E1 cleanly; if `>= 300`, commit external freeze metadata (`forecast_sha256`, `freeze_receipt.json`, `physical_isolation_receipt.json`, input census/lineage, custodian grant digest, journal snapshot) and **STOP for independent Tier 1B external freeze verification** before ANY `2022–2024` discovery or evaluation (`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS` remains **`SEALED`**!).

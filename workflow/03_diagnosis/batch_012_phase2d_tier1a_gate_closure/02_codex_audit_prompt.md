# Round 12 Tier-L Independent Forensic Audit Prompt (`read-only`, Codex `gpt-6.3-astra @ ultra`)

You are performing an independent **READ-ONLY** Tier-L forensic ground-truth audit of **Round 12 (`batch_012_phase2d_tier1a_gate_closure`)** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**Strict Rules**:
- Reply strictly in **English**.
- Strictly **READ-ONLY** — do NOT modify any repository files.
- Do NOT download any external data or inspect any real `val.npz` files.
- Independently verify closure of ALL FOUR Round 11 Tier-W findings (`R12-P1-A`, `R12-P1-B`, `R12-P2-A`, `R12-P2-B`), complete immutability of all protected scopes, remote `gpu2` Linux Python 3.10 full-rehearsal + live strict-POSIX receipts, and sealed-gate integrity.
- End with explicit tokens: `AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND`, `OPEN_P0_COUNT: <int>`, `OPEN_P1_COUNT: <int>`, `OPEN_P2_COUNT: <int>`, `R12_P1_A: CLOSED|OPEN`, `R12_P1_B: CLOSED|OPEN`, `R12_P2_A: CLOSED|OPEN`, `R12_P2_B: CLOSED|OPEN`, `FULL_FIX_CYCLE_CLOSURE: YES|NO`, and `PHASE2D_DATA_ACCESS: SEALED`.

---

## Mandatory Forensic Checks

### Check 1 — Immutability & Pinned Commitments
Verify via `git diff`:
1. `0` diff bytes across ALL `16/16` frozen Stage 3B files (`745e96da`).
2. `0` diff bytes in `sensingcompress/v2/phase2d_adapter.py` (`80c9343b`, LF SHA-256 `0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023`).
3. `0` diff bytes across `configs/phase2d_exposure_registry.json`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, and `scripts/v2/verify_phase2d_preregistration.py`.
4. `0` diff bytes across ALL `523/523` tracked historical files in `batch_001`–`batch_011` (`819404e3`).
5. Local `check-registry` (`cd94ff8c...`) and `check-e1-spec` (`7eb69863...`, `0c878b55...`, `access == "sealed"`) exit `0` and match the archived `gpu2` receipts byte-for-byte.

### Check 2 — Direct Adversarial Reproduction of `R12-P1-A`, `R12-P1-B`, `R12-P2-A`, `R12-P2-B` (from `Round11_TierW_Checks.py`)
1. **`R12-P1-A` (Default-Deny Custodian Stage Grants & Non-Empty Strict POSIX Isolation)**:
   - Independently execute the dispatch truth table from `Round11_TierW_Checks.py`: confirm `sealed`, `tier1a_train_only`, and `unknown` are ALL **DENIED** for BOTH `train` and `eval` without a matching external custodian grant!
   - Confirm that WITH a synthetically valid completed training freeze AND valid pre-score attestation already present, passing a Tier 1A train-only authority/grant (`authorized_grants={"train": sha, "eval": None}`) to `--role eval` fails closed BEFORE journal construction, input reading, or eval-dir listing (both CLI and runner API)!
   - Confirm expired grant, unanchored grant SHA, wrong role/stage, wrong host/job/inputs_ref/prior_journal_sha256, and mismatched Tier 1B freeze bindings fail closed, while a valid separate Tier 1C eval grant succeeds on the **EXACT SAME scientific commitments (`code_ref`, `spec_sha256`, `registry_sha256`, `document_sha256`, `environment`)**, and post-completion replay is still denied!
   - Confirm `_verify_train_physical_isolation(tmp, ())` now raises `ValueError` (NEVER returns `all_probed_paths_inaccessible=True` on empty probes), and confirm symlinks/subdirs inside `train_dir` and non-strict/writable `train_dir` checks fail closed cleanly.
2. **`R12-P1-B` (Pre-Dictionary Unique Physical Schema & Exact PSV Row Widths)**:
   - Independently reproduce EVERY counterexample from `Round11_TierW_Checks.py` through `_reports` / `_records` with valid source-byte digests:
     - Duplicate `temperature` (`[5, 40]`, `[40, 5]`, `[5, 5]`) rejected in BOTH PSV and Parquet!
     - Duplicate `Station_ID` (both orders) rejected in BOTH PSV and Parquet!
     - Blank / whitespace-padded column name rejected in BOTH PSV and Parquet!
     - PSV row 1 field short AND 1 field extra rejected (including annual tails), while valid explicit empty tokens `""` at exact width pass!
     - Nested/binary Arrow column rejected in Parquet; duplicate JSONL key rejected; existing co-present distinct alias conflict (`Longitude` vs `LONGITUDE`) and annual-tail coordinate conflicts still raise!
3. **`R12-P2-A` (Durable Pre-Scoring Journal Transition & Completion Digest Binding)**:
   - Verify `CrossHostReleaseJournal.record_scoring_start` writes an atomic, chained `ready -> ready (with score_start)` transition BEFORE `_score(...)`: pre-extraction failure leaves `"score_start" not in failed`; post-scoring output-write failure durably retains `failed["score_start"] == scoring_started_at`; completed evaluation binds `completed["evaluation_sha256"] == evaluation_sha256`.
4. **`R12-P2-B` (Numerical Gaussian Graph Support Audit)**:
   - Independently reproduce the 299-dense + 1-remote stress layout from `Round11_TierW_Checks.py`: confirm `verify_graph_numerical_support` reports `support_matches_intended_mask is False`, `isolated_site_count == 1`, `missing_numerical_edges >= 8`, and `_geometry` returns `status == "unresolved_numerical_graph_underflow"` with `bases == []` without changing the median Gaussian bandwidth; confirm the 300-site regular layout retains all `1,340` edges (`support_matches_intended_mask is True`).

### Check 3 — Remote `gpu2` Linux Python 3.10 Full Rehearsal Receipts & Local Fast Pytest
1. Inspect ALL pulled `gpu2` receipts in `workflow/03_diagnosis/batch_012_phase2d_tier1a_gate_closure/results/` (`check_registry_receipt.json`, `check_e1_spec_receipt.json`, `stage3b_primary_adapter_parity_receipt_r12.json`, `posix_strict_isolation_and_grant_receipt_r12.json`, `linux_py310_full_pytest_r12.txt`, and Scheduleurm task summary), cross-checking against local Scheduleurm metadata (`rc=0`, single-threaded BLAS, default primary Stage 3B freeze, `npz_files_opened = 0`, `max_abs_error = 0.0`, full `564/564` Linux Python 3.10 test pass including both 299-site & 300-site Parquet rehearsals + live non-root Linux `chmod 0o000` & read-only `train_dir` strict POSIX isolation proof!).
2. Run local fast pytest (`tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py tests/test_v2_phase2d_runner_rehearsal.py -k "not test_299_terminal_stop and not test_offline_single_shot_rehearsal"`) with single-threaded BLAS + PyArrow PYTHONPATH.

### Check 4 — Sealed-Gate Integrity
Confirm ZERO real E1 Australia inventories, station-year observations, or Phase 2D locked outcome artifacts exist anywhere in the workspace or git history, and non-rehearsal CLI invocations without a custodian grant fail closed with `PHASE2D_DATA_ACCESS: SEALED`.

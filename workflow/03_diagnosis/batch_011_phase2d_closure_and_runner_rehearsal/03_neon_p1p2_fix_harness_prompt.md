# Neon Surgical Harness Prompt — Round 11 Tier-L Closure (`RUNNER_PHYSICAL_ISOLATION` P1 + 2 P2s)

You are executing a surgical, strictly whitelisted closure pass in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` to close the **1 open P1** and **2 open P2s** identified in `workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/02_codex_audit.md` while keeping ALL frozen files, `phase2d_adapter.py`, preregistration configs/docs, and historical batches 100% unmodified.

**Reply strictly in English.**

---

## Strict File Whitelist & Immutability Ban
You may edit **ONLY** these 7 files:
1. `sensingcompress/v2/phase2d_registry.py`
2. `sensingcompress/v2/phase2d_e1_harness.py`
3. `sensingcompress/v2/phase2d_runner.py`
4. `scripts/v2/run_phase2d_e1_runner.py`
5. `tests/test_v2_phase2d_registry.py`
6. `tests/test_v2_phase2d_protocol.py`
7. `tests/test_v2_phase2d_runner_rehearsal.py`

**HARD IMMUTABILITY BAN (ZERO BYTES MODIFIED):**
- ZERO changes to any of the 16 frozen Stage 3B files (`745e96da`).
- ZERO changes to `sensingcompress/v2/phase2d_adapter.py` (`80c9343b`).
- ZERO changes to `configs/phase2d_exposure_registry.json`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, or `scripts/v2/verify_phase2d_preregistration.py` (all 3 pinned SHA-256 digests MUST remain identical!).
- ZERO changes to `workflow/03_diagnosis/batch_001`–`batch_010`.
- ZERO downloads of real external data and ZERO inspection of real `val.npz` files.
- **Python 3.10+ compatibility mandatory** (`datetime.timezone.utc`, NO `datetime.UTC`, NO 3.11-only `fromisoformat("...Z")`).

---

## Exact Surgical Fixes Required

### Fix 1 (`RUNNER_PHYSICAL_ISOLATION`, P1) — OS-Level Physical Isolation Proof & Exact `first_outcome_access_at` vs. `score_start` Separation
1. **Training-Stage Physical Inaccessibility Enforcement & Receipt (`phase2d_runner.py` & `scripts/v2/run_phase2d_e1_runner.py`)**:
   - Add repeatable CLI option `--verify-inaccessible-path` (`action="append"`, `type=Path`, restricted strictly to `--role train`) to `scripts/v2/run_phase2d_e1_runner.py`, forwarding `verify_inaccessible_paths: tuple[Path, ...] = ()` to `run_e1_train_stage`.
   - Implement a fail-closed physical isolation probe `_verify_train_physical_isolation(train_dir, verify_inaccessible_paths)` invoked inside `run_e1_train_stage` **BEFORE** reserving the journal or reading any training files:
     - Resolve `train_dir` and reject if `train_dir` contains any eval-year (`2022`/`2023`/`2024`) station-year files or eval manifest files.
     - For every path `p` in `verify_inaccessible_paths`:
       - Attempt `os.lstat(p)` / existence check; if it does NOT exist (`FileNotFoundError`), record `{path: str(p), exists: False, status: "absent", readable: False}`.
       - If it DOES exist (directory or file), actively attempt from inside the live training process to list it (if directory: `os.listdir(p)`) and/or open it for reading (if file: `open(p, "rb")`; if directory and `os.listdir` raises `PermissionError`, ALSO probe `open(p / probe_sentinel, "rb")` if known or confirm `PermissionError`).
       - If `os.listdir(p)` OR `open(p, "rb")` **succeeds** (does NOT raise `PermissionError`), **FAIL CLOSED IMMEDIATELY** with `ValueError(f"Training process has read access to forbidden outcome path: {p}")` BEFORE touching the journal or training inputs!
       - If `PermissionError` is raised, record `{path: str(p), exists: True, status: "permission_denied", errno: exc.errno, mode_octal: oct(st.st_mode & 0o777), readable: False}`.
     - Record complete runtime execution identity in the returned `physical_isolation` dict:
       - `can_read_outcomes: False`
       - `host: socket.gethostname()`
       - `process_id: str(os.getpid())`
       - `platform: sys.platform`
       - `uid: os.getuid() if hasattr(os, "getuid") else None`
       - `euid: os.geteuid() if hasattr(os, "geteuid") else None`
       - `gid: os.getgid() if hasattr(os, "getgid") else None`
       - `train_dir_real_path: str(Path(train_dir).resolve())`
       - `inaccessible_path_probes: [...]`
       - `os_permission_denied_verified: any(probe["status"] == "permission_denied" for probe in probes)`
       - `all_probed_paths_inaccessible: all(not probe["readable"] for probe in probes)`
     - Note: in `run_e1_train_stage`, persist `job.out_dir / "physical_isolation_receipt.json"` (canonical JSON, SHA-256 recorded in the returned train receipt as `physical_isolation_receipt_sha256`), embed `physical_isolation` inside `infeasibility_receipt.json` AND `freeze_manifest.json` (and `freeze_receipt.json` should NOT break any existing fields; keep `freeze_receipt.json` clean or add `physical_isolation_receipt_sha256` consistently in both train and `_verify_frozen` — wait: keep `physical_isolation` inside `physical_isolation_receipt.json` + `freeze_manifest.json` + `infeasibility_receipt.json` and check carefully that hidden-future invariance STILL holds byte-identically when `train_dir` and `verify_inaccessible_paths` are identical across runs! **CRITICAL DETAIL**: Do NOT put volatile `process_id` or `tmp_path` timestamps inside `freeze_manifest.json` if `test_offline_single_shot_rehearsal` asserts `(tmp_path / "training" / "freeze_manifest.json").read_bytes() == (tmp_path / "repeat" / "freeze_manifest.json").read_bytes()`! Put process-specific fields (`process_id`, `probed_at`, `train_dir_real_path`, `inaccessible_path_probes`) in the standalone `physical_isolation_receipt.json` AND return `physical_isolation` / `physical_isolation_receipt_sha256` in the CLI JSON stdout + journal/receipt without breaking byte-identical `freeze_manifest.json` / `freeze_receipt.json` across independent hidden-future-invariance repeats!!).
     - Double-check that! That is a super clean design:
       - `freeze_manifest.json` and `freeze_receipt.json` remain 100% deterministic & byte-identical across repeated runs with identical training inputs even when hidden future files mutate!
       - `physical_isolation_receipt.json` is written alongside them in `job.out_dir` with full live-process OS permission-denial proof (`uid`, `euid`, `gid`, `process_id`, `host`, `inaccessible_path_probes`, `os_permission_denied_verified`, `all_probed_paths_inaccessible`, `can_read_outcomes: False`), and its digest `physical_isolation_receipt_sha256` is returned by `run_e1_train_stage`!
2. **Exact Separation of `first_outcome_access_at` vs. `score_start` (`phase2d_registry.py` & `phase2d_runner.py`)**:
   - In `sensingcompress/v2/phase2d_registry.py`:
     - Update `_check_history`: when an `eval` attempt transitions from `ready` -> `completed`, allow `score_start` (in addition to `ended_at`) to be added on finalization if it was omitted at reservation time. (Keep backwards compatibility if a caller DOES pass `score_start` at reservation time!)
     - Update `_check_evaluation`:
       - Always require `first_outcome_access_at` on `eval` attempts and enforce `_moment(train, "freeze_committed_at") <= before < access`.
       - If `"score_start"` IS present OR `attempt["status"] == "completed"`, require `"score_start"` and enforce `access <= _moment(attempt, "score_start")` and (if `"ended_at"` present) `_moment(attempt, "ended_at") >= _moment(attempt, "score_start")`.
       - For recovery from a prior failed `eval` attempt `previous`: use `_moment(previous, "score_start")` if `"score_start"` is in `previous`, otherwise `_moment(previous, "first_outcome_access_at")`; enforce `access > prev_anchor` (and `start > prev_anchor` when `start` is present) and `before >= prev_anchor`.
   - In `sensingcompress/v2/phase2d_runner.py` (`run_e1_eval_stage`):
     - Reserve the journal with `first_outcome_access_at=grant` (do **NOT** set `score_start=grant` at reservation time!).
     - Authorize & extract `eval_dir`.
     - Immediately before `_score(...)`, capture `scoring_started_at = _now()` (guaranteeing `first_outcome_access_at <= scoring_started_at`).
     - Finalize the journal with `job.finish(journal, "completed", score_start=scoring_started_at, ended_at=_now())`, so the journal's `score_start` is literally identical to `evaluation.json["scoring_started_at"]` and accurately reflects the true post-extraction scoring start timestamp!
3. **POSIX OS `chmod 0o000` Proof in `tests/test_v2_phase2d_runner_rehearsal.py`**:
   - In `test_offline_single_shot_rehearsal`:
     - BEFORE running training, verify the **negative fail-closed check**: invoking `--role train --verify-inaccessible-path <readable eval dir>` MUST fail closed (`returncode != 0`, `"read access to forbidden outcome path"`) and leave the journal completely untouched!
     - On POSIX non-root (`os.name == "posix" and os.geteuid() != 0`, i.e., Linux `gpu2`!), actually set `os.chmod(eval_dir, 0o000)` (wrapped in `try ... finally: os.chmod(eval_dir, 0o700)` so cleanup never fails!), run the 300-site training subprocess with `--verify-inaccessible-path <eval_dir>` AND `--verify-inaccessible-path <tmp_path / "absent_eval_mount">`, and assert:
       - Training succeeds (`status == "completed"`),
       - `training/physical_isolation_receipt.json` exists and matches `first["physical_isolation_receipt_sha256"]`,
       - `iso["can_read_outcomes"] is False`, `iso["os_permission_denied_verified"] is True`, `iso["all_probed_paths_inaccessible"] is True`, and the `eval_dir` probe has `status == "permission_denied"`, `exists is True`, `readable is False`, while `absent_eval_mount` has `status == "absent"`, `exists is False`, `readable is False`!
       - Restore `os.chmod(eval_dir, 0o700)` ONLY after `freeze_manifest.json` and `freeze_receipt.json` are committed (and do the same `0o000` lock during the hidden-future-invariance repeat training run after mutating `eval_dir`!).
     - On Windows (where POSIX `chmod 0o000` does not restrict the owner), still verify the negative readable-dir fail-closed check AND pass `--verify-inaccessible-path <tmp_path / "absent_eval_mount">` to verify `status == "absent"` and `all_probed_paths_inaccessible is True`!
     - Also assert in `test_offline_single_shot_rehearsal` that for the completed evaluation journal entry `c`:
       - `c["first_outcome_access_at"] < c["score_start"] == results["scoring_started_at"] <= c["ended_at"]` (using `<=` on `first_outcome_access_at` vs `score_start` or strict `<` since 300-site Parquet extraction takes >1s — assert `c["score_start"] == results["scoring_started_at"]` and `c["first_outcome_access_at"] < c["score_start"]`!).

---

### Fix 2 (`ANNUAL_TAIL_COORDINATE_CHECK`, P2) — Epoch-Coordinate Reconciliation on ALL Station-Year Rows Including Dec 31 `21:00:01Z..23:59:59Z`
1. In `sensingcompress/v2/phase2d_e1_harness.py`:
   - Extract a clean helper `validate_row_epoch_coordinates(row, aliases, locations)` (checking `station_id in aliases`, finite `longitude`/`latitude`, and `abs(lon - lon0) <= tol + ATOL and abs(lat - lat0) <= tol + ATOL`, raising the exact existing `ValueError("Report coordinates disagree with registered physical epoch; relocation reconciliation required")` on disagreement) and call it from `align_reports`.
2. In `sensingcompress/v2/phase2d_runner.py`:
   - Pass `aliases, locations` (from `e1._station_index(epochs)`) into `_reports(...)` so that **EVERY** normalized row in every station-year file — including annual-tail rows after `2021-12-31T21:00:00Z` (`train`) and `2024-12-31T21:00:00Z` (`eval`) — is validated against the registered physical epoch coordinates **BEFORE** the `if stamp <= cutoff:` filter discards rows after the final 3-hourly alignment tick!
3. Add a direct regression test in `tests/test_v2_phase2d_protocol.py` (or `tests/test_v2_phase2d_registry.py`) reproducing Codex's exact PSV/Parquet annual-tail counterexample (`2021-12-31T22:00:00Z` for `train` and `2024-12-31T22:00:00Z` for `eval` with ancillary-only missing values and `Longitude=145°` vs registered `132°`) and verifying BOTH now raise `ValueError("Report coordinates disagree with registered physical epoch; relocation reconciliation required")`!

---

### Fix 3 (`SPATIAL_DELETION_REPORTING`, P2) — Per-Cell Held-Target Removal Accounting in Spatial Deletions
1. In `sensingcompress/v2/phase2d_e1_harness.py` (`_uncertainty` & `level1_outcomes_and_uncertainty`):
   - Track, for each spatial deletion cell `c`, how many held targets are removed in each rotation (`removed_held_targets_by_rotation: list[int]`), how many distinct held sites across the 3 rotations are removed (`removed_unique_held_sites: int`), and whether the cell is an effective deletion (`effective_deletion: bool`, i.e., `removed_unique_held_sites > 0`).
   - Add those 3 fields to every dict inside `uncertainty["spatial_deletions"]`, AND add `uncertainty["spatial_deletion_summary"] = dict(total_cells=len(spatial), effective_deletion_cells=..., unchanged_cells=...)`.
   - Preserve exact existing keys (`cell`, `usable`, `counts`, `macro`) and primary decision / bootstrap math unchanged!
2. Add targeted assertions in `tests/test_v2_phase2d_protocol.py` AND `tests/test_v2_phase2d_runner_rehearsal.py` verifying:
   - Every entry in `spatial_deletions` reports `removed_held_targets_by_rotation`, `removed_unique_held_sites`, and `effective_deletion`,
   - Unchanged cells (`removed_unique_held_sites == 0`) have `effective_deletion is False` and `macro` equal to the nominal full-cohort macro score, while effective cells have `removed_unique_held_sites > 0` and `effective_deletion is True`,
   - `spatial_deletion_summary["total_cells"] == effective_deletion_cells + unchanged_cells == len(spatial_deletions)`.

---

## Mandatory Verification Before Returning
Run ALL of the following locally (using `$env:PYTHONDONTWRITEBYTECODE="1"`, `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"`, `$env:OMP_NUM_THREADS="1"`, `$env:OPENBLAS_NUM_THREADS="1"`, `$env:MKL_NUM_THREADS="1"`, and PyArrow `PYTHONPATH`):
1. `git diff --name-only` — confirm ONLY files in the 7-file whitelist were modified; confirm `git diff 745e96da -- <16 frozen files>` is 0 bytes, `git diff 80c9343b -- sensingcompress/v2/phase2d_adapter.py` is 0 bytes, and `configs/` + `docs/` + `scripts/v2/verify_phase2d_preregistration.py` are 0 bytes!
2. `python -B scripts/v2/verify_phase2d_preregistration.py check-registry` and `check-e1-spec` — confirm all 3 pinned SHA-256 digests (`cd94ff8c...`, `7eb69863...`, `0c878b55...`) are unchanged and pass!
3. `python -B -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py` — confirm 100% PASS!
4. Run a fast targeted unit test of the new `--verify-inaccessible-path` negative/positive checks, `first_outcome_access_at < score_start`, annual-tail coordinate rejection, and spatial-deletion accounting! (Do NOT run the heavy 300-site Parquet rehearsal locally on Windows — that will run on remote Linux `gpu2` via `scheduleurm` right after!)
5. Return a concise English summary of all edits, modified file list, exact pytest output, and verification receipts.

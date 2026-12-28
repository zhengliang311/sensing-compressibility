# Neon Surgical Harness Prompt — Round 12 (`batch_012_phase2d_tier1a_gate_closure`) Pre-Tier-1A Offline Closure (`R12-P1-A`, `R12-P1-B`, `R12-P2-A`, `R12-P2-B`)

You are executing a single surgical, strictly whitelisted offline closure pass in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` to close ALL FOUR findings from ChatGPT Web `6.3 Astra Pro` (`workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/web_attachments/Round11_TierW_Review.md` and `Round11_TierW_Checks.py`): **`R12-P1-A`**, **`R12-P1-B`**, **`R12-P2-A`**, and **`R12-P2-B`**.

**Reply strictly in English.**

---

## Strict File Whitelist & Hard Immutability Ban
You may edit **ONLY** these 7 files:
1. `sensingcompress/v2/phase2d_registry.py`
2. `sensingcompress/v2/phase2d_e1_harness.py`
3. `sensingcompress/v2/phase2d_runner.py`
4. `scripts/v2/run_phase2d_e1_runner.py`
5. `tests/test_v2_phase2d_registry.py`
6. `tests/test_v2_phase2d_protocol.py`
7. `tests/test_v2_phase2d_runner_rehearsal.py`

**HARD IMMUTABILITY BAN (ZERO DIFF BYTES):**
- ZERO changes to any of the 16 frozen Stage 3B files (`745e96da`).
- ZERO changes to `sensingcompress/v2/phase2d_adapter.py` (`80c9343b`).
- ZERO changes to `configs/phase2d_exposure_registry.json`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, or `scripts/v2/verify_phase2d_preregistration.py` (all 3 pinned SHA-256 digests `REGISTRY_SHA256 = cd94ff8c...`, `SPEC_SHA256 = 7eb69863...`, `DOCUMENT_SHA256 = 0c878b55...` and `access == "sealed"` MUST remain 100% UNCHANGED!).
- ZERO changes to `workflow/03_diagnosis/batch_001`–`batch_011` (`819404e3`).
- ZERO downloads of real external data and ZERO inspection of real `val.npz` files.
- **Python 3.10+ compatibility mandatory** (`datetime.timezone.utc`, NO `datetime.UTC`, NO Python-3.11-only `fromisoformat("...Z")`).

---

## Exact Required Closures

### Fix 1 (`R12-P1-A`, P1) — Default-Deny Role-Specific External Custodian Stage Grants + Non-Empty Physical Isolation Evidence
1. **Default-Deny Stage-Grant Dispatch Authorization (`sensingcompress/v2/phase2d_runner.py` & `scripts/v2/run_phase2d_e1_runner.py`)**:
   - Keep `configs/phase2d_e1_australia_spec.json` (`access: "sealed"`) permanently unchanged so scientific commitments (`registry`, `spec`, `document`, `stage3b`, `code_ref`, `environment`) stay **100% IDENTICAL** across Tier 1A training, Tier 1B freeze verification, and Tier 1C evaluation!
   - Add 3 optional fields to `Dispatch` (default `None`) and matching CLI options to `scripts/v2/run_phase2d_e1_runner.py`:
     - `--custodian-authority-json` (`Path`) — independent external custodian authority manifest anchoring currently authorized grant SHA-256 digests by role (`{"train": "<sha256>|null", "eval": "<sha256>|null"}`) OUTSIDE the job's own arguments and writable directories.
     - `--stage-grant-json` (`Path`) — role-specific custodian stage grant JSON.
     - `--expected-stage-grant-sha256` (`64-hex`) — expected SHA-256 of the stage grant.
   - **Strict Default-Deny in `Dispatch.verify(role)` (executes BEFORE journal construction, input reading, or directory listing!)**:
     - Always call `receipt = pins.check_e1_spec()`.
     - **NEVER admit dispatch based on `receipt["access"] != "sealed"`!** In fact, require `receipt["access"] == "sealed"` (any tampered or unknown `access` value like `"tier1a_train_only"` or `"unknown"` MUST raise `ValueError("PHASE2D_DATA_ACCESS: SEALED (unapproved specification access state)")`!).
     - When `not self.rehearsal_mode` (production): ALL THREE grant fields (`custodian_authority_json`, `stage_grant_json`, `expected_stage_grant_sha256`) are **mandatory**; if ANY is missing, IMMEDIATELY raise `ValueError("PHASE2D_DATA_ACCESS: SEALED")`.
     - When `self.rehearsal_mode` (synthetic): if ANY of the 3 grant fields is supplied, ALL THREE must be supplied and undergo the exact same `_verify_stage_grant(...)` verification (with `synthetic=True`). Also verify in rehearsal mode that `out_dir`, `journal_path`, and `inputs_manifest` do NOT reside inside the repository root (`pins.ROOT`)!
     - Implement `_verify_stage_grant(self, role, commitments, *, stage_dir=None, expected_stage3b_sha256=None)`:
       1. Confirm `custodian_authority_json` and `stage_grant_json` are existing regular files (`is_file()` and not symlinks) outside `self.out_dir` (and disjoint from `stage_dir` if provided).
       2. Read `authority_bytes = custodian_authority_json.read_bytes()`, `authority_sha = sha256(authority_bytes).hexdigest()`, `authority = json.loads(authority_bytes)`. Verify:
          - `authority.get("authority_version") == "phase2d_custodian_authority_v1"`
          - `authority.get("release_id") == RELEASE` and `authority.get("unit_id") == UNIT`
          - `authority.get("synthetic") is self.rehearsal_mode`
          - `grants_map = authority.get("authorized_grants")` is a `dict` with `set(grants_map.keys()) <= {"train", "eval"}` (reject unknown role keys!).
          - `anchored_sha = grants_map.get(role)` — if `anchored_sha is None`, IMMEDIATELY raise `ValueError(f"PHASE2D_DATA_ACCESS: SEALED (role {role!r} not authorized by custodian)")`!
          - Verify `anchored_sha == self.expected_stage_grant_sha256` (so a job cannot self-authorize by inventing a grant SHA in its CLI arguments!).
       3. Read `grant_bytes = stage_grant_json.read_bytes()`, `grant_sha = sha256(grant_bytes).hexdigest()`, `grant = json.loads(grant_bytes)`. Verify:
          - `grant_sha == self.expected_stage_grant_sha256` and `sc.canonical_sha256(grant) == grant_sha` (canonical bytes match exact SHA-256).
          - `grant.get("grant_version") == "phase2d_stage_grant_v1"`
          - `grant.get("status") == "authorized"`
          - `grant.get("release_id") == RELEASE` and `grant.get("unit_id") == UNIT`
          - `grant.get("synthetic") is self.rehearsal_mode`
          - `grant.get("allowed_role") == role`
          - Expected stage name: `"tier1a_train_only"` if `role == "train"` else `"tier1c_eval_only"` (reject any other `stage` value!).
          - Explicit-timezone validity window: `issued = e1._utc(grant["issued_at"])`, `expires = e1._utc(grant["expires_at"])`, `now = e1._utc(_now())`; require `issued <= now <= expires`!
          - Exact scientific commitment match (identical across Tier 1A and Tier 1C!):
            - `grant.get("code_ref") == commitments["code_ref"]`
            - `grant.get("environment") == commitments["environment"]`
            - `grant.get("registry_sha256") == commitments["registry"]`
            - `grant.get("spec_sha256") == commitments["spec"]`
            - `grant.get("document_sha256") == commitments["document"]`
            - `stage3b_pin = expected_stage3b_sha256 or commitments["stage3b"]`; verify `e1._require_digest(grant.get("stage3b_freeze_sha256"), "Stage 3B grant")` and (when `not self.rehearsal_mode`) `grant["stage3b_freeze_sha256"] == STAGE3B_FREEZE_SHA256`, and if `expected_stage3b_sha256` provided, `grant["stage3b_freeze_sha256"] == expected_stage3b_sha256`.
          - Exact dispatch binding:
            - `grant.get("authorized_host") == socket.gethostname()`
            - `grant.get("authorized_job_id") == self.job_id`
            - `grant.get("expected_prior_journal_sha256") == self.prior_journal_sha256`
            - `grant.get("authorized_inputs_ref") == self.inputs_ref`
          - Role-specific fields:
            - If `role == "train"`: require `grant.get("source_years") == [2018, 2019, 2020, 2021]` and `grant.get("prohibited_years") == [2022, 2023, 2024]`.
            - If `role == "eval"`: require `grant.get("source_years") == [2022, 2023, 2024]`, plus 64-hex `forecast_sha256`, `freeze_receipt_sha256`, `train_journal_sha256`, and non-empty `train_attempt_id`. (In `run_e1_eval_stage`, BEFORE reserving the journal, verify these 4 Tier 1B freeze bindings against the completed `train` attempt in the journal, `freeze_manifest`, and `freeze_receipt`!)
       4. Return a clean `grant_evidence = dict(custodian_authority_sha256=authority_sha, stage_grant_sha256=grant_sha, stage=grant["stage"], allowed_role=grant["allowed_role"], issued_at=grant["issued_at"], expires_at=grant["expires_at"])` recorded in the journal attempt (`job.reserve(...)`), WITHOUT altering the invariant `commitments` dict stored inside `freeze_manifest.json`!
     - **CRITICAL**: In `run_e1_train_stage` and `run_e1_eval_stage`, call `job.verify(role)` (including `_verify_stage_grant`) **BEFORE** instantiating `CrossHostReleaseJournal`, touching `train_dir`/`eval_dir`, or reading `inputs_manifest`! Also verify `stage_dir` is disjoint from `custodian_authority_json` and `stage_grant_json`!
2. **Non-Empty Physical Isolation Evidence (`_verify_train_physical_isolation`)**:
   - **REJECT empty probe list unconditionally**: if `not verify_inaccessible_paths`, IMMEDIATELY raise `ValueError("Physical isolation requires explicit inaccessible outcome/sentinel path probes")`! (`_verify_train_physical_isolation(tmp, ())` MUST raise `ValueError`, NEVER return `all_probed_paths_inaccessible=True`!).
   - Reject any symlink or subdirectory inside `train_dir` (`if entry.is_symlink() or not entry.is_file(): raise ValueError(...)` — flat directory of regular files only!).
   - Add parameter `require_strict_posix_isolation: bool = False` (automatically `True` inside `run_e1_train_stage` whenever `not job.rehearsal_mode` AND `os.name == "posix"`, or when `grant.get("require_strict_posix_isolation") is True`):
     - Require non-root `os.geteuid() != 0`,
     - Require BOTH at least one `status == "absent"` probe (absent evaluation mount) AND at least one `status == "permission_denied"` probe (`errno == 13`, denied inert sentinel),
     - Require `train_dir` is read-only (`(os.stat(train_dir).st_mode & 0o222) == 0` and `not os.access(train_dir, os.W_OK)`), recording `train_dir_readonly_verified: bool` in the isolation receipt!
   - Update rehearsal test helpers (`test_299_terminal_stop`, `_train`, etc.) so EVERY training call supplies explicit inaccessible probes (absent path + `chmod 0o000` inert sentinel on POSIX!).

---

### Fix 2 (`R12-P1-B`, P1) — Pre-Dictionary Physical Schema & Exact PSV Row-Width Validation
In `sensingcompress/v2/phase2d_runner.py` (`_records`):
1. **PSV Reader**:
   - Replace `csv.DictReader` with `csv.reader(StringIO(data.decode("utf-8")), delimiter="|")`.
   - Read header row first; reject missing/empty header.
   - Validate every header column name is a non-blank string (`bool(col) and col == col.strip()`) and **strictly unique** (`len(set(header)) != len(header)` -> `ValueError("Duplicate or blank physical column name in GHCNh PSV header")`).
   - For EVERY data row (including annual tail rows!): enforce **`len(values) == len(header)`**; if shorter OR longer, raise `ValueError("Malformed GHCNh PSV row width")`!
   - Preserve legitimate explicit empty string tokens `""` when `len(values) == len(header)` so existing QC rules still accept valid empty provenance fields (e.g., blank `Measurement_Code`).
   - Construct dict via `dict(zip(header, values))` ONLY after unique header and exact width are verified!
2. **Parquet Reader**:
   - Open `pf = pq.ParquetFile(BytesIO(data))`, read `schema = pf.schema_arrow`, `names = list(schema.names)`.
   - Reject empty `names`, blank/whitespace-padded column names, or **duplicate physical column names** (`len(set(names)) != len(names)` -> `ValueError("Duplicate or blank physical column name in GHCNh Parquet schema")`) BEFORE calling `to_pylist()` or converting to dicts!
   - Validate Arrow types: reject nested types (`pa.types.is_nested(field.type)`) or raw binary types (`pa.types.is_binary(field.type)`, `pa.types.is_large_binary(field.type)`, `pa.types.is_fixed_size_binary(field.type)`).
   - Keep existing `DATE` `datetime -> isoformat()` conversion and preserve existing distinct-alias reconciliation (`Longitude` vs `LONGITUDE`) inside `normalize_ghcnh_v110_row`!
3. **JSONL Reader (rehearsal-only)**:
   - Parse each line with `object_pairs_hook` rejecting duplicate or blank keys (`ValueError("Duplicate or blank key in GHCNh JSONL record")`).

---

### Fix 3 (`R12-P2-A`, P2) — Durable Pre-Scoring Journal Transition & Completion Output Digest Binding
1. In `sensingcompress/v2/phase2d_registry.py`:
   - In `_check_history`: allow a trailing `ready` eval attempt to transition `ready (no score_start)` -> `ready (with score_start)` in-place (retaining every other field identically!), AND allow `ready -> completed` for `eval` to add `evaluation_sha256` (in addition to `ended_at` and optional `score_start`).
   - In `_check_evaluation`: if `attempt["status"] == "completed"` and `"evaluation_sha256"` is present, validate it with `_sha(attempt, "evaluation_sha256")`.
   - Add `CrossHostReleaseJournal.record_scoring_start(self, attempt_id, *, score_start, prior_journal_sha256)`: atomically acquires lock, validates `prior_journal_sha256`, confirms `attempt_id` exists in `ready` state with `role == "eval"` and `"score_start" not in prior`, appends the chained transition setting `score_start=score_start` (keeping `status="ready"`), validates the full journal via `_snapshot`, `fsync`s, and atomically replaces the journal file!
2. In `sensingcompress/v2/phase2d_runner.py` (`run_e1_eval_stage`):
   - Immediately after `_extract(...)` completes and **BEFORE `_score(...)` begins**, capture `scoring_started_at = _now()` and call:
     `journal.record_scoring_start(job.attempt_id, score_start=scoring_started_at, prior_journal_sha256=journal.snapshot()["journal_sha256"])`
   - Then run `result = _score(...)`, write `evaluation.json` (returning `report` SHA-256), and finalize via:
     `job.finish(journal, "completed", evaluation_sha256=report, ended_at=_now())`
   - Result: pre-extraction technical failures have `"score_start" not in failed`, post-scoring output-write failures **durably retain** `failed["score_start"] == scoring_started_at` in the journal, and completed evaluations bind `completed["evaluation_sha256"] == done["evaluation_sha256"]`!

---

### Fix 4 (`R12-P2-B`, P2) — Numerical Gaussian Graph Support Verification (No Adaptive Bandwidth)
1. In `sensingcompress/v2/phase2d_e1_harness.py`:
   - Add `verify_graph_numerical_support(site_ids, lon_lat, adj, *, k=8)`:
     - Recompute the exact intended symmetrized `k`-NN binary neighbor mask `intended_mask` using the exact same geodesic tie-break ordering as `build_8nn_geodesic_graph`.
     - Compare `positive_mask = (np.asarray(adj, float) > 0)` against `intended_mask`.
     - Return `dict(expected_edges=..., positive_edges=..., missing_numerical_edges=..., support_matches_intended_mask=bool(np.array_equal(positive_mask, intended_mask)), min_degree=int(positive_mask.sum(axis=1).min()), n_components=int(nx.number_connected_components(nx.from_numpy_array(positive_mask))), isolated_site_count=int((positive_mask.sum(axis=1) == 0).sum()))`.
   - Do **NOT** modify `build_8nn_geodesic_graph`'s return type or adaptively alter its median Gaussian bandwidth!
2. In `sensingcompress/v2/phase2d_runner.py` (`_geometry`):
   - Compute `support_audit = e1.verify_graph_numerical_support(sites, coords, adj, k=rule["k"])`.
   - If `not support_audit["support_matches_intended_mask"]`, skip rewiring and return `dict(status="unresolved_numerical_graph_underflow", support_audit=support_audit, trials=[], bases=[])` (so `spatial_coherence_excess` is reported unresolved without data-dependent bandwidth alteration!).
   - Otherwise proceed normally and include `status=("ok" if len(bases) == len(trials) else "unresolved_insufficient_mixing")` and `support_audit=support_audit`.

---

## Mandatory New Regression Tests
Add comprehensive offline tests across `tests/test_v2_phase2d_registry.py`, `tests/test_v2_phase2d_protocol.py`, and `tests/test_v2_phase2d_runner_rehearsal.py` covering EVERY exit condition from `Round11_TierW_Review.md`:
1. **`R12-P1-A` Exit Tests**:
   - Dispatch-only truth table: `sealed`, `tier1a_train_only`, and `unknown` ALL denied for BOTH `train` and `eval` without a valid custodian grant!
   - Full synthetic custodian-grant lifecycle (both CLI and runner API):
     - Valid Tier 1A train grant (`allowed_role="train"`, `authorized_grants={"train": sha, "eval": None}`) authorizes synthetic train;
     - **With a synthetically valid completed training freeze AND valid pre-score attestation already present**, passing that Tier 1A authority/grant to `--role eval` MUST fail closed BEFORE journal construction, input reading, or eval-dir listing!
     - Expired grant, wrong host, wrong job_id, wrong inputs_ref, wrong prior_journal_sha256, tampered grant SHA, unanchored grant SHA, and unknown stage name ALL fail closed!
     - Issuing a separate Tier 1C eval grant (`authorized_grants={"train": train_sha, "eval": eval_sha}`, bound to exact `forecast_sha256`, `freeze_receipt_sha256`, `train_attempt_id`, `train_journal_sha256`) authorizes synthetic evaluation on the **EXACT SAME scientific commitments (`code_ref`, `spec_sha256`, `registry_sha256`, `document_sha256`, `environment`)**, and replay after completion is still denied!
   - Empty isolation probe list `_verify_train_physical_isolation(tmp, ())` raises `ValueError`!
   - Strict POSIX isolation mode (`require_strict_posix_isolation=True` on non-root Linux) rejects writable `train_dir`, rejects symlinks/subdirs inside `train_dir`, rejects probe lists missing either an `absent` path or a `permission_denied` inert sentinel, and passes on a read-only flat `train_dir` + absent eval mount + `chmod 0o000` inert sentinel!
2. **`R12-P1-B` Exit Tests**:
   - Duplicate `temperature` columns in BOTH orders (`[5, 40]` and `[40, 5]`) AND identical duplicate columns (`[5, 5]`) rejected in BOTH PSV and Parquet!
   - Duplicate `Station_ID` in BOTH orders rejected in BOTH PSV and Parquet!
   - Blank column name rejected in BOTH PSV and Parquet!
   - PSV row 1 field short AND 1 field extra rejected (including on annual-tail rows!), while valid explicit empty provenance tokens `""` at exact width are accepted!
   - Nested/binary Arrow column rejected in Parquet; duplicate JSONL key rejected; existing co-present alias conflict (`Longitude` vs `LONGITUDE`) and annual-tail coordinate conflict tests remain green!
3. **`R12-P2-A` Exit Tests**:
   - Pre-extraction failure leaves `"score_start" not in failed` in the journal;
   - Post-scoring output-write failure (simulated after `_score` returns) **durably retains** `failed["score_start"] == scoring_started_at` in the journal;
   - Completed evaluation binds `completed["evaluation_sha256"] == done["evaluation_sha256"]` and `first_outcome_access_at < score_start == scoring_started_at <= ended_at`!
4. **`R12-P2-B` Exit Tests**:
   - Reproduce ChatGPT's exact 299-dense + 1-remote stress layout (`coords = [(130 + 0.006*(i%20), -25 + 0.005*(i//20)) for i in range(299)] + [(131.0, -25.0)]`): assert `support_matches_intended_mask is False`, `isolated_site_count == 1`, `missing_numerical_edges >= 8`, and `_geometry` returns `status == "unresolved_numerical_graph_underflow"` with `bases == []` without altering bandwidth!
   - On well-posed 300-site rehearsal layout: assert `support_matches_intended_mask is True`, `missing_numerical_edges == 0`, `isolated_site_count == 0`, `n_components == 1`!

---

## Mandatory Local Verification Before Returning
Run ALL of the following locally (`PYTHONDONTWRITEBYTECODE=1`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, PyArrow `PYTHONPATH`):
1. `git diff --name-only` — confirm ONLY files in the 7-file whitelist were modified; confirm `0` diff bytes across all 16 Stage 3B files (`745e96da`), `phase2d_adapter.py` (`80c9343b`), `configs/`, `docs/`, `scripts/v2/verify_phase2d_preregistration.py`, and `batch_001`–`batch_011` (`819404e3`).
2. `python -B scripts/v2/verify_phase2d_preregistration.py check-registry` and `check-e1-spec` — confirm all 3 pinned SHA-256 digests (`cd94ff8c...`, `7eb69863...`, `0c878b55...`) and `access == "sealed"` are unchanged and pass!
3. Run fast local pytest: `python -B -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py tests/test_v2_phase2d_runner_rehearsal.py -k "not test_299_terminal_stop and not test_offline_single_shot_rehearsal"` — confirm 100% PASS! (Do NOT run the heavy 300-site Parquet tests on Windows; those will run on remote Linux `gpu2` via `scheduleurm`!)
4. Verify Python 3.10 AST syntax compatibility across all 7 edited files.
5. Return a concise English summary of all edits, modified file list, exact pytest output, and verification receipts.

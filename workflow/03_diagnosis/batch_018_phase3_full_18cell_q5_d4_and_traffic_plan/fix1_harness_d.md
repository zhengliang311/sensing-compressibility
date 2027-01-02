# Neon Surgical Fix Harness (Fix Cycle 1) — Workstream P3-D (Tier 3 WebTRIS Custody & Labeled Robustness Temporal Runner)

Reply strictly in **English**.

You are closing Tier-L Read-Only Codex audit findings in an isolated git worktree (`work/phase3-fix-d`).
**Strict File Whitelist** — modify ONLY these Phase 3 files (ZERO edits to any historical frozen `5d82fe94` file!):
1. `configs/phase3_tier3_webtris_spec.json`
2. `sensingcompress/v2/phase3_tier3_webtris_custody.py`
3. `scripts/v2/run_phase3_tier3_webtris.py`
4. `scripts/v2/run_phase3_robustness_temporal.py`
5. `tests/test_phase3_tier3_webtris.py`

## Mandatory Fixes to Implement & Test

### 1. Close `P0-03` (Complete Tier 3 Frozen Decoder Portfolio: `D1` + `D3_graph` + `D4_signed_readout`)
- Update `configs/phase3_tier3_webtris_spec.json` to explicitly declare the full 3-family decoder confirmation endpoint:
  - `"decoders"`: `["D1_graph_reg_lmmse", "D3_graph", "D4_signed_readout"]`
  - `"decoder_budget_fracs"`: `[0.10, 0.20, 0.50]`
  - `"decoder_rotation"`: `0`
  - `"d4_training"`: `{"epochs": 80, "batch_size": 64, "patience": 6, "val_fraction": 0.15, "weight_decay": 1e-4, "k_hops": 2, "signed_lambda": 0.25, "seeds": [20261222]}` (CLI-overridable `--d4-epochs` for fast synthetic tests ONLY while verifying default 80 epochs in spec!)
- In `sensingcompress/v2/phase3_tier3_webtris_custody.py`:
  - During `freeze` (Tier 3A DEV-ONLY): for each of the 3 WebTRIS panels (`webtris_m25_L0`, `webtris_major_motorways_L1`, `webtris_all_active_L2`), fit and serialize (using `sensingcompress.v2.phase3_d4_scalable.ScalableDecoder` and `fit_d4_scalable`!) the frozen `D3_graph` ridge states AND `D4_signed_readout` checkpoints at the 3 canonical budgets (`0.10, 0.20, 0.50`, placement `P2_phys`, rotation 0), saving them under `freeze_dir/decoders/` and recording EVERY checkpoint's exact SHA-256 in `tier3a_freeze_manifest.json` and `tier3a_freeze_receipt.json`!
  - In release readiness & `acquire` / `score` pre-flight: **FAIL CLOSED** if any of the 3 panels lacks verified `D1`, `D3_graph`, or `D4_signed_readout` frozen artifacts or if any checkpoint SHA-256 fails verification!
  - During `score` (Tier 3B Offline Single-Shot): verify all frozen decoder checksums, evaluate `D1`, `D3_graph`, AND `D4_signed_readout` on the blind Q2 2024 window (both physical RMSE and equal-site standardized RMSE across the full Q2 window and per 30-day block), and emit full `decoders` endpoint results in `tier3b_evaluation.json` and `tier3b_summary.json`!
  - Also optimize `_hazards` in `phase3_tier3_webtris_custody.py` so it uses streaming `phase3_fault_robustness.disjoint_panel_hazards` (or streaming haversine without allocating an `N x N` distance matrix on `webtris_all_active_L2` `N=6,080`!).

### 2. Close `P0-04` (Strict Allowlist Offline Path Isolation for BOTH `freeze` & `score` + POSIX `0o555` Directory Sealing)
- Implement strict role-specific audit hooks in `phase3_tier3_webtris_custody.py`:
  - **`freeze` hook**:
    - Forbid ALL network sockets (`socket.connect`, `socket.getaddrinfo`, etc.).
    - Forbid ALL reads of any file matching `val.npz`, `test.npz`, `eval_*.npz`, `tier3b*`, `20240401`, `2024_04` anywhere on disk!
    - Restrict data-file opens (`.npz`, `.pkl`, `.csv`, `.csv.gz`, `.parquet`, `.json` outside Python/venv/system roots) strictly to the authorized `spec_path`, `dev_roots` (`meta.npz` and `train.npz` ONLY!), optional `stage3b` frozen predictions JSON, and `freeze_dir`! Deny reads of unrelated `train.npz`, `test.npz`, or `val.npz`!
  - **`score` hook**:
    - Forbid ALL network sockets.
    - Validate `--release-authorization-json` structure/schema BEFORE reading any eval data (or allow reading ONLY the exact CLI-supplied `authorization_path`, `spec_path`, `freeze_dir/**`, `acquire_dir/**`, `out_dir/**`, and Python/venv/system roots — strictly DENY any open of `val.npz`, `test.npz`, `unrelated/train.npz`, or any data file outside the verified release paths!).
- **POSIX Directory Sealing (`0o555`)**:
  - After writing all files & receipts in `freeze` (`freeze_dir` and `freeze_dir/decoders`) and `acquire` (`raw_dir` and `eval_npz` parent), apply `0o444` to every sealed file AND `0o555` to the sealed directories on POSIX (skip cleanly on Windows while testing the POSIX chmod call via monkeypatch/mock in unit tests so it is 100% verified!).

### 3. Close `P0-05` (WebTRIS BST Local-Date vs UTC Window Boundary Alignment)
- Because National Highways WebTRIS REST API only accepts whole UK local calendar dates (`start_date=01042024&end_date=30062024`), requesting local April 1 under BST (UTC+1) returns 4 intervals (`00:00..00:45 BST` = `2024-03-31 23:00..23:45 UTC`) on the wire.
- Resolve cleanly without violating `phase2d_registry.py`:
  1. In `configs/phase3_tier3_webtris_spec.json`, explicitly declare:
     - `"api_query_local_dates"`: `["2024-04-01", "2024-06-30"]`
     - `"utc_half_open_window"`: `["2024-04-01T00:00:00Z", "2024-06-30T23:00:00Z"]`
     - `"pre_utc_boundary_bst_discard_policy"`: `"drop_in_flight_before_raw_archive_write"` (explicitly noting the 4 `2024-03-31T23:00..23:45Z` BST intervals from API local-day query `01042024` are dropped in-flight during Stage 1 Custodian HTTP ingestion BEFORE writing any row to disk!)
  2. In `phase3_tier3_webtris_custody.py` `acquire`:
     - Filter EVERY incoming JSON row through strict `Europe/London -> UTC` conversion **in-flight inside `_fetch_site` BEFORE writing to the `.csv.gz` archive on disk**!
     - Count & log `discarded_pre_utc_bst_rows` (strictly ONLY `2024-03-31T23:00Z..23:45Z` from local `2024-04-01`), fail closed on ANY other out-of-window date, and guarantee that **ZERO rows with UTC timestamp `< 2024-04-01T00:00:00Z` or `>= 2024-06-30T23:00:00Z` are EVER written to disk**!
     - Validate the resulting stored source interval `["2024-04-01T00:00:00Z", "2024-06-30T23:00:00Z"]` directly against frozen `phase2d_registry.py` (`validate_source_window` / registry check) and assert PASS!

### 4. Close `P1-04` (External Release Authorization Binding)
- Require `--release-authorization-json` to bind:
  - `"authorized": true`
  - `"expected_spec_sha256"` (exact match!)
  - `"expected_freeze_receipt_sha256"` (exact match!)
  - `"expected_dev_splits_sha256"` (dict of `panel -> {meta.npz, train.npz}` SHA-256 matching `tier3a_freeze_receipt.json`!)
  - `"tier1_codex_audit_sha256"` (nonempty 64-hex SHA-256)
  - `"tier2_web_review_sha256"` (nonempty 64-hex SHA-256)
  - `"authorization_issued_at_utc"` (valid ISO UTC timestamp)
- Fail closed if ANY field is missing, malformed, or mismatched!

### 5. Close `P1-03` & `P2-02` (`scripts/v2/run_phase3_robustness_temporal.py`)
- **`P1-03`**:
  - Add `D3_graph` reconstruction scoring (using `phase3_d4_scalable.ScalableDecoder` fitted strictly on Stage 3A `train.npz`) alongside `D1` on every robustness temporal block!
  - Admit `pems_04050607_mainline_L2` cleanly alongside `pems_d4_fwy101_L0` and `pems_d4_all_mainline_L1` for `pems_d4_2026_05_04_to_2026_05_10`, stamping explicit metadata `"pems_district_scope_note": "post_stage3b_d4_d7_extension_paired_with_d4_registry_window"` when `panel == "pems_04050607_mainline_L2"`!
- **`P2-02`**:
  - Do NOT pad unauthorized PeMS boundary slots into the availability denominator! Keep `availability` computed strictly over the authorized timestamps (`authorized_slots`), recording `excluded_boundary_slots` separately so 100% authorized coverage reports `availability == 1.0000` (NOT `0.9524`)!

## Verification
Update `tests/test_phase3_tier3_webtris.py` to thoroughly test ALL fixes (`P0-03`, `P0-04` freeze+score allowlists + mocked POSIX `0o555`, `P0-05` in-flight BST filtering + frozen `phase2d_registry` acceptance, `P1-04` full authorization binding, `P1-03` D3_graph + PeMS L2, `P2-02` 100% PeMS authorized availability).
Run `pytest tests/test_phase3_tier3_webtris.py -q`, `git status -s`, and verify `0` diff in all frozen historical files. Return a concise English summary.

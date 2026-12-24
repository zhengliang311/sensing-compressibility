# Round 7 Final Clearance Fix Stream 2 — Close ALL 3 Residual P0 Byte-Boundary & Upstream-Proof Blockers

You are working in an isolated git worktree (`d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\wt_r7_final_b`, branch `r7-final-b`) to close ALL THREE remaining P0 execution blockers (**P0-01, P0-02, P0-03**) identified in `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/08_codex_pre_exec_reaudit_report.md`.

**STRICT RULES:**
- Reply **strictly in English**.
- **STRICT FILE WHITELIST (modify ONLY these 3 files — ZERO other files may be touched!):**
  1. `scripts/v2/materialize_stage3a_hpc.py`
  2. `scripts/v2/acquire_stage3a_hydrology.py`
  3. `tests/test_v2_stage3a_materializers.py`
- Pure offline synthetic verification ONLY (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider`). NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Read `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/08_codex_pre_exec_reaudit_report.md` first for exact reproduction details of P0-01, P0-02, and P0-03.

## Required Fixes (100% Zero-Touch Byte-Boundary & Provenance Proof)

1. **P0-01 — WebTRIS pre-decompression partition certification (`scripts/v2/materialize_stage3a_hpc.py`, `tests/test_v2_stage3a_materializers.py`)**:
   - Tier-L proved that opening an uncertified `site_*_20240101_20240303.csv.gz` with `gzip.open()` decompresses a full zlib block (`110` bytes, including a stray post-cutoff `2024-03-04` volume `123456789`) BEFORE the line parser rejects the date!
   - **Required fix**:
     - Establish development-only partition eligibility **BEFORE opening/decompressing ANY `.csv.gz` file**:
       - Require a verified partition manifest `partition_manifest.json` inside `raw/<scope>/20240101_20240303/` (created automatically by our bounded `--fetch-webtris-dev` fetcher after verifying every row has `date <= 2024-03-03` BEFORE writing the `.csv.gz`!) containing for every `.csv.gz` file: exact filename, exact `sha256` digest, `date_start == "2024-01-01"`, `date_end == "2024-03-03"`, `sealed_windows_excluded == True`!
       - Before calling `gzip.open()` on ANY `.csv.gz`, verify its entry exists in `partition_manifest.json`, its `date_end <= "2024-03-03"`, `sealed_windows_excluded is True`, AND its on-disk `sha256` matches the manifest! Refuse (`ValueError`) ANY uncertified or tampered `.csv.gz` BEFORE calling `gzip.open()` (so **0 bytes** are ever decompressed!).
       - Also support **uncompressed** `.csv` development reports read with `buffering=0` (raw unbuffered OS reads stopping at the first separator of any post-cutoff date BEFORE reading the volume field!).
       - Keep line-level date validation inside the reader as defense-in-depth too!
     - **Regression test (with REAL `gzip` compression + instrumented decompressor!)**:
       - Test 1: Uncertified or tampered `site_1_20240101_20240303.csv.gz` containing a forbidden `2024-03-04` row (`123456789`) is rejected BEFORE decompression -> verify **0 bytes decompressed** (`decompressed_bytes == 0`)!
       - Test 2: Genuine `--fetch-webtris-dev` writes `partition_manifest.json` with verified `sha256` and `date_end="2024-03-03"`, and certified `.csv.gz` materializes cleanly!
       - Test 3: Uncompressed `.csv` with `buffering=0` containing a mispartitioned `2024-03-04` row stops at the exact end of the date token without reading a single byte of `123456789`!

2. **P0-02 — SimBench strict unfilled-checkpoint OR explicit pre-filter finiteness proof (`scripts/v2/materialize_stage3a_hpc.py`, `tests/test_v2_stage3a_materializers.py`)**:
   - Tier-L proved that `failed_powerflows == 0` + `in_service == True` is NOT sufficient because a converged `runpp` could still emit a `NaN` that `finite_filter` later interpolates from July/October!
   - **Required fix**:
     - For SimBench in `power()`:
       - **Path A (Preferred)**: Use the unfilled raw power-flow checkpoint `*_powerflow_X.npy` (reading strictly rows `0..26304` via seek/prefix read without touching Q4 bytes, with Q1–Q2 training-only eligibility and `phase2a` causal filling!).
       - **Path B (Pickle cache ONLY with explicit pre-filter finiteness & complete-registry provenance)**: Accept `X_raw` from a SimBench `.pkl` cache ONLY if `meta` explicitly proves ALL FOUR:
         1. `meta.get("failed_powerflows") == 0`,
         2. `meta.get("pre_filter_nonfinite_cells") == 0` (strictly integer `0`!),
         3. `meta.get("pre_filter_dropped_buses") == 0` (or `meta.get("pre_filter_n_buses") == len(sites)` with `meta.get("pre_filter_nonfinite_cells") == 0`), AND
         4. Q1–Q3 prefix `y` is 100% finite!
       - If NEITHER Path A (unfilled checkpoint) NOR Path B (explicit `pre_filter_nonfinite_cells == 0` + `pre_filter_dropped_buses == 0` producer proof) is satisfied, **RAISE `ValueError`** refusing the pickle fallback!
     - **Regression test**:
       - Reproduce Tier-L's exact 35,136-row 8-bus synthetic SimBench test (`failed_powerflows=0`, all `in_service=True`, interpolated NaN before July/Oct): verify `power()` **REJECTS** the pickle fallback (`ValueError`) while the unfilled `_powerflow_X.npy` checkpoint path succeeds and preserves `NaN` (`mask=False`) with exact invariance!
       - Verify Path B accepts a pickle cache ONLY when `pre_filter_nonfinite_cells == 0` and `pre_filter_dropped_buses == 0` (and rejects if either is missing or nonzero)!

3. **P0-03 — EStreams zero-touch underlying byte boundary (`scripts/v2/acquire_stage3a_hydrology.py`, `tests/test_v2_stage3a_materializers.py`)**:
   - Tier-L proved that Python's buffered reader and `zipfile` deflate inflate read ahead past `2016-01-01` and consumed `A,invalid,invalid` (102 vs 84 bytes long; 80 vs 62 bytes wide)!
   - **Required fix**:
     - **For compressed `.zip` discharge archives (both local `.zip` and remote Zenodo `.zip`)**:
       - REQUIRE independently year-qualified development-only member names (`remote=True` strict year rule: filename/relative path MUST explicitly declare a year range with `max(years) <= 2015` and `min(years) >= 2012` or overlapping `2012..2015` with `max(years) <= 2015` — NEVER allow an undated mixed-year `discharge.csv` inside ANY `.zip` archive!).
       - Refuse any undated or post-2015 discharge member inside a `.zip` BEFORE calling `archive.open()` (so **0 ZIP bytes** of any mixed/post-2015 member are EVER inflated!).
       - Verify every line inside a qualified dev-only ZIP member is `<= 2015-12-31` as defense-in-depth.
     - **For uncompressed local `.csv` files (`_members` / `_estreams_rows`)**:
       - Open with **`path.open("rb", buffering=0)`** (unbuffered raw `FileIO` — ZERO read-ahead buffer!).
       - Read the header and every row's first field strictly byte-by-byte (`stream.read(1)`) up to `sep` (or `\n`):
         - If `day > EU[2]` on a wide chronological CSV: **STOP IMMEDIATELY (`break`)** — **0 bytes** after `sep` are ever read from the OS file descriptor!
         - If `day > EU[2]` on a long CSV: **RAISE `ValueError` IMMEDIATELY** — **0 bytes** after `sep` are ever read from the OS file descriptor!
         - Only when `day <= EU[2]` (and `day >= EU[0]` for parsing; `< EU[0]` may consume up to `\n` via byte-by-byte read) read the remainder of that permitted line strictly byte-by-byte up to `\n` (NEVER using buffered `readline()` or `TextIOWrapper` which reads ahead 8 KiB!)!
     - **Regression tests (instrumenting the ACTUAL underlying raw file reader AND genuine deflated ZIP!)**:
       - Test 1 (Uncompressed long format): instrument raw `read` byte count on the underlying file — assert exact bytes read stops at the separator after `2016-01-01` (`bytes_read == permitted_prefix`), NEVER reading a single byte of `A,invalid,invalid`!
       - Test 2 (Uncompressed wide format): instrument raw `read` byte count on the underlying file — assert exact bytes read stops at the separator after `2016-01-01` (`bytes_read == permitted_prefix`), NEVER reading a single byte of post-2015 values!
       - Test 3 (Deflated `.zip` with undated mixed `discharge.csv`): assert rejected / excluded with **0 bytes inflated** from that member, while a qualified `discharge_2012_2015.csv` member inside a deflated `.zip` ingests cleanly!

## Verification

Run:
1. `python -B -m pytest -p no:cacheprovider -q tests/test_v2_stage3a_materializers.py`
2. Full offline synthetic suite `python -B -m pytest -p no:cacheprovider -q tests/test_v2_*.py -k "not real"` verifying **0 failures** and `git status --short` shows ONLY the 3 whitelisted files!
3. Report concise summary with exact underlying byte-count assertions for P0-01, P0-02, and P0-03.

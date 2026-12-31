# Neon Surgical Harness Prompt — Round 16 Fix Cycle 1 (Close Final 2 P1s + 1 P2 -> ZERO P0 / ZERO P1 / ZERO P2)

Reply strictly in English.

## Context
Our clean-commit read-only Tier-L Codex audit (`workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/02_codex_audit_protocol_closure.md`) at `f65c171c1c21016522afb7f6395bae881850aa3c` confirmed:
- `OPEN_P0_COUNT: 0`
- `CLOSURE_P0_01_M2: CLOSED`, `CLOSURE_P1_03_REVISION_GRAMMAR: CLOSED`, `CLOSURE_W_P1_09_R1_REWIRING: CLOSED`, `CLOSURE_W_P2_01_PROVENANCE_AND_G3: CLOSED`
- `IMMUTABLE_FILES_UNTOUCHED: YES`, `SEALED_DATA_BOUNDARY_INTACT: YES`

Only **2 narrow P1 defects** (`P1-08` directory sync durability & `W-P1-10` returned-invalid USGS QC provenance) and **1 narrow P2** (`P2-01` descriptive 2-bin Q1 sensitivity when 25/25 mix) remain open. Close ALL THREE cleanly so our next clean-commit Tier-L audit achieves `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`.

## Hard File Whitelist (ANTI-DRIFT BAN)
You may ONLY edit these whitelisted Round 15 files (ZERO edits to any other file; ZERO edits to protected historical baselines or `batch_001`–`batch_015`; keep `access: "sealed"` and Python 3.10 AST compatibility):
- `configs/phase2d_tier2_hydrology_spec.json`
- `docs/phase2d_tier2_hydrology_preregistration_v1.md`
- `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
- `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
- `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
- `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
- `scripts/v2/verify_phase2d_tier2_hydrology.py`
- `tests/test_v2_phase2d_tier2_hydrology.py`

---

## Exact Surgical Fixes Required

### 1. Close `P1-08` — Propagate Genuine Directory Sync Errors & Synchronize Directory on Idempotent Publication Recovery
In `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`:
1. **`_sync_directory(path)`**:
   - Do NOT blindly suppress every `OSError`!
   - Define explicit unsupported-directory-fsync errnos:
     `_UNSUPPORTED_DIR_SYNC_ERRNOS = frozenset(e for e in (errno.EINVAL, errno.EBADF, errno.EROFS, errno.EOPNOTSUPP, getattr(errno, "ENOTSUP", errno.EOPNOTSUPP)) if e is not None)`
   - On POSIX (`os.name == "posix"`), open `path` (`os.O_RDONLY`) and call `os.fsync(fd)` (closing `fd` in `finally`).
   - Catch `OSError as exc`: ONLY suppress if `exc.errno in _UNSUPPORTED_DIR_SYNC_ERRNOS`! **RE-RAISE all genuine I/O, interruption, or unknown errors** (including `errno.EIO`, `errno.ENOSPC`, `errno.EINTR`, and `OSError` with `errno is None`)!
   - Check `Tier2ReleaseJournal._commit`:
     - If `_sync_directory(self.path.parent)` raises `OSError(errno.EIO, ...)` AFTER `os.replace(pending, self.path)` (`replaced = True`):
       - Because `replaced = True`, `finally:` still attempts `pending.unlink(missing_ok=True)` (suppressed) and `lock.unlink(missing_ok=True)` (note: guard `lock.unlink(missing_ok=True)` with `suppress(OSError)` when an exception is ALREADY in flight from `_sync_directory`, so the genuine `_sync_directory` `OSError` is never masked, while if no exception was in flight and `lock.unlink` fails, the `lock.unlink` `OSError` propagates!).
       - And in `run_eval_stage` / `run_freeze_stage`: because the journal replacement ALREADY succeeded, `_replay_attempt` sees `status == "completed"` (for `finish()`) or `status == "ready"` (for `score_start`!), preserving committed bytes and NEVER silently proceeding past a `score_start` or `completed` directory-sync `EIO`!
       - Specifically: if `score_start` journal dir-sync raises `OSError(errno.EIO)`, numerical scoring MUST NOT proceed! If `completed` journal dir-sync raises `OSError(errno.EIO)`, `evaluation.json.tmp` stays intact (`0o444`, digest verified, NO conversion to `failed`), publication does NOT proceed until explicit recovery (`publish_committed_evaluation`), and total scores == 1!
2. **`publish_committed_evaluation(out_dir, journal_path)`**:
   - Even when `final` (`evaluation.json`) ALREADY exists and `pending` is absent (e.g., `os.replace(pending, final)` succeeded earlier, then `_sync_directory(final.parent)` was interrupted or failed with `EIO`), **ALWAYS verify digest + `0o444` mode AND call `_sync_directory(final.parent)`** (and also `_sync_directory(Path(journal_path).parent)` so journal-directory durability is also established before declaring publication recovery complete!) before returning `final`!
   - Keep zero rescoring and zero journal mutation.
3. **Tests (`tests/test_v2_phase2d_tier2_hydrology.py`)**:
   - Update any existing test expecting `OSError("directory sync unavailable")` to be ignored so it uses an explicit unsupported errno (e.g. `OSError(errno.EINVAL, "directory sync unsupported")`), AND add dedicated tests injecting:
     - `OSError(errno.EIO, "io error")` at `score_start` journal directory sync -> aborts BEFORE `_score` runs (`scores == 0`)!
     - `OSError(errno.EIO, "io error")` at `completed` journal directory sync -> preserves `evaluation.json.tmp` (`0o444`), does NOT publish, does NOT convert to `failed`, `scores == 1`, then `publish_committed_evaluation` completes publication & directory sync with zero rescoring!
     - `OSError(errno.EIO, "io error")` AND `OSError(errno.EINTR, "interrupted")` at final publication directory sync (after `os.replace(pending, final)`) -> runner raises `OSError` (does NOT return `completed`), `evaluation.json` preserved (`0o444`), does NOT mark `failed`, and subsequent `publish_committed_evaluation` DOES call `_sync_directory(final.parent)` and returns `final` with zero rescoring!

### 2. Close `W-P1-10` — Preserve & Compare Canonical Original QC/Status/Revision Provenance on ALL Returned USGS Gauge-Days (Including Unusable / Null Rows!)
In `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`:
1. Inside `_normalize_calendars`:
   - In addition to selected winning provenance for valid days (`selected_tier`, `selected_status_code`, `selected_revision_id`, `selected_qualifiers_id`), preserve per-gauge-day **canonical original returned QC/status/revision/flags provenance** for **ALL returned gauge-days** (especially returned-but-unusable rows where `value` is `None`, negative, sentinel, or nonfinite!):
   - Specifically: for every row ingested at `key = (day_idx, site_idx)`, construct its canonical row provenance tuple:
     `prov_entry = (status, canonical_revision_or_None, tuple(sorted(q.upper() for q in qualifiers)), is_valid_bool)`
     - Track a lightweight sparse dict `cell_prov` or `invalid_prov`:
       - Even better & super memory-efficient for CONUS (`731 × 7,780`):
         - Maintain `returned_qc_id = np.full(y.shape, -1, dtype=np.int32)` (22 MB for CONUS) and `returned_qc_vocab` (mapping canonical tuple of sorted distinct `(status, canonical_revision, sorted_qualifiers_tuple, valid_bool)` tuples seen on that `(day, site)` -> `int32` ID)!
         - Fast path (99.5%+ of cells have 1 returned row!): assign `single_id = returned_qc_ids.setdefault((prov_entry,), len(returned_qc_ids))` directly into `returned_qc_id[key]` with ZERO dict overhead!
         - Only when a second row arrives on the SAME `(day, site)` (`returned[key]` was already True): promote `key` into a small `multi_qc` dict holding the set/counter of `prov_entry` tuples, and after the loop canonicalize `tuple(sorted(entries))` -> `returned_qc_ids.setdefault(...)` into `returned_qc_id[key]`!
         - Note: this uses ONLY 22 MB of int32 for full CONUS `731 × 7,780`, preserves exact per-day original `(status, canonical_revision, sorted_qualifiers, is_valid)` provenance for EVERY returned cell (whether valid, invalid/null, singleton, or duplicate!), AND does NOT change any validity rule, clean-mask rule, or numerical estimand!
   - Expose `returned_qc_id` and `returned_qc_vocab` on every normalized panel observation dict (and project `returned_qc_id[:, columns]` in `project_canonical_usgs_panels`).
2. Inside `verify_usgs_nested_consistency`:
   - Align `returned_qc_vocab` across panels into shared integer codes (exactly like `revision_vocab` / `qualifier_vocab`, mapping `-1 -> -1`).
   - For EVERY shared physical gauge `g` between any pair of USGS panels `(a, b)`, require exact equality of `returned_qc_id` across ALL `731` days (specifically covering BOTH `mask == True` AND `returned == True & ~mask`!) — raising `_nested_violation(f"returned_qc_id differs {where}")` on ANY mismatch!
   - This immediately catches the exact Tier-L counterexample:
     - Gauge 1000, `2023-01-01`: CONUS/Mississippi `(None, Approved, ICE, v1)` vs HUC-05 `(None, Provisional, [], v2)`
     - Gauge 1000, `2023-01-02`: CONUS/Mississippi `(None, Provisional, [], v2)` vs HUC-05 `(None, Approved, ICE, v1)`
     and aborts STRICTLY BEFORE `job.score_start(journal)`!
3. Update `tests/test_v2_phase2d_tier2_hydrology.py` to test the exact swapped-date null-row QC disagreement counterexample through BOTH `verify_usgs_nested_consistency` AND `run_eval_stage` (confirming abort BEFORE `score_start`!), while retaining the valid-vs-invalid selected sentinel checks (`selected_tier == -1` on invalid rows, `returned_qc_id >= 0` on returned-invalid rows!).

### 3. Close `P2-01` — Report Descriptive Two-Bin Companion Spatial `Q1` When All 25 Seeds Mix
In `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`:
- During `freeze_directed_mechanism`:
  - Collect `companion_rewires` (`_edges(c_adj)`) alongside `matched` R1 rewires when `companion["status"] == "ok"`. If all 25 seeds pass `>= 0.50` (`len(companion_rewires) == len(SEEDS)`), store `distance_2bin_matched = companion_rewires` in the frozen directed dict (otherwise `distance_2bin_matched = []`, preserving `unresolved_insufficient_mixing`!).
- During `evaluate_directed_mechanism` / `_directed_report`:
  - If `len(frozen.get("distance_2bin_matched", [])) == 25`, compute purely the descriptive symmetric `_component_retention(sym_2bin, z, z_perp=z_perp)` spatial `Q1` (NO D1 covariance matrix inversion needed — purely component-wise eigendecomposition, super fast and zero impact on primary R1!) for each of the 25 seeds and report in `_directed_report`:
    ```python
    distance_2bin_sensitivity = dict(
        role="descriptive_only",
        status="scored",
        Q1_spatial_nontrivial=q1_2bin_list,
        mean_Q1_spatial_nontrivial=float(np.mean(q1_2bin_list)) if None not in q1_2bin_list else None,
        Q1_topology_empirical_p=_empirical_p(q1, q1_2bin_list),
    )
    ```
  - If `< 25` mixed, report `distance_2bin_sensitivity = dict(role="descriptive_only", status="unresolved_insufficient_mixing", Q1_spatial_nontrivial=[], mean_Q1_spatial_nontrivial=None, Q1_topology_empirical_p=None)`.
  - Ensure `distance_2bin_sensitivity` has ZERO vote and ZERO effect on `topology_retention_passed`, `predictive_advantage_passed`, `directed_spatial_prior_predictive_advantage`, or `passed`!
- Update `configs/phase2d_tier2_hydrology_spec.json`, `docs/phase2d_tier2_hydrology_preregistration_v1.md`, and re-pin `TIER2_SPEC_SHA256` + `TIER2_DOCUMENT_SHA256` in `scripts/v2/verify_phase2d_tier2_hydrology.py` (ensuring pure **LF** line endings on `docs/phase2d_tier2_hydrology_preregistration_v1.md`!).
- Add a unit test verifying descriptive 2-bin spatial Q1 reporting BOTH when 25/25 mix (e.g., synthetic LamaH / weighted forest) AND when unmixed (`unresolved_insufficient_mixing`), verifying primary R1 verdict is completely unaffected!

---

## Mandatory Local Verification Before Finishing
Run with offline Python env (`$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"`, `$env:PYTHONDONTWRITEBYTECODE="1"`, `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"`, `$env:OMP_NUM_THREADS="1"`, `$env:OPENBLAS_NUM_THREADS="1"`, `$env:MKL_NUM_THREADS="1"`):
1. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-spec`
2. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-registry-bindings`
3. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-lamah-clearance --out-json workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json`
4. `python scripts/v2/verify_phase2d_tier2_hydrology.py run-synthetic-rehearsal`
5. `python -m pytest -p no:cacheprovider -q tests/test_v2_phase2d_tier2_hydrology.py`
6. Verify pure LF line endings on `docs/phase2d_tier2_hydrology_preregistration_v1.md` (`b'\r\n' not in raw`), Python 3.10 AST check, and `git diff --stat` strictly inside the 8 whitelisted files.

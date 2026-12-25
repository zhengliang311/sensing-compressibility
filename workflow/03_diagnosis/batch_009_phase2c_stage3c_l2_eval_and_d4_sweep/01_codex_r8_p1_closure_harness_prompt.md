# Neon Surgical Harness Prompt — Round 9 Pre-Stage-3C Closure (`R8-P1-01` & `R8-P1-02`)

You are implementing two strictly non-scientific operational custody and audit tools to close the two remaining Round 8 Tier-W P1 release conditions (`R8-P1-01` and `R8-P1-02`) before Stage 3C-1 L2 validation reads and Stage 3C-2 Option A D4 execution.

## HARD ANTI-DRIFT & FREEZE PRESERVATION BAN
- **DO NOT MODIFY A SINGLE BYTE** of ANY frozen scientific or modeling file, including:
  - Anything under `sensingcompress/`
  - `scripts/v2/run_stage3b_blind_freeze.py`
  - `scripts/v2/run_phase2c_prescale_diagnostics.py`
  - `scripts/v2/build_stage3b_roster_and_crosswalk.py`
  - `scripts/v2/export_stage3b_descriptors.py`
  - Anything under `workflow/03_diagnosis/batch_001*` through `batch_008*`
- **File Whitelist (ONLY create/edit these 3 files)**:
  1. `scripts/v2/run_stage3c_single_shot.py`
  2. `scripts/v2/audit_stage3b_historical_exposure.py`
  3. `tests/test_v2_stage3c_single_shot.py`
- Reply strictly in **English**.

---

## Deliverable 1: `scripts/v2/run_stage3c_single_shot.py` (Closes `R8-P1-01`)

A thin, fail-closed, write-once custody wrapper around the unchanged frozen scripts `scripts/v2/run_phase2c_prescale_diagnostics.py` and `scripts/v2/run_stage3b_blind_freeze.py`.

### Required Constants & Helpers
- Default externally pinned Stage 3B constants (can also be overridden explicitly via CLI flags for synthetic tests, never read from the target file being checked):
  - `EXPECTED_ROSTER_SHA256 = "78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705"`
  - `EXPECTED_EXPORT_SHA256 = "cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd"`
  - `EXPECTED_PRIMARY_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"`
  - `EXPECTED_RETRO_FREEZE_SHA256 = "82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc"`
  - `EXPECTED_ALLOWLIST_SHA256 = "3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a"`
  - `PRIMARY_5_PANELS = ("eea_europe_L2", "simbench_L2", "tamu_voltage_N10000", "usgs_conus_L2_q", "webtris_all_active_L2")`
  - `RETROSPECTIVE_EPA_PANELS = ("epa_us_L2",)`
- Atomic write-once file creation helper using `os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)` so concurrent or repeated invocations fail closed with `FileExistsError` and NEVER overwrite an existing lock, custody receipt, mechanistic curve JSON, or scored report!
- Canonical digest verification helper matching `sensingcompress.v2.scaling_protocol.canonical_sha256` (`json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")`).

### Required Subcommands

1. **`verify-remote-ledger`**:
   - Args: `--remote-root <dir>`, `--ledger-txt <path-to-stage3b_remote_artifact_sha256.txt>`, `--expected-roster-sha256`, `--expected-export-sha256`, `--expected-primary-freeze-sha256`, `--expected-retro-freeze-sha256`, `--expected-allowlist-sha256`, `--out-json <path>` (optional, write-once if supplied).
   - Verifies:
     - All 8 file byte SHA-256 hashes listed in `--ledger-txt` exist under `--remote-root` and match byte-for-byte.
     - `frozen/stage3c_dev_allowlist.json` byte SHA-256 matches `--expected-allowlist-sha256` independently of the ledger.
     - All 4 canonical JSON objects (`stage3b_roster_and_crosswalk.json`, `stage3b_l2_descriptors.json`, `frozen/stage3b_frozen_l2_predictions.json`, `frozen/stage3b_frozen_retrospective_predictions.json`) match their canonical SHA-256 digests (`roster_sha256`, `export_sha256`, `freeze_sha256`), report `val_files_opened == 0` where present, and all 24 slice `freeze_sha256` digests (`12` primary + `12` retrospective) verify cleanly.
     - Does NOT touch or read any `val.npz` file (enforce with `sys.addaudithook`!).
   - Prints concise JSON verification receipt (and writes write-once to `--out-json` if given).

2. **`init-release`**:
   - Args: `--release-dir <dir>`, `--release-id <str>`, `--suite {primary_5l2,retrospective_epa_l2}`, `--panels <csv>` (optional override for synthetic tests; defaults to `PRIMARY_5_PANELS` or `RETROSPECTIVE_EPA_PANELS`), `--expected-roster-sha256`, `--expected-freeze-sha256`, `--expected-allowlist-sha256`, `--code-commit <str>` (optional, auto-read `.synced_commit_sha` or `git rev-parse HEAD` if omitted), `--threads <int>` (default 1).
   - Creates `--release-dir` and atomically writes `release_lock.json` via `O_CREAT | O_EXCL` (fails closed if `release_lock.json` already exists!).
   - Records `release_id`, `suite`, sorted `expected_panels`, externally pinned digests, `code_commit`, Python/NumPy/SciPy/threadpoolctl versions, hostname, UTC timestamp, and `status="initialized"`.

3. **`run-panel`**:
   - Args: `--release-dir <dir>`, `--panel <panel_id>`, `--splits-root <dir>` (repeatable), `--manifest-path <path>`, `--roster-json <path>`, `--stage3c-allowlist-json <path>`, `--frozen-predictions-json <path>`, `--out-dir <dir>`, `--threads <int>` (default 1), `--python-exe <path>` (default `sys.executable`), `--extra-check-allowlist-sha256 <hex>` (optional override; defaults to lock's `expected_allowlist_sha256`).
   - Fail-closed pre-flight checks BEFORE running the mechanistic runner (and BEFORE any `val.npz` read):
     - `release_lock.json` must exist; `release_completed.json` must NOT exist.
     - `--panel` must belong to `release_lock["expected_panels"]`.
     - Verify byte SHA-256 of `--stage3c-allowlist-json` equals `release_lock["expected_allowlist_sha256"]` AND `--panel` is present in the allowlist JSON.
     - Verify `roster_sha256` inside `--roster-json` equals `release_lock["expected_roster_sha256"]` (recomputing canonical SHA-256).
     - Verify `freeze_sha256` inside `--frozen-predictions-json` equals `release_lock["expected_freeze_sha256"]` (recomputing canonical SHA-256).
     - Verify manifest at `--manifest-path` contains complete SHA-256 entries for `<panel>/train.npz`, `<panel>/meta.npz`, and `<panel>/val.npz`, and verify `<panel>/train.npz` and `<panel>/meta.npz` on disk BEFORE invoking the runner (DO NOT hash or open `<panel>/val.npz` here — preserve the runner's exact order of operations where `run_phase2c_prescale_diagnostics.py` reconciles design/support/rotations/prefixes BEFORE hashing/loading `val.npz`!).
     - Output target `<out-dir>/mechanistic_<panel>.json` MUST NOT already exist!
     - Custody receipt `<release-dir>/custody_<panel>.json` MUST NOT already exist!
     - Atomically reserve `<release-dir>/attempt_<panel>.lock` via `O_CREAT | O_EXCL` (fails closed if a prior run/attempt already reserved this panel in this release, preventing silent retries or cherry-picking; preserve failed attempt logs in `<release-dir>/attempt_<panel>_failed.json`!).
   - Invokes subprocess:
     `[python_exe, "scripts/v2/run_phase2c_prescale_diagnostics.py", "--mode", "mechanistic", "--panels", panel, "--allow-l2", "--sparse-layers", "--threads", str(threads), "--splits-root", ..., "--manifest-path", ..., "--roster-json", ..., "--stage3c-allowlist-json", ..., "--frozen-predictions-json", ..., "--expected-freeze-sha256", lock["expected_freeze_sha256"], "--out-dir", str(out_dir)]`
     with pinned single-threaded BLAS env (`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `NUMEXPR_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS` = `str(threads)`).
   - Captures wall-clock seconds, child peak RSS (via `resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss` on Linux/POSIX if available, plus `peak_rss_mb` from the produced JSON), exit code, stdout/stderr tail.
   - If subprocess exits non-zero: writes failure record `<release-dir>/attempt_<panel>_failed.json` preserving stdout/stderr and raises `RuntimeError` (leaving `attempt_<panel>.lock` intact so silent retry is blocked!).
   - On exit 0: verifies `<out-dir>/mechanistic_<panel>.json` exists, computes its byte SHA-256 immediately, checks `result["panel"] == panel` (or `panel_id`), and atomically writes `<release-dir>/custody_<panel>.json` via `O_CREAT | O_EXCL` storing `panel`, `mech_json_path`, `mech_json_sha256`, `mech_json_bytes`, `wall_seconds`, `peak_rss_mb`, `release_id`, `suite`, `freeze_sha256`, `roster_sha256`, `allowlist_sha256`, `completed_at_utc`.

4. **`score-suite`**:
   - Args: `--release-dir <dir>`, `--manifest <path>` (repeatable), `--splits-root <dir>` (repeatable), `--roster-json <path>`, `--stage3c-allowlist-json <path>`, `--frozen-predictions-json <path>`, `--custody-json <path>` (repeatable — allows consolidating per-panel custody receipts from `gpu2`/`gpu1`/`HPC`!), `--mech-json-override <panel>=<path>` (optional repeatable — when a panel was run on `gpu1` or `HPC` and its verified mechanistic JSON was copied to a consolidation dir on `gpu2`, map `<panel>` to its local path on `gpu2` while STILL verifying byte SHA-256 against the remote generation-time `custody_<panel>.json`!), `--out-json <path>`, `--python-exe <path>` (default `sys.executable`).
   - Fail-closed custody checks BEFORE calling `run_stage3b_blind_freeze.py score`:
     - `release_lock.json` must exist; `release_completed.json` MUST NOT exist; `--out-json` MUST NOT exist (write-once!).
     - Atomically reserve `<release-dir>/score_attempt.lock` via `O_CREAT | O_EXCL` (rejects any second scoring attempt on this release!).
     - Re-verify `--stage3c-allowlist-json` byte SHA-256 == `lock["expected_allowlist_sha256"]`, AND verify every panel in `lock["expected_panels"]` is listed in allowlist.
     - Re-verify canonical `roster_sha256` == `lock["expected_roster_sha256"]` and canonical `freeze_sha256` == `lock["expected_freeze_sha256"]`.
     - Verify the supplied `--custody-json` files cover the EXACT set of `lock["expected_panels"]` (no missing panels, no extra panels, no duplicates, NEVER a mixed 6-panel primary+EPA call!).
     - For EVERY panel: check custody receipt matches `lock["suite"]`, `lock["expected_freeze_sha256"]`, `lock["expected_roster_sha256"]`, `lock["expected_allowlist_sha256"]`; resolve mechanistic JSON path (via `--mech-json-override` if supplied, else `custody["mech_json_path"]`); verify on-disk byte SHA-256 EQUALS `custody["mech_json_sha256"]`! (Any tampered error array / substituted file fails closed immediately!)
   - Invokes subprocess `scripts/v2/run_stage3b_blind_freeze.py score` ONCE with all verified `--manifest`, `--splits-root`, `--roster-json`, `--frozen-predictions-json`, `--expected-freeze-sha256`, `--mech-json ...`, `--out-json`.
   - On success: computes `--out-json` byte SHA-256 and atomically writes `<release-dir>/release_completed.json` via `O_CREAT | O_EXCL` containing `release_id`, `suite`, `out_json`, `out_json_sha256`, `per_panel_custody_hashes`, `allowlist_sha256`, `roster_sha256`, `freeze_sha256`, `completed_at_utc`.

5. **`verify-d4-anchors`**:
   - Args: `--anchors-root <dir>`, `--manifest <path>` (repeatable), `--panels <csv>` (default `pems_d4_fwy101_L0,epa_ca_L0,feederbw_4ch_p_mean,lamah_ce_L0_q_aspub`), `--out-json <path>` (write-once).
   - Verifies:
     - `--anchors-root` contains ZERO L2 directories/manifests (fail closed if any immediate subdirectory name contains `L2` or `N10000` case-insensitively).
     - Every requested anchor has complete manifest SHA-256 digests for `train.npz`, `meta.npz`, and `val.npz`, AND all 3 files verify byte-exact on disk!
     - If `feederbw_4ch_p_mean` is present, confirms `voltage_group_ids` (or `group_ids`) exists inside its `meta.npz` and records group count.
     - Records each anchor's manifest digests and writes the verification receipt to `--out-json`.

---

## Deliverable 2: `scripts/v2/audit_stage3b_historical_exposure.py` (Closes `R8-P1-02`)

Metadata-only historical site/variable/window exposure reconciliation tool.

### Strict Non-Negotiable Safety Requirements
- Install a `sys.addaudithook` active throughout the entire run that IMMEDIATELY raises `AssertionError` if ANY `open()` call touches a path whose basename is `val.npz` (case-insensitive). Record `val_files_opened: 0` in the output receipt.
- **NEVER** modify, redraw, delete, or refit any roster, sentinel draw, or frozen prediction!

### Functional Contract
- CLI args:
  - `--roster-json <path>` (required)
  - `--expected-roster-sha256 <hex>` (optional; defaults to `EXPECTED_ROSTER_SHA256`; always verify canonical `roster_sha256`!)
  - `--target-panels <csv>` (default `webtris_all_active_L2,eea_europe_L2,usgs_conus_L2_q`)
  - `--historical-panel-dir <label>=<path>` (repeatable; reads ONLY `meta.npz` and optional `manifest.json` in `<path>` — NEVER `val.npz`!)
  - `--historical-json <label>=<path>` (repeatable; reads historical mechanistic/diagnostic JSONs such as `mechanistic_webtris_m25_L0_cutoff_w6.json` or Round 1/2/3/4/5/6/7 summary/manifest JSONs to extract any recorded `site_ids`, `supported_site_ids`, `held_site_ids`, `sentinel_ids`, `candidate_site_ids`, `site_id` tables, date windows, and roles!)
  - `--historical-id-file <label>=<path>` (repeatable; optional JSON/TXT/CSV listing recovered historical site IDs + optional metadata `{domain/family, variable, window_start, window_end, roles, site_ids}`)
  - `--unrecoverable-source <panel_id>:<label>:<reason>` (repeatable; explicitly logs any historical cohort whose site IDs could not be recovered on disk, forcing that panel to `descriptive_historical_overlap` per Tier-W `R8-P1-02`!)
  - `--out-json <path>` (required)
- Site ID canonicalization & alias matching:
  - Match using BOTH exact string equality AND provider-aware canonicalization consistent with `sensingcompress/v2/exposure_ledger.py` (e.g., stripped uppercase/lowercase, stripping known prefixes like `USGS-`, numeric zero-pad normalization for pure-digit IDs where appropriate, plus `alias_components` if stored in `meta.npz` / roster!). Check `sensingcompress/v2/exposure_ledger.py` first so canonicalization is 100% consistent!
- For each target panel in `--target-panels`:
  - Read its fixed `novel_sentinel_rotations` from `roster_json` (3 rotations), check disjointness across rotations (`disjoint_across_rotations: bool`).
  - Match each historical source whose family/domain & variable match (or is explicitly tagged for that target panel) and check date-window overlap (`window_start..window_end` overlaps target evaluation window, or report both `any_window_site_overlap` and `overlapping_window_site_overlap` separately!).
  - Break down counts per historical source and per rotation (`r0`, `r1`, `r2`, and union across rotations): `total_held_sentinels`, `overlapping_window_held_overlap_count`, `any_window_held_overlap_count`, `overlapping_site_ids_sample` (first 50 sorted) + full counts, and historical roles covered (`target`, `validation_input`, `calibration`, `whole_field`).
  - Assign prespecified reporting stratum:
    - `"operational_novel"` iff `total_overlapping_window_held_overlap == 0` AND `len(unrecoverable_sources_for_panel) == 0` AND `disjoint_across_rotations == True`.
    - `"descriptive_historical_overlap"` otherwise (recording exact reason without mutating any frozen artifact!).

---

## Deliverable 3: `tests/test_v2_stage3c_single_shot.py`

Write fast, comprehensive offline synthetic tests covering:
1. `verify-remote-ledger` passes on a valid synthetic 8-file ledger + 4 canonical objects + 24 slice hashes + allowlist hash, and fails closed if any file byte, allowlist hash, canonical digest, or slice digest is mutated (and verifies `val_files_opened == 0`).
2. End-to-end `init-release` -> `run-panel` -> `score-suite` succeeds ONCE on a synthetic Stage 3B freeze fixture (both primary and retrospective separate suites).
3. **Adversarial `R8-P1-01` probes (directly reproducing Tier-W's probe)**:
   - Mutating `errors`/`physical_errors`/`standardized_errors` in the mechanistic JSON AFTER `run-panel` causes `score-suite` to FAIL CLOSED on byte SHA-256 custody mismatch!
   - Re-running `score-suite` a second time (even with identical inputs) FAILS CLOSED because `release_completed.json` / `score_attempt.lock` / `--out-json` already exist!
   - Re-running `run-panel` a second time on the same release FAILS CLOSED (`attempt_<panel>.lock` / existing output)!
   - Passing a mixed panel set or wrong allowlist SHA-256 to `score-suite` FAILS CLOSED!
   - Failed `run-panel` preserves failure receipt and blocks silent overwrite!
4. `verify-d4-anchors` passes on valid L0-only anchor root with complete digests & FeederBW `voltage_group_ids`, and FAILS CLOSED if an L2 subdirectory exists or any `val.npz` byte/digest is missing or mutated.
5. `audit_stage3b_historical_exposure.py`:
   - Proves `val.npz` is NEVER opened (`val_files_opened == 0`, even when `val.npz` exists in historical/target directories; add a test confirming attempting to open `val.npz` under the audit hook raises `AssertionError`).
   - Clean non-overlapping historical 743-site vs 728-site cohort -> `"operational_novel"`.
   - Historical 743-site cohort overlapping 2 held sentinels in rotation 1 -> exact overlap count `2` in rotation 1, exact overlapping IDs reported, stratum `"descriptive_historical_overlap"`, frozen roster JSON unchanged byte-for-byte!
   - Unrecoverable historical source flag -> stratum `"descriptive_historical_overlap"`.

---

## Verification Commands to Run Before Reporting Back
Run with single-threaded BLAS & PyArrow environment:
```powershell
$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"
$env:PYTHONDONTWRITEBYTECODE="1"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
$env:OMP_NUM_THREADS="1"; $env:OPENBLAS_NUM_THREADS="1"; $env:MKL_NUM_THREADS="1"
python -m pytest -p no:cacheprovider -q tests/test_v2_stage3c_single_shot.py tests/test_v2_stage3b_freeze_runner.py
git status --short
```
Verify `git diff --name-only` shows ZERO edits to any frozen scientific file!

# Neon Surgical Harness — Round 18 Fix Cycle 2 (`P1-01`, `P1-02`, `P2-01`, `P2-02`)

Implement the exact targeted corrections for **P1-01**, **P1-02**, **P2-01**, and **P2-02** identified in `02c_codex_tier3a_freeze_audit.md` and `attachments/tier3a_web/Round18_TierW_Ruling.md`. Reply strictly in **English**.

## File Whitelist (STRICT — DO NOT TOUCH ANY OTHER FILES)
You may ONLY modify these 4 files:
1. `sensingcompress/v2/phase3_d4_scalable.py`
2. `tests/test_phase3_d4_scalable.py`
3. `scripts/v2/materialize_phase3_robustness_windows.py`
4. `tests/test_phase3_robustness_windows.py`

**HARD ANTI-DRIFT BAN**:
- ZERO bytes modified in frozen `sensingcompress/v2/decoders.py`, `sensingcompress/v2/phase3_tier3_webtris_custody.py`, `configs/*`, or any file from `8852264c` / `batch_001..017`.
- Do NOT run remote SSH/HPC jobs or touch any sealed/online WebTRIS endpoints.

---

## Task 1: `P1-01` & `P2-02` — Stabilize `_tikhonov()` in `sensingcompress/v2/phase3_d4_scalable.py`

### Exact Failure Modes Reproduced in `Round18_TierW_Checks.py::p1_probes()`
1. **Prefix-invariance violation / Schur amplification on weak bridges**:
   - On 4-node normalized-Laplacian chains `edges=[1e-10, 1e-12, 1.0]` and `edges=[1.0, 1e-14, 1.0]` with `reg=0.01`, `sites=[0, 3]`, `targets=[1, 2]`, changing ONLY row 1's availability (`mask = [[True, False], [True, False]]` vs `[[True, False], [True, True]]`) changed row 0's prediction from `-2.57e-8` to `99,079.29` (and by `1.0294` on the second fixture).
   - Root cause: factoring `(reg * L + diag(live))` on the union of across-time active sites `live = mask.any(0)` and Schur-completing missing current entries via `linear._complete()` amplifies FP64 roundoff by `1 / bridge_weight` when a weak/subnormal bridge separates observed from missing sensors, and makes row `t` depend on future rows' masks `mask[t' != t]`.
2. **Incomplete post-fallback validation**:
   - `gain` M-matrix checks only validated the initial sparse solve, not post-fallback dense gains, completed `x`, or per-row residuals (and `eea_europe_L2 r2` showed D2 = `185.87 / 185.45 / 185.39` vs D1 = `7.90 / 7.55 / 6.92`).

### Required Mathematical Fix in `phase3_d4_scalable.py::_tikhonov()`
1. **Consistent, mask-independent component & bridge treatment**:
   - Preserve exact `< 1e-12` parity with frozen `decoders.py::tikhonov` on all well-conditioned graphs (all existing `44` tests in `tests/test_phase3_d4_scalable.py` MUST continue to pass unchanged!).
   - Whenever `reg > 0`, detect weak/subnormal bridges deterministically from the graph itself (independent of `mask`!) OR whenever a Schur complement block `sym` for a mask group is ill-conditioned (e.g., `rcond`/smallest eigenvalue `< 1e-8`, `LinAlgError`, or post-Schur `x` / `result` violates M-matrix / residual bounds):
     - **Solve directly per unique observation-mask group on the exact currently observed anchors `obs_t`** (`(reg * L_sub + diag(obs_t)) x = z_obs_t` restricted to connected components actually anchored by `obs_t`, with unanchored components yielding `0.0`), so row `t`'s prediction depends **STRICTLY ONLY** on `(L, reg, obs_t, z_{obs_t})` — guaranteeing **prefix invariance (`max_change <= 1e-10`)**!
     - Specifically:
       - Check off-diagonal entries of `sub_graph`: if any nonzero off-diagonal `|w| < 1e-8 / max(reg, 1e-12)` (such as `[1e-10, 1e-12, 1.]`, `[1., 1e-14, 1.]`, or Gaussian k-NN tails on WebTRIS/EEA!), OR if the union-`live` solve/Schur block triggers singularity, M-matrix violation (`gain.min() < -1e-6` or `max(|gain|) > 1e4` or non-finite), ill-conditioned Schur block (`min_eig <= 1e-8 * max_eig` or `cond > 1e8`), or non-finite/out-of-bounds completed prediction:
       - Route to a clean helper `_tikhonov_per_mask_direct(graph, reg, sites, z, mask, targets)` that:
         1. Prunes strictly subnormal/underflow edges `< 1e-14 / reg` deterministically from `graph` (preserving normalized vs combinatorial Laplacian diagonal scaling), then for each unique observation mask `m_row` across `rows`:
         2. Takes ONLY the active sensors `obs = sites[m_row]` for that mask group and computes connected components of the pruned graph (anchored strictly by `obs`!).
         3. For each anchored component containing targets, builds `system = reg * sub_L + diag(obs_local)`, solves via `splu`/`_sparse_solve`, validates M-matrix & residual bounds on the actual solve (`isfinite`, `gain.min() >= -1e-6`, `max(|gain|) <= 1e4`, and system residual `<= 1e-6 * (1 + ||rhs||)`), and if ill-conditioned falls back to dense symmetric `lstsq(rcond=1e-12)` (also validated; if still violating bounds due to ultra-weak bridges like `1e-12` at `reg=0.01`, prunes bridges `< 1e-10 / max(reg, 1e-12)` on that component and re-solves cleanly!).
         4. Because every unique mask group `m_row` is solved purely from `(graph, reg, sites[m_row], z[rows, m_row])`, **future or past rows' masks can NEVER alter row `t`'s prediction** (`max_change == 0.0`!).
   - Keep the fast vectorized `splu` + Schur path for well-conditioned components without weak bridges (verifying Schur block conditioning and post-completion residual/finiteness so fallback triggers automatically if needed).

### Required Tests in `tests/test_phase3_d4_scalable.py` (`P1-01` + `P2-02`)
- Add explicit regression tests covering:
  1. Both exact `Round18_TierW_Checks.py` chains (`edges=[1e-10, 1e-12, 1.0]` and `[1.0, 1e-14, 1.0]`, `reg=0.01`, `later in (False, True)`) asserting `max_change <= 1e-10`, finite bounded predictions, and zero warnings/blow-ups.
  2. Prefix invariance across arbitrary multi-row random availability masks on disconnected/weak-bridge graphs (appending extra rows with different masks changes earlier predictions by `<= 1e-12`).
  3. **P2-02 branch coverage**: Instrument/monkeypatch or construct explicit fixtures proving that BOTH the pruning recovery branch AND the dense symmetric `lstsq` recovery branch are genuinely executed (NOT vacuously bypassed!).
  4. Exact parity (`<= 1e-12`) against frozen `sensingcompress.v2.decoders.tikhonov` on well-conditioned connected and disconnected graphs.

---

## Task 2: `P1-02` & `P2-01` — Harden Raw Readers in `scripts/v2/materialize_phase3_robustness_windows.py`

### Exact Failure Modes Reproduced in `Round18_TierW_Checks.py::p1_probes()`
1. `P2-01`: `_webtris_raw()` accepted daily `Time Interval = 96` on day 0 and silently mapped it to day 1 slot 0 (`y[96, 0] == 8.0`).
2. `P1-02`: `_webtris_raw()` accepted a directory missing site 2's report (`missing_second_report_accepted == True`), used naive first-match `candidates[0]` without verifying date coverage, and accepted a wrong-window (`1999-12-31`) file yielding an all-NaN matrix (`wrong_window_all_missing_accepted == True`).
3. `P1-02` (EPA): `_epa()` silently accepted missing sites without verifying complete annual files / recording absence provenance.

### Required Fixes in `scripts/v2/materialize_phase3_robustness_windows.py`
1. **In `_webtris_raw(root, dates, ids, *, allow_absent_sites=None, provenance=None)`**:
   - **P2-01**: Parse `slot = int(row[slot_i].strip())` and enforce **`0 <= slot < 96`** strictly BEFORE `idx = offset + slot` (raise `ValueError` on `slot < 0` or `slot >= 96`).
   - **Deterministic date-verifying file selection**:
     - For each frozen site `local`, scan all candidate files `site_{local}_*.csv.gz` / `site_{local}_*.csv` (also supporting `site_{local}.csv.gz` / `site_{local}.csv`).
     - A candidate file is valid for `dates` ONLY if it has verified matching `site_id == local` and at least one row whose `Report Date` falls inside `day_offsets` (the authorized window) — distinguish a valid in-window file whose `Total Volume` values are genuinely blank/missing (`in_window_rows > 0`, `valid_values == 0` -> valid genuine missingness!) from a wrong-window/dev-only file (`in_window_rows == 0` -> NOT a match for this window!).
     - If multiple distinct candidate files match the authorized window for the same site, raise `ValueError` (ambiguous acquisition).
     - If NO candidate file covers the authorized window for a frozen site: raise `ValueError` UNLESS that site is explicitly listed in an opt-in `allow_absent_sites` set (default `None` = fail closed!). Thus:
       - Missing second site report -> raises `ValueError`!
       - Wrong-window report (`1999-12-31`) -> `in_window_rows == 0` -> raises `ValueError`!
       - Valid in-window report (`2000-01-01`, `Time Interval` in `0..95`, blank `Total Volume`) -> accepted cleanly as genuine `NaN` missingness!
   - Populate optional `provenance` dict (when passed) with exact per-site `source_file`, `in_window_rows`, `valid_observations`, `missing_observations`, `matched_sites`, and `absent_sites`.
2. **In `_epa(root, dates, ids, *, skip_gmt_boundary_tail=False, require_complete_roster=True, provenance=None)`**:
   - Verify EVERY required annual archive file (`hourly_88101_{year}.zip` or `.csv` for every `year in dates.year.unique()`) exists on disk before reading (raise `FileNotFoundError`/`ValueError` if any year file is missing).
   - Track exact `matched_sites` vs `absent_sites` across all frozen `ids` (and record them in `provenance` / sidecar metadata when materializing!).
   - When `require_complete_roster=True` (default for unit/integrity validation; CLI may pass an explicit `--allow-inactive-epa-sites` flag with mandatory provenance logging for genuine post-2021 retired AQS stations in official complete annual ZIPs), raise `ValueError` if any frozen site is absent from the raw source!
3. Update `materialize_panel()` CLI/wrapper cleanly so provenance (`matched_sites`, `absent_sites`, `observed_site_counts`, `source_files_checked`) is persisted into the `.manifest.json` sidecar for auditability across all 18 robustness panels, while keeping ALL existing CLI invocations backward-compatible (with explicit `--allow-inactive-epa-sites` if needed for genuine retired 2023–2024 EPA monitors).

### Required Tests in `tests/test_phase3_robustness_windows.py` (`P1-02` + `P2-01`)
- Add unit tests proving:
  1. `Time Interval = 96` (and `-1`) on WebTRIS raw report raises `ValueError` (never spills to next day).
  2. Missing second site report raises `ValueError` by default.
  3. Wrong-window report (`1999-12-31` when window is `2000-01-01..02`) raises `ValueError` (never yields silent all-NaN matrix).
  4. Valid in-window report with blank `Total Volume` IS accepted cleanly as genuine `NaN` missingness.
  5. Multiple matching in-window reports for the same site raises `ValueError` (ambiguous); one dev-window file + one target-window file deterministically selects the target-window file!
  6. EPA missing annual file or missing site under default `require_complete_roster=True` raises `ValueError`, while explicit `require_complete_roster=False` records exact `absent_sites` in provenance.

---

## Verification Commands Required Before Concluding
1. Run ALL Phase 3 tests: `pytest -q tests/test_phase3_d4_scalable.py tests/test_phase3_robustness_windows.py tests/test_phase3_fault_robustness.py tests/test_phase3_tier3_webtris.py tests/test_phase3_australia_export.py` (must be 100% pass, 0 failed, 0 skipped).
2. Verify `git diff 8852264c9fe79f85d1198ec9b815d0fb4f83aa1b -- sensingcompress/v2/decoders.py sensingcompress/v2/phase3_tier3_webtris_custody.py configs/` is 0 bytes (`phase3_tier3_webtris_custody.py` must also have 0 diff vs `0b7b380e`).
3. Report exact test counts, files modified, and probe outputs in a concise English summary.

# Round 8 Stream 8A — Neon Surgical Harness Prompt (`R7-P1-01` USGS OGC Strict Contract & `R7-P1-05` Spectral Short-Return Guard)

You are implementing two targeted fixes on isolated git worktree branch `r8-stream-a` in `sensing-compressibility` addressing **`R7-P1-01`** and **`R7-P1-05`** from `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Review.md` and `Round7_TierW_Probes.py`.

**Strict File Whitelist (modify ONLY these 5 files — disjoint from parallel Streams 8B and 8C):**
1. `scripts/v2/acquire_phase2b_usgs_l0.py`
2. `scripts/v2/acquire_stage3a_hydrology.py`
3. `sensingcompress/v2/representation.py`
4. `tests/test_v2_stage3a_materializers.py`
5. `tests/test_v2_phase2c_sparse_production.py`

**Strict Rules:**
- Do NOT touch any file outside the whitelist above (do NOT edit `scaling_protocol.py`, `exposure_ledger.py`, `phase2c_controls.py`, `run_phase2c_prescale_diagnostics.py`, or any `workflow/` files).
- NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Run ONLY offline synthetic verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`).
- Reply **strictly in English**.

---

## Specification 1 — `R7-P1-01`: Fail-Closed USGS OGC Observation Contract (`acquire_phase2b_usgs_l0.py` & `acquire_stage3a_hydrology.py`)

Reproduced failure in `Round7_TierW_Probes.py::ogc()`:
1. In `scripts/v2/acquire_phase2b_usgs_l0.py::_daily_batch_csv(sites, start, end, context, limit=10000)`, a full CSV page (`len(rows) >= limit`) returns `None` BEFORE row validation! If a full page contains a `2023-01-01` out-of-window row, it silently returns `None`.
2. In `scripts/v2/acquire_stage3a_hydrology.py::_usgs_ogc_acquire` (`fetch_batch`), non-redirect exceptions are caught with `except Exception: return (), 0`, silently recovering an out-of-window CSV (`2023-01-01`) via JSON fallback while recording `pages=1` instead of `2`!

Required fixes:
1. Define `_ObservationContractError(ValueError)` in `scripts/v2/acquire_phase2b_usgs_l0.py` and make `_ObservationRedirect` a subclass of `_ObservationContractError` (so both inherit from `ValueError` and share fail-closed propagation!).
2. In `_daily_batch_csv(sites, start, end, context, limit=10000, *, audit=None)`:
   - Count every HTTP attempt/response BEFORE parsing (`if audit is not None: audit["pages"] = audit.get("pages", 0) + 1; audit["responses"] = audit.get("responses", 0) + 1`).
   - Validate **EVERY** received CSV row **BEFORE** checking `len(rows) >= limit`! Specifically validate:
     - Required schema columns present (`monitoring_location_id`, `time`, `value`, `unit_of_measure`),
     - `monitoring_location_id` is in the requested `sites` set,
     - `time[:10]` satisfies `start <= day <= end` (never include excluded measurement values in error messages or audit logs!),
     - `parameter_code == "00060"` and `statistic_id == "00003"` whenever those columns are present in the CSV header,
     - `unit_of_measure` is non-empty and confirmed `ft^3/s` (or accepted cfs spelling normalized identically to `_unit()` — NEVER accept missing/empty `unit_of_measure`!).
   - Raise `_ObservationContractError` immediately on ANY violation (even when `len(rows) >= limit`!). Only return `None` if ALL rows pass validation AND `len(rows) >= limit`.
3. In `_daily(query, context, *, audit=None)`:
   - Similarly enforce confirmed non-empty `ft^3/s` unit provenance, `parameter_code == "00060"`, `statistic_id == "00003"`, site membership, and `start <= day <= end`, raising `_ObservationContractError` without echoing excluded measurement values, and count every JSON response BEFORE parsing.
4. In `scripts/v2/acquire_stage3a_hydrology.py::_usgs_ogc_acquire`:
   - In `fetch_batch`: ALWAYS propagate `_ObservationContractError` (which covers `_ObservationRedirect`, date, station, series, unit, and schema violations!) — NEVER swallow semantic violations into JSON fallback! Allow CSV->JSON fallback ONLY for `(a)` validated full-page (`grouped is None` after passing all row checks!) or `(b)` explicitly enumerated transport errors (`HTTPError` with `code == 500`, `URLError`, `TimeoutError`, `IncompleteRead`, `OSError`), AND ALWAYS return/record the exact number of responses received BEFORE parsing!
   - On resumed cache records in `fetch_site`: verify `q["parameter_code"] == "00060"`, `q["statistic_id"] == "00003"`, AND require EVERY cached record to carry confirmed non-empty `ft^3/s` `uom` (do NOT allow `if uom:` to silently skip missing units!) and valid `US` date bounds — raising `_ObservationContractError` on any violation!
5. Add comprehensive unit/adversarial tests in `tests/test_v2_stage3a_materializers.py`:
   - Out-of-window `2023-01-01` CSV followed by valid `2018` JSON MUST raise `_ObservationContractError` (NO silent JSON recovery!) and must NOT leak excluded values in error text.
   - Full-page (`limit=1`) CSV with `2023-01-01` MUST raise `_ObservationContractError` (NOT return `None`!).
   - Wrong/missing `unit_of_measure`, wrong station, wrong `parameter_code`/`statistic_id` on fresh CSV, fresh JSON, AND resumed cache MUST raise `_ObservationContractError`.
   - Valid full-page (`limit=1` with valid `2018` CSV rows) cleanly falls back to JSON and records `pages == 2` (both CSV and JSON responses counted!).
   - Ensure all existing tests in `tests/test_v2_phase2b_acquirers.py` and `tests/test_v2_stage3a_materializers.py` remain 100% green!

---

## Specification 2 — `R7-P1-05`: Cross-Environment Spectral Short-Return Guard (`sensingcompress/v2/representation.py`)

Reproduced failure in `Round7_TierW_Probes.py::spectrum()` on OpenBLAS Haswell / SciPy 1.15.3–1.17.0:
- On the 24-node complete graph (`tests/test_v2_vertical_pilot.py::test_runner_finishes_fitting_and_forecasting_before_validation`), `scipy.linalg.eigh(lap, subset_by_index=(21, 23), check_finite=False)` returned 1 eigenpair instead of 3, causing `_fixed_spectrum` to raise `IndexError` when checking ties!

Required fixes in `sensingcompress/v2/representation.py`:
1. Define `DENSE_FALLBACK_MAX_N = 2048` and a helper `_checked_eigh_subset(lap, lo, hi)` used by `_fixed_spectrum` (and any subset `eigh` call in `representation.py`):
   - Call `linalg.eigh(lap, subset_by_index=(lo, hi), check_finite=False)`.
   - Verify:
     - exact cardinality `len(vals) == hi - lo + 1` and `vecs.shape == (n, hi - lo + 1)`,
     - finiteness `np.isfinite(vals).all() and np.isfinite(vecs).all()`,
     - eigenpair residuals `max ||lap @ v - lam * v|| <= 1e-8 * max(1, ||lap||_inf)` (fast vectorized check `np.linalg.norm(lap @ vecs - vecs * vals, axis=0).max()`).
   - If ANY check fails:
     - If `n <= DENSE_FALLBACK_MAX_N`, fall back cleanly to full verified `linalg.eigh(lap, driver="evd", check_finite=False)` and slice `vals[lo:hi+1], vecs[:, lo:hi+1]` (re-checking finiteness and residuals!).
     - If `n > DENSE_FALLBACK_MAX_N`, raise a clear `RuntimeError("Subset eigensolver returned incomplete/invalid eigenpairs above dense fallback bound")` instead of indexing out-of-bounds!
2. Also guard `sparse.linalg.eigsh` returns in `_positive_modes` (verify exact cardinality, finiteness, and residual tolerance; if short/invalid and `n <= DENSE_FALLBACK_MAX_N`, fall back to verified full `_eigh(lap.toarray(order="F"))`; if `n > DENSE_FALLBACK_MAX_N`, raise `RuntimeError`).
3. Also close the small nonblocking Round 7 P2 in `_adaptive_spectrum` (`representation.py:664`): when `k_max` is explicitly passed and `k == limit` hits a tied boundary eigenspace, perform a 1-mode lookahead (when `limit < n`) so `k_max` never silently splits a tied positive eigenspace without raising `ValueError("k_max cuts the boundary eigenspace; increase k_max")`! (Verify production callers continue to leave `k_max=None`.)
4. Add targeted adversarial tests in `tests/test_v2_phase2c_sparse_production.py`:
   - Monkeypatch `scipy.linalg.eigh` so `subset_by_index=(21, 23)` on the 24-node complete graph returns only 1 eigenpair -> verify `_fixed_spectrum(lap, 2, highest=True)` falls back cleanly to `driver="evd"` and returns the full 24-node block with `0` `IndexError`!
   - Test that a simulated short return when `n > DENSE_FALLBACK_MAX_N` (mocking `DENSE_FALLBACK_MAX_N = 16` on a 24-node matrix) raises `RuntimeError` cleanly instead of `IndexError`!
   - Test that a simulated short return from `sparse.linalg.eigsh` in `_positive_modes` falls back cleanly within `DENSE_FALLBACK_MAX_N` and raises cleanly above it!
   - Test that `k_max=5` on the 61-node 6-tributary river tree detects the split tied eigenspace cleanly!

---

## Verification Before Completion
Run and report exact output for:
1. Targeted suites: `tests/test_v2_stage3a_materializers.py`, `tests/test_v2_phase2b_acquirers.py`, `tests/test_v2_phase2c_sparse_production.py`, `tests/test_v2_vertical_pilot.py`.
2. Full 12-module offline synthetic suite (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`, with cached PyArrow if available).
3. `git diff --stat` and `git diff --check` verifying ONLY the 5 whitelisted files changed.

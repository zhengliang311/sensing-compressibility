# Round 6 Pre-Execution Final Closure Fix Pass (`06_codex_pre_exec_reaudit_report.md`)

Our Tier-L re-audit (`workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/06_codex_pre_exec_reaudit_report.md`) confirmed that `P1-01`, `P1-03`, `P1-05`, `P1-07`, `P2-01`, and `P2-02` are **CLOSED**, and identified **2 P0 findings** and **7 remaining P1 findings** (`P1-02`, `P1-04`, `P1-06`, `P1-08`, `P1-09`, `P1-10`, `P1-11`) plus 3 minor edge cases.

Please close **every single one of these findings cleanly** in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`, with deterministic synthetic regression tests reproducing every single counterexample from `06_codex_pre_exec_reaudit_report.md`.

**Language & Safety Rules**:
- Respond strictly in **English**.
- Do NOT touch any locked confirmation windows, immutable `batch_001`..`batch_005` artifacts, or run any remote/real-data jobs.
- Keep all existing tests (`236` currently passing) green with zero regressions and zero skips.

---

## Exact Fix Specifications

### 1. Close `P0-01`, `P0-02`, `P1-08`, `P1-09`, `P1-10`, `P1-11` & Minor Findings in `scripts/v2/audit_hpc_aliases_and_exposure.py`
Inspect the existing repo readers cited by the audit BEFORE editing:
- `scripts/v2/materialize_dev_splits.py` (especially lines 127–199, selective pickle reader that skips signal/graph buffers, and line 443 EPA prospective registry),
- `scripts/revision/inspect_tamu_native_cache_contract_20261028_r1.py` (lines 1–50, handling `pandas.StringDtype('python', NaN)` incompatibility cleanly),
- `scripts/revision/epa_pm25_hourly_cache.py`, `eea_pm25_hourly_cache.py`, `pems_d4d7_multweek_cache.py`, `webtris_12week_cache.py`, and `scripts/v2/materialize_phase2a_canaries.py` (lines 28–30, 177–196).

Then refactor `scripts/v2/audit_hpc_aliases_and_exposure.py` so it satisfies ALL of the following:
1. **`P0-01` (Zero sealed-payload deserialization)**:
   - NEVER call plain `pickle.load(fh)` on caches containing measurement arrays or derived graph matrices!
   - Reuse/mirror the selective buffer-skipping unpickler pattern from `scripts/v2/materialize_dev_splits.py` (skipping `X`, `X_raw`, `Y`, `Y_raw`, `W_*`, `L_*`, dense array/matrix buffers while reading ONLY static metadata, `coords`, `station_ids`, `dates`, `unit`, `shape` metadata!).
   - Prefer sidecar `.meta.json` when it supplies static metadata; when selective unpickling reads a cache, explicitly record `payload_buffers_skipped: True`, `post_cutoff_values_read: False`, `sealed_payload_untouched: True` (and if any object cannot be selectively read without deserializing payload buffers, report `status: "unresolved_requires_static_metadata"` rather than calling full `pickle.load`).
2. **`P0-02` & `P1-10` (PeMS developmental calendar & production eligibility invariance)**:
   - Restrict raw PeMS filenames strictly BEFORE opening to the established developmental calendar `[2026-04-13, 2026-05-04)` (`train: [2026-04-13, 2026-04-27)`, `val: [2026-04-27, 2026-05-04)` — strictly NEVER opening `2026-05-04` or later, and NEVER opening before `2026-04-13`!).
   - Validate timestamp bounds BEFORE parsing flow values; use the last permitted training timestamp (`< 2026-04-27 00:00:00`, e.g., `2026-04-26 23:55:00`) as the inclusive cutoff so `2026-04-27 00:00:00` is strictly in the post-cutoff (`> cutoff_ts`) validation window!
   - Align the invariance callback with the actual production PeMS eligibility rule from `scripts/v2/materialize_phase2a_canaries.py` (published coverage threshold `>= 0.90` on the training window AND positive training standard deviation / supported variation), NOT a trivial `count >= 1` rule!
3. **`P1-08` (Actual station registries from `coords`)**:
   - Extract real static station IDs AND coordinates from the actual cache producer schemas: `coords.index` (EPA, EEA, PeMS), `coords['site_id']` (WebTRIS), plus fallback `station_ids`/`site_ids`/`bus_ids`/`node_ids`/`columns`.
   - NEVER fabricate synthetic panel-specific IDs (`panel::col_i`) and feed them into `AliasCrosswalk` as if they were real disjoint stations! If real station IDs are absent/unresolved, set `station_ids_resolved: False` and report pairwise overlap as `status: "unknown_missing_station_ids"` instead of artificial `0` overlap.
4. **`P1-09` (Exact EPA 2022 prospective cohort exposure propagation)**:
   - Do NOT blindly tag full-horizon `F3_epa_L2` or `epa_us_2024_N807` / `epa_ca_2024_N103` as `DEV_EXPOSED` without checking actual cohort & window provenance!
   - Inspect the static station registry of the actual Round 2 exposed cohort (`epa_us_cutoff2021_prospective` / `data/v2_splits/epa_us_cutoff2021_prospective/meta.json` or HPC equivalent if provided via `--epa-prospective-meta`), tag ONLY the `2022` validation window of stations matching that cohort as `DEV_EXPOSED` (keeping `2023-2024` explicitly `SEALED_ELIGIBLE` per `workflow/ROADMAP.md`!), and record exact station intersection counts between `epa_us_cutoff2021_prospective`, `F3_epa_L0`, `F3_epa_L1`, and `F3_epa_L2`.
5. **`P1-11` (Graceful handling of TAMU pandas 3.0.2 `StringDtype` pickle incompatibility)**:
   - Handle `pandas.StringDtype` / unpickling compatibility errors per-panel cleanly (try safe selective unpickler with compatibility shim if feasible, or record `status: "unreadable_pandas_compat"` + exact error message + recommended `scomp-py310` / pandas-3.0.2 reader note) without ever crashing the rest of the audit!
6. **Minor findings**:
   - Use `.iloc[-1]` / positional indexing for pandas Series `dates` (never `val[-1]` which throws `KeyError: -1` on default-indexed Series).
   - Guard against JSON `null` / non-dict sidecars (`isinstance(loaded, dict)`).
   - Add `--require-found` (default `False` for flexible synthetic tests, `True` when auditing real HPC) so zero discovered panels returns non-zero when completeness is required.

### 2. Close `P1-02` (`sensingcompress/v2/scaling_protocol.py`)
- When callers supply explicit `hit_indices` alongside `records` (e.g., `DiscreteFirstHitHazardModel.fit(records, hit_indices)` or `CensoredAFTModel.fit(records, hit_indices)`), validate every explicit index against available record outcome metadata (`climatology_passed`, `first_hit_budget`, `positive_budgets`) AND consistently exclude/separate climatology-passing observations (`climatology_passed is True` or `first_hit_budget == 0`) so passing `hit_indices=[0, None]` for `[budget=5, budget=0]` produces the EXACT same loss as record-only fitting (never treating a budget-0 climatology pass as right-censored!).

### 3. Close `P1-04` (`sensingcompress/v2/placement.py` + `tests/test_v2_phase2c_sparse_production.py`)
- Close the reproduced repeated-count Schur placement divergence (`y = np.random.default_rng(123).poisson(.02, (608, 100)).astype(float); y[:, 1::2] = y[:, ::2]`):
  - In `sensingcompress/v2/placement.py` Schur greedy selection (`_schur_order` / marginal gain argmax), resolve numerically indistinguishable marginal placement gains (e.g., within a relative/absolute tie tolerance such as `1e-12 * max(1.0, max_gain)`) deterministically by ascending candidate index so `2e-16` covariance ULP drift between dense and sparse Laplacians cannot flip tied-pair ordering!
  - Verify existing placement tests remain 100% intact AND add the exact reproduced paired-count regression test (`seed=123, poisson(0.02, (608, 100)), y[:, 1::2] = y[:, ::2]`) verifying **0 placement differences** for both `P2_phys` and `P2_std` at block sizes `17` and `512`!

### 4. Close `P1-06` (`sensingcompress/v2/phase2a.py` + `sensingcompress/v2/phase2c_controls.py` + `tests/test_v2_phase2c_prescale_mechanisms.py`)
- Preserve historical achieved counts alongside historical replay service scores in `phase2a.py` / `phase2c_controls.py`, and in `_predict` aggregate historical `oof_historical_d1_replay` scores strictly across origins whose **achieved budget count matches the target achieved budget** (never summing an achieved-3 capped observation into the achieved-7 replay baseline!).
- Add the exact audit counterexample regression test: perturbing ONLY the achieved-3 service error of a capped origin must leave the achieved-7 replay baseline and achieved-7 replay Option B upper bound **bit-for-bit invariant**!

---

## Mandatory Verification Before Finishing
1. Run all 3 Round 6 test files (`tests/test_v2_phase2c_scaling_and_exposure.py`, `tests/test_v2_phase2c_prescale_mechanisms.py`, `tests/test_v2_phase2c_sparse_production.py`) -> **0 failures, 0 skips**.
2. Run the full offline v2 suite (`tests/test_v2_*.py -k "not real"`, `-p no:cacheprovider`) -> **0 failures, 0 skips**.
3. Explicitly test ALL 2 P0 + 7 P1 counterexamples from `06_codex_pre_exec_reaudit_report.md` and report exact verified outputs in English.

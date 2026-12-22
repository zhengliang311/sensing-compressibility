# Neon Surgical P0 Fix Prompt — Round 2 Fix Cycle 1 (`batch_002_mechanism_and_engineering_hardening`)

**Language Directive**: Write all code, comments, reports, and your final reply strictly in **English**.

The independent Tier-L Read-Only Forensic Audit (`workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/02_codex_audit.md`) verified **71/71 pytest pass**, **27/27 CSVs (6,520 rows, 86,748 fields, 0 discrepancies)**, **166/166 sealed Stage B artifacts**, and full mathematical/causal correctness of `D2`, `D3`, `D4`, `P5`, Q3 mismatched risk, and EPA crossed ablations, and returned **`AUDIT_VERDICT: FIX_P0_REQUIRED`** with 2 real P0 deployment blockers, 2 small P1 integrity gaps, and 3 minor P2 items.

Fix ALL of them cleanly in this single pass, keep Round 1 (`workflow/03_diagnosis/batch_001_vertical_pilot_probes/`) and all legacy directories 100% untouched, keep all locked final test windows strictly untouched, keep total Round 2 runtime **under 480 seconds**, and regenerate the verified Round 2 artifacts cleanly.

## Strict File Whitelist (Edit ONLY these files)
1. `scripts/v2/materialize_dev_splits.py`
2. `sensingcompress/v2/{data_loading,representation,placement,decoders,prior_forecast}.py`
3. `scripts/v2/run_round2_hardening.py`
4. `tests/test_v2_vertical_pilot.py` (only if needed for backward-compat defaults; keep all 41 tests passing!) and `tests/test_v2_round2_hardening.py`
5. Outputs ONLY under `data/v2_splits/` and `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/`

---

## Mandatory Fixes

### 1. Fix P0-2 — Training-Derived Input-Support Guardrail (`sensingcompress/v2/data_loading.py`, `placement.py`, `decoders.py`, `scripts/v2/run_round2_hardening.py`)
- Define a deterministic, training-only input-support rule `supported_inputs(Y_train, mask_train, min_obs=2, std_tol=1e-12) -> np.ndarray[bool]` returning `True` iff a site has at least `min_obs` finite training observations AND nonzero empirical training standard deviation (`std > std_tol`).
- In `Decoder`:
  - Accept optional `input_supported: np.ndarray | None = None` (default `None` for full backward compatibility with Round 1 tests; computed automatically in `run_round2_hardening.py` from `train` ONLY).
  - Inside `Decoder.predict(S, Y_observed, mask_observed)`, automatically suppress any retained site `j` where `not input_supported[S[j]]` (setting its effective observation mask to `False` for reconstruction inputs — while still keeping `preserve_measured` policy explicit and NEVER altering the target evaluation population!).
- In `placement.py` / `run_round2_hardening.py`:
  - Exclude unsupported sites (`~input_supported`) from deployable installation candidates (`eligible_candidates = candidates[input_supported[candidates]]`), while preserving the full target evaluation population (and original sentinel set!).
  - When a requested budget `b > len(eligible_candidates)`, cap gracefully at `effective_b = len(eligible_candidates)` and explicitly record `requested_b`, `effective_b`, and `capacity_capped: bool` in output tables.
  - On `pems_d4_fwy101_L0_obs100`: run the hardened **supported-input-guarded** policy as the primary Round 2 run (eliminating the `183.38` untrained-scale blowup cleanly without validation peeking!) AND preserve the unguarded vs guarded ablation inside `pems_support_diagnostic.csv` so the adverse operational discovery remains transparently documented.
- Add regression tests in `tests/test_v2_round2_hardening.py` proving that a previously unobserved sensor (`0` training observations) coming online with huge values at test time produces **zero explosion** under `input_supported` gating, and proving `effective_b` capacity capping works cleanly.

### 2. Fix P0-1 — Prospective Cutoff-Only Cohort Materializer & Parity Proof (`scripts/v2/materialize_dev_splits.py`, `scripts/v2/run_round2_hardening.py`)
- Implement a clean, reusable **prospective cutoff-only cohort builder** in `scripts/v2/materialize_dev_splits.py` that builds a genuinely zero-future-membership cohort **`epa_us_cutoff2021_prospective`** strictly from 2018–2021 daily EPA files (`us_pm25_{2018..2021}_daily_v2.pkl`) + static site coordinates (applying a training-only 20% completeness filter on 2018–2021 alone — NEVER reading 2022–2024 during site selection or graph construction! — building `W_phys` strictly from training-eligible static site coordinates via geodesic k-NN / Gaussian kernel matching the standard physical distance graph, then attaching 2022 validation rows solely for those frozen training-selected site IDs!).
- Run a compact **Prospective Cutoff-Only Parity Check** in `run_round2_hardening.py` comparing `epa_us_cutoff2021_prospective` vs legacy `epa_us_multiyear_N689` on Q1–Q2 representation & Q4 placement (`P2_phys`, `P2_std`, `MI`, `legacy_qr`, `random`) — saved in `results/prospective_cutoff_parity.csv` and summarized in `round2_summary.md` — proving our Phase 2 cutoff-only builder works cleanly end-to-end with zero future-eligibility leakage!
- Preserve honest provenance labeling for the 4 historical development panels in `round2_summary.md`.

### 3. Fix P1-1 — Complete SHA-256 Split Manifest (`scripts/v2/materialize_dev_splits.py`)
- Ensure `data/v2_splits/manifest.json` records SHA-256 checksums for **100% of materialized split files** (`webtris_m25_L0`, `tamu_load_N1125`, `epa_us_multiyear_N689`, `pems_d4_fwy101_L0`, **`pems_d4_fwy101_L0_obs100`**, and **`epa_us_cutoff2021_prospective`** — all `meta.npz`, `train.npz`, `val.npz` files!).
- Add a unit test verifying every `.npz` under `data/v2_splits/` is listed in `manifest.json` and matches its SHA-256 digest!

### 4. Fix P1-2 — Stage C Receipt Integrity Verification (`scripts/v2/run_round2_hardening.py`)
- Include SHA-256 digests of ALL fit/profile metadata files consumed by Stage C (`chosen_parameters.json`, `l1_profile.csv` or L1 profile JSON, `round2_audits.json`, etc.) inside `sealed_forecast_receipt.json`, and verify EVERY single digest inside Stage C BEFORE exporting `round2_results.json` and `round2_summary.md` (failing closed with `ValueError` if any metadata file was altered after sealing!).
- Add a negative unit test proving that mutating `chosen_parameters.json` (or fit metadata) causes Stage C to fail closed with `ValueError`!

### 5. Fix P2 Items (Clean Consistency)
- **Single canonical standardization**: Use ONE shared `standardize_window()` helper in both `representation.py` and `run_round2_hardening.py` so zero floating-point Laplacian divergence (`4.43e-5`) can occur between inner/final fits.
- **Exact summary wording**: Fix EPA abstention sentence (`round2_summary.md`) to say "three attainable layout decisions at threshold 0.50" and PeMS candidate wording to specify "673 sites total (605 installation candidates after excluding 68 sentinels)".

---

## Verification & Reporting Requirements
1. Re-run `python scripts/v2/materialize_dev_splits.py` and confirm 100% of `.npz` files under `data/v2_splits/` match `manifest.json` SHA-256 digests.
2. Run `python -m pytest -v tests/test_v2_vertical_pilot.py tests/test_v2_round2_hardening.py -p no:cacheprovider` — ALL tests (41 Round 1 + all expanded Round 2 tests) MUST pass.
3. Run `python scripts/v2/run_round2_hardening.py` end-to-end (`exit 0`, wall-clock `< 480s`), plus verify independent Stage B+C restart passes cleanly with zero receipt mismatches.
4. Confirm ALL CSV rows reconcile 100% against `round2_results.json` with zero NaN/Inf.
5. Reply concisely in **English** with exact test counts, wall-clock time, guarded PeMS `obs100` vs unguarded diagnostic numbers, EPA prospective cutoff-only parity numbers, and confirmation that every P0/P1/P2 item from `02_codex_audit.md` is closed.

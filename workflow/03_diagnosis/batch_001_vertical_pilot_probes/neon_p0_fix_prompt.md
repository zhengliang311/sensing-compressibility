# Neon Surgical P0 + P1 Fix Prompt — Round 1 Fix Cycle 1 (`batch_001_vertical_pilot_probes`)

The independent Tier-L Read-Only Forensic Audit (`workflow/03_diagnosis/batch_001_vertical_pilot_probes/02_codex_audit.md`) returned **`AUDIT_VERDICT: FIX_P0_REQUIRED`** with 3 production data-access isolation P0s plus 4 high-impact scientific P1 improvements (most notably asymmetric `kappa` calibration in Q3).

Execute ALL required fixes cleanly in this single pass, keep total pilot wall-clock **under 300 seconds**, verify ALL tests pass, and regenerate the results and report cleanly.

## Strict File Whitelist (DO NOT touch any legacy file!)
You may ONLY create/edit files inside:
1. `scripts/v2/materialize_dev_splits.py` (NEW one-time split materializer)
2. `sensingcompress/v2/data_loading.py`
3. `sensingcompress/v2/representation.py`
4. `sensingcompress/v2/placement.py`
5. `sensingcompress/v2/decoders.py`
6. `sensingcompress/v2/prior_forecast.py`
7. `scripts/v2/run_vertical_pilot_probes.py`
8. `tests/test_v2_vertical_pilot.py`
9. Outputs ONLY under `data/v2_splits/` (local gitignored `/data/`!) and `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/`

---

## Mandatory Fixes

### 1. Fix P0-1, P0-2, P0-3 — Hard Physical File-Boundary Isolation (`scripts/v2/materialize_dev_splits.py` + `sensingcompress/v2/data_loading.py`)
- Create a standalone data-prep script `scripts/v2/materialize_dev_splits.py` that reads raw/legacy sources **ONCE** and writes physically separated, self-contained development files under `data/v2_splits/<scale_id>/`:
  - `meta.npz` (contains ONLY: `W_phys` CSR arrays `data/indices/indptr/shape`, `coords` or `has_coords=False`, `domain`, `unit`, `nonnegative`, `n_test_locked`, `metadata_json` — **ZERO `W_corr`**, **ZERO full-period centered means**, **ZERO validation or locked-test signals!**)
  - `train.npz` (`Y_train_raw`, `mask_train`, `dates_train_ns` — raw physical units strictly within the training window:
    - `webtris_m25_L0`: raw `.csv.gz` Weeks 1–6 `[0:4032]` only;
    - `tamu_load_N1125`: Jan–Jun `[0:4368]` in MW;
    - `epa_us_multiyear_N689`: directly from `data/epa/us_pm25_{2018..2021}_daily_v2.pkl` aligned to the 689 sites — **ZERO usage of full-period centered cache `X` or full-period median offset!**
    - `pems_d4_fwy101_L0`: Weeks 1–2 `[0:4032]` in veh/5min.)
  - `val.npz` (`Y_val_raw`, `mask_val`, `dates_val_ns` — physically separate file strictly for validation window: M25 Weeks 7–9, TAMU Jul–Sep, EPA `us_pm25_2022_daily_v2.pkl`, PeMS Week 3. **NEVER contains locked-test data!**)
  - Record SHA-256 checksums of `meta.npz`, `train.npz`, `val.npz` in `data/v2_splits/manifest.json`.
- Refactor `sensingcompress/v2/data_loading.py` so:
  - `load_training(scale_id)` opens **ONLY** `data/v2_splits/<scale_id>/meta.npz` and `data/v2_splits/<scale_id>/train.npz` (it has ZERO code path to open `val.npz`, legacy `.pkl` caches, raw 12-week `.csv.gz` files, or locked-test data!).
  - `load_validation(scale_id)` opens **ONLY** `data/v2_splits/<scale_id>/val.npz` (called strictly AFTER `prepare()` completes all training fits, placement rankings, and Q3 pre-deployment forecasts!).
- **Strict OS-level Boundary Tests (`tests/test_v2_vertical_pilot.py`)**:
  - Monkeypatch `builtins.open` / `io.open` / `Path.open` / `np.load` during `load_training()` to assert that EVERY opened path is strictly `meta.npz` or `train.npz` (NEVER `val.npz`, NEVER any file outside `data/v2_splits/<scale_id>/`).
  - Also assert that NO key named `W_corr`, `total_load_mw`, or `test` exists inside `meta.npz`, `train.npz`, or `val.npz`, and assert `train.npz` dates strictly precede `val.npz` dates and `val.npz` dates strictly precede the locked-test boundary!
- Preserve the honest P0-4 historical disclosure note in `pilot_summary.md` (earlier exploratory TAMU session exception) AND P1-6/P1-7 disclosures (fixed legacy panel membership & PeMS provider-imputed cell share).

### 2. Fix P1-3 (Elevated to P0 Scientific Fairness!) — Independent Training-Only Drift Calibration for EVERY Prior in Q3 (`sensingcompress/v2/prior_forecast.py` + `scripts/v2/run_vertical_pilot_probes.py`)
- In `prepare()` / `prior_forecast.py`:
  - Calibrate `kappa_graph` strictly on inner training holdout using `inner.std` theoretical variance vs inner `D1(inner.std)` reconstruction errors.
  - **Independently calibrate `kappa_lw`** strictly on the SAME inner training holdout using `inner.lw` theoretical variance vs inner `D1(inner.std)` reconstruction errors (to predict the deployed `D1` curve fairly from a covariance-only prior) AND ALSO record `kappa_lw_self` calibrated against `D1(inner.lw)`!
  - Even better: compare ALL 4 pre-deployment curve predictors cleanly in `q3_prior_forecast.csv` & `pilot_summary.md`:
    1. `multilayer_graph_prior` (uses `cov.std` + its own `kappa_graph`)
    2. `cov_only_prior` (uses `cov.lw` + its own independently calibrated `kappa_lw` — **ZERO borrowing of `kappa_graph`!**)
    3. `cov_only_shared_kappa_diagnostic` (optional diagnostic or remove — better: keep the 3 canonical predictors `multilayer_graph_prior`, `cov_only_prior`, `naive_scale_baseline` where BOTH `multilayer_graph_prior` and `cov_only_prior` use their OWN independently calibrated `kappa`, AND record both `kappa_graph` and `kappa_lw` in `pilot_results.json` and `pilot_summary.md`!).
  - Also weight node posterior variances in `forecast()` by training uptime `uptime[v]` (`(uptime * var).sum() / uptime.sum()`) so the forecast denominator aligns cleanly with observed-cell validation MSE (still 100% training-only!).

### 3. Fix P1-2 — Scale-Matched Precision Fusion & Finer Weight Grid (`sensingcompress/v2/placement.py`)
- In `_fused(lw, precision, graph, fusion, weight, beta)`:
  - For `fusion == "precision"`, compute `prior = graph + beta * I`, then **trace-match the prior scale to empirical precision**:
    `scale_match = np.trace(precision) / np.trace(prior)`
    `fused_prec = (1 - weight) * precision + weight * scale_match * prior`
    `return _corr(_inverse(fused_prec))`
  - Expand inner-CV candidate grid cleanly:
    - `lw` (`weight=0.0, beta=0.0`)
    - `precision` with `weight in (0.005, 0.02, 0.05, 0.15, 0.4)` and `beta in (0.01, 0.25)`
    - `covariance` with `weight in (0.01, 0.05, 0.15, 0.4)` and `beta in (0.01, 0.25)`
  - Keep inner-CV fast (vectorized, `< 15s` per dataset). Record full CV score table in `pilot_results.json` so we can inspect honestly whether scale-matched precision fusion wins on TAMU/M25/EPA/PeMS!

### 4. Fix P1-1 — Aligned Inner-CV Adaptive Layer Weighting (`sensingcompress/v2/representation.py`)
- In `choose_weights(inner_layers, Z_fit, Z_hold)`:
  - Instead of minimizing full-spectrum Dirichlet energy with sharp `tau=0.01`, evaluate a compact, well-motivated candidate set of simplex weights directly on **inner-training held-out subspace energy retention at fixed target bandwidth `K_target`** (where `K_target` is the equal-weight `K_std` computed strictly on `Z_fit`!):
    - Candidates: the 5 single layers (`e_1..e_5`), equal weight (`1/5`), plus smooth Dirichlet-energy softmax blends at `tau in (0.05, 0.15, 0.40)` plus top-2 pair blends (`0.5/0.5` of best single + equal). (Only ~12–15 eigendecompositions total -> takes `< 1.5s` per dataset!)
    - Pick the candidate maximizing held-out inner retention at `K_target` (breaking ties toward equal weight via tiny `+1e-4 * entropy(w)`).
  - Report honestly in `pilot_summary.md` how `R2_std_optw` compares to `R1_std_eq`, `physical_only`, `best_train_single_layer`, and `random_subspace_mean`!

### 5. Fix P1-4 — Properly Scaled Causal Spatio-Temporal Graph Ridge (`D3`) (`sensingcompress/v2/decoders.py`)
- Scale ridge regularization by training length `T_fit` (`gram = (design.T @ design) / T_fit + alpha_rel * I` with `cross = (design.T @ target) / T_fit`), tuning `alpha_rel in (0.01, 0.05, 0.25, 1.0, 4.0)` AND optional **multilayer-graph target-space smoothing** `gamma in (0.0, 0.02, 0.1)` via `(I + gamma * L_w)^{-1}` applied to the predicted standardized vector (still 100% linear, closed-form, fast, zero leakage, genuinely incorporating multilayer graph structure into `D3`!).
- Expand `D2` Tikhonov grid downward slightly too: `(1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1)` since all 4 datasets previously hit the `1e-4` lower boundary!

### 6. Fix P1-5 — M25 Q5 Accuracy–Redundancy Pareto Frontier Sweep (`scripts/v2/run_vertical_pilot_probes.py`)
- In `placement.py` / `run_vertical_pilot_probes.py`, keep `fault_resilient_a_optimal` (`p_fail=0.20`) in Q4, AND in M25 Q5 evaluate the redundancy sweep **`P4_p05` (`p_fail=0.05`), `P4_p10` (`p_fail=0.10`), `P4_p20` (`p_fail=0.20`), `P4_p35` (`p_fail=0.35`)** alongside `legacy_unweighted_uk_qr` and `graph_bayes_a_optimal` (`p_fail=0.0`) across the 0/10/20/30% random, high-leverage, and geographic-cluster outages!
- Optimize `Service.score()` / `fault_stress()` if needed so the entire 4-dataset run including the Q5 redundancy sweep finishes cleanly **under 300 seconds** (e.g., cache `cho_factor` / reuse pattern grouping cleanly; target `< 220s`!).
- Summarize the Accuracy–Redundancy Pareto Frontier honestly in `pilot_summary.md` (normal RMSE vs 30% post-outage RMSE vs outage degradation across `p_fail = 0, 0.05, 0.10, 0.20, 0.35`).

---

## Verification & Reporting Requirements
1. Run `python scripts/v2/materialize_dev_splits.py` and verify `data/v2_splits/manifest.json`.
2. Run `python -m pytest -v tests/test_v2_vertical_pilot.py -p no:cacheprovider` — ALL tests (including the new OS-level open-path isolation tests and independent `kappa_lw` Q3 tests) must pass.
3. Run `python scripts/v2/run_vertical_pilot_probes.py` end-to-end, recording exact wall-clock seconds (`< 300s`) and exit code 0 in `pilot_results.json`.
4. Fix all deliverable links in your output report to use `./results/...` (fixing P2-2).
5. Report all updated numbers honestly — including any negative/mixed outcomes!

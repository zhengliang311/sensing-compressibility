# Surgical Harness Prompt — Phase 2B Materializers, Domain-Aware Canary Runner & Synthetic Tests

Reply strictly in **English**.

## Objective
Implement the Phase 2B cutoff-only materializers, domain-aware 4-stage qualification canary runner (`fit -> score -> aggregate -> restart-check`), and offline synthetic regression suite for:
1. **US Directed Hydrology L0**: `usgs_huc05_L0_q` (Ohio River Basin, USGS OGC + NHDPlusV2 NLDI directed routing, `m^3/s`, `nonnegative=True`)
2. **EU Directed Hydrology L0**: `lamah_ce_L0_q` (LamaH-CE Zenodo `5153305`, directed `nextdown_id` routing, `m^3/s`, `nonnegative=True`, restored `-999` sentinels)
3. **EU Real Operational Signed Power Distribution L0**: `feederbw_L0_p` (German DSO Netze BW *Nature Scientific Data* 2026 Zenodo `17831177`, signed active power `kW`, `nonnegative=False`, PV reverse power flow) and `feederbw_L0_s` (apparent power `kVA`, `nonnegative=True`, exact same cohort & calendar for signed-vs-unsigned contrast)

**Hard Operational & Scientific Rules (DO NOT VIOLATE):**
- **NEVER run real network downloads or real-data computations locally.** All local verification MUST use purely offline synthetic fixtures (`pytest`).
- **100% Backward Compatibility with Phase 2A (`batch_003` immutable)**: Do NOT alter any existing Phase 2A behavior, output keys, or numeric outputs for `PHASE2A` traffic panels (`webtris_m25_L0_cutoff_w6`, `pems_d4_L1_cutoff_aspub`, `pems_d4_L1_cutoff_obs100`).
- **Strict Cutoff-Only Membership & Sealed Locked Test**:
  - Eligibility (`coverage >= threshold` AND `supported_inputs(..., min_coverage=0.05, min_active_blocks=3)`) is computed **strictly on the training window ONLY**.
  - Locked test dates (`2023–2024` for USGS, `> val_end` for LamaH-CE and FeederBW) are **PHYSICALLY NEVER READ OR MATERIALIZED** during Phase 2B development.
- **Python 3.10.14 Compatibility**: All code must pass `ast.parse(..., feature_version=(3, 10))` and avoid requiring `pyarrow` at module-import time when running non-Parquet tests (lazy-import `pyarrow` inside Parquet readers & use `pytest.importorskip("pyarrow")` inside Parquet-specific tests).

## Whitelist of Files to Create / Edit
Modify ONLY these existing files (minimal additive hooks, zero Phase 2A regression):
1. `sensingcompress/v2/data_loading.py`
2. `sensingcompress/v2/representation.py`
3. `sensingcompress/v2/phase2a.py`

Create ONLY these 4 new files:
4. `sensingcompress/v2/phase2b.py`
5. `scripts/v2/materialize_phase2b_canaries.py`
6. `scripts/v2/run_phase2b_canaries.py`
7. `tests/test_v2_phase2b_canaries.py`

## Detailed Specifications

### 1. Minimal Additive Hooks in `sensingcompress/v2/{data_loading,representation,phase2a}.py`
- **`data_loading.py`**:
  - Add `PHASE2B = ("usgs_huc05_L0_q", "lamah_ce_L0_q", "feederbw_L0_p", "feederbw_L0_s")`.
  - Add `parse_phase2b_panels(text)` and `phase2b_manifest(splits_root, manifest_path=None)` (default `<splits_root>/manifest_phase2b.json`).
  - Allow `_panel(scale_id, splits_root)` to accept `*PHASE2B` in addition to existing panels.
- **`representation.py`**:
  - In `fit_representation(filled_train, W_phys, w, best_single, *, mu=None, sd=None, W_phys_directed=None)`:
    - Keep exact existing behavior when `W_phys_directed is None`.
    - When `W_phys_directed is not None`, check if it is non-empty and genuinely asymmetric (`(W_phys_directed != W_phys_directed.T).nnz > 0` after converting to CSR). If so, add `controls["directed_routing"] = _basis(directed_routing_laplacian(W_phys_directed))[:, :k]`.
- **`phase2a.py`**:
  - In `_refit(train, stop, selection, final=False)`, pass `W_phys_directed=train.W_phys_directed if train.domain == "hydrology" else None` to `rep.fit_representation(...)`. (Zero behavioral change for `traffic`/`power`/`air`!)

### 2. `sensingcompress/v2/phase2b.py` — Domain-Specific Diagnostics & Transform Sensitivities
Implement clean, zero-leakage Stage A (`fit_domain_state`) and Stage B (`score_domain_diagnostics`) functions called by `run_phase2b_canaries.py` alongside `phase2a.fit_panel` / `phase2a.score_panel`:
- **Stage A (`fit_domain_state(panel, train, base_state, base_design, base_params)`)**:
  - Uses ONLY `train` (`train.y`, `train.mask`, `train.metadata`), `base_state`, and `base_design["rotations"][0]` (first sentinel rotation `held` and `orders`).
  - For **`domain == "hydrology"`**:
    1. Compute strictly train-only per-site quantiles (`q10`, `q50`, `q90`, `q95`) on finite observed training values (`train.mask & np.isfinite(train.y)`), plus positive scale `s_train = np.where(q50 > 1e-6, q50, np.where(iqr > 1e-6, iqr, 1.0))` (using train-only median / IQR / fallback `1.0`).
    2. Fit **variance-stabilizing transform sensitivities** (`"log1p"` via `np.log1p(np.maximum(y, 0.0) / s_train)` and `"asinh"` via `np.arcsinh(y / s_train)`): on each transformed training matrix, fit the exact same `base_params["decoder_covariance"]` covariance model on the standardized filled transform (`_prefix` logic with `observed_scale=True` and `max_gap_steps`), storing only compact `decoder`, `mu`, `sd`, `target_var`, `support`, `s_train`, and train residual variance (for Gaussian/smearing back-transform bias correction!).
    3. Copy static `drainage_area_km2` (if present in `train.metadata`) and static `regulation_class` / `degimpact` (if present).
  - For **`domain == "power"`**:
    1. Record train-only signed statistics (`train_negative_fraction`, `train_min`, `train_max`, `nonnegative`, `unit`, `has_group_ids`, `n_groups`).
- **Stage B (`score_domain_diagnostics(domain_state, base_state, val, design, base_scores)`)**:
  - Uses ONLY sealed Stage A state + `val` (`val.y`, `val.mask`) on rotation 0 (`held`, `budgets`, `orders` for `P2_phys`, `P2_std`, `MI`, `random`, `legacy_qr`):
  - For **`domain == "hydrology"`**:
    1. **`specific_discharge_mm_day`**: For held sites with finite `drainage_area_km2 > 0`, compute `86.4 * pred / area` vs `86.4 * truth / area` -> report pooled & equal-site `mm/day` RMSE across placements & budgets (plus `n_area_sites`).
    2. **`flow_regime_tails`**: Stratify held validation cells by **train-only** per-site thresholds: `flood_ge_q95` (`y >= q95_train`), `high_ge_q90` (`y >= q90_train`), `mid_q10_q90`, and `low_le_q10` (`y <= q10_train`). Report cell count and pooled RMSE per placement & budget (`P2_phys`, `P2_std`, `MI`, `random`).
    3. **`transform_sensitivities`** (`log1p` & `asinh`): Score each transform's sealed Stage A decoder on held sites across `P2_phys`, `P2_std`, `MI`, `random` at each budget, reporting:
       - `transformed_rmse` (and `equal_site_transformed_rmse`),
       - `backtransformed_naive_rmse` (in `m^3/s`, using `s * expm1(t_hat)` / `s * sinh(t_hat)` clipped `>= 0`),
       - `backtransformed_bias_corrected_rmse` (in `m^3/s`, using exact Gaussian log-normal conditional variance factor `exp(0.5 * cond_var)` for `log1p` — clamped safely to prevent overflow — and smearing factor for `asinh`).
    4. **`quality_and_regulation_strata`**: If `val_aux` (e.g., optional `val_flags.npz` with `approved_clean_mask`) or static `regulation_class` exists, report stratified validation RMSE (e.g., `approved_clean` vs `flagged_ice_or_estimated_or_provisional`; `unregulated` vs `regulated`).
  - For **`domain == "power"`**:
    1. **`signed_flow_regimes`** (for `nonnegative == False`): Stratify held validation cells into `net_import_ge_0` (`y >= 0`) and `reverse_export_lt_0` (`y < 0`), reporting cell counts, export fraction, raw RMSE, MAE, sign-match accuracy, and `pred_min` / `pred_max` verifying negative predictions are preserved without zero-clipping.
    2. **`group_leakage_check`**: Verify across ALL sentinel rotations in `design["rotations"]` that `group_ids` (when present) have `0` shared groups between `pool` and `held`.

### 3. `scripts/v2/materialize_phase2b_canaries.py`
- **CLI**:
  - `--data-root PATH` (default `Path("data_phase2b")`)
  - `--splits-root PATH` (default `dl.SPLITS`)
  - `--panels` (comma-separated subset of `PHASE2B`, parsed via `dl.parse_phase2b_panels`)
  - `--manifest-path PATH` (default `<splits-root>/manifest_phase2b.json`; refuse overwriting `manifest.json` or `manifest_phase2a.json`!)
  - Calendar override options (with safe defaults):
    - `--usgs-train-start 2018-01-01 --usgs-train-end 2021-12-31 --usgs-val-end 2022-12-31` (refuse `usgs_val_end > "2022-12-31"`)
    - `--lamah-train-start 2011-01-01 --lamah-train-end 2014-12-31 --lamah-val-end 2015-12-31`
    - `--feederbw-train-start 2023-04-01 --feederbw-train-end 2024-06-30 --feederbw-val-end 2024-10-31`
    - `--min-train-coverage FLOAT` (default `0.70`)
- **Pure Reusable Helper `contract_directed_graph(full_ids, full_edges, keep_ids)`**:
  - Given directed edges `(u, v)` on `full_ids` and a cutoff-eligible subset `keep_ids`, contract paths through dropped intermediate nodes (`u -> dropped... -> v`) onto `keep_ids` and perform transitive reduction to retain ONLY immediate downstream cohort edges `(u, v)` with `u, v in keep_ids`, returning a clean DAG edge list + contraction stats (`n_raw_edges`, `n_contracted_edges`, `is_dag`)!
- **Materializer 1 — `usgs_huc05_L0_q`**:
  - Loads `usgs_huc05_l0/cutoff_cohort.json`, `monitoring_locations.json.gz`, `nldi_topology.json`, and `daily_by_site/*.json.gz`.
  - Converts `ft^3/s` -> `m^3/s` (`* 0.028316846592`). Values `< 0` or non-finite become `NaN` (counts recorded).
  - Strictly builds `Y_train` (`2018-01-01..2021-12-31`) FIRST and determines `keep` strictly from `Y_train` (`coverage >= min_train_coverage` AND `supported_inputs(Y_train, valid_train, min_coverage=0.05, min_active_blocks=3)`).
  - Builds `W_phys_directed` via `contract_directed_graph(...)` weighted by `exp(-great_circle_km / 50.0)` (or `1.0` if missing coords), and `W_phys_sym = W_phys_directed.maximum(W_phys_directed.T)` (pure river topology, zero fabricated cross-basin edges!).
  - Builds `Y_val` (`2022-01-01..2022-12-31`) AND optional `val_flags.npz` storing `approved_clean_mask` (`approval_status == "Approved"` and no `"ICE"`/`"ESTIMATED"` qualifier, aligned to `(T_val, N)`).
  - Writes `meta.npz` (`domain="hydrology"`, `unit="m^3/s"`, `nonnegative=True`, `n_test_locked=731`, `metadata` containing `drainage_area_km2`, `huc8`, `state_name`, provenance stats), `train.npz`, `val.npz`, `val_flags.npz`.
- **Materializer 2 — `lamah_ce_L0_q`**:
  - Streams `lamah_ce/2_LamaH-CE_daily.tar.gz` (or extracted directory `lamah_ce/extracted` if present) without extracting gigabytes.
  - Restores `-999` (and `< 0`) sentinel values to `NaN` BEFORE splitting, stops reading each daily file immediately once `day > val_end` (NEVER reading locked tail rows!).
  - Determines cutoff-eligible gauges strictly on `[lamah_train_start, lamah_train_end]`.
  - Builds exact directed river graph `W_phys_directed` from `nextdown_id` (contracted via `contract_directed_graph`) + `W_phys_sym = W_phys_directed.maximum(W_phys_directed.T)`.
  - Stores `drainage_area_km2` and `degimpact` / `regulation_class` in `metadata`.
- **Materializer 3 — `feederbw_L0_p` & `feederbw_L0_s`**:
  - Reads `feederbw/feeder_metadata.csv`, `weather_data.parquet` (optional), and all `feeder_measurement_data_*.zip` files present in `data_root / "feederbw"` using lazy-imported `pyarrow.parquet` directly from `zipfile.ZipFile` streams!
  - Auto-detects exact active power (`P`) and apparent power (`S`) columns (supporting both total `P`/`S` or 3-phase `P_L1+P_L2+P_L3` / `p_total` / standard FeederBW column names; raising a clear error listing found columns if unrecognized).
  - Aggregates sub-hourly/1-minute readings into **UTC hourly bins**, marking an hour valid ONLY if at least `75%` of expected samples in that hour are finite (`min_samples_per_hour`, e.g., `>= 45` for 1-minute data, `>= 3` for 15-minute data, `>= 1` for hourly data — inferred per-file or configurable via `--min-hour-coverage 0.75`).
  - Strictly ignores any timestamp `> feederbw_val_end` (physically never reading locked tail!).
  - Computes cutoff-only eligibility strictly on `[feederbw_train_start, feederbw_train_end]` using `P` (so `feederbw_L0_p` and `feederbw_L0_s` share the EXACT same feeder cohort!).
  - Constructs a clean, documented static/train-only proxy `W_phys` (using train-window `weather_data.parquet` k=8 cosine/Gaussian similarity if available, else pre-cutoff `feeder_metadata.csv` standardized asset-profile k=8 Gaussian similarity — explicitly documenting in `metadata["graph"]` that Netze BW anonymizes feeder coordinates/electrical edges for GDPR!).
  - Writes `feederbw_L0_p` (`domain="power"`, `unit="kW"`, `nonnegative=False`) and `feederbw_L0_s` (`domain="power"`, `unit="kVA"`, `nonnegative=True`).

### 4. `scripts/v2/run_phase2b_canaries.py`
- Mirrors `scripts/v2/run_phase2a_canaries.py` cleanly with:
  - `--splits-root`, `--manifest-path` (default `dl.phase2b_manifest`), `--checkpoint-root`, `--out-dir` (default `ROOT / "output/phase2b"`), `--panels` (`dl.parse_phase2b_panels`), `--stage` (`all`, `fit`, `score`, `aggregate`, `restart-check`), `--threads`, `--device`, `--skip-d4`.
  - Uses `phase2a.fit_panel` + `phase2b.fit_domain_state` in Stage A (storing `(state, domain_state)` in the sealed checkpoint `.pkl` covered by `sealed_forecast_receipt.json`!).
  - Uses `phase2a.score_panel` + `phase2b.score_domain_diagnostics` in Stage B (sealed by `stage_b_scores_receipt.json` & `.sha256`!).
  - Exports `phase2b_results.json` and `phase2b_resources.json` in Stage C, and verifies `0` changed scientific fields in `restart-check`!
  - Note: in `rc.CONFIG` keep clean config filename (`phase2b_config.json` or reuse `rc` cleanly — if using `rc.seal`/`rc.verify_forecast`, keep `rc.CONFIG` untouched so `receipts.py` works with ZERO breaking changes to Phase 2A!).

### 5. `tests/test_v2_phase2b_canaries.py`
Purely offline synthetic unit tests (`pytest`):
1. `test_contract_directed_graph_drops_intermediate_and_preserves_dag`
2. `test_materialize_usgs_huc05_cutoff_and_units_and_sealed_tail`: builds a tiny synthetic `usgs_huc05_l0` cache (`ft^3/s`, `ICE`/`ESTIMATED` flags, a dropped intermediate gauge in NLDI, a future-only gauge), runs `materialize_phase2b_canaries.py --panels usgs_huc05_L0_q`, verifies exact `m^3/s` conversion, contracted directed DAG, `val_flags.npz`, and `manifest_phase2b.json`.
3. `test_materialize_lamah_ce_restores_minus_999_and_seals_locked_tail`: builds a tiny synthetic `.tar.gz` with `-999` sentinels, `nextdown_id`, and `2016+` sentinel traps (`999999` that would explode if ever read), verifies `-999 -> NaN`, directed edges, and zero reading past `val_end`.
4. `test_materialize_feederbw_hourly_coverage_and_signed_vs_apparent`: (uses `pytest.importorskip("pyarrow")`) builds synthetic 1-minute Parquet inside `.zip` with signed `P` (`+` import / `-` PV export), `S`, one hour with only 20/60 valid minutes (must become `NaN`!), and locked-tail rows, verifies `feederbw_L0_p` (`nonnegative=False`) vs `feederbw_L0_s` (`nonnegative=True`) share exact cohort & manifest hashes.
5. `test_end_to_end_phase2b_four_stage_hydrology_and_signed_power`: runs `run_phase2b_canaries.py` (`fit -> score -> aggregate -> restart-check`, `--skip-d4`) on BOTH a synthetic directed hydrology panel (`usgs_huc05_L0_q`) AND a synthetic signed power panel (`feederbw_L0_p`), asserting:
   - `directed_routing` appears in hydrology `retention` (and NOT in traffic!),
   - hydrology `domain_diagnostics` contains finite `specific_discharge_mm_day`, `flow_regime_tails` (`flood_ge_q95`, `low_le_q10`), `transform_sensitivities` (`log1p`, `asinh` with transformed + naive + bias-corrected back-transform RMSE), and `quality_and_regulation_strata`,
   - signed power `domain_diagnostics` contains `signed_flow_regimes` (`net_import_ge_0`, `reverse_export_lt_0`) with `pred_min < 0` (preserving negative PV reverse flow!),
   - `restart-check` reports **`0` changed scientific fields**!

## Verification Requirements
1. Run offline synthetic pytest:
   - `pytest -q tests/test_v2_phase2b_canaries.py tests/test_v2_phase2b_polish.py tests/test_v2_phase2b_acquirers.py tests/test_v2_phase2a_canaries.py -k "not real"` (all passing!).
2. Run `python -m py_compile` and Python 3.10 AST check (`ast.parse(..., feature_version=(3, 10))`) on all modified/created files.
3. Verify `git diff --stat` and `git status -s` stay strictly within the 7 whitelisted files above.

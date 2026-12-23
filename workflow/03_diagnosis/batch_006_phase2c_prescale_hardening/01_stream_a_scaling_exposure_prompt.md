# Neon Surgical Harness Prompt — Round 6 Stream A: Executable Scaling Protocol & Historical Exposure Ledger (`P1-01`..`P1-04`)

**Role**: Implement the amended, executable Phase 2C scaling-law protocol and physical-gauge alias / historical exposure ledger under Neon's contract. Reply strictly in **English**.

## File Whitelist (STRICT — Do NOT touch any file outside this list!)
1. NEW: `sensingcompress/v2/scaling_protocol.py`
2. NEW: `sensingcompress/v2/exposure_ledger.py`
3. NEW: `tests/test_v2_phase2c_scaling_and_exposure.py`

## Anti-Drift & Integrity Rules
- NEVER touch any existing locked confirmation window, `batch_001`–`batch_005`, or any file outside the whitelist above.
- Keep all code clean, modular, deterministic, Python 3.10+ compatible, using only standard library + `numpy` / `scipy` (no exotic dependencies).

## Exact Technical Specification

### 1. `sensingcompress/v2/scaling_protocol.py` (Resolves `P1-01`, `P1-02`, `P1-03`)
1. **Unified Supported-Candidate Budget Grid (`canonical_budget_grid`)**:
   - Accept `n_supported_candidates: int`, `fractions=(0.05, 0.10, 0.20, 0.30, 0.50, 0.70)`, `abs_anchors=(0, 5, 10, 20, 40)`, and `rounding="floor"` (strict ceiling: `floor(frac * n_cand)` so `70%` never exceeds `70%` of supported candidates; also support `"ceil"` explicitly for versioned backward comparison).
   - Deduplicate sorted positive budgets `<= n_supported_candidates` (preserving `b=0` climatology anchor separately when `include_zero=True`), track `n_nominal`, `n_supported`, `n_candidates`, `effective_budgets`, `collapsed_duplicate_caps`, and `max_budget_cap`.
   - Zero-support guardrail: if `n_supported_candidates <= 0`, return a structured unestimable descriptor (`status="unestimable_zero_candidates"`) without crashing.
2. **Outcome Extraction for Nonmonotone Realized Service Curves (`extract_first_hit_outcome`)**:
   - Given ordered distinct `budgets` (including optional `b=0` climatology error), realized `errors` (may be nonmonotone!), and a normalized threshold `eps_abs = eps_ratio * baseline_scale`:
     - **Path A (Primary Operational Endpoint — Discrete First-Hit)**: return `hit_index` (0-based index of the FIRST budget with `error <= eps_abs`, or `None` if no budget passes), `first_hit_budget`, `no_hit: bool`, `floor_hit: bool` (`hit_index == 0`), `nonmonotone_after_hit: bool` (whether any larger budget exceeds `eps_abs` after an earlier pass), AND `sustained_hit_budget` (earliest budget where EVERY budget `>= b` satisfies `error <= eps_abs`, for Path B sensitivity).
3. **Path A — Discrete First-Hit Hazard Scaling Model (`DiscreteFirstHitHazardModel`)**:
   - Models conditional hazard $h_j(x) = \sigma(\alpha_j + x^\top \beta)$ at ordered budget step $j$ given no prior hit:
     $$P(J = j \mid x) = h_j(x) \prod_{k < j} (1 - h_k(x)), \qquad P(\text{no hit} \mid x) = \prod_{k} (1 - h_k(x))$$
   - Fit via L2-regularized maximum likelihood (`scipy.optimize.minimize`, L-BFGS-B, deterministic init, ridge penalty `l2_reg > 0` for small-sample stability on `<= 16` expanding L0/L1 observations!).
   - Explicitly handle:
     - **Parsimonious Primary Feature Set**: `["log_n"]` and `["log_n", "log_d_eff"]` / `["log_n", "log_d_eff", "c_sigma"]`;
     - **Full Structural Feature Set**: `["log_n", "log_d_eff", "c_sigma", "missing_rate"]` plus sensitivity covariates `effective_var_support_frac = n_supported ** (-c_sigma)` ($N_{\mathrm{supp}}^{-C_\sigma}$) and `matched_horizon_flag`;
     - **Unknown Held-Out Domains / Parents**: never estimate a held-out domain or parent intercept from its outcomes; integrate/pool unknown group effects cleanly to 0 (population mean) during LOPO / LODO / L0–L1$\to$L2 prediction!
   - Predict full probability distribution over `{0..K-1, no_hit}`, expected `log_budget` conditional on hit, and achievability probability `1 - P(no_hit)`.
4. **Path B — Latent Continuous Censored AFT Sensitivity Model (`CensoredAFTScalingModel`)**:
   - Log-normal accelerated failure time likelihood on `log(b)` handling ALL THREE censoring types cleanly without double-counting achievability:
     - **Left-censored** at `b_1` (floor hit at smallest positive budget): $\log F(\log b_1)$
     - **Interval-censored** between `b_{j-1}` and `b_j` (first pass at `b_j`): $\log\big(F(\log b_j) - F(\log b_{j-1})\big)$
     - **Right-censored** at `b_max` (no hit): $\log\big(1 - F(\log b_{\max})\big)$
   - Fit via regularized L-BFGS-B (`scipy.stats.norm` logcdf/logsf with numerical clipping for exact stability); expose identical `.predict_distribution(X, grid)` and `.score(...)` interface as Path A!
5. **Mandatory Frozen Null Comparators (`fit_null_comparators`)**:
   - Fit strictly inside each outer training fold using the SAME discrete observation grid & proper log-score support:
     - `null_const_frac`: predicts constant fraction $b = c_0 N$ (log-location shifted by $\log N$, slope fixed at $\beta \equiv 1$);
     - `null_const_count`: predicts constant sensor count $b = k_0$ (slope fixed at $\beta \equiv 0$);
     - `null_size_only`: fits $\log N$ alone without $d_{\mathrm{eff}}, C_\sigma, M_{\mathrm{miss}}$.
6. **Out-of-Sample Extrapolation & Thinning-Isolation Evaluator (`evaluate_scaling_protocol`)**:
   - Supports `l0l1_to_l2`, `lopo` (leave-one-parent-network-out), `loprovider` (leave-one-provider-out), and `lodo` (leave-one-domain-out).
   - **Hard L2-Thinning Isolation Guard**: assert that any row tagged `is_l2_derived_thinning=True` is NEVER present in the training partition of an `l0l1_to_l2` split (raise `ValueError("L2-derived thinning leakage detected")` immediately if violated!).
   - Compute: proper parent-macro mean negative log-likelihood (`proper_log_score`, lower is better), achievability Brier score (`achievability_brier`), and common-hit `log_budget_mae` & `log_budget_rmse` evaluated on the EXACT same observed hits across every compared model and null, plus family-level deltas and leave-one-family influence.

### 2. `sensingcompress/v2/exposure_ledger.py` (Resolves `P1-04`)
1. **Frozen Confirmation Eligibility & Historical Exposure Registry (`DEFAULT_EXPOSURE_LEDGER`)**:
   - Machine-readable ledger recording every dataset/window with status in `{"DEV_ONLY", "DEV_EXPOSED", "SEALED_ELIGIBLE", "CONDITIONAL_SEALED", "SEALED_AFTER_OVERLAP_AUDIT", "STRICT_BLIND_SEALED"}`:
     - `feederbw_2024_11_to_2025_03`: `DEV_ONLY`
     - `epa_f3_l2_2022_val`: `DEV_EXPOSED` (prior Round 2 `batch_002` `epa_us_cutoff2021_prospective` `N=1,160` 2022 val overlap!)
     - `epa_f3_2023_2024_locked`: `SEALED_ELIGIBLE`
     - `usgs_huc05_2023_2024_locked`: `SEALED_ELIGIBLE`
     - `lamah_ce_2016_2017_locked`: `CONDITIONAL_SEALED` (`degimpact_prospective_allowed=False`)
     - `noaa_ghcnh_e1`: `STRICT_BLIND_SEALED`
   - Explicit quantity/regime harmonization guards:
     - `validate_panel_harmonization(panel_specs)`: rejects mixing `TAMU` load (`MW`) and voltage (`pu`) inside a single homogeneous scaling ladder unless explicitly tagged `harmonized_quantity_split=True`; rejects pooling synthetic `SimBench` and real operational `FeederBW` into one parent family!
2. **Physical-Gauge Alias Crosswalk & Strictest-Embargo Propagator (`AliasCrosswalk`)**:
   - Accepts station metadata records (`station_id`, `provider`, `lat`, `lon`, `drainage_area_km2`, `reach_id`, `variable`, `unit`, `embargo_status`, `parent_group`, `window_start`, `window_end`).
   - Detects exact ID matches, reach matches, and near-duplicate spatial+area aliases (`haversine_km <= max_km` and relative drainage-area difference `<= max_area_rel_diff` when area present), clusters connected alias components, and **propagates the strictest embargo rank** (`DEV_ONLY` / `DEV_EXPOSED` > `CONDITIONAL_SEALED` > `SEALED_AFTER_OVERLAP_AUDIT` > `SEALED_ELIGIBLE` > `STRICT_BLIND_SEALED`) across the entire alias component!
   - Enforces fold-split separation (`check_transfer_split_leakage(train_records, test_records, allow_nested_within_parent=False)`): fails closed on shared alias component or overlapping evaluation labels in transfer folds, while explicitly allowing documented nested overlap ONLY for within-parent scaling when `allow_nested_within_parent=True` and evaluation labels are disjoint.
3. **Synthetic Future-Row Perturbation Invariance Verifier (`verify_future_row_invariance`)**:
   - Generic test harness taking a cutoff-filtered builder function `build_fn(raw_df, cutoff_ts) -> dict[str, bytes | np.ndarray | dict]` and a raw dataframe/array spanning `[pre_cutoff, post_cutoff]`:
   - Runs `build_fn` on original data AND on data where ALL post-cutoff rows are aggressively perturbed (spikes, NaNs, sign flips, shuffled IDs), hashes every returned training artifact (SHA-256), and asserts **bit-identical SHA-256 match** (raising `AssertionError` if ANY post-cutoff byte leaks into training eligibility, imputation, scaling, graphs, or splits!).

### 3. `tests/test_v2_phase2c_scaling_and_exposure.py`
Write thorough deterministic synthetic unit tests verifying ALL of the following:
- Supported-candidate budget grid (`floor` strict ceiling vs `ceil`, small absolute anchors `0, 5, 10, 20, 40`, duplicate-cap collapse, zero-candidate guard).
- Nonmonotone realized curve handling (first-hit vs sustained-hit vs no-hit, upward step after hit).
- Floor-hit slope artifact check: demonstrate that on synthetic constant-sensor-count data ($b^* = 15$ independent of $N \in [200, 5000]$), a pure `%`-of-$N$ grid starting at `0.05 N` manufactures a spurious positive slope, whereas adding small absolute anchors `(0, 5, 10, 20, 40)` recovers near-zero slope!
- Path A discrete first-hit hazard model AND Path B left/interval/right-censored AFT model: proper probability normalization ($\sum P(J=j) + P(\text{no hit}) = 1$), exact beating of `null_const_frac` and `null_const_count` on synthetic sublinear scaling data, zero-crash on unknown held-out domains/parents in LOPO & LODO, and strict ValueError on L2-derived thinning leakage!
- Exposure ledger: `EPA F3 L2 (2022)` quarantined as `DEV_EXPOSED`, alias crosswalk strictest-embargo propagation across providers, TAMU load-vs-voltage & SimBench-vs-FeederBW separation guards, and `verify_future_row_invariance` passing on a clean cutoff builder while CATCHING an intentionally leaky builder!

## Verification Gate
Run `pytest tests/test_v2_phase2c_scaling_and_exposure.py` and confirm ALL tests pass (`0` failures, `0` skips) and existing `pytest tests/test_v2_*.py -k "not real"` remains 100% green. Summarize created files, test counts, and design verification clearly.

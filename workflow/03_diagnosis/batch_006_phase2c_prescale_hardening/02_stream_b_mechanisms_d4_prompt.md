# Neon Surgical Harness Prompt — Round 6 Stream B: Mechanistic Isolation, Q3 Recency/Block Controls & D4 Alignment (`P1-05`, `P1-06`, `A1/A2`)

**Role**: Implement the Round 6 mechanistic isolation upgrades, Q3 recency/delete-one-block/common-success controls, and D4 alignment + 12-fit signed-head diagnostic under Neon's contract. Reply strictly in **English**.

## File Whitelist (STRICT — Do NOT touch any file outside this list!)
1. `sensingcompress/v2/placement.py`
2. `sensingcompress/v2/phase2c_controls.py`
3. `sensingcompress/v2/transformer_d4.py`
4. NEW: `scripts/v2/run_phase2c_prescale_diagnostics.py`
5. NEW: `tests/test_v2_phase2c_prescale_mechanisms.py`

## Anti-Drift & Backward-Compatibility Rules
- **100% Backward Compatibility**: Do NOT break ANY existing test in `tests/test_v2_*.py` (all 164 existing offline synthetic tests MUST remain green with ZERO regressions!). Keep all existing function signatures, default return keys, and legacy `D4_NAMES` / `D4_ALL_NAMES` bit-identical.
- NEVER modify `representation.py`, `scaling_protocol.py`, `exposure_ledger.py`, or `benchmark_phase2c_d4_and_l2.py` (those belong to Streams A & C!).
- Never touch `batch_001`–`batch_005` or any locked confirmation window.

## Exact Technical Specification

### 1. `sensingcompress/v2/placement.py` (True Standardized CV Arm — `A1`)
- Add an optional keyword parameter `standardized: bool = False` to `_CVFold.losses(self, cov, order, budgets, *, standardized=False)`:
  - When `standardized=False` (default): preserve 100% bit-identical existing behavior (`pred *= self.sd`).
  - When `standardized=True`: skip `pred *= self.sd`, scoring equal-site standardized MSE directly in standardized units (with nonnegativity floor still applied in standardized units `-self.mu / self.sd`).
- Add a clean helper `select_standardized_p2_cv(folds, decoder_params, budgets, candidates=None)` (or optional true-standardized CV score fields `P2_std_true_std_mse` inside `tune_decoupled_covariance` / a new helper function) so `phase2c_controls.py` can evaluate a genuinely standardized `P2_std__true_std_cv` arm alongside the existing joint-CV baseline without breaking any existing test!

### 2. `sensingcompress/v2/phase2c_controls.py` (Resolves `P1-05`, `A1`, `A2`)
1. **Q3 Recency, All-Origin, Delete-One-Block & Common-Success Paired Excess (`P1-05`)**:
   - Add two explicit benchmark policies alongside `pooled_legacy`, `option_a_partial_pool`, `option_b_regime_envelope`:
     - `latest_three_max`: empirical maximum of the latest 3 valid calibration origins (explicitly testing whether `option_b_regime_envelope` beats recency or matches it!).
     - `all_six_max`: empirical maximum across ALL valid calibration origins.
   - Add `delete_one_block_sensitivity(...)`: for each valid calibration origin `i`, drop origin `i`, recompute Option B's regime split & upper envelope holding raw forecasts fixed, and return per-dropped-block `(ff, declarations, fa, achievable)` + `max_delete_one_ff` so single-block fragility is automatically audited!
   - Add **common-success paired excess** metrics (`paired_excess_vs_option_a` and `paired_excess_vs_pooled`): compute `mean(k_B - k_A)` strictly over `(layout, epsilon)` queries where **both** policies succeed (alongside `n_shared_successes`, `newly_served_by_b`, `lost_vs_a`, and `paired_excess_pct_of_capacity`), so unconditional averages never hide Option B's shared-query sensor savings!
2. **2×2 Crossed Directed River Factorial (`A2`)**:
   - Implement `crossed_directed_factorial(...)` decoupling placement operator vs decoder operator at a **fixed** non-zero graph weight (e.g., `weight=0.25`, `fusion="covariance"`, plus `graph_free` `LW` reference and `reversed` control):
     - Cells: `(placement_op, decoder_op)` over `{symmetric, forward_directed, reversed_directed, distance_weighted_directed, graph_free}` (or full 2×2 `{symmetric, forward} × {symmetric, forward}` + `{reversed, distance_weighted}` matched arms + `graph_free` reference), estimating placement contrast at each fixed decoder AND decoder contrast at each fixed placement!
   - Add honest label `distance_weighted_directed` (keeping `travel_time_weighted_directed` as backward-compatible alias/key so old tests never break!).
3. **Variance-Weight Permutation Falsification Test (`A1`)**:
   - Implement `variance_weight_permutation_control(...)`: permute training variance weights $\sigma_i^2$ across supported sites (`n_perms=10`, deterministic seed) while holding the standardized covariance, graph, masks, candidate pool, and $C_\sigma$ **strictly identical**. Compare real `P2_phys` / $R_\alpha$ vs permuted-weight designs on the same physical validation targets to isolate whether $C_\sigma$ alone or variance-to-leverage alignment drives placement gains!
4. **Rewiring Diagnostics & Genuine Physical-Only Bandwidth (`A2`)**:
   - Add `rewiring_diagnostics(W_phys, n_seeds=25)` reporting swap acceptance rate, edge turnover fraction, and weighted strength shift; compute a genuine physical-only training bandwidth `K_phys_only` directly from the 1-layer physical Laplacian (not copied from multilayer `K_std`, while retaining existing `K_phys` key for backward compatibility!).

### 3. `sensingcompress/v2/transformer_d4.py` (Resolves `P1-06`)
1. **New Signed Centered Unit-Sum Spatial Head (`SIGNED_READOUT = "D4_signed_readout"`)**:
   - Keep `D4_NAMES` (5 variants) and `D4_ALL_NAMES` (6 variants) **100% UNCHANGED** so existing tests pass bit-identically!
   - Export `SIGNED_READOUT = "D4_signed_readout"`, `MATCHED_RANDOM_MASK = "D4_matched_random_mask"`, and `D4_EXTENDED_NAMES = D4_ALL_NAMES + (SIGNED_READOUT, MATCHED_RANDOM_MASK)`.
   - For `D4_signed_readout`: given logits `L = len(self.sites) * w + self.bias`, form:
     $$A = \operatorname{softmax}(L) + \lambda \big(w - \bar w_{\mathrm{row}}\big)$$
     with fixed hyperparameter `signed_lambda: float = 0.25` (configurable constructor arg, default `0.25`), preserving **exact unit row sum** ($\sum_j A_{ij} = 1$) while permitting negative weights! Log diagnostics `mean_negative_weight_mass` ($\frac{1}{N}\sum_{i,j}\max(0, -A_{ij})$) and `max_abs_row_sum_error` ($\max_i |\sum_j A_{ij} - 1|$) in fit/score records!
2. **Matched-Support Random Mask Control (`D4_matched_random_mask`) & Sentinel Support Diagnostics**:
   - For `D4_matched_random_mask`: match the **exact per-row allowed-site count** of `D4_topology_constrained` (`k_hops=2`) by drawing a deterministic random subset of retained sites of identical cardinality per target row (preserving empty-support fallback identically), isolating whether hard-mask degradation comes from topology vs support starvation!
   - Record sentinel-specific support diagnostics (`sentinel_constrained_fraction`, `sentinel_mean_allowed_sites`, `sentinel_fallback_count`) whenever `sentinels` are scored in `score_d4_suite`!
   - Support higher `epochs` cleanly (e.g., default `epochs=80` in diagnostic runner so `D4_temporal_only` on LamaH converges before hitting the epoch cap, while keeping `fit_d4_suite` default signature backward-compatible!).

### 4. `scripts/v2/run_phase2c_prescale_diagnostics.py` (Remote Diagnostic Runner for `gpu2`)
Write a clean, self-contained CLI script with two modes (all small JSON outputs, `0` locked-window access):
- `--mode mechanistic`: runs on existing materialized Phase 2C splits (`usgs_huc05_L0_q`, `lamah_ce_L0_q_aspub`, `lamah_ce_L0_q_qc_strict`, `feederbw_4ch_p_mean`, `feederbw_4ch_s_mean`):
  - 2×2 crossed directed river factorial (hydrology panels);
  - 10-permutation variance-weight falsification control;
  - true standardized `P2_std__true_std_cv` arm;
  - Q3 `latest_three_max`, `all_six_max`, `delete_one_block_sensitivity`, and common-success paired excess;
  - genuine `K_phys_only` & rewiring swap/turnover diagnostics.
- `--mode d4-diagnostics`: runs on remote `gpu2`:
  - **12-fit FeederBW signed-head diagnostic** (`feederbw_4ch_p_mean` vs `feederbw_4ch_abs_p_mean` on identical **grouped 28-sentinel** split, budget `20%`, 3 seeds × 2 heads `{D4_full, D4_signed_readout}` = 12 fits, `epochs=80`);
  - **LamaH convergence & matched-random-mask diagnostic** (`lamah_ce_L0_q_aspub`, budget `20%`, 3 seeds × `{D4_full, D4_temporal_only, D4_topology_constrained, D4_matched_random_mask, D4_signed_readout}`, `epochs=80`, logging sentinel support & fallback counts).

### 5. `tests/test_v2_phase2c_prescale_mechanisms.py`
Write deterministic synthetic unit tests covering:
- `_CVFold.losses(..., standardized=True)` vs `standardized=False` (proving scale-invariance under standardized=True).
- Q3 `latest_three_max`, `all_six_max`, `delete_one_block_sensitivity`, and common-success paired excess arithmetic.
- 2×2 crossed directed river factorial (proving placement-side vs decoder-side separation works independently).
- Variance-weight permutation falsification control (proving exact $C_\sigma$ preservation with permuted target weights).
- `D4_signed_readout` (unit row sum `< 1e-5`, non-zero negative weight mass after gradient steps, strict causality / zero sentinel leakage) and `D4_matched_random_mask` (exact per-row allowed-count match to `D4_topology_constrained` + sentinel support diagnostics).
- Verify ALL 164 existing offline tests remain 100% green (`pytest tests/test_v2_*.py -k "not real"`).

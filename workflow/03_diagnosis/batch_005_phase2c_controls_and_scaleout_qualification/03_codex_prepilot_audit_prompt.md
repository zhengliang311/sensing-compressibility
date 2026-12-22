# Tier-L Pre-Pilot Forensic Read-Only Audit — Phase 2C Core Build (`98fa4953`)

You are an independent read-only forensic code auditor (`gpt-6.3-astra @ ultra`, `sandbox: read-only`, fresh session). Reply strictly in **English**.

**Hard Operational Constraints**:
- **READ-ONLY ONLY**: Do NOT modify any files, do NOT access the internet/network, and do NOT invoke SSH, SCP, or `scheduleurm`.
- Audit the complete Phase 2C pre-pilot code delta (`git diff fc1e074f..98fa4953`) across the 7 code/test files:
  - `sensingcompress/v2/phase2c_controls.py`
  - `sensingcompress/v2/transformer_d4.py`
  - `scripts/v2/run_phase2c_l0_controls.py`
  - `scripts/v2/materialize_phase2c_controls.py`
  - `scripts/v2/benchmark_phase2c_d4_and_l2.py`
  - `tests/test_v2_phase2c_controls.py`
  - `tests/test_v2_phase2c_d4_and_materials.py`

---

## Forensic Audit Checklist (Pre-Pilot Gate — Before Any Remote Compute)

1. **Stream 1 <-> Stream 2 Integration & Live-Execution Safety**:
   - Verify `scripts/v2/run_phase2c_l0_controls.py` and `sensingcompress/v2/phase2c_controls.py` cleanly interoperate with ALL outputs of `scripts/v2/materialize_phase2c_controls.py` (`feederbw_4ch_*`, `origin_weather_graphs.json`, `voltage_group_ids`, `lamah_ce_L0_q_aspub` / `lamah_ce_L0_q_qc_strict`, `usgs_huc05_L0_q`) AND with existing Phase 2B splits!
   - Check specifically for runtime crashes, `ValueError` traps (e.g., `max(s for s in weather if s <= start)` on empty sequences, mismatched manifest filenames, missing `val_flags.npz` or `val_qc_mask.npz`, zero-variance columns, disconnected graphs, or excessive runtime on `N=874`!).
   - Check `scripts/v2/benchmark_phase2c_d4_and_l2.py` on real materialized splits (`--splits-root`, `--panel`, `--device cuda`) for device mismatches (CPU/CUDA tensor placement bugs!) and RAM-guard correctness.

2. **Strict Anti-Leakage, Cutoff Isolation & Causality**:
   - `materialize_phase2c_controls.py`:
     - FeederBW 4-channel: strictly `< 2024-11-01T00:00:00` UTC before aggregation; identical 1-min valid mask across all 4 channels; anonymous voltage grouping strictly `< val_start`; origin-specific weather graphs strictly `< train[end]`.
     - LamaH-CE QC/gap audit: strictly `<= 2015-12-31` (never parses post-`2015-12-31` discharge or gap records); `degimpact` strictly tagged retrospective diagnostic only, NEVER used prospectively.
   - `phase2c_controls.py`:
     - Zero validation leakage in `fit_panel`, `alpha_objective_sweep`, `tune_independent_mi_covariance`, `select_objective_specific_covariances`, `calibrate_q3_decision_aware` (both Option A `partial_pool_layout` and Option B `regime_envelope` strictly causal on expanding training prefixes!).
     - Verify `MI_target` / `P2_target_phys` clearly separate target-aware sentinel comparators from general deployment baselines without contaminating Q3 or general placement selection.
   - `transformer_d4.py`:
     - Verify `D4_topology_constrained` applies `-inf` mask BEFORE softmax on non-$k$-hop sensors, falls back to unconstrained ONLY on isolated targets, and remains strictly causal (zero future/target leakage).
     - Verify chronological early stopping (`val_fraction > 0`) uses ONLY the tail of the training window (never validation data!) and preserves 100% backward compatibility when called with legacy defaults.

3. **Mathematical & Algorithmic Correctness**:
   - $R_\alpha(S)$: exact scale invariance of $H_\sigma$ and $R_\alpha$, exact $\alpha=0 \leftrightarrow \text{P2\_std}$ and $\alpha=1 \leftrightarrow \text{P2\_phys}$ correspondence.
   - `rewire_physical_preserving_components`: exact preservation of degree sequence, edge-weight multiset, symmetry, zero diagonal, and connected components.
   - `directed_operator_laplacians`: all 4 operators symmetric PSD; `travel_time_weighted_directed` sensitive to both direction reversal AND edge-weight variation on unit-out-degree chains.
   - Q3 calibration: verify non-monotone explicit budget search, Option A empirical-Bayes shrinkage + upper residual quantile, Option B regime-stratified envelope + escalate-before-abstain, and exact 3-endpoint denominator math.

4. **Offline Synthetic Pytest & Python 3.10 AST Compatibility**:
   - Verify `ast.parse(..., feature_version=(3, 10))` on all 7 files.
   - Run full offline synthetic `pytest` across all `tests/test_v2*.py` (deselecting real-data tests) and confirm `0` failures.

---

## Required Output Format
1. Executive Summary & Verification Counts (AST, pytest, integration check).
2. Detailed Findings strictly classified into **P0 (Bugs / Crashes / Leakage / Math Defects Blocking Pilot)**, **P1 (Moderate / Should Fix Before Full Sweep)**, and **P2 (Minor / Polish)** with exact `file:line` citations.
3. Final Verdict Line (exact string on its own line at the end):
   - `AUDIT_VERDICT: PASS_NO_P0` (if `P0 == 0`), OR
   - `AUDIT_VERDICT: FAIL_HAS_P0` (if `P0 > 0`).

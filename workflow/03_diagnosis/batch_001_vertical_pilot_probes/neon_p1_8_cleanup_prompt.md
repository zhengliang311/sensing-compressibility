# Neon Surgical Cleanup — Fix Cycle 2 (Close P1-8 Constant-Block Dust + P2 Polish)

The Tier-L Re-Audit (`02_codex_reaudit.md`) returned `AUDIT_VERDICT: PASS_NO_P0` (all P0s closed, 40/40 tests pass, 6,088/6,088 rows exact), and flagged **ONE consequential mathematical bug (`P1-8`)** plus **TWO trivial P2 polish items**. Fix ONLY these 3 items cleanly, add a regression test, rerun the pilot, and verify 100% pass.

## Whitelist (Edit ONLY these files)
1. `sensingcompress/v2/representation.py`
2. `scripts/v2/run_vertical_pilot_probes.py`
3. `tests/test_v2_vertical_pilot.py`
4. Outputs under `workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/`

## Exact Fixes
1. **Fix `P1-8` (`sensingcompress/v2/representation.py`, `_unit_columns`)**:
   - Explicitly detect constant columns before/after centering: any column with `np.ptp(x, axis=0) == 0` (exact constant, e.g., carry-forward over an unobserved training block) OR centered norm `<= 1e-12 * np.maximum(1.0, np.max(np.abs(x), axis=0))` MUST be set to exact all-zeros (`0.0`) so floating-point subtraction dust NEVER gets amplified to unit norm or creates spurious correlation/stability edges!
2. **Fix P2-1 (`scripts/v2/run_vertical_pilot_probes.py`, `summary()` intro)**:
   - Narrow `pilot_summary.md` line 3 so it accurately distinguishes Q1–Q2 (dimensionless full-network standardized energy retention) from Q3–Q5 (fixed-sentinel physical-unit service comparisons).
3. **Fix P2-2 (`scripts/v2/run_vertical_pilot_probes.py`, `fault_stress()`)**:
   - For `rate == 0` (`lost == 0`), set `degradation = 0.0` explicitly (eliminating `1e-14` floating-point dust from averaging identical zero-outage MSE values).
4. **Add Regression Test (`tests/test_v2_vertical_pilot.py`)**:
   - Add `test_constant_training_block_produces_zero_stability_edges` testing a non-zero constant carry-forward column (e.g., `c = 37.123456789` repeated across an entire 1/5 block, where `c - mean(c)` has floating-point dust) and asserting ZERO nonzero entries in its correlation/stability adjacency row & column.
5. **Re-run & Verify**:
   - Run `python -m pytest -v tests/test_v2_vertical_pilot.py -p no:cacheprovider` (expect `41/41` passed).
   - Run `python scripts/v2/run_vertical_pilot_probes.py` (expect clean exit 0, `< 240s`, `6,088` finite verified rows matching CSV/JSON/summary).
   - Remove temporary `results/before_cycle_1.zip` ONLY if obsolete — actually keep `before_cycle_1.zip` untouched if you want archival history, or verify all 7 HTML links still resolve cleanly!

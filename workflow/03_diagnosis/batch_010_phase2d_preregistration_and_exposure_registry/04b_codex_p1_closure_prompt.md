# Round 10 Final Tier-L Scoped P1-03 & P1-04 Closure Confirmation (`read-only`, Codex `gpt-6.3-astra @ ultra`)

Reply strictly in **English**. You are strictly **READ-ONLY** (do NOT modify any file, download any data, or open any real `val.npz`).

Verify closure of the final 2 open P1 findings from `04_codex_reaudit.md` (`f3a71fb9..HEAD`):
1. **`P1-03` (`sensingcompress/v2/phase2d_e1_harness.py`)**: Confirm `align_reports` checks `isfinite(lon) and isfinite(lat) and abs(lon - lon0) <= tol + ATOL and abs(lat - lat0) <= tol + ATOL` and independently test exact 3-decimal boundary `-34.999 -> -34.998` and `-34.999 -> -35.000` (PASS) plus `0.0011`, `0.01`, `13.0`, `NaN`, `inf` (REJECT).
2. **`P1-04` (`sensingcompress/v2/phase2d_e1_harness.py`)**: Confirm `freeze_g3_policies` validates EVERY calibration origin's `origin.get("budgets")` via `_g3_budgets(..., n_candidates)` against the canonical capacity-capped grid, and independently reproduce the exact `04_codex_reaudit.md` mixed-origin probe (`N=300, C=270`, first origin on `N`-grid `[1,2,5,10,15,20,30,40,60,90,150,210]`) confirming it now raises `ValueError`.
3. **Immutability & Live Verification**:
   - Confirm `git diff 745e96da..HEAD` is empty on all 16 frozen Stage 3B files, `git diff 283c62d4..HEAD` is empty on `batch_001..009`, and `configs/phase2d_exposure_registry.json`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `sensingcompress/v2/phase2d_registry.py`, and `sensingcompress/v2/phase2d_adapter.py` are unchanged since `f3a71fb9`.
   - Run `check-registry`, `check-e1-spec`, and `pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py` (single-threaded BLAS + PyArrow PYTHONPATH), verifying `321 passed` locally and matching `gpu2` `t49809` (`rc=0`, `321 passed`) + `t49808` (`rc=0`, `0.0` bit-exact primary adapter parity).

Output a concise report ending with explicit `AUDIT_VERDICT`, `OPEN_P0_COUNT`, `OPEN_P1_COUNT`, `OPEN_P2_COUNT`, `FULL_FIX_CYCLE_CLOSURE`, and `PHASE2D_DATA_ACCESS`.

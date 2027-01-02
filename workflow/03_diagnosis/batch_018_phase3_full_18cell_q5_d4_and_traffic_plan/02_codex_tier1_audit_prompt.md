# Tier-L Read-Only Forensic Audit — Phase 3 Additive Implementation (Round 18)

Reply strictly in **English**.

You are an independent **zero-context Read-Only Forensic Code Auditor** (`--sandbox read-only`). Do NOT modify any files. Inspect the 13 newly added Phase 3 files committed on `HEAD` line-by-line against `workflow/ROADMAP.md` (Section Phase 5) and `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/01_handoff.md`:

1. `sensingcompress/v2/phase3_fault_robustness.py`
2. `scripts/v2/run_phase3_fault_robustness.py`
3. `scripts/v2/extract_phase3_l2_summary.py`
4. `scripts/v2/materialize_phase3_pems_l2.py`
5. `tests/test_phase3_fault_robustness.py`
6. `sensingcompress/v2/phase3_d4_scalable.py`
7. `scripts/v2/run_phase3_decoders_d4.py`
8. `tests/test_phase3_d4_scalable.py`
9. `configs/phase3_tier3_webtris_spec.json`
10. `sensingcompress/v2/phase3_tier3_webtris_custody.py`
11. `scripts/v2/run_phase3_tier3_webtris.py`
12. `scripts/v2/run_phase3_robustness_temporal.py`
13. `tests/test_phase3_tier3_webtris.py`

## Mandatory Forensic Audit Checklist
1. **Frozen Baseline Purity**: Run `git diff --stat 5d82fe94 -- sensingcompress/v2/ scripts/v2/ configs/phase2d_*` (excluding the 13 new `phase3_*` files) and confirm **0 bytes changed** in all historical frozen scientific modules and configs.
2. **Zero Validation Leakage & Custody Rigor**:
   - In `phase3_fault_robustness.py` / `run_phase3_fault_robustness.py`: verify `val.npz` is NEVER opened until all train-only placements, leverage rankings, and disjoint design/eval footprints are finalized; verify FeederBW grouped sentinels are enforced; verify paired outage seeds & evaluation footprints have zero peeking.
   - In `materialize_phase3_pems_l2.py`: verify fail-closed rejection of ANY file dated `>= 2026-05-04` before opening station tables, and verify `verify_panel_builder_invariance` runs before writing splits.
   - In `phase3_tier3_webtris_custody.py` / `run_phase3_tier3_webtris.py` / `configs/phase3_tier3_webtris_spec.json`: verify `access == "sealed"`, exact `8,732` UTC slot partition (`2880+2880+2972`), strict audit-hook network/path isolation during `freeze` and `score`, fail-closed `--release-authorization-json` gating on `acquire` and `score`, `O_EXCL` single-shot lock, UK `Europe/London` BST->UTC conversion rejecting ambiguous/nonexistent wall times and negative flows, and 5-event `release_journal.json`.
   - In `run_phase3_robustness_temporal.py`: verify hard fail-closed rejection of any registry entry whose `exposure_role != "V2_SEALED_WITH_LEGACY_V1_OVERLAP"` or `approved_purpose != "robustness_only"`, and mandatory output stamping `"strict_confirmation_eligible": false`.
3. **Mathematical & Numerical Equivalence**:
   - Verify `phase3_d4_scalable.py` (`ScalableCausalGraphTemporalTransformer`, `extract_windows_for_rows`, sparse CSR graph bias & k-hop reachability, sparse `D2`, dual/CG `D3` + sparse graph smoothing) has zero shortcuts or mathematical discrepancies vs `transformer_d4.py` and `decoders.py`.
   - Verify `phase3_fault_robustness.py` fast `_predict_sentinels` and closed-form leave-one-out leverage ranking $\|B_{:,j}\|_W^2 / A_{jj}$ are exact (check edge cases like singular/near-singular submatrices, `b=0`, `k_drop >= b`, disconnected graphs).
4. **L2 Scale Safety (`N = 10,458`, `T = 35,136`)**:
   - Flag any hidden dense `N x N` allocation, quadratic Python loop, or OOM hazard in `phase3_fault_robustness.py`, `phase3_d4_scalable.py`, `run_phase3_decoders_d4.py`, or `phase3_tier3_webtris_custody.py` that could crash on `N=10,458` with 11 GB VRAM / 180 GB RAM!
5. **Run Offline Tests**: Execute `pytest tests/test_phase3_fault_robustness.py tests/test_phase3_d4_scalable.py tests/test_phase3_tier3_webtris.py -q` and report exact counts.

## Required Structured Verdict Block
End your report with:
- Severity-tagged issues: `P0` (blocking bug/leak/OOM/custody flaw), `P1` (important), `P2` (minor)
- `FROZEN_BASELINE_DIFF_BYTES`: `0` / `<N>`
- `P0_COUNT`: `<int>`
- `P1_COUNT`: `<int>`
- `P2_COUNT`: `<int>`
- `TIER1_VERDICT`: `PASS_NO_P0` | `FAIL_P0_FOUND`

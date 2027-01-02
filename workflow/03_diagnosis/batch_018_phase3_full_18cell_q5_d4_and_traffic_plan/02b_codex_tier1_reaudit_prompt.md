# Tier-L Read-Only Forensic Re-Audit — Phase 3 Fix Cycle 1 Verification (Round 18)

Reply strictly in **English**.

You are an independent **zero-context Read-Only Forensic Auditor** (`--sandbox read-only`). Do NOT modify any files.
Inspect the Fix Cycle 1 commits on `HEAD` against the prior Round 18 audit (`workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/02_codex_tier1_audit.md`) and updated `01_handoff.md`.

## Mandatory Closure Verification Checklist
Verify every single prior finding cleanly:
1. **`P0-01`**: Confirm `phase3_fault_robustness.py` reuses frozen training-only adaptive multilayer Laplacian selection + decoupled placement/decoder CV (`decoder_cov`, `placement_cov`, `std_placement_cov`) on both dense and CSR sparse paths, with zero validation reads during fitting.
2. **`P0-02`**: Confirm `disjoint_panel_hazards` enforces disjoint design vs evaluation membership (`overlap_sites == 0` wherever feasible), excludes infinite-distance unreachable nodes (`unreachable == 0`), and selects integer hop radius closest to 10% coverage.
3. **`P0-03`**: Confirm `configs/phase3_tier3_webtris_spec.json` and `phase3_tier3_webtris_custody.py` freeze, verify SHA-256 of, and evaluate all three required decoder families (`D1_graph_reg_lmmse`, `D3_graph`, `D4_signed_readout`), failing closed on any missing or tampered decoder artifact before acquisition or scoring.
4. **`P0-04`**: Confirm strict allowlist filesystem & socket audit hooks during BOTH `freeze` and `score` (denying `val.npz`, `test.npz`, unrelated `train.npz`, and unauthorized eval data), plus POSIX `0o444` file and `0o555` directory sealing after `freeze` and `acquire`.
5. **`P0-05`**: Confirm WebTRIS Stage 1 custodian filters out the 4 pre-00:00Z BST intervals (`2024-03-31T23:00..23:45Z`) in-flight BEFORE writing any `.csv.gz` archive to disk, and passes frozen `phase2d_registry.py` window validation (`2024-04-01T00:00:00Z`..`2024-06-30T23:00:00Z`) cleanly.
6. **`P1-01, P1-03, P1-04, P1-05, P1-07, P1-08, P1-09, P1-10, P2-01, P2-02`**: Confirm each closed cleanly (note: `P1-02` paired per-rate seed formula and `P1-06` `< 1.5 GB` VRAM budget at `N=10,458, b=5,229` were formally adjudicated in `01_handoff.md`).
7. **Frozen Baseline Purity**: Verify `0` bytes changed across all frozen `5d82fe94` scientific modules and Phase 2D configs.
8. **Run Offline Tests**: Execute `pytest tests/test_phase3_fault_robustness.py tests/test_phase3_d4_scalable.py tests/test_phase3_tier3_webtris.py -q` and report exact counts.

## Required Structured Verdict Block
- Remaining severity-tagged issues (`P0`, `P1`, `P2`) if any
- `FROZEN_BASELINE_DIFF_BYTES`: `0` / `<N>`
- `OFFLINE_TESTS_PASSED`: `<int>`
- `P0_COUNT`: `<int>`
- `P1_COUNT`: `<int>`
- `P2_COUNT`: `<int>`
- `TIER1_VERDICT`: `PASS_NO_P0` | `FAIL_P0_FOUND`

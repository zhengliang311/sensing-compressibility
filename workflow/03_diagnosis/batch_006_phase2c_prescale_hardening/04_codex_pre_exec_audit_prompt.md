# Round 6 Pre-Execution Tier-L Read-Only Code Audit (`batch_006_phase2c_prescale_hardening`)

Please perform a strict, adversarial, **read-only** code audit of the merged Round 6 pre-scale-out hardening changes (`git diff 6b938431..HEAD`) in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**Language & Output Rules**:
- Respond strictly in **English**.
- You are running in `read-only` sandbox mode. Do NOT modify any files or launch any real-data experiments.
- Cite exact `file:line` evidence for every finding.
- Conclude with an explicit machine-parseable verdict line: either `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: BLOCK_P0_FOUND`.

---

## Audit Scope (11 Changed/Created Files in `6b938431..HEAD`)

1. **Stream A (`P1-01..P1-04` — Scaling Protocol & Historical Exposure Ledger)**:
   - `sensingcompress/v2/scaling_protocol.py`
   - `sensingcompress/v2/exposure_ledger.py`
   - `tests/test_v2_phase2c_scaling_and_exposure.py`
2. **Stream B (`P1-05`, `P1-06`, `A1/A2` — Standardized CV, Q3 Controls, Directed River Factorial & D4 Diagnostics)**:
   - `sensingcompress/v2/placement.py`
   - `sensingcompress/v2/phase2c_controls.py`
   - `sensingcompress/v2/transformer_d4.py`
   - `scripts/v2/run_phase2c_prescale_diagnostics.py`
   - `tests/test_v2_phase2c_prescale_mechanisms.py`
3. **Stream C (`P1-07` — Sparse 5-Layer CSR Graph Path & L2 Production Qualification)**:
   - `sensingcompress/v2/representation.py`
   - `scripts/v2/benchmark_phase2c_d4_and_l2.py`
   - `tests/test_v2_phase2c_sparse_production.py`

---

## Mandatory Adversarial Checklists

### 1. Mathematical Soundness, Leakage & Statistical Integrity
- **`scaling_protocol.py`**:
  - Verify `canonical_supported_candidate_grid` properly combines small absolute anchors (`0, 5, 10, 20, 40`) with fractional `floor(frac * N_cand)` budgets, enforces `[0, N_cand]`, deduplicates/sorts deterministically, and prevents pure-% floor-hit slope artifacts.
  - Verify first-hit outcome extraction handles left-censoring (`<= b_min`), interval-censoring (`(b_{j-1}, b_j]`), right-censoring (`> b_max`), and nonmonotonic curves conservatively and consistently.
  - Verify Path A discrete hazard and Path B censored AFT models have zero outer-fold target/standardization leakage, numerically stable likelihood/probability normalization, and safe handling of all-censored or degenerate small folds.
  - Verify all 3 outer-fold nulls (`const_frac`, `const_count`, `size_only`) fit strictly on training folds.
  - Verify L2-thinning isolation guard cannot be bypassed silently.
- **`exposure_ledger.py`**:
  - Verify permanent confirmation eligibility ledger matches Round 5 Tier-W rulings (`FeederBW Nov 2024-Mar 2025 = DEV_ONLY`, `EPA F3 2022 = DEV_EXPOSED`, `EPA 2023-2024 = SEALED_ELIGIBLE`, `USGS HUC-05 2023-2024 = SEALED_ELIGIBLE`, `LamaH-CE 2016-2017 = CONDITIONAL_SEALED`, `NOAA GHCNh E1 = STRICT_BLIND_SEALED`).
  - Verify `PhysicalGaugeAliasCrosswalk` propagates `DEV_EXPOSED`/`DEV_ONLY` embargoes across overlapping physical station IDs across scales, and verifies physical variable harmonization guards (e.g. TAMU load vs voltage, SimBench vs FeederBW).
  - Verify `verify_future_row_invariance` genuinely perturbs post-cutoff rows and fails loudly if any cutoff-built artifact changes.

### 2. Mechanistic Controls, Q3 Audit & D4 Alignment
- **`placement.py` & `phase2c_controls.py`**:
  - Verify `_CVFold.losses(..., standardized=True)` computes per-site standardization strictly from training-fold statistics (zero held-out leakage), leaves legacy raw `P2_phys` behavior intact, and wires `P2_std` CV cleanly.
  - Verify Q3 `latest_three_max`, `all_six_max`, `delete_one_block_sensitivity`, and `common_success_paired_excess` have zero off-by-one/indexing errors and match Round 5 probe definitions.
  - Verify the 2×2 crossed directed river factorial (`{sym, fwd} placement × {sym, fwd} decoder` at fixed nonzero graph weight, plus reversed & graph-free controls) genuinely decouples placement from decoder and cannot collapse via CV `LW` weight selection.
  - Verify `distance_weighted_directed`, genuine physical-only `K_phys_only`, rewiring swap/turnover diagnostics, and variance-weight permutation falsification are mathematically honest and deterministic under fixed seeds.
- **`transformer_d4.py` & `run_phase2c_prescale_diagnostics.py`**:
  - Verify `D4_signed_readout` (`A = softmax(L) + lambda * (W - row_mean(W))` or exact implemented form) handles zero-support rows, sentinel masking, and gradients cleanly with zero NaN/Inf.
  - Verify `D4_matched_random_mask` preserves exact per-row accessible sentinel support counts and logs fallback rates accurately.
  - Verify legacy `D4` variant lists (`D4_VARIANTS` / defaults) are strictly preserved so earlier scripts/tests do not silently shift.
  - Verify `run_phase2c_prescale_diagnostics.py` uses one shared retained-site layout across `P` and `|P|` on FeederBW (grouped 28-sentinel protocol), does NOT hardcode local paths that break on remote Linux (`gpu2`), and NEVER touches any locked confirmation windows.

### 3. Sparse 5-Layer Production Path, Memory & Crash Diagnostics
- **`representation.py` & `benchmark_phase2c_d4_and_l2.py`**:
  - Verify `sparse_graph_layers=True` avoids materializing simultaneous dense `N×N` layer adjacencies/Laplacians, matches dense `representation.py` to machine precision across all 5 layers (`physical`, `distance`, `correlation`, `temporal`, `knn` or exact repo layer names), and preserves exact placement/validation parity.
  - Verify adaptive `eigsh` bandwidth expansion (`sparse_basis_and_bandwidth`) escalates cleanly without silently truncating below 95% energy (critical for high-rank systems like EPA `K=921`).
  - **Memory & Remote L2 Readiness Audit**: Stream C noted that synthetic `T=35,136 × N=10,458` exceeded its 12 GiB local allowance while `T=2,000 × N=10,458` peaked at `4.23 GiB`. Inspect `representation.py` and `benchmark_phase2c_d4_and_l2.py` for any avoidable peak-RAM spikes (redundant dense `T×N` or `N×N` copies, float64 duplication during correlation/covariance/fusion, or memory retained across stages) and explicitly report whether any `P0` or `P1` memory hazard exists when running `T=35,136 × N=10,458` on remote servers (`gpu2` 500 GB RAM / HPC 256–512 GB RAM).
  - Verify `stage_progress.json` and `faulthandler` flush atomically on every stage and survive abrupt worker exit.

### 4. Hygiene, Credentials, & Sealed-Window Safety
- Confirm zero hardcoded credentials/tokens/secrets in `6b938431..HEAD`.
- Confirm zero edits to immutable historical artifacts (`workflow/03_diagnosis/batch_001*` through `batch_005*`).
- Confirm all remote scripts are Linux-portable (no Windows-only path assumptions or multiprocessing `spawn` hazards on Linux).

---

## Required Report Format

1. **Executive Summary & Verdict** (`AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: BLOCK_P0_FOUND`)
2. **P0 Blocking Issues** (must be fixed before remote execution; empty list if none)
3. **P1 High-Priority Issues** (should be fixed now or explicitly tracked before L2 scale-out)
4. **P2 Minor / Polish Observations**
5. **Remote L2 Memory & Linux Portability Assessment** (explicit peak-RAM breakdown for `T=35,136 × N=10,458` on `gpu2`/HPC)
6. **Verification Checks Run** (exact read-only commands executed during this audit)

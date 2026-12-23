# Round 6 Pre-Execution Tier-L Re-Audit (`d6c580d3..349c550c`)

Please perform a focused, adversarial, **read-only** re-audit of commit `349c550c` (`git diff d6c580d3..349c550c`) in `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

**Language & Safety Rules**:
- Respond strictly in **English**.
- Running in `read-only` sandbox mode. Do NOT modify files, run real-data experiments, or access remote servers.
- Conclude with an explicit verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: BLOCK_P0_FOUND`, plus an explicit `OPEN_P1_COUNT: <N>` line.

---

## Verification Targets

1. **Verify Closure of All 7 P1 + 2 P2 Findings from `04_codex_pre_exec_audit_report.md`**:
   - `P1-01`: `canonical_budget_grid` wired cleanly into `run_phase2c_prescale_diagnostics.py` alongside legacy comparability curves, without overwriting CV scores, with explicit `budget_convention` tags.
   - `P1-02`: Zero-inclusive first-hit extraction vs positive budget grid cleanly separated (`budget 5 -> positive_hit_index 0`, climatology `budget 0` unambiguous).
   - `P1-03`: Cross-fold alias-component, parent-group, evaluation-label, physical-station-ID, thinning-provenance, and `DEV_ONLY`/`DEV_EXPOSED` embargo checks enforced across all 4 transfer schemes (`lopo`, `loprovider`, `lodomain`, `l0l1_to_l2`).
   - `P1-04`: Discrete Poisson count + repeated-signal dense-vs-sparse parity (`layers` vs `sparse_layers`, `P2_phys`/`P2_std` orders, RMSE) fixed deterministically without regressing continuous signals.
   - `P1-05`: `placement.fit_covariance` natively accepts CSR Laplacians (`fit_representation(..., sparse_graph_layers=True).L`), duplicate `_sparse_fusion` removed from `benchmark_phase2c_d4_and_l2.py`, and `--mode sparse-parity` covers Q3 decision parity.
   - `P1-06`: Q3 envelopes align historical residuals strictly by achieved budget count (zero cross-budget contamination) with explicit missing-origin accounting.
   - `P1-07`: `--require-all-ok` prevents silent `skipped` qualification passes; chunked training preparation (`data_loading.py` / `representation.py` / `phase2a.py`) matches unchunked numerical output while reducing `T=35,136 × N=10,458` peak RAM.
   - `P2-01` & `P2-02`: Extrapolated hazard steps carry forward last fitted intercept with explicit `unseen_hazard_steps` metadata; direct Q3 recency-equivalence counters retained.
2. **Audit New Read-Only Script `scripts/v2/audit_hpc_aliases_and_exposure.py`**:
   - Verify strictly read-only metadata inspection: NEVER computes statistics, errors, or model fits on post-cutoff sealed payloads (`2023-2024` EPA/EEA, etc.); immediately `del obj; gc.collect()` after reading static metadata to avoid memory accumulation across 21 pickles; Linux-portable on HPC `node003`/`node006`; `run_pems_raw_cutoff_invariance` reads only developmental PeMS `2026-04-13..2026-05-04` rows and runs `verify_future_row_invariance` honestly.
   - Check for any subtle bug (e.g., pickle compatibility, malformed sidecar, pandas index/Series types, edge cases when a cache is missing or holds a dict vs DataFrame).
3. **Hygiene**:
   - Confirm `0` credentials/secrets introduced and `0` changes to `batch_001`..`batch_005`.

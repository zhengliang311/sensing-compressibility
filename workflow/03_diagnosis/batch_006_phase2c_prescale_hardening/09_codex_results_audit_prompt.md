# Round 6 Tier-L Read-Only Results & Summary Integrity Audit (`batch_006_phase2c_prescale_hardening`)

Please perform a strict, forensic, **read-only** audit of all Round 6 remote execution results under:
- `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/results/` (`15` JSON artifacts + `results_sha256_manifest.json`), and
- `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/phase2c_prescale_hardening_summary.md`.

**Language & Safety Rules**:
- Respond strictly in **English**.
- Running in `read-only` sandbox mode. Do NOT edit files, run remote jobs, or access locked confirmation windows.
- Conclude with explicit machine-parseable lines:
  - `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: BLOCK_P0_FOUND`
  - `TABLE_DISCREPANCY_COUNT: <N>`

---

## Mandatory Forensic Verification Checklist

1. **Cryptographic & Numerical Integrity**:
   - Recompute SHA-256 of all 15 result JSON files under `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/results/` and verify `15/15` exact matches against `results_sha256_manifest.json` AND verify `hpc_alias_exposure_audit.json` matches `hpc_alias_exposure_audit.receipt.json`.
   - Scan every numeric value across all 15 JSON files and report total finite count and NaN/Inf count (must be `0`).
2. **100% Table-to-JSON Reconciliation**:
   - Independently recompute from the raw JSON files EVERY SINGLE numeric cell, ratio, percentage, count, and claim in `phase2c_prescale_hardening_summary.md` (Sections 1 through 6):
     - Section 2.1 (`production_l2_benchmark.json`: `N=10,458`, `T=35,136`, all 11 stages' wall time, stage-end RSS, cumulative peak RSS, `layer_nnz`, spectral requests/energy, `7,321/7,321` Schur steps, `restart_exact_match=True`, `state_bytes`, `wall_seconds`).
     - Section 2.2 (`sparse_parity_benchmark.json`: `N=200, 600, 1000`, `K_raw/K_std/K_optw`, Laplacian/covariance/retention max diffs, `P2_phys`/`P2_std` order/Jaccard/RMSE diffs, `48/48` per size = `144/144` total Q3 decision parity).
     - Section 3.1–3.3 (`mechanistic_*.json` for all 5 real L0 panels: `joint_cv` vs `true_std_cv`, `P2_std` @ 20%, variance permutation counts & percentage reductions, matched rewiring `K_optw` vs `K_phys_only` + acceptance/turnover, canonical vs legacy rot-0 `P2_phys` anchors, 2×2 crossed directed river factorial across `usgs_huc05_L0_q`, `lamah_ce_L0_q_aspub`, and `lamah_ce_L0_q_qc_strict`, Q3 `recency_equivalence`, `paired_excess_vs_option_a`, and `delete_one_block_sensitivity`).
     - Section 4.1–4.2 (`d4_feederbw.json`, `d4_lamah.json`, `d4_cuda_feederbw_p.json`, `d4_cuda_lamah.json` compared with Round 5 `batch_005.../results/benchmarks/d4_canary_cpu_*.json`: exact means, SDs, percentage deltas, epoch caps, sentinel support/fallback counts, CUDA vs CPU max abs mean RMSE diff, max CUDA peak VRAM, projected GPU-hours).
     - Section 5 (`hpc_alias_exposure_audit.json`: `21/21` panels found, `post_cutoff_values_read=False`, exact EPA prospective intersections `23/67`, `108/152`, `402/460`, exact cross-scale counts, `6` `unreadable_pandas_compat` panels, harmonization guards, PeMS raw invariance `21` files / `807,800` rows / `200` eligible stations).
   - Flag ANY rounding mismatch, misstated sign/denominator, or overclaimed scientific boundary as an explicit P0/P1/P2 finding.
3. **Sealed-Window & Security Hygiene**:
   - Verify zero locked confirmation windows (`NOAA GHCNh E1`, `USGS 2023-2024`, `EPA 2023-2024`, `LamaH 2016-2017` payload) were scored or read.
   - Verify zero credentials/secrets in `batch_006_phase2c_prescale_hardening/` and zero modifications to `batch_001`..`batch_005`.

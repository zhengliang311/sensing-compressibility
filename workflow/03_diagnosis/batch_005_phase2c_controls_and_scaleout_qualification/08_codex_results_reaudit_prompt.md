# Tier-L Read-Only Forensic Re-Audit — Phase 2C `batch_005` Fix Cycle 1

**Instructions**: Fresh independent **read-only** forensic verification (reply strictly in **English**). Do NOT modify any files. Verify closure of EVERY finding raised in `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/07_codex_results_audit.md`.

## Re-Audit Checklist
1. **`P0-01` (Historical Plaintext Credentials Scrubbed Repo-Wide)**:
   - Inspect `imported_history_and_designs/original_designs_and_logs/research_log/2026-04-25_phase2_loaders.md`, `imported_history_and_designs/codex_chats/01_2026-05-14_Nature_SensorCompress.md`, and scan ALL tracked repository files (`git ls-files`) for any remaining plaintext PeMS passwords, EPA AQS API keys, NEON/JWT tokens, private keys, or API key literals. Confirm ZERO remaining plaintext credentials in the working tree (note: git history rewrite is intentionally left to the user; audit the current working tree / next commit cleanly).
2. **`P1-01..P1-07` & `P2-01..P2-08` (Numerical Ledger & Scientific Qualification in `phase2c_l0_controls_summary.md`)**:
   - Re-check `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/phase2c_l0_controls_summary.md` Sections 1–8 against the underlying JSONs under `results/{usgs_det,lamah_qc,feederbw_4ch,benchmarks}/`:
     - Verify `P1-01` (valid training feeder-hours per channel, `109.13%` net contribution of rectification, inferred anonymous voltage groups + combined grouping/rotation/covariance caveat for `+5.20%`).
     - Verify `P1-02` (`6/7` physical `aw`, `4/7` joint physical+std, `0/3` hydrology joint, exact LamaH `std` changes `+8.79%`/`+7.50%`, Jaccard distance vs per-set replacement `64.66%`/`70.18%`/`67.46%`).
     - Verify `P1-03` (`617`-node directed DAG, `609` directed edges, `>= 8` weakly connected components, static directed graph framing).
     - Verify `P1-04` (882 raw flags `12,890`/`4,176` vs 874 retained flags `9,552`/`3,572` vs `9,102` finite training observations removed).
     - Verify `P1-05` (USGS pooled FF `4--7`, Option B excess-sensor counterexamples on LamaH replay/strict and FeederBW `|P|`/`S`, FeederBW `S` adaptive regret up to `0.0239` / fixed up to `0.0521`).
     - Verify `P1-06` (`N=17,000` reported strictly as 3x `BrokenProcessPool`, `failure_category=UNKNOWN` without unverified OOM stage claim; `--max-ram-gb 20` pre-execution workspace check; `3,203.6 MiB` = `3.129 GiB` / `3.359 GB`; `5.7x` cumulative stage high-water RSS).
     - Verify `P1-07` (`D4_spatial_only_no_history` retains token transformation & additive bias; FeederBW softmax range `5.0826--6.5241` incl. topology-constrained; penalties vs BOTH `D1` and `D4_full`; 4-domain totals & CUDA runtimes clearly marked unmeasured).
     - Verify `P2-01..P2-08` (`230/305` explicit `post_cutoff_payload_parsed=False` + `75` inventory-only, `projected_gpu_hours={"180":null,"540":null}`, `+0.0453`, `22.34`, `0.065`, `MI_indep_std` QC-clean `82.6617`/`7.8438`, 6-candidate CV among tuned methods vs untuned heuristics, `36` adaptive vs `12` fixed queries).
   - Confirm `0` remaining numerical table discrepancies across all 846 table entries and `0` regressions on the `30/30` locally verifiable SHA-256 receipts.

## Required Output
- Report exact status (`CLOSED` / `OPEN`) for `P0-01`, `P1-01..P1-07`, and `P2-01..P2-08`.
- End with an explicit verdict line: `AUDIT_VERDICT: PASS_NO_P0` or `AUDIT_VERDICT: FAIL_P0_FOUND`.

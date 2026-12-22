# Tier-L Focused Pre-Pilot Read-Only Re-Audit — Phase 2C Fix Cycle 1 (`98fa4953..a2d6c619`)

You are an independent read-only forensic re-auditor (`gpt-6.3-astra @ ultra`, `sandbox: read-only`, fresh session). Reply strictly in **English**.

**Hard Operational Constraints**:
- **READ-ONLY ONLY**: Do NOT modify any files, do NOT access the internet/network, and do NOT invoke SSH, SCP, or `scheduleurm`.
- Inspect ONLY the Fix Cycle 1 delta (`git diff 98fa4953..a2d6c619 -- sensingcompress/ scripts/ tests/`) against `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/03_codex_prepilot_audit.md`.

---

## Focused Closure Checklist (Verify All 10 Prior Findings)

1. **`P0-01` (Ex-ante calendar stops)**: Verify `_training_plan` and `_origin_stops` never inspect `train.mask` and pass the end-to-end 120-row, 20-site future-mask mutation probe (bit-identical earlier forecasts).
2. **`P0-02` (Causal voltage grouping & strict origin-weather enforcement)**: Verify `materialize_phase2c_controls.py` computes `voltage_groups` strictly `< train[stops[0]]`, records `voltage_grouping_cutoff_utc`, includes `origin_weather_graphs.json` in the manifest, and passes the 20-feeder, 300-hour future-voltage mutation probe; verify `run_phase2c_l0_controls.py` enforces strict origin weather on `feederbw_4ch_*` unless `--allow-fixed-power-weather` is passed and tags `replay_graph_mode`.
3. **`P0-03` (Byte-level LamaH gap cutoff isolation)**: Verify `_gap_summary` never reads/decodes payload bytes of post-2015 records and passes the byte-consumption test.
4. **`P0-04` (Zero-variation / unestimable panels)**: Verify constant-channel panels do not crash `run_phase2c_l0_controls.py` or `benchmark_phase2c_d4_and_l2.py` and produce clean `unestimable_insufficient_supported_variation` outputs with 0 restart drift.
5. **`P1-01..P1-03` & `P2-01..P2-03`**: Verify manifest auto-discovery (`--splits-root` alone), matched QC-clean validation scoring (`val_qc_mask.npz` / `val_flags.npz`), nested Linux cgroup v1/v2 memory accounting, `pytest.approx` tolerance, `target_aware_upper_bound` preservation in summaries, and rejection of `epochs <= 0` / `batch_size <= 0`.
6. **Offline Synthetic Pytest + Python 3.10 AST**: Verify `ast.parse(..., feature_version=(3, 10))` on all 7 files and run offline synthetic `pytest` across `tests/test_v2*.py` (deselecting real-data tests) confirming `0` failures and legacy D4 bit-identity.

---

## Required Output Format
1. Itemized Closure Table (`P0-01..P0-04`, `P1-01..P1-03`, `P2-01..P2-03`) with `CLOSED` / `OPEN` status and `file:line` citations.
2. Verification Counts (AST, pytest, mutation probes).
3. Final Verdict Line (exact string on its own line at the end):
   - `AUDIT_VERDICT: PASS_NO_P0` (if `P0 == 0`), OR
   - `AUDIT_VERDICT: FAIL_HAS_P0` (if `P0 > 0`).

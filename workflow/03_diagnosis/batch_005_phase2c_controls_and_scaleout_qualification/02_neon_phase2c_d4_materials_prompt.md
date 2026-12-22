# Neon Surgical Harness Prompt — Phase 2C Stream 2: FeederBW 4-Channel Rectification + Voltage Grouping + Origin-Specific Weather, LamaH Gap Audit, Full-Window Multi-Seed CUDA D4 & L2 Memory Profiler

You are implementing Phase 2C Stream 2 under Neon's contract (`gpt-6.3-astra @ ultra`, `sandbox: workspace-write`). Reply strictly in **English**.

## Scientific Context (Authorized by Round 4 Tier-W `milestone_passed` & `ROADMAP.md`)
To execute Phase 2C under Tier-W's 5 GO conditions, Stream 2 builds:
1. Full-window multi-seed CUDA-ready `D4` with a genuinely identifiable **topology-constrained spatial attention** variant (`R4-P1-06`),
2. **FeederBW 4-channel rectification sequence** ($\overline P \to |\overline P| \to \overline{|P|} \to \overline S$) on identical 1-min valid timestamps + **anonymous training-only voltage-trace grouping** + **origin-specific training weather graphs** for strict historical replay (`R4-P1-03`, `P1-06`),
3. **LamaH-CE original-gap & `qceq`/`qcol` quality-sensitivity auditor/materializer** (strictly keeping `degimpact` non-prospective diagnostic-only, `R4-P1-02`), and
4. **1-Item CUDA `D4` & Dense L2 (`N=2,000..17,000`) Resource Qualification Benchmark** (`R4-P1-06`, `R4-P1-01`).

---

## Strict File Whitelist (EDIT/CREATE ONLY THESE 4 FILES — ZERO OVERLAP WITH STREAM 1)
1. `sensingcompress/v2/transformer_d4.py` (backward-compatible upgrade)
2. `scripts/v2/materialize_phase2c_controls.py` (NEW)
3. `scripts/v2/benchmark_phase2c_d4_and_l2.py` (NEW)
4. `tests/test_v2_phase2c_d4_and_materials.py` (NEW)

**HARD ANTI-DRIFT BAN**:
- Do NOT touch ANY other file in `sensingcompress/`, `scripts/`, `tests/`, or `workflow/`! (A parallel Codex worker owns `phase2c_controls.py`, `run_phase2c_l0_controls.py`, and `test_v2_phase2c_controls.py` — strict file disjointness is mandatory!)
- Do NOT break ANY existing function signature or behavior in `sensingcompress/v2/transformer_d4.py` (`D4_NAMES`, `SPATIAL_ONLY`, `SEED`, `CausalGraphTemporalTransformer`, `fit_d4`, `score_d4`, `fit_smoke`, `score_smoke` MUST remain 100% backward compatible so all existing tests in `tests/test_v2_*.py` pass unchanged!).
- Do NOT access the network, SSH, SCP, or `scheduleurm`.
- Maintain strict Python 3.10+ compatibility (`ast.parse(..., feature_version=(3, 10))`).

---

## Exact Required Specifications

### 1. `sensingcompress/v2/transformer_d4.py` (Backward-Compatible Upgrade)
- Keep `SPATIAL_ONLY = "D4_spatial_only_no_history"`, `D4_NAMES = ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only", SPATIAL_ONLY)`, and `SEED = 20261222` unchanged!
- Add `TOPOLOGY_CONSTRAINED = "D4_topology_constrained"` and `D4_ALL_NAMES = D4_NAMES + (TOPOLOGY_CONSTRAINED,)` (accept any variant in `D4_ALL_NAMES` in `CausalGraphTemporalTransformer`).
- **Topology-Constrained Spatial Attention (`D4_topology_constrained`, closing `R4-P1-06`)**:
  - In `CausalGraphTemporalTransformer.__init__(self, L, S, variant="D4_full", history=4, width=8, k_hops=2, seed=SEED)`:
    - Note: use `seed` (default `SEED`) for `D4_shuffled_graph` permutation too!
    - When `variant == TOPOLOGY_CONSTRAINED`, compute binary $k$-hop reachability $M_k = ((I + A_{bin})^k > 0)$ from `adjacency = (-L).clamp_min(0)` restricted to retained columns `S`: `mask_s = M_k[:, self.sites]` (bool `[N, |S|]`).
    - For any target node `i` whose row in `mask_s` has ZERO `True` entries (isolated/disconnected node with no retained sensor within `k_hops`), fall back to all-`True` for that row ONLY and record `self.constrained_target_fraction` (fraction of targets with strictly `< |S|` allowed retained neighbors) and `self.mean_allowed_fraction` as plain Python floats!
    - Register buffer `support_mask` (`bool [N, |S|]`).
    - In `decode()`, BEFORE `softmax(-1)`, apply `logits = logits.masked_fill(~self.support_mask, float("-inf"))`! This guarantees zero attention weight on non-neighborhood sensors — mathematically un-absorbable by an unconstrained graph-free model!
- **Full-Window Multi-Seed Training with Chronological Early Stopping (`fit_d4` optional kwargs + `fit_d4_suite` / `score_d4_suite`)**:
  - Extend `fit_d4(y, mask, mu, scale, L, S, variant, epochs=18, *, device="cpu", seed=SEED, max_train_rows=128, batch_size=64, val_fraction=0.0, patience=6, lr=1e-3, weight_decay=0.0, k_hops=2, history=4, width=8)`:
    - Preserve exact legacy behavior when called with default kwargs (`max_train_rows=128, val_fraction=0.0, seed=SEED, weight_decay=0.0`)!
    - When `max_train_rows is None` (full-window mode): use ALL valid trailing rows `idx = torch.arange(h, len(y), device=device)`!
    - When `val_fraction > 0.0`: split `idx` STRICTLY CHRONOLOGICALLY (`split = int(len(idx) * (1.0 - val_fraction))`; `train_idx = idx[:split]`, `es_idx = idx[split:]`, ensuring `len(train_idx) >= 1` and `len(es_idx) >= 1`), run AdamW with `weight_decay`, evaluate early-stopping MSE on `es_idx` (masked to unretained valid cells) each epoch, keep best-validation weights (`best_epoch`, `best_es_loss`), and stop after `patience` epochs without improvement!
    - Use a local seeded `torch.Generator().manual_seed(seed)` for minibatch permutation (`torch.randperm(len(train_idx), generator=gen).to(device)`) and `torch.manual_seed(seed)` for weight init, ensuring matched init & minibatches across all variants for a given `seed`!
    - When `device` starts with `"cuda"` and `torch.cuda.is_available()`, reset and record `cuda_peak_mb = torch.cuda.max_memory_allocated(device) / (1024 ** 2)` (else `0.0`), plus `constrained_target_fraction` and `mean_allowed_fraction` in returned metadata!
    - Pass `history`, `width`, `k_hops`, `seed` cleanly in `state` so `score_d4` reconstructs the exact model architecture automatically without breaking legacy `score_d4` signatures!
  - Add `fit_d4_suite(train, mu, scale, L, order, budgets, *, variants=D4_ALL_NAMES, seeds=(20261222, 20261223, 20261224), epochs=40, batch_size=64, val_fraction=0.15, patience=6, weight_decay=1e-4, k_hops=2, max_train_rows=None, device="cpu", threads=None)` and `score_d4_suite(...)` returning per-seed + seed-aggregated (`mean_rmse`, `std_rmse`, `mean_train_seconds`, `mean_latency_ms`, `max_cuda_peak_mb`) summaries!

### 2. `scripts/v2/materialize_phase2c_controls.py`
Implement three strictly cutoff-enforced Phase 2C control materializers (reusing `materialize_phase2b_canaries.py` / `audit_phase2b_lamah_ce.py` helpers cleanly):

1. **FeederBW 4-Channel Rectification Sequence + Voltage Grouping + Origin-Specific Weather (`--task feederbw-4ch`)**:
   - Strictly enforces exclusive cutoff `< 2024-11-01T00:00:00` UTC (honoring `DEV_ONLY` ruling and honest `locked_length` metadata!).
   - On IDENTICAL valid 1-minute timestamps per feeder (requiring BOTH `active_power_kW` AND `apparent_power_kVA` finite, `S >= 0`, and `>= min_hour_coverage` valid minutes per hour — guaranteeing 100% matched masks across all 4 channels!):
     - `feederbw_4ch_p_mean`: hourly mean $\overline P$ (`nonnegative=False`, `kW`)
     - `feederbw_4ch_abs_p_mean`: $|\overline P|$ (`nonnegative=True`, `kW` — isolates pure hourly sign rectification!)
     - `feederbw_4ch_mean_abs_p`: hourly mean $\overline{|P|}$ (`nonnegative=True`, `kW` — isolates within-hour directional cancellation!)
     - `feederbw_4ch_s_mean`: hourly mean $\overline S$ (`nonnegative=True`, `kVA` — full measured apparent power!)
   - Simultaneously computes strictly train-window diagnostics per feeder (when `reactive_power_kVar` exists): `reactive_intensity = median(|Q| / max(|P|, 1.0))` and `within_hour_cancellation = mean(mean_abs_p - abs_p_mean)`, stored in `meta.npz` metadata for post-hoc stratification!
   - **Anonymous Training-Only Voltage-Trace Grouping (`voltage_one_phase_V`, strictly `< val_start`)**:
     - Computes pairwise correlation & median absolute voltage difference (`MAD`) across valid overlapping training minutes (subsampled deterministically e.g. every 10th or 15th minute over the 15-month training window so 200×200 correlation is fast, `<2s`!).
     - Clusters feeders into anonymous connected components where `n_overlap >= 500`, `corr >= 0.999`, and `mad_v <= 0.15` V; stores `voltage_group_ids` (`"vg_000"`, ...) and cluster summary stats (`n_groups`, `n_multi_feeder_groups`, `max_group_size`) in `meta.npz` metadata (ZERO identity/location recovery!).
   - **Origin-Specific Training Weather Proxy Graphs**:
     - For calibration origin dates (e.g., 4 rolling chronological cutoffs inside `train_start..train_end`), builds `W_phys` strictly from `weather_data.parquet` rows `< origin_stop` and saves `origin_weather_graphs.npz` (or compact JSON edge list) alongside the split manifest so strict historical replay uses ZERO post-origin weather!
   - Writes a separate manifest (`manifest_phase2c_feederbw4ch.json`, NEVER overwriting Phase 2A/2B manifests!).

2. **LamaH-CE Original-Gap & `qceq`/`qcol` Quality Sensitivity Auditor & Materializer (`--task lamah-qc`)**:
   - Audits `2_LamaH-CE_daily.tar.gz` (or extracted dir) strictly up to `2015-12-31` for:
     - Any separate gap / interpolation / appendix files inside the archive (listing exact member paths and inspecting gap summaries strictly `<= 2015-12-31` without reading `> 2015-12-31` discharge values!),
     - Exact per-gauge & global counts of `qceq == 1` (persistent equal values) and `qcol == 1` (potential outliers) in `2011–2014` train and `2015` val.
   - Materializes paired common-cohort panels (`lamah_ce_L0_q_aspub` and `lamah_ce_L0_q_qc_strict`, where `qc_strict` sets `qceq==1` or `qcol==1` cells to `NaN` in training and/or records a `val_qc_mask.npz` for exact common-cell vs QC-masked comparison!).
   - Explicitly tags `degimpact` in `meta.npz` metadata with `degimpact_policy="retrospective_diagnostic_only_never_prospective"`.
   - Writes a separate manifest (`manifest_phase2c_lamah_qc.json`).

3. **USGS HUC-05 L0 Deterministic Re-Materializer (`--task usgs-det`)**:
   - Invokes `materialize_phase2b_canaries.py`'s updated deterministic `P1-01` duplicate resolver into a clean separate Phase 2C splits root (`v2_splits_phase2c_usgs_det`, separate manifest `manifest_phase2c_usgs_det.json`), preserving original Phase 2B splits completely untouched!

### 3. `scripts/v2/benchmark_phase2c_d4_and_l2.py`
- Two self-contained remote qualification subcommands (`--mode d4-canary` and `--mode l2-memory`, or `--mode both`):
  - **`d4-canary`**: Runs a single real materialized panel (e.g. `feederbw_L0_p` or synthetic fallback for offline tests) through `fit_d4_suite` + `score_d4_suite` across all 6 variants (`D4_ALL_NAMES`), 1 budget (`20%`), 3 seeds, full training window (`max_train_rows=None`), on `--device cuda` (or `cpu`), plus matched `D1` and causal `D3` linear baselines on identical retained sites & sentinels! Outputs a tiny JSON report (`d4_canary_benchmark.json`) with exact wall seconds, peak CUDA VRAM MB, peak RSS MB, per-variant mean±std RMSE, and projected GPU-hours for Option A (`180` fits = 1 rotation, `540` fits = 3 rotations)!
  - **`l2-memory`**: Benchmarks memory (peak RSS MB) and wall time on synthetic sparse-graph + dense covariance/Cholesky/Schur-placement/`eigh` vs truncated `eigsh` (`k=512`) across configurable sizes `--sizes 1000,2000,5000,10000,17000` (with `--max-ram-gb` safety guard skipping any size whose theoretical `3 * N^2 * 8` bytes exceeds `--max-ram-gb`, so it NEVER OOMs a machine!). Outputs `l2_memory_benchmark.json` giving exact empirical RAM/time scaling for Phase 2C L2 planning!

### 4. `tests/test_v2_phase2c_d4_and_materials.py`
- Comprehensive offline synthetic unit tests covering:
  - `D4_topology_constrained`: verify (a) strictly zero attention weight on all non-$k$-hop sensors (explicitly inspect softmax weights!), (b) fallback to unconstrained ONLY on isolated nodes with `constrained_target_fraction` reported accurately, (c) strict causality (mutating future timestamps does not change earlier predictions), (d) full-window multi-seed determinism & chronological early stopping (`val_fraction=0.2` produces identical predictions on identical seed and differs across seeds), and (e) 100% backward compatibility of legacy `fit_d4`/`fit_smoke`.
  - `FeederBW` 4-channel materializer: verify all 4 channels ($\overline P, |\overline P|, \overline{|P|}, \overline S$) share 100% identical observation masks, verify $|\overline P| \le \overline{|P|}$ everywhere (strict triangle inequality, with equality when sign is constant and strict gap when sign flips within an hour!), verify locked rows `>= 2024-11-01` are strictly excluded, verify anonymous training-only voltage grouping clusters identical-voltage synthetic feeders into the same group while separating distinct feeders, and verify origin-specific weather graphs do NOT change when post-origin weather is mutated!
  - `LamaH` QC auditor/materializer: verify `qceq==1`/`qcol==1` masking, `degimpact_policy` tag, and strict `2015-12-31` stop.
  - `benchmark_phase2c_d4_and_l2.py`: fast tiny synthetic smoke test (`N=60`, `sizes=50,100`, `--device cpu`) verifying JSON schema, `D1`/`D3`/`D4` all 6 variants run cleanly, and `--max-ram-gb` guard triggers cleanly without allocating huge arrays.
  - Properly use `pytest.importorskip("pyarrow")` ONLY on Parquet-specific tests so non-Parquet tests always run on every interpreter.

---

## Mandatory Offline Verification Before Returning
1. `python -m py_compile sensingcompress/v2/transformer_d4.py scripts/v2/materialize_phase2c_controls.py scripts/v2/benchmark_phase2c_d4_and_l2.py tests/test_v2_phase2c_d4_and_materials.py`
2. Python 3.10 AST check (`ast.parse(..., feature_version=(3, 10))`) on all 4 files.
3. Run `pytest tests/test_v2_phase2c_d4_and_materials.py tests/test_v2_phase2b_polish.py tests/test_v2_phase2a_canaries.py -q` (confirming ZERO regressions on existing `transformer_d4` tests!).
4. Confirm `git status` shows ONLY your 4 whitelisted files modified/created!

Return a concise English implementation & verification summary.

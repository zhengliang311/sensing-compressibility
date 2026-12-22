# Tier-W Delta Handoff — Round 2 Hardening Complete & Phase 2 Release Review (`batch_002_mechanism_and_engineering_hardening`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`, clean pushed commit in repo context header; thread reused from Round 1 `sensing-compressibility-code-gpt`)
- **Language Directive**: Please write your entire review strictly in **English**.
- **Key Files to Inspect in Repo**:
  - `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/05_plan_fidelity_and_integrity_audit.md`
  - `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results/round2_summary.md`
  - `workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/02_codex_reaudit.md`
  - `workflow/ROADMAP.md` (updated Section 1 verbatim anchors + Phases 2–3)
  - `sensingcompress/v2/{data_loading,representation,placement,decoders,prior_forecast,transformer_d4}.py`
  - `scripts/v2/{materialize_dev_splits,run_round2_hardening}.py`

---

## 1. Executive Delta Since Round 1 (`targeted_round2_recommended`)

We accepted and implemented **100% of your Round 1 P0, P1, and P2 recommendations**, passed independent Tier-L Read-Only Codex forensic audit + Fix Cycle 1 + independent Tier-L Re-Audit (**`AUDIT_VERDICT: PASS_NO_P0`**, `P0 = 0`, `P1 = 0`), while keeping Round 1 (`batch_001`) immutable, locked final test windows untouched, and NOAA GHCNh E1 strictly sealed.

| Verification Check | Result |
| :--- |---:|
| Unit tests (`test_v2_vertical_pilot.py` + `test_v2_round2_hardening.py`) | **83/83 passed** (41 R1 + 42 R2) |
| Split SHA-256 manifest (`6` panels × `3` NPZ files) | **18/18 matched** |
| Stage A → B → C sealed receipt & tamper rejection | **168/168 matched**, Stage B+C restart **0** field diffs |
| CSV–JSON reconciliation | **28/28 CSVs, 6,581 rows, 101,695 fields, 0 discrepancies, 0 NaN/Inf** |
| End-to-end local CPU runtime / L1 (`N=2,291, b=1,604`) peak RSS | **380.99 s** / **933.04 MiB** |
| `D2` disconnected components (static + dynamic anchor loss) | **Closed** (max diff `5.88e-10`) |
| `D4` strict causality & mutation invariance (all 4 matched-capacity variants) | **Verified** (`0.0` change under future/target mutations) |

---

## 2. Decisive Round 2 Findings (Answering Every Open Question from Round 1)

### A. PeMS Observed-Only (`obs100`) & Training-Derived Input-Support Guardrail (`P0-2` Closed + Major Operational Discovery)
- In strictly observed PeMS (`pct_observed == 100` & `samples > 0`), valid cell coverage is `36.31%` (train) / `48.03%` (val); `0/673` sites reach 80% training coverage and `326/673` have zero training variation (`323` never observed in training).
- Six previously silent stations (e.g., station `401469`) came online in validation with fallback `scale=1.0`, exploding unguarded linear RMSE to `38.74 / 78.24 / 183.38` across 3 rotations!
- Enforcing our frozen training-only input-support guardrail (`n_train_obs >= 2` and `std_train > 1e-12`, capping requests above eligible capacity to `effective_b = 309–312` while keeping full original sentinel targets) slashed RMSE on all 3 rotations to **`19.08 / 19.87 / 22.23`** (even outperforming post-hoc suppression-only `21.47 / 21.14 / 24.79` via clean refitting!).

### B. 3-Rotation Disjoint Stratified Sentinels & Prospective Cutoff-Only EPA Parity (`P0-1` & `P1-2`)
- **Single-seed MI fluke resolved**: Across **3 disjoint stratified sentinel rotations** (width-weighted trapezoidal RMSE over common retention grid):
  - **`P2_phys` beats `MI` on 5/5 panels in physical RMSE** (`M25: 31.40 vs 31.90`, `TAMU: 0.326 vs 0.430`, `EPA: 4.035 vs 4.081`, `PeMS_pub: 28.32 vs 29.13`, `PeMS_obs100: 23.09 vs 23.72`).
  - **`P2_std` beats BOTH `P2_phys` and `MI` on 5/5 panels in standardized RMSE** (5-panel mean **`0.2383`** vs `MI 0.2458` vs `P2_phys 0.2624`).
  - Known-target `P2_target` / `MI_target` further reduce RMSE on **5/5** panels once PeMS input-support gating is active.
- **Prospective Cutoff-Only EPA (`epa_us_cutoff2021_prospective`, $N=1,160$ sites selected strictly on 2018–2021 observations with >=20% coverage + static coordinate 8-NN Gaussian graph, zero 2022–2024 peeking)**:
  - Exact placement hierarchy preserved: **`P2_std (3.858) < P2_phys (3.922) < MI (3.951) < legacy_qr (4.055) < random (4.065)`**.
  - Honest null: adaptive representation retention slightly trailed equal weights on this noisier 1,160-site cohort (`0.9179 vs 0.9215`), though both beat physical-only (`0.8948`), rewired null (`0.8121`), and random (`0.7935`).
- **EPA $4\times 4$ Crossed Covariance & `_corr()` Ablation**:
  - Separating placement covariance from decoder covariance **won 2022**: **`LW placement + Cov(0.40) decoder = 3.540`** (lowest of all 24 pairings; beats symmetric `LW+LW 3.621`, `Cov+Cov 3.597`, `Prec+Prec 3.637`, `MI 3.709`, `random 3.726`).
  - **`_corr()` unit-diagonal renormalization after precision fusion HURT 17/18 fixed-layout comparisons!**
  - Round 1's `0.44504%` retained SSE at EPA `b=483` was **100% explained** (`1.23e-11` exact match) by clipping 1,040 negative PM2.5 measurements; `preserve_measured=True` eliminated it cleanly.

### C. Q3 Mismatched-Risk, Historical Replay & Operational Decision Risk (`P1-1`)
Across 60 prospective threshold calls (5 panels × 3 layouts × 4 dimensionless thresholds $\{0.15, 0.25, 0.35, 0.50\}\times\mathrm{RMS}_{\mathrm{train}}$):

| Calibrated Predictor | Violations / Declarations | Mean Excess Sensors | Correct Abstentions / Unattainable | Missed Feasible | Mean Layout Regret |
| :--- |---:|---:|---:|---:|---:|
| `oof_historical_d1_replay` | **2/36 (5.6%)** | 37.50 | 12/13 | 12 | 1.0195 |
| `mismatched_graph_under_lw` | **4/42 (9.5%)** | **33.66** | 12/13 | **6** | 1.0127 |
| `mask_averaged_mismatched_risk` | 4/42 (9.5%) | 36.55 | 12/13 | 6 | 1.0127 |
| `lw_posterior` | 4/39 (10.3%) | 36.54 | 12/13 | 9 | **1.0117** |
| `graph_posterior` | 8/39 (20.5%) | 0.00 | 12/13 | 9 | 1.0127 |
| `scale_baseline` | 6/42 (14.3%) | 39.28 | 12/13 | 6 | 1.0158 |

- **Takeaway**: `mismatched_graph_under_lw` dominates both `graph_posterior` (halves violations from `8/39` to `4/42`, cuts missed feasible from `9` to `6`) and `lw_posterior` (same `4` violations with 3 fewer missed feasible calls and lower excess sensors `33.66 vs 36.54`), while `oof_historical_d1_replay` provides the safest conservative floor (`2/36` violations) at the cost of higher abstention (`12` missed feasible, including 3 attainable layout decisions at EPA 0.50).

### D. M25 Exogenous Block-Dropout (`P5_block_a_opt`), `D3` Disentanglement, & Causal `D4` Smoke Prototype (`P1-3 & P1-4`)
- **`P5_block_a_opt` (6 training vs 6 disjoint held-out centers)**: Slightly beat `P2_phys` on normal (`53.305 vs 53.425`), 8 km mean (`55.053 vs 55.167`), 8 km worst-center (`59.966 vs 60.346`), and 15 km worst-center (`62.506 vs 62.677`), while tying on 15 km mean (`58.948 vs 58.912`, where 15 km disks have substantial physical overlap `598/685`). We will frame geographic resilience honestly as modest tail stabilization rather than dramatic mean dominance.
- **`D3` Disentanglement (on BOTH `P2_phys` & `legacy_qr`)**: Instantaneous ridge (`D3_inst_ridge`) beat `D1` on M25 (`52.40 vs 53.42` on `P2`) and PeMS `P2` (`27.26 vs 27.77`), while `D1` led on TAMU (`0.289 vs 0.454`) and EPA (`3.637 vs 3.814`). Adding linear lags alone (`D3_lag_only`) NEVER achieved lowest error on any of the 8 panel×layout pairs!
- **Strictly Causal `D4` CPU Smoke Prototype on M25 (`P2_phys`, matched 54.6k–270.7k params, 128 train steps × 18 epochs, `14.8 s` total)**:
  - Sparse **`b=74`**: `D4_full = 60.11` beats `D4_graph_free = 73.90` (-18.7%) and `D4_shuffled_graph = 74.56` (-19.4%), showing strong graph inductive bias in the sparse regime (still above linear `D1 = 55.22` at 128 train steps).
  - Mid **`b=147`**: `D4_full = 53.75` vs `graph_free = 56.21`, `shuffled = 56.42`, `D1 = 52.36`.
  - Dense **`b=368`**: `D4_full = 49.09` beats BOTH linear `D1 (53.32)` and `D3 (52.78)` by **-7.9%** (`graph_free` & `shuffled` = `49.35`, `temporal_only = 77.25`)!

---

## 3. Focused Phase 2 Release Questions for ChatGPT `6.3 Astra Pro (max)`

Please give a decisive, concise *Nature*-referee release ruling on 4 specific questions:

1. **Phase 2 Release Ruling (`milestone_passed` vs `fix_required`)**: With all Round 1 prospective P0s resolved, Tier-L Re-Audit at `PASS_NO_P0`, `83/83` pytest, `168/168` sealed receipts, and L1 peak RSS at `933 MiB`, are we cleared to enter **Phase 2 (`scheduleurm` L1 qualification canary on real `PeMS L1` + real operational EU DSO `UKPN/NGED` + real US/EU Hydrology `USGS` / `LamaH-CE` + `node007` GPU `D4` full-training validation)** while keeping locked final tests and NOAA GHCNh E1 strictly sealed?
2. **Default Phase 2 Pipeline Specification**: Based on Round 2's clean evidence, should we freeze the Phase 2 default operational protocol as:
   - **Placement**: `P2_phys` (for physical-unit service) + `P2_std` (for standardized service) + `MI` + `legacy_qr` + `random` (with `P5_block_a_opt` on geographic-hazard systems, and dropping `_corr()` normalization on precision fusion since it degraded 17/18 contrasts!)?
   - **Decoupled Covariance**: Allow inner CV to select **placement covariance** (`LW` vs graph-fused) separately from **decoder covariance** (removing `_corr()` on precision fusion and retaining `Cov(0.50)` in the grid)?
   - **Q3 Pre-Deployment Forecasting**: Use **`mismatched_graph_under_lw`** (primary calibrated curve + decision risk) paired with **`oof_historical_d1_replay`** (conservative safety envelope) and `lw_posterior` / `scale_baseline` comparators?
   - **Input-Support Guardrail**: Mandate `supported_inputs(min_obs=2, std_tol=1e-12)` + graceful `effective_b` capacity capping universally across every Phase 2 & Phase 3 system?
3. **GPU `D4` Scope on `node007`**: Given the sparse-graph (`b=74`: `-19%` vs graph-free/shuffled) to dense-nonlinear (`b=368`: `49.09 vs D1 53.32`) crossover even at 128 training steps, is full-training GPU `D4` worth running on a curated multi-domain subset (e.g., M25 L0, PeMS L0, EPA, UKPN real grid, LamaH-CE hydrology — 3 seeds, matched capacity ablations) rather than all 24 scales blindly?
4. **First Phase 2 Canary Order**: Confirm our safest Phase 2 execution sequence: **(Step 2A)** Real PeMS L1 + cutoff-only M25 L0 resource & data canary on `scheduleurm` → **(Step 2B)** Acquire & qualify **UKPN/NGED real operational power grid** + **USGS (L0–L2) & LamaH-CE/EStreams EU hydrology** with strict cutoff-only eligibility & preserved directed topology → **(Step 2C)** Full US+EU 8-family scale-out + GPU `D4` curated suite → **(Step 2D)** Pre-register Level 2 & Level 1 SHA freeze BEFORE acquiring NOAA GHCNh E1.

Please end with an explicit verdict tag (`milestone_passed` / `targeted_round3_recommended` / `fix_required`) and any remaining `P0`/`P1`/`P2` items.

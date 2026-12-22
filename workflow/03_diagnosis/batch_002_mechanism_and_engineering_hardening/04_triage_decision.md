# Neon PI Triage Decision — Round 2 (`batch_002_mechanism_and_engineering_hardening`)

- **Reviewed Artifact**: `03_web_diagnosis.md` (ChatGPT Web `6.3 Astra Pro` max, thread reused `sensing-compressibility-code-gpt`, `235.0s`, independently reconciled `28/28` CSVs / `6,581` rows / `101,695` fields / `720/720` threshold decisions / `360/360` layout choices / `66/66` standalone tests).
- **Tier-1 Verdict (Codex Read-Only Re-Audit)**: `PASS_NO_P0` (`P0 = 0`, `P1 = 0`, `83/83` pytest).
- **Tier-2 Verdict (ChatGPT Web `6.3 Astra Pro` max)**: **`milestone_passed`** — **GO for Phase 2 qualification (Step 2A → 2B → 2C → 2D)**; maintain hold on unrestricted scale-out, locked final test splits, and NOAA GHCNh E1 until canaries pass.
- **Neon PI Ruling**: **FULL ALIGNMENT (`aligned`) — ACCEPT `milestone_passed` and advance to Phase 2A (`batch_003_phase2a_real_canaries_and_decoupled_cv`).**

---

## 1. Accepted Phase 2 Modifications (All Embedded into Phase 2A Pipeline)

| ID | Astra Pro Finding / Guidance | PI Disposition | Phase 2A Implementation Action |
| :--- | :--- | :--- | :--- |
| **P1-1** | `legacy_qr` singularity when candidate exclusion removes a basis mode's support. | **ACCEPT** | Add numerical rank detection & deterministic fallback in `placement._legacy_qr()` + regression unit test before sparse-network runs. |
| **P1-2** | Forecast receipts do not yet bind complete `manifest.json`, code config hash, or independently hashed Stage B scores. | **ACCEPT** | Extend `sealed_forecast_receipt.json` schema in Phase 2A to include split manifest SHA-256, frozen config JSON hash, and Stage B score hash. |
| **P1-3** | Unsupported sites contribute 99.69% of observed-only PeMS standardized validation energy. | **ACCEPT** | Add a training-supported representation energy sensitivity column (`R2_supported_only`) alongside full-target physical metrics. |
| **P1-4 / Q2** | Separate placement vs decoder covariance selection (`LW`, `Cov(0.50)`, unnormalized raw precision + `_corr()` ablation); report BOTH equal-weight rotation mean AND pooled observed-cell sensitivity; separate point curve forecasting (raw mismatched risk: `0.0397` NRMSE) from risk-sensitive budget selection (calibrated: `4/42` violations). | **ACCEPT** | Implement decoupled chronological inner-CV placement/decoder selection in `sensingcompress/v2/placement.py`, retain raw & calibrated mismatched-risk + replay comparators, and report both rotation-mean and pooled-cell views. |
| **Q3 (`D4`)** | Approved curated GPU `D4` suite (`M25`, `PeMS`, `EPA`, `UKPN`, `LamaH-CE`, 3 seeds, sparse/mid/dense); add a **no-history spatial-attention control** to isolate temporal vs spatial nonlinear gain (`b=368`: `D4` beat strongest linear by `5.05%`, `graph_free` by `0.52%`). | **ACCEPT** | Add `D4_spatial_only_no_history` ablation in `transformer_d4.py` before launching the curated GPU `D4` suite on `node007` (Step 2C). |
| **P2** | EPA observation-date vintage wording ("observations dated 2018–2021"), multi-random layouts, disjoint non-overlapping geographic footprints. | **ACCEPT** | Apply cleanly across all Phase 2A–2C runners and reports. |

---

## 2. Confirmed Staged Phase 2 Execution Sequence
- **Step 2A (Next — Immediate)**: Real **PeMS L1 (`N=2,291`)** + **cutoff-only M25 L0** qualification canary (with P1-1..P1-4 upgrades built in), measuring end-to-end runtime, peak RSS, missing-pattern load, and restart parity.
- **Step 2B**: Acquire & qualify **UKPN** and **NGED** real operational distribution grids (kept separate first!) + **USGS NWIS/NHDPlus** (US L0–L2) & **LamaH-CE / Hub'Eau / EStreams** (EU L0–L2) real river networks with strict observation-date cutoff eligibility, signed measurement support, and preserved directed routing.
- **Step 2C**: Scale across the 8 region–domain families + curated 5-network GPU `D4` suite (3 seeds) via `scheduleurm` (subject to active cluster node availability).
- **Step 2D**: SHA-freeze Level 2 numerical predictions & Level 1 procedures BEFORE acquiring NOAA GHCNh E1 (East Asia or Australia) and unsealing locked final tests ONCE.

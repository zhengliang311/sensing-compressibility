# Neon PI Triage Decision — Round 1 (`batch_001_vertical_pilot_probes`)

- **Reviewed Artifacts**: `03_gpt_pro_review.md` (21 KB), `web_attachments/Sensing_R1_Referee_Review.md` (53 KB), `web_attachments/Sensing_R1_checks.py` (12.6 KB, independently executed locally: `EXIT=0`, all 6,088 rows / 116,136 fields / 288 curves / 396 Pareto groups / synthetic probes verified).
- **Tier-1 Verdict (Codex Read-Only Re-Audit)**: `PASS_NO_P0` (after Cycle 1 + Cycle 2 P1-8 closure; `41/41` pytest pass).
- **Tier-2 Verdict (ChatGPT Web `6.3 Astra Pro` max, 13m 28s thinking)**: **`targeted_round2_recommended`** — accept Round 1 as development baseline; authorize ONE bounded local Round 2; hold immediate 24-configuration Phase 2 HPC launch; keep locked final tests and NOAA E1 strictly sealed.
- **Neon PI Ruling**: **FULL ALIGNMENT (`aligned`) — ACCEPT `targeted_round2_recommended` and launch Round 2 (`batch_002_mechanism_and_engineering_hardening`) immediately.**

---

## 1. Editorial & Scientific Elevation (Adopted Into `workflow/ROADMAP.md`)

Astra Pro sharpened our *Nature Communications* north star into an even stronger falsifiable thesis:
> **Determine prospectively when an infrastructure network's historical sensing compressibility translates into reliable sensor-budget reduction at a declared service standard — and when it fails (including principled abstention)** — cleanly separating four quantities that Round 1 proved can diverge: **(1) signal compressibility**, **(2) sensor observability**, **(3) reconstruction accuracy**, and **(4) prospective decision risk**.

Every negative or mixed result (e.g., graph fusion helping point reconstruction while underperforming LW on naive unadjusted curve slope, or single-hub resilience failing under spatial clusters) is a publishable mechanism boundary rather than an artifact to tune away.

---

## 2. Itemized Triage Table

| ID | Astra Pro Finding | PI Disposition | Concrete Round 2 Action (`batch_002_mechanism_and_engineering_hardening`) |
| :--- | :--- | :--- | :--- |
| **P0-1** | Legacy panels (M25, TAMU, EPA) inherit full-period eligibility; PeMS has 49.57%/32.91% `pct_observed=0` provider estimates. | **ACCEPT** | Keep legacy 4 panels labeled as historical dev cohorts; implement **cutoff-only eligibility** builder + **PeMS observed-only sensitivity cohort (`pct_observed == 100` vs `as-published`)** and EPA monitor/negative-value audit in Round 2. |
| **P0-2** | Hard-coded `nonnegative=True` & `W.maximum(W.T)` breaks signed variables & directed hydrology; `D2` crashes (`LinAlgError`) on unanchored disconnected components; measured retained cells get clipped (`EPA P2 b=483` 0.445% retained SSE). | **ACCEPT (Code Bug Verified!)** | Fix all 4 in `sensingcompress/v2/`: per-variable `nonnegative` contract, store `W_phys_directed` alongside `W_phys_sym`, persist stable `site_ids`, fix `D2` to solve anchored components & fall back to training mean on unanchored components (plus dynamic anchor-loss regression test), and preserve exact measured values at retained live sensors when `preserve_measured=True`. |
| **P0-3** | Service estimand, budget weighting (width-weighted vs equal-point flips EPA P2-vs-MI & M25 geographic P2-vs-P4), stage separation (fitting vs sealed forecast export vs scoring), and E1 gates under-specified. | **ACCEPT** | Freeze **width-weighted trapezoidal area over fixed common retention grid** as primary curve summary alongside equal-point diagnostic; separate `fit -> sealed_forecast_artifact (SHA-256) -> score` into restartable stages; sharpen E1 gates & scaling definitions in `ROADMAP.md`. |
| **P1-1** | Q3 conflates reconstruction covariance with predictive risk; uptime inflation equals optimal fixed linear map on zero-filled rescaled inputs $x_j=m_j z_j/u_j$ (upper-bounding mask-aware `D1`). | **ACCEPT (Core Theory!)** | Implement exact **mismatched-risk** identity $R_M(B_A)=\mathrm{tr}(Q(I-B_A H)M(I-B_A H)^\top)$ & **5-way Q3 comparison** (current graph, current LW, mismatched graph-gain-under-LW, mask-averaged mismatched risk, and **out-of-fold historical D1 replay with clipping**) across expanding chronological training origins; add operational decision scores (**false feasibility rate, excess sensors, abstention, layout regret**). |
| **P1-2** | EPA Cycle-1 regression (`3.839 -> 4.009`) was NOT an inner/outer contradiction — `Cov(0.50)` beat `Prec(0.40)` on BOTH inner (`25.19 vs 26.25`) and outer (`3.839 vs 4.009`) but had been dropped from the Cycle-1 grid! Also `P2_phys` vs `MI` optimize different targets. | **ACCEPT (Crucial Discovery!)** | Run the **$4\times 4$ crossed placement-cov × decoder-cov ablation** (`LW`, `Prec(0.40)`, `Cov(0.40)`, `Cov(0.50)`) on EPA (calendar-aligned chronological origins 2020 & 2021) + add **`P2_phys` vs `P2_std` vs `P2_target` vs `MI`** across **3 disjoint stratified sentinel rotations** (by persistent `site_id`). |
| **P1-3** | M25 geographic outage used 1 center & placement-dependent radius; `P4(0.05)` actually wins 7/11 geographic budgets and flips ahead under width-weighting (`65.68 vs 65.88`). | **ACCEPT** | Implement Astra Pro's exact greedy **expected block-dropout Schur placement (`P5_block_a_opt`)** using **exogenous physical footprints $F_\omega$** (independent of placement!) trained on training centers and evaluated on **disjoint held-out geographic centers & radii** on M25. |
| **P1-4** | Add PCA frontier & rewired graph nulls to Q1–Q2; disentangle `D3` (instantaneous ridge vs lag-only vs lag+graph) on BOTH legacy and `P2` placements; build small strictly causal `D4` smoke prototype (`D4` vs graph-free vs shuffled-graph vs temporal-only). | **ACCEPT** | Include PCA & degree-preserving rewired nulls in Q1–Q2; add `D3` ablation on `P2` + legacy layouts; build minimal strictly causal, mutation-invariance-tested **`D4` (`CausalGraphTemporalTransformer`) local smoke prototype** on M25 before any `node007` GPU launch. |
| **P2-1/2** | Dense `D3` memory blowup (`8.5 GB` for one prefix at $N=10k, b=7k$; `17.2 GB` for 6 prefixes); need L1 resource qualification & restartable stage checkpointing. | **ACCEPT** | Truncate greedy orders to `max(budgets)` (avoiding full $O(N^3)$ tails), add memory-bounded / dual-or-low-rank `D3` option for large $b$, and run a realistic **L1 resource qualification** (`N≈2,291` PeMS L1 or `N=2,000` synthetic profile recording peak RSS & runtime) before Phase 2 `scheduleurm` dispatch. |
| **Roadmap E1/Scaling** | Pin **NOAA GHCNh** (ISD successor) in **East Asia or Australia** (drop Canada — North America); separate **density scaling** (fixed extent) vs **extent scaling** (fixed density); require L0–L1→L2 & leave-family-out tests; commit Level 2 numerical predictions before inspecting E1 signals. | **ACCEPT** | Updated directly in `workflow/ROADMAP.md` today. |

---

## 3. Scope Guardrail for Round 2
- **100% local execution** (no `scheduleurm` HPC jobs yet, no E1 download yet, **zero access to locked final test windows**).
- Target runtime: keep core Round 2 verification suite fast (`< 5–8 minutes` total CPU) with clean modular scripts and full regression tests (`pytest`), followed by **Tier-L Read-Only Codex Forensic Audit** and **Tier-W ChatGPT Web `6.3 Astra Pro` Release Review** before unlocking Phase 2 HPC scale-out.

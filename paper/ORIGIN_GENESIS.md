# Origin Genesis & First-Principles Intellectual Arc (`paper/ORIGIN_GENESIS.md`)

> **Purpose**: Preserve the living scientific soul of this research—how an ambitious cross-infrastructure hypothesis collided with real operational data, exposed four fundamental mathematical confusions in existing sensor-network theory, and matured into a sharper, falsifiable science of when historical sensing compressibility transfers to future budgets and decisions and when it breaks down.
> **Boundary**: Guiding conceptual sparks are kept explicitly separate from ledger-verified empirical claims (`paper/PAPER_PLAN.md`).

---

## 1. The Founding Intuition (`local_doc`: April 2026 Proposal)
- **Source**: `imported_history_and_designs/original_designs_and_logs/感知可压缩性研究立项书.md` ("From Over-Sensing to Smart-Sensing: Universal Sensing Compressibility of Large-Scale Infrastructure Networks", April 2026).
- **The Spark**: Modern physical infrastructure—highways, power grids, river networks, air-quality arrays—operates millions of sensors at escalating capital, energy, and maintenance cost. Rather than treating sensor placement as a narrow domain-specific engineering optimization, ask a foundational cross-system question: *Is the sensing layer of large-scale physical infrastructure intrinsically compressible, and can network structure tell operators in advance how many sensors are actually required?*
- **What Survived vs. What Real Data Falsified**:
  - *Survived*: The cross-continent, multi-domain, multi-scale vision (traffic, air quality, power grids, directed river networks, and an independent third-continent meteorological benchmark) and the ambition to connect spectral representation, optimal sensor design, spatio-temporal reconstruction, and operational decision-making in one coherent framework.
  - *Falsified and Upgraded*: The early hypothesis of a universal "85–95% redundancy law ($k^\ast \sim N^{0.6}$)" collapsed under leakage-free auditing. That failure turned out to be far more scientifically interesting than an easy universal fit: it revealed **why** compressibility is *not* an intrinsic universal constant of a network, and **how** naive spectral metrics create false confidence.

---

## 2. Four Co-Created First-Principles Sparks (Human × AI Evolution, May 2026 – Jan 2027)

### Spark 1 — The Spectral Illusion & Metric-Induced Divergence (`local_doc` + `antigravity_chat`: Dec 2026 Audit)
- **Origin**: `docs/sensing_compressibility_research_plan_20261213.md` & `scientific_audit_and_redesign_report.md` (Dec 2026).
- **Insight**: Two widespread methodological shortcuts silently inflate or distort sensor-network compressibility:
  1. *Supra-Laplacian layer-division floor (Proposition 1)*: Stacking $L$ strongly coupled graph layers and normalizing spectral bandwidth by $NL$ forces $\rho_\omega \ge 1 - 1/L$ even on pure white noise (e.g., $0.80$ for $L=5$ when physical bandwidth is $98.8\%$).
  2. *Unstandardized heteroskedastic bandwidth distortion & unweighted full-$K$ QR hijacking*: Measuring graph smoothness without per-node standardization treats correlated nodes with different physical magnitudes (e.g., 50 MW vs. 0.5 MW buses, or mainstem vs. headwater river gauges) as high-frequency noise—inflating bandwidth by up to $120\times$ (`K_op = 951` vs. `erank = 7.9` on Texas load)—while unweighted pivoted QR on the resulting high-rank subspace selects eccentric peripheral sensors instead of informative hubs.
- **Constructive Resolution**: Working in standardized physical-node space with train-only adaptive layer weighting, paired with service-aligned Bayesian A-optimal placement (`P2_phys` for physical-unit error, `P2_std` for equal-site standardized error) and graph-precision-regularized LMMSE (`D1`), eliminates both pathologies and exposes the true domain structure across all 20 development panels.

### Spark 2 — Decoupling Four Conflated Quantities (`local_doc` + `chatgpt_web`: Dec 2026 – Jan 2027)
- **Origin**: `sensing_compressibility_research_plan_20261213.md` §2 & `workflow/ROADMAP.md` §1.
- **Insight**: Real infrastructure forces a clean mathematical separation of four quantities often treated interchangeably:
  1. **Signal compressibility** (effective rank $d_{\mathrm{eff}}$ and variance concentration $c_\sigma$);
  2. **Graph-aligned spatial observability** (subspace retention on physical or directed networks vs. degree- and component-matched rewired nulls);
  3. **Reconstruction accuracy** (linear graph-regularized vs. causal nonlinear spatio-temporal decoding across physical vs. equal-site standardized service objectives);
  4. **Prospective decision risk** (predicting attainable monitoring density and controlling false-feasibility rates over repeated short-horizon operating blocks under realistic availability and regime shift).
- **Why Reviewers Care**: Any single benchmark that tests only in-sample reconstruction conflates all four. Only by freezing representations, placements, density forecasters, and operational decision rules *before* evaluating held-out scales, an unseen third continent, and future hydrological years can we observe exactly where the chain holds and where it breaks.

### Spark 3 — Achievability vs. Conditional Budget & Heavy-Tailed Service Asymmetry (`chatgpt_web` Rounds 8–17)
- **Origin**: Stage 3C L2 scaling readout (Round 9), Blind Australia Tier 1C (Round 14), and Frozen Hydrology Tier 2B (Round 17).
- **Insight**:
  - Proper scoring of discrete-time first-hit sensor budgets decomposes joint log loss cleanly into **achievability (event) loss** plus **hit-weighted conditional budget loss**. Across large-scale development networks (Stage 3C, up to $N = 10{,}458$), structural descriptors (`log_n`, `log_d_eff`, `c_sigma`, `missing_rate`) cut proper log loss by 60.6% (`0.7630` vs. `1.9344` for constant fraction; `12/12` slices won).
  - Yet out-of-domain (Australia meteorology) and over long temporal gaps (French Hub'Eau, 8 intervening years), the two components diverge sharply: spatial structure still orders physical difficulty (`6/6` deseasonalized directional contrasts passed in Australia; `4/4` one-year-lead river panels met individual criteria including continental CONUS across `18/18` basin deletions), while **right-censoring and rare high-confidence event errors** dominate failure (e.g., 6 French standardized targets at $\varepsilon = 0.50$ account for `92.45%` of French net log-loss excess; Australian sea-level pressure reaches $\varepsilon = 0.25$ at `10–15` stations vs. frozen lower bounds of `62–219`).
  - Equally revealing, heavy-tailed variance concentration in river networks ($c_\sigma \in [0.49, 0.65]$, top 5% SD gauges carrying `89.3–95.9%` of baseline physical SSE) creates a fundamental **metric-dependent reversal**: on continental CONUS (`N = 7,780`), Chung directed downstream priors beat **all six** controls on same-day physical NRMSE (`0.2744`, gains `2.11%–90.09%`, `993–1,000/1,000` bootstrap draws), yet worsen equal-site standardized error (`386.63` vs. `305.45` for common mode across `18/18` basin deletions).

### Spark 4 — Pooled Averages Mask Repeated Operational Failure (`chatgpt_web` Rounds 14 & 17)
- **Origin**: G3 repeated 30-day block evaluations on blind Australia (36 blocks) and frozen Hydrology (24 complete blocks).
- **Insight**: Whole-window pooled errors make sensor retirement appear safe (`0–2.78%` false feasibility over pooled 3-year Australia shift; `0/87` on Stage 3C development validation). Under repeated 30-day operating windows, however, frozen covariance-mismatch risk envelopes break down dramatically—breaching the `5%` risk ceiling in Australia by January 2023 (before late-2024 availability fell from `95.1–99.0%` to `13.6%`) and incurring `29.90%–57.14%` false-feasible rates for Option B across the four US and French hydrology panels, while stricter envelopes (`all_six_max`) reveal a stark risk–coverage wall (`14.58%` false feasibility at the price of `80.72%` false abstention on Hub'Eau).

---

## 3. Unified Manuscript Thesis (Soul × Truth)
We do NOT frame this paper as either a hype claim ("retire 90% of all sensors universally") or a timid apology ("our tests failed"). We launch a sharp, deeply constructive *Nature Communications* thesis:
> **Prospective sensor-network compressibility is governable—and fail-safe—only when spectral dimensionality, service-weighted placement, directed topology, and short-horizon operational risk are decoupled.** Across 28 infrastructure and environmental panels spanning three continents and five physical domains (up to 10,458 nodes), standardized network structure accurately predicts required sensor budgets across scales and short temporal horizons and improves physical-unit placement and continental river reconstruction, yet systematically fails to guarantee two-parent transfer across long gaps, equal-site standardized accuracy under heavy-tailed heterogeneity, or calibrated short-horizon operational reliability—demonstrating why real-world sensor reduction requires metric-specific design and principled abstention.

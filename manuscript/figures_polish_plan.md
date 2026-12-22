# Main Figures — NCOMMS Polish Plan

NCOMMS allows ~6 main figures + Extended Data + Supplementary. Below is the
consolidation plan from our 20+ existing figures into 6 main figures, each
multi-panel and self-contained per the NCOMMS style.

**Sizing**: NCOMMS columns are 88 mm (single) and 180 mm (double). Most main
figures should be double-column. Font: Arial 7-8pt for axis labels, 9-10pt
for panel titles.

**Panel labels**: lowercase letters `a`, `b`, `c`, `d` in upper-left corner,
bold, 10pt sans-serif. No periods after the letter.

**Color palette** (color-blind safe, consistent across all main figures):
- System families (used uniformly throughout):
  - EPA CA          `#fdae61`  (light orange)
  - EPA US 2024     `#f46d43`  (medium orange)
  - EPA US 18-24    `#a50026`  (dark red)
  - PeMS US-101 L0  `#74add1`  (light blue)
  - PeMS D4 L1      `#4575b4`  (medium blue)
  - PeMS D4-D7 L2   `#313695`  (dark blue)
  - TAMU load       `#abd9e9`  (very light blue)
  - TAMU V 2k       `#5b78c2`  (purple-blue)
  - TAMU V 10k      `#1a3a8c`  (deep navy)
- Algorithms:
  - Plan B (gsp_qr_pivot):  `#D55E00` (vermillion)
  - Plan C (mi_greedy):     `#0072B2` (blue)
  - Random baseline:        `#7f7f7f` (grey)
  - Transferred rule:       `#009E73` (green)

---

## Figure 1 — Conceptual framework and universality across nine systems

**Source figures to merge**:
- `figures/figure1_universality.pdf` panels (a) and (c)
- `figures/figure3_geographic.pdf` (geographic maps for 3 systems)

**Target layout** (double-column, 180 × 120 mm):

```
┌──────────────────────────────┬──────────────────────────────┐
│  a  Multilayer framework      │  b  Stage 1 compressibility  │
│     schematic                 │     ρ vs ε  (9 systems)      │
│     ┌────────────────┐         │     log-x, all systems       │
│     │ L1 topology    │         │     dashed=single, solid=multi│
│     │ L2 Pearson     │         │                              │
│     │ L3 MI          │         │                              │
│     │ L4 Granger     │         │                              │
│     │ L5 temporal    │         │                              │
│     └────────────────┘         │                              │
├──────────────────────────────┼──────────────────────────────┤
│  c  Scaling law                │  d  Multilayer gain Δρ vs N  │
│     k* vs N log-log            │     at ε=0.05, 9 systems     │
│     α = 0.79 fit + 95% CI      │     scattered + trend        │
│     reference: N^0.6, N        │     systems labeled          │
└──────────────────────────────┴──────────────────────────────┘
```

**Caption (NCOMMS style)**: "Multilayer graph framework and universal compressibility. **a**, Schematic of the multilayer super-Laplacian: five layers (topology $L_1$, Pearson correlation $L_2$, mutual information $L_3$, Granger causality $L_4$, temporal slices $L_5$) are coupled via inter-layer weight $\omega$ and decomposed via spectral analysis. **b**, Compressibility $\rho$ as a function of energy-loss tolerance $\varepsilon$ for the nine validated systems. Solid lines denote multilayer Theorem 1' values; dashed lines denote the best single-layer baseline. **c**, Essential sensor count $k^\ast(\varepsilon=0.05)$ versus network size $N$, log-log scale, with linear fit yielding $\alpha = 0.79 \pm 0.07$ ($95\%$ CI from bootstrap). Reference dashed lines indicate $N^{0.6}$ (single-layer prediction) and $N^{1.0}$ (no compression). **d**, Multilayer increment $\Delta\rho = \rho_{\text{multi}} - \rho_{\text{single best}}$ at $\varepsilon = 0.05$ versus network size $N$, demonstrating super-linear gain at scale."

**Action items**:
1. Add a new schematic panel (a) — needs to be designed; recommend Inkscape/Illustrator
2. Improve (b) to include legend inset showing N for each system
3. Re-fit (c) with bootstrap 95% CI; add reference lines for $N^{0.6}$ and $N^{1.0}$
4. (d): improve to show data + log-linear trend overlay

---

## Figure 2 — Stage 1 theoretical mechanism

**Source figures to merge**:
- `figures/figure2_theory_empirical.pdf` panels (a, b, c)

**Target layout** (double-column, 180 × 100 mm):

```
┌──────────────────┬──────────────────┬──────────────────┐
│ a  Cumulative    │ b  Effective    │ c  Multilayer    │
│    spectral      │    bandwidth    │    vs single     │
│    energy vs r/N │    r*(ε) per ε  │    gain (bars)   │
│    9 systems     │    9 systems    │    9 systems     │
│                  │                  │    +57pp, +88pp  │
│                  │                  │    annotations   │
└──────────────────┴──────────────────┴──────────────────┘
```

**Caption**: "Multilayer compressibility mechanism. **a**, Cumulative spectral energy of each system's signal projected onto the smallest eigenvectors of its multilayer super-Laplacian. Horizontal dashed lines mark $1-\varepsilon$ thresholds; the smallest $r/N$ at which each line is crossed gives $r^\ast/N$. **b**, Effective bandwidth $r^\ast(\varepsilon)$ at the four tested $\varepsilon$ thresholds, log-log axes, per system. The slope of each curve reflects the system's spectral concentration. **c**, Multilayer compressibility $\rho_{\text{multi}}$ versus best single-layer $\rho_{\text{single}}$ at $\varepsilon=0.05$ across nine systems; lift above the diagonal demonstrates the multilayer increment."

---

## Figure 3 — Selection algorithm performance and stability

**Source figures to merge**:
- `figures/stage2_stability/stability_per_system.pdf` (per-system R² curves with random bands)
- `figures/stage2_stability/stability_gap_vs_spread.pdf` (smart vs random gap)
- `figures/figure3_geographic.pdf` (geographic maps for selected sensors)

**Target layout** (double-column, 180 × 180 mm = 4 panels):

```
┌──────────────────────────────┬──────────────────────────────┐
│  a  R²(k/N) curves            │  b  Smart vs random gap     │
│     mi_greedy / gsp / random   │     9 systems × 2 ε         │
│     ±2σ random band             │     bar chart               │
│     6 representative systems   │     at k/N=0.05 and 0.20    │
├──────────────────────────────┼──────────────────────────────┤
│  c  Geographic visualization   │  d  Three weak-case          │
│     TAMU N=10k WECC map        │     attribution table       │
│     mi_greedy top-20% colored  │     EPA CA (k<r*),          │
│     PeMS L2 California map     │     EPA 18-24 (sub-bound),  │
│                                │     TAMU V 2k (32pp gap)    │
└──────────────────────────────┴──────────────────────────────┘
```

**Caption**: "Sensor selection: performance, stability and three weak cases. **a**, Reconstruction quality $R^2_{\text{unsel}}$ versus retained sensor fraction $k/N$ for six representative systems, comparing mi_greedy (Plan C), gsp_qr_pivot (Plan B) and a 30-seed random baseline (shaded $\pm 2\sigma$ band). **b**, Smart-vs-random gap (mean) at $\varepsilon=0.05$ and $\varepsilon=0.20$, with $2\sigma$ thresholds shown for statistical significance. **c**, Geographic distribution of mi_greedy-selected key sensors at $k/N = 0.20$ for two representative systems (TAMU voltage at WECC scale and PeMS L2 across four California districts). **d**, Attribution table for the three systems with $R^2_{\text{unsel}}(\varepsilon=0.20) < 0.80$, identifying the underlying mechanism (predicted by Chen 2015, Krause 2008 or basis mismatch)."

---

## Figure 4 — Robustness to sensor failure

**Source figures to merge**:
- `figures/stage2_robustness/figure_R1_curves.pdf` (9-panel R²(p))
- `figures/stage2_robustness/figure_R3_adversarial.pdf` (4-mode bar chart)
- `figures/stage2_robustness/figure_R6_decomposition.pdf` (Fig R6 with Stage-1 split)

**Target layout** (double-column, 180 × 160 mm):

```
┌──────────────────────────────────────────────────────────────┐
│ a  R²(p) curves per system, 9 panels in 3×3 grid            │
│    fail rate 0-50% on x-axis                                │
│    R²_unsel on y-axis                                       │
│    3 algorithms + 30-seed random ±σ band                    │
├──────────────────────────────┬──────────────────────────────┤
│  b  4-mode failure           │  c  Stage-1-aware α          │
│     comparison @ p=0.20       │     decomposition           │
│     (random / adv / spatial) │     yellow = α_ceiling,     │
│     9 systems bar chart       │     red = BLUE pathology,   │
│                                │     blue = BLUE > Stage 1   │
└──────────────────────────────┴──────────────────────────────┘
```

**Caption**: "Robustness across four failure modes. **a**, Reconstruction $R^2_{\text{unsel}}$ versus random sensor-failure rate $p$ for each of nine systems (mi_greedy selection, 30-seed average with $\pm 2\sigma$ shaded band). **b**, Reconstruction quality at 20% sensor failure across four modes: random, leverage-score adversarial, spatial-cluster outage and the baseline (no failure). **c**, Decomposition of the empirical fragility slope $\alpha_{\text{actual}}$ in $R^2(p) \approx R^2(0)(1-\alpha p)$ into a Stage-1 budget-threshold component $\alpha_{\text{ceiling}}$ (yellow) and a residual $\alpha_{\text{residual}}$ (red if positive, indicating BLUE pathology beyond Stage 1 prediction; blue if negative). Only TAMU voltage at $N=10\,000$ exhibits substantial BLUE pathology ($\alpha_{\text{residual}} = +0.59$); seven of nine systems have $|\alpha_{\text{residual}}| \leq 0.10$."

---

## Figure 5 — Cross-city and cross-grid transferability

**Source figures to merge**:
- `figures/cross_city/figure_X1_stage1_rho.pdf`
- `figures/cross_city/figure_X2_stage2_curves.pdf`
- `figures/cross_city/figure_X4_transfer.pdf`
- `figures/cross_city/figure_X5_coldstart_transfer.pdf`
- `figures/cross_city/figure_X6_jaccard_heatmap.pdf`
- `figures/cross_city/tamu_cross_grid_summary.csv` (visualize)

**Target layout** (double-column, 180 × 220 mm = 6 panels in 3×2):

```
┌─────────────────────┬─────────────────────┬─────────────────────┐
│ a  4-district ρ     │ b  R²(k/N) curves   │ c  Transfer 4-fold  │
│    bar chart        │    overlay          │    LOO bar chart    │
│    universality     │    consistency      │    +0.5 to 1.1%     │
│                     │                     │    degradation      │
├─────────────────────┼─────────────────────┼─────────────────────┤
│ d  Cold-start 19-   │ e  Cross-grid TAMU  │ f  Jaccard heatmap  │
│    feat comparison   │    Texas → WECC     │    4 methods × 4    │
│    +1% extra loss   │    +1.21% deg       │    districts        │
└─────────────────────┴─────────────────────┴─────────────────────┘
```

**Caption**: "Cross-city and cross-grid transferability. **a**, Stage 1 multilayer compressibility $\rho$ at $\varepsilon = \{0.05, 0.10, 0.20, 0.50\}$ for the four PeMS districts (D4 Bay Area, D5 Central Coast, D6 Central Valley, D7 Los Angeles), revealing universality of compressibility across structurally distinct districts. **b**, Stage 2 $R^2_{\text{unsel}}$ versus $k/N$ for mi_greedy across the same four districts, showing curve-shape consistency. **c**, Leave-one-district-out cross-validation: a 23-feature logistic-regression rule trained on three districts and applied to the held-out district yields $R^2$ within 0.53–1.09 percentage points of native mi_greedy. The proposal's pre-registered transfer-degradation threshold of <40% (legacy MST-T criterion) is exceeded by approximately 40-fold. **d**, A cold-start variant excluding traffic-statistical features (19 features only) achieves a further 0.66–1.12 pp degradation while requiring no flow-data observation, supporting fresh-city deployment. **e**, Cross-grid transfer (TAMU ACTIVSg2000 Texas → ACTIVSg10k WECC) achieves degradation of +1.21% (full features) and +1.01% (cold-start), demonstrating that transferability extends across infrastructure types. **f**, Pairwise Jaccard overlap of selected-sensor subsets among four methods (mi_greedy, gsp_qr_pivot, transferred rule, cold-start rule) at $k/N = 0.20$ on each district. Mean overlap is 0.16 across all method pairs; even principled algorithms (Plan B vs Plan C) share only 10.9% of selections, despite achieving statistically indistinguishable $R^2$. This empirical observation establishes the existence of *multiple equivalent sparse representations* as a universal phenomenon."

---

## Figure 6 — Economic and environmental impact

**Source figures to merge**:
- `figures/figure4_economics.pdf` (4 panels)

**Target layout** (double-column, 180 × 120 mm):

Already a clean 4-panel figure — keep current layout.

**Caption**: "Economic and environmental impact estimates. **a**, Estimated annual operations and maintenance savings (USD millions per year), at US and global scales, broken down by sensor class. **b**, One-time capital expenditure avoidance across deferred sensor deployments. **c**, Avoided annual CO$_2$-equivalent emissions (kt/yr), at US and global scales. **d**, Comparison of our central global estimate (3-system, $\varepsilon = 0.20$ conservative) with a 5-system, $\varepsilon = 0.50$ scenario used in our pre-registered project plan."

**Action item**: re-run with current data (M21 numbers); ensure no $\varepsilon$ rounding.

---

## Extended Data / Supplementary Figures

Suggested supplementary content:

**ED Fig 1**: Per-system 5-layer cache diagnostics (sparsity, eigenvalue spectra).

**ED Fig 2**: Per-system 'passport' summary (1 page per system, current figures_per_system.py outputs).

**ED Fig 3**: Negative results — strict bandlimited reconstruction R² (Chen 2015 verbatim) across 9 systems, showing systematic failure modes.

**ED Fig 4**: Negative results — Tikhonov smoothness-regularized reconstruction on TAMU V 10k across 54 (L, λ) hyperparameter combinations.

**ED Fig 5**: Plan A-Lite Gumbel-Softmax preliminary results across 9 systems, showing anti-optimization on TAMU V 10k.

**ED Fig 6**: Per-system data preprocessing details (completeness filtering, log1p transformation, mean centering).

**Supplementary Note 1**: Theorem 1' formal statement and proof sketch.

**Supplementary Note 2**: Negative results inventory (strict bandlimited, Tikhonov, Plan A-Lite) and their implications for the MST-T technical paper.

**Supplementary Tables**:

- S1: Per-sensor unit costs and deployment counts used in Figure 6.
- S2: Hyperparameter sensitivity sweep summary.
- S3: 8-SOTA-method comparison (placeholder for future addition).

---

## Implementation order

1. **Phase 1 (Week 1)**: Generate Figure 6 (impact) at NCOMMS quality — easiest, all data ready.
2. **Phase 2 (Week 2)**: Compose Figure 4 (robustness) from 4-mode test, Figure 5 (transfer) from cross-city. Both have ready data.
3. **Phase 3 (Week 3)**: Compose Figure 1 (universality) and Figure 2 (theory). May need new schematic for panel 1a in Inkscape.
4. **Phase 4 (Week 4)**: Compose Figure 3 (algorithms) from stability + geographic + attribution table.
5. **Phase 5 (Week 5)**: SI figures + 8-SOTA addition (if time permits).

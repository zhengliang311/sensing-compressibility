# Target-Venue Distribution Profile (`paper/DISTRIBUTION_PROFILE.md`)

Synthesized from the **2 Expert + 7 Offline Data** anchor corpus (`paper/anchors/ANCHOR_MANIFEST.md`) for ***Nature Communications*** (`tier_s`, LaTeX `sn-jnl.cls` with `sn-nature.bst`).

---

## 1. Canonical *Nature Communications* Article Backbone

| Section | Typical Length / Cadence | Structural & Stylistic Norms (from Expert & Offline Anchors) |
| :--- | :--- | :--- |
| **Title** | $\le 15$ words, active & declarative | Crisp scientific statement without colons/acronyms/hype words ("Universal", "Novel", "Framework for..."). |
| **Abstract** | **~145–155 words** (strict *Nature Communications* limit $\le 150$ words target) | Unstructured single paragraph; zero citations, zero equations, zero undefined acronyms; Farquhar 5-part arc ending with **2–3 memorable anchor numbers** AND explicit mention of all three negative confirmatory verdicts alongside the positive structural findings. |
| **Introduction** | **~650–850 words** (no subheadings!) | 4–5 tight paragraphs: (1) Real-world stakes of large-scale infrastructure sensing; (2) Why existing observability/GSP/sensor-placement paradigms conflate spectral dimension, reconstruction accuracy, and prospective operational risk; (3) Core four-quantity decoupling framework + prospective multi-continent protocol; (4) Concise preview of headline findings (both positive structure/scale/physical wins and honest confirmatory limits). |
| **Results** | **~2,800–3,400 words**, 5–6 thematic declarative subheadings | Each subsection maps cleanly to one main Figure or Table; human-readable WHY prose (consolidating exact 4-decimal numbers, denominators, and CIs into concise tables & Supplementary Tables rather than wall-to-wall inline parentheticals). Explicit progression: (1) Representation & placement disentanglement across 4 domains; (2) Linear vs. nonlinear causal decoding boundary; (3) Multi-scale density forecasting across L2 infrastructure (`N <= 10,458`); (4) Blind third-continent meteorological transfer (Australia); (5) Prospectively frozen temporal-holdout hydrology: density transfer, directed river topology, and operational reliability collapse. |
| **Discussion** | **~750–950 words** (no subheadings or 2–3 short themes) | Synthesize physical & statistical mechanisms behind the observed decoupling; contrast with GSP/BOED/conformal risk-control literature; articulate actionable implications for infrastructure operators (metric-aligned design + principled abstention); state study boundaries cleanly (historical holdouts vs. live interventions, acquisition deviation, unreported meteorological strata, heavy-tailed variance sensitivity as open hypothesis). |
| **Methods** | **~2,000–2,800 words** (placed after Discussion per *Nature Communications* format) | Complete self-contained mathematical formulations (Proposition 1 proof sketch + full SI proof, standardized multilayer Laplacian & adaptive weighting, Bayesian A-optimal `P2_phys`/`P2_std` & `MI`, graph-regularized `D1` / causal ridge `D3` / signed-readout attention `D4`, discrete-time survival scaling `Path A`, Chung directed Laplacian & R1 component-preserving rewiring, covariance-mismatched risk envelope `Q3`, block-bootstrap & spatial-deletion inference, and **verbatim mandatory hydrology custody disclosure** from `Round17_TierW_Ruling.md` §1). |
| **Display Items** | **5 Main Figures + 1–2 Compact Main Tables** | Fig. 1 conceptual/framework overview (deterministic vector); Figs. 2–5 data-driven multi-panel figures generated 100% from relative JSON ledgers; Table 1 master confirmatory/transfer scorecard. |
| **Supplementary Information** | Standalone `paper/supplement.tex` | Full Proposition 1 proof, full 28-panel dataset inventory, Stage 3C/Australia/Hydrology granular tables, post-hoc French diagnostic & CONUS HUC-2 deletion breakdown, **verbatim supplementary custody provenance wording + task table + cumulative request counts + provider cutoffs** required by `Round17_TierW_Ruling.md` §1, and extended ablation plots. |

---

## 2. Common-Support Gap Checklist (Anchors vs. Our Verified Ledgers)

| Common Anchor Element | Status in Our Verified Ledgers | Treatment in Manuscript |
| :--- | :--- | :--- |
| Intuitive Fig. 1 overview connecting framework & multi-domain scope | **Will generate (Channel B deterministic vector)** | Build clean multi-plane overview figure showing the 4 decoupled quantities, 3-continent 5-domain study design, and frozen evaluation cascade. |
| Multi-domain empirical coverage across scales (`N ~ 50` to `10^4`) | **Covered** (20 L0/L1 dev panels + 6 L2 dev panels + 3 Australian meteorological fields + 5 frozen hydrology panels) | Report exact parent families (distinguishing nested scales and synthetic vs. real operational networks). |
| Competing sensor-placement baselines (`P2_phys`, `P2_std`, `MI`, `legacy QR`, `degree`, `spatial coverage`, `random`) | **Covered** (Batch 004, 006, 008, 014) | Present head-to-head across physical and equal-site standardized services. |
| Linear vs. nonlinear spatio-temporal decoder ablation (`D1`, `D3`, 7-variant `D4` incl. `D4_signed_readout`) | **Covered** (756 GPU fits in Batch 009 + 72 linear baselines) | Frame cleanly as domain-dependent linear ceiling vs. signed-readout neural gain. |
| Directed topology vs. matched rewired & undirected controls (6 controls incl. `symmetrized` and `installed_physical_mean`) | **Covered** (Batch 017 Tier 2B `evaluation.json`) | Present both failed primary criteria (CONUS topology & standardized error) alongside continental physical advantage and regional topology-vs-prediction split. |
| Uncertainty quantification (block bootstrap + spatial group deletions) | **Covered** (1,000 shared 30-day block bootstrap draws + HUC-2/HUC-4/weak-component/2°-cell/5°-cell deletions) | Report usable/total draws, 90%/95% CIs, and deletion persistence transparently. |
| Prospective risk–coverage frontier & selective abstention | **Covered** (7 Q3 policies across Stage 3C, Australia 36 blocks, Hydrology 24 blocks) | Pair false-feasible risk with false-abstention and boundary coverage on Pareto plots. |
| Meteorological altitude/coast/exposure/source/300-site sensitivities | **Unreported / Unavailable** (per Round 14 `W-P2-03`) | Disclose honestly in Methods/Discussion as unavailable in the archived blind summary; zero new runs. |
| Future traffic temporal holdouts (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) | **Permanently Deferred & Sealed** (per Round 14/16/17 stopping rule) | Note clearly in Methods/Discussion that traffic confirmation was pre-deferred under the project stopping rule. |

---

## 3. Out-of-Distribution (OOD) Forbidden Zone (Strict Ban in Manuscript Prose)

Applying the OOD litmus test (*"Would any Nature Communications / Nature Sustainability / PNAS paper print this?"*):
- **BANNED in Main Text & Captions**:
  - Python/script filenames (`run_phase2d_tier2_hydrology_runner.py`, `phase2d_adapter.py`, `Round17_Evidence_Checks.py`);
  - Internal workflow/batch/round jargon (`batch_017`, `Round 14`, `Round 17`, `Phase 2C Stage 3C`, `Phase 2D Tier 1C`, `Tier-L`, `Tier-W`, `Code Hub`, `P0-01`, `P1-01`, `W-P2-01`, `v2`, raw scheduler task IDs, scheduler/node names);
  - Raw Git commit SHAs or SHA-256 hash tables inside main prose (move archival checksums strictly to a concise Code/Data Availability note or Supplementary Information provenance table);
  - Defensive audit-report boilerplate ("strictly audited under frozen ledger", "to avoid overclaiming we explicitly refrain from...", "zero-cheating audit");
  - AI clichés (`delve`, `pivotal`, `tapestry`, `landscape`, `underscores`, `testament`, `nuanced`, `realm`, `paramount`, `meticulous`, `seamlessly`, `foster`, `holistic`, `cutting-edge`, `game-changing`, `It is worth noting that`, `Importantly,`, `Notably,`);
  - Non-academic brackets (`【】`, `「」`) or raw repo snake_case identifiers (`null_size_only_hazard_matched_reg`, `option_b_regime_envelope`, `usgs_conus_L2_q`) — translate EVERY internal identifier into crisp human scientific terminology (`Terminology & Symbols` mapping), introducing clean abbreviations once!
- **MANDATORY EXCEPTION (Binding Governance Condition)**:
  - The two exact scientific provenance paragraphs specified in `Round17_TierW_Ruling.md` §1 (*Required Methods wording* and *Required supplementary provenance wording*)—which are already written in clean, publication-grade *Nature Communications* prose—MUST appear verbatim in **Methods** and **Supplementary Information**, respectively, together with the SI task/cutoff/cumulative-request provenance table!

---

## 4. Human-Readability & Statistical Presentation Rules
- Keep Abstract <= 150 words with 2–3 key anchor statistics + explicit statement of the three negative frozen hydrology verdicts.
- In main-body prose, round percentages to 1 decimal place (or 2 where needed for tight margins like `2.11%` or `5.09%`) and consolidate exact 4-decimal metrics, counts, and confidence intervals into Main Tables and Supplementary Tables so every paragraph reads smoothly aloud to a multidisciplinary *Nature Communications* reader.
- Explicitly distinguish **preregistered/frozen confirmatory outcomes** from **post hoc mechanistic diagnostics** (e.g., the 6 French standardized $\varepsilon = 0.50$ targets accounting for `92.45%` of French net JLL excess).

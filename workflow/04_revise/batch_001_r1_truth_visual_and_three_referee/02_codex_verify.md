# Track B — Ground-truth audit report

**Recommendation: Correct the substantive discrepancies before submission.** The principal numerical scorecards reproduce successfully. The main problems are unsupported historical examples, incorrect descriptions of the fitted models, overinterpretation of diagnostic results, and a reproducible BibTeX style defect.

```text
NUMERIC_AUDIT_VERDICT: FAIL
REPRO_AND_ANONYMITY_VERDICT: FAIL
CITATION_AUDIT_VERDICT: FAIL
P0_COUNT: 0
P1_COUNT: 16
P2_COUNT: 14
```

P0 denotes an invalidated primary result, compromised evaluation integrity, or identity disclosure. P1 denotes substantive scientific, reproducibility, attribution or compilation errors. P2 denotes narrower reporting and metadata corrections. Related occurrences of the same underlying problem are grouped.

## 1. Verification results

| Check | Result | Evidence |
|---|---|---|
| Table 1 and S1–S6 reproduction | **PASS** | All seven tables regenerated in memory from the permitted scripts and JSON ledgers. All 407 source lines matched the supplied TeX. |
| L2 forecasting | **PASS** | 180/180 scored, 82 hits, structural JLL 0.7630207251 versus 1.9343635323. Reduction **60.55443%**, correctly reported as 60.6%. |
| L2 robustness | **PASS** | Independently recovered 12/12 joint wins against six named nulls overall, on both specified subsets, under all five parent exclusions and on retrospective EPA. |
| D4 comparison | **PASS** | 756 fits, 672 novel, 84 exact repeats. Signed-readout wins 5/12, full attention 1/12, D3 wins 6/6 air-quality and feeder cells. |
| Australian transfer | **PASS** | 108 scored, 72 hits. JLL 2.4861 versus 2.3896 and 2.3754. All four engineering verdicts failed. |
| Hydrology Level 1 | **PASS** | 60/72 scored, 14 hits, 46 no-hits, 12 unsupported. Equal-parent JLL disadvantage +0.6579811921. |
| Hydrology M2 | **PASS** | All 56 NRMSE entries, 48 relative gains, paired lower-error counts and 100 matched-reference values reconciled. |
| Hydrology G3 | **PASS** | All 105 FF, FA and boundary-coverage ratios in S4 reconcile. Both required comparative gains remain undefined. |
| Custody disclosure | **PASS** | Required Methods passage matches exactly. Supplementary passage matches after normalizing the typographic apostrophe and mathematical minus sign. |
| Scientific-tree immutability | **PASS** | Requested `git diff` returned exit 0, stdout **0 bytes**, stderr 0 bytes. |
| Script hygiene | **PASS** | Eleven Python scripts inspected. Zero hardcoded absolute paths or empirical result arrays. |
| Blind anonymity | **PASS** | No author identity, personal email, specified GitHub username or machine path found in the permitted manuscript sources or five figure PDFs, including extracted text and metadata. |
| Bibliography key integrity | **PASS** | 43 entries, 43 unique cited keys, 66 citation occurrences. Zero missing keys, duplicate keys, dead entries or `[VERIFY]` markers. |
| BibTeX execution | **FAIL** | Seven `@inproceedings` records encounter the same editor-dependent stack defect. |

## 2. Findings

File abbreviations below refer to `paper/main.tex` (**Main**), `paper/sections/01_introduction.tex` (**I**), `02_results.tex` (**R**), `03_discussion.tex` (**D**), `04_methods.tex` (**M**), `paper/supplement.tex` (**SI**), and the numbered files in `paper/tables/`.

Evidence identifiers **B001–B017** refer to the corresponding committed `workflow/03_diagnosis/batch_NNN_*/results/` directories.

### P0 — None

I found no evidence requiring the frozen primary results to be withdrawn or rescored. The previously adjudicated acquisition deviation is disclosed.

### P1 — Substantive corrections

| ID | File:line | Observed claim | Ground truth and minimal fix |
|---|---|---|---|
| P1-01 | R:5,16 | EEA 661/669 modes, TAMU 951 modes, rank 7.9 and 120-fold inflation | B009 `stage3b_legacy_v1_historical_reconciliation.json:7` establishes the legacy EEA roster of 669, without a 661-mode result. B007 `rehearsal_tamu_load_N1125/phase2c_results.json:3506–3513` gives **982 raw, 154 standardized, 1,008 physical-only, 119 adaptive, rank 9.17081**. Remove unsupported legacy quantities and use the recorded definitions. |
| P1-02 | R:32 | M25 RMSE exceeding 20,000 veh/15 min | B001 `pilot_results.json:62537–62555` records legacy QR sentinel RMSE **6,503.88466** at \(b=74\), with maximum prediction **2,046,197.14**. No permitted RMSE record supports the stated threshold. Replace with the documented example and distinguish peak prediction from RMSE. |
| P1-03 | M:9 | \(c_\sigma\) defined as a normalized Herfindahl–top-share index | B007 TAMU `phase2c_results.json:1946–1953` gives entropy 0.8665790475 and concentration 0.1334209525. Top-decile variance share is separately 0.51547418. Define the **normalized variance-entropy complement** explicitly. |
| P1-04 | M:57 | Path A described as a regularized logistic discrete hazard | B009 `stage3c_q3_and_tamu_audit.json:3041–3067,3128–3154` records a log-budget location–scale predictor. The recorded probabilities agree with a logistic CDF evaluated at standardized log budget. Specify this distribution, its discretization and censoring mass. Distinguish it from the size-only hazard comparator. |
| P1-05 | M:36–41,75; R:18,26,34 | One canonical floor-of-capacity budget grid presented as universal | B004 `phase2b_results.json` and B009 D4 provenance use `round5_legacy_ceil_total`. Ohio's first displayed budget is **31**, whereas the canonical capacity grid gives **27**. B009 also records L2 Q3 capacity 9,411 for SimBench. Separate the historical placement/D4 grids from the prospective forecast and decision grids. |
| P1-06 | I:11; R:38–40,48; D:3; M:57; SI:79 | Unqualified fresh-network exposure, zero historical USGS exposure and one universal 17-panel fit | B008 `stage3b_roster_summary.json` records 2,508 previously used USGS gauges and 5,272 novel ones. B009 reconciliation establishes zero exposure among **2,334 held sentinels**, legacy overlap for EEA and WebTRIS. B008 `stage3b_freeze_summary.json:3101–3123` gives a separate **15-panel** retrospective EPA fit. Restrict novelty to the verified held targets and describe the retrospective fit separately. |
| P1-07 | R:18; D:3; M:25–34 | Placement gains attributed generally to graph-fused covariance | B004 Ohio placement selected LW with graph weight **0**. LamaH selected `precision_raw` at 0.4 for placement and LW at zero graph weight for decoding. Report the selected families and attribute the gains to the evaluated placement–decoder combinations. Document how `precision_raw` relates to the displayed precision equation. |
| P1-08 | D:7 | Rare event misses dominated aggregate Australian log loss | S5:19,28 and B013–014 give Australian macro ELL **0.8863**, CBC **1.5999**. Pressure ELL is **1.0168**, CBC **3.1556**. The event penalty dominates the **excess over constant fraction**. Correct the denominator of this interpretation. |
| P1-09 | D:11; M:77; R:102; S4:10–48 | Pooled multi-year envelopes characterized as conservative in hydrology, with separate shift results promised but absent | B017 `tier2b_evaluation_summary.json`, `g3.panels[*][0].shift` gives pooled FF as high as **77.78%**. Restrict the conservative pooled finding to Australia. Report the separate hydrology shift and remainder results given below. |
| P1-10 | Main:24; Table 1:12 | Abstract gives 29.9–57.1% across US and French panels without identifying Option B | Round 17 ruling:99 explicitly requires the policy qualifier. Add **“under Option B across the four US and French panels”**. Identify the same policy in the first G3 scorecard row. |
| P1-11 | R:90; D:5,9 | The 26.6% deterioration is attributed to all 18 deletions, with regional/drought explanations ruled out | **26.58%** is the full-CONUS result. The deletion evidence concerns an absolute positive gap of **+50.2219 to +87.2226**. Round 17 ruling:83 establishes persistence to single-basin omission. Remove the claimed exclusion of environmental causes. |
| P1-12 | D:11 | Early Australian failure demonstrates that regime shifts alone defeat calibration | Round 14 `04_triage_decision.md:44–48` establishes chronology and observed availability, without identifying the cause of the errors. Retain the January 2023 breach and explicitly leave causal attribution unresolved. |
| P1-13 | M:55–59,67,75–77; SI:115–142 | Confirmatory support, feasibility and reporting rules are incomplete | Hydrology preregistration:43,57,103–113 requires ≥366 valid days, ≥90% resolved held gauges, ≥2 adequate rotations, a warm-up, specified query ratios and separate joint success requirements. Australia preregistration:70,84–92 additionally requires fieldwise support, ≥2 field wins and sensitivity reporting. State the actual study-specific rules and report existing omitted results. |
| P1-14 | M:47–49,71–75; SI:62–73 | LMMSE equated unconditionally with conditional expectation. Averaging trace risks described as yielding an RMSE curve | The covariance identity proves linear prediction risk in squared physical units. Conditional expectation needs additional assumptions. Specify the live-mask weighting, valid target-observation denominator and final square root. Distinguish unclipped linear risk from realized clipped-decoder error. |
| P1-15 | `references.bib:23–31,184–192`; I:3,5; R:5,66; D:11 | Missing authors and material mismatches between citations and attributed results | Treutlein omits **Frederik Gielnik**. Xiao omits **Gonzalo Mateos and Xianbin Wang**. Several references are assigned claims outside their demonstrated scope. Apply the individual verdicts in Section 5. |
| P1-16 | `sn-nature.bst:1050–1062,1450–1460,1716` | Seven BibTeX literal-stack errors | Missing `editor` exposes a defective style branch in all seven proceedings entries. Correct the booktitle formatting call as detailed in Section 4. |

### P2 — Numerical precision, scope and provenance

| ID | File:line | Observed issue | Ground truth and minimal fix |
|---|---|---|---|
| P2-01 | Main:24; I:9; S1:59 | 28 distinct networks implied | Inventory is **20 − 1 alternate M25 + 6 L2 + 3 Australian fields = 28 analysis panels**. Two LamaH masks are counted separately. Use the recorded panel convention. |
| P2-02 | Main:24; R:58; S5:7–12,62 | Abstract's 6/6 contrasts can imply six held-out outcomes | Specify six anomaly contrasts consisting of **four held-out outcomes and two training-derived ranks**. Raw contrasts passed 5/6. |
| P2-03 | R:16 | River concentration an order of magnitude above every other domain | River \(c_\sigma=0.49232–0.64879\), TAMU load 0.13342. The ratio is **3.69–4.86×**. Restrict the order-of-magnitude comparison to the relevant low-concentration panels. |
| P2-04 | R:18 | Feeder proxy described as having no physical-only gain | B005 `feederbw_4ch/phase2c_results.json` records active-power retention 0.892487 versus 0.884362, difference **+0.008125**, rank 5/26. Report no compelling matched-null advantage instead of zero gain. |
| P2-05 | R:18,25 | Feeder overall and export averages have different aggregations | Overall 4.956731 kW is width-weighted across three rotations. Export 7.387435 versus 7.896120 kW is equal-budget rotation 0. Specify both averaging conventions. |
| P2-06 | R:26; `representation.py:150–151` | Figure 2c caption implies all seven architectures are displayed | Seven variants were evaluated. The heatmap displays four. Identify the four displayed variants. |
| P2-07 | R:42 | TAMU tolerance reversal generalized across the network | The quoted **0.005792423 → 0.0000007388** belongs to standardized service with P2 physical placement. Physical service on that placement changes **0.000149855 → 0.636582**. Add the service and placement. |
| P2-08 | R:42; D:5 | Continental concentration fractions appear to describe all 7,780 gauges and identified mainstems | B009 `stage3c_usgs_conus_service_divergence_decomposition.json` uses **39 highest-SD held gauges** out of 772/772/773 resolved per rotation at \(b=350\). Drainage denominators are 717/721/730. State these denominators and retain the measured SD grouping. |
| P2-09 | R:48 | Figure 3a reports \(N=725–10,458\) without defining the maximum | S1:27,59 gives **10,456 supported of 10,458 eligible**. Label 10,458 as eligible. |
| P2-10 | R:58; S5:8,11 | Australian fixed-budget NRMSE lacks its budget | Australian preregistration:58 specifies common geometric order, D1 at 20% capacity. \(348-\lceil34.8\rceil=313\), and \(\lfloor0.2(313)\rfloor=\mathbf{62}\). State 62 installations. |
| P2-11 | R:62 | Option B described as halving historical replay FF | B014 exact rates 0.1055384088 and 0.2003600823 give a **47.3256% relative reduction**. The reported +9.01 percentage-point coverage difference is correct. |
| P2-12 | R:5; M:18; SI:49–57 | White noise said to require exactly \((1-\varepsilon)N\) modes | This is an expected-energy statement for a fixed orthogonal basis, with integer count \(\lceil(1-\varepsilon)N\rceil\). B001 itself records 58 modes at \(N=60\), where 95% of 60 is 57. Qualify the white-noise illustration. |
| P2-13 | D:13; SI:99 | Discussion states that no retuning occurred | Match the adjudicated evidentiary wording **“No retuning or selection among alternative scores was identified.”** |
| P2-14 | `references.bib:2,34,64,344–352,380–388` | Byline normalization and missing proceedings DOIs | Match published names Seid Koric, Julia Rudlang and Karl Petty. Add the two verified NeurIPS DOIs listed below. These omissions do not cause the seven BibTeX errors. |

## 3. Scientific guardrails and mathematical verification

### 3.1 Mandatory custody and scientific wording

| Requirement | Verdict |
|---|---|
| Round 17 Required Methods wording, M:86 | **PASS**, exact source-text match |
| Required supplementary wording, SI:96 | **PASS**, normalized match. Literal difference is `Hub'Eau` versus `Hub’Eau`, alongside the permitted mathematical minus formatting. |
| Three failures prominent in abstract | **PASS** |
| Three failures prominent in Table 1:10–12 | **PASS** |
| Single acquisition, zero retries, fully compliant | **PASS**, no affirmative claims |
| Causal propagation or one-day-ahead superiority | **PASS**, no affirmative claims |
| General recovery of attainable minimum density | **PASS**, explicitly qualified |
| Western drought attribution | **WARN**, unjustified exclusion of causes at R:90 and D:9 |
| FF range scoped to Option B | **FAIL**, abstract needs the policy qualifier |
| Undefined comparative gains preserved | **PASS** |
| W-P2-01 | **PASS**, exact physical-minus-rewired gaps 0.288804 / 0.154769 / 0.258888 |
| W-P2-02 | **Numerical PASS**, causal qualification fails at D:11 |
| W-P2-03 | **PASS**, native pressure rank 3.9596, paired raw 4.03852, anomaly 6.09702. Unreported strata explicitly disclosed. |

The custody counts reconcile independently. \(272+173=445\) successful USGS requests, alongside nine HTTP 429 responses. The repeated-gauge fraction is \(2720/7780=34.96\%\). LamaH has \(638894-1040-5232=632622\) strict-QC observations.

### 3.2 Missing hydrology operational results

These are available directly in B017 `stage2_eval/tier2b_evaluation_summary.json`, under `g3.panels`, rotation 0, `option_b_regime_envelope`.

| Panel | Complete blocks FF | 11-day remainder FF | Pooled 731-day FF |
|---|---:|---:|---:|
| CONUS | 348/672 (51.79%) | 17/28 (60.71%) | 21/28 (75.00%) |
| France | 96/168 (57.14%) | 4/7 (57.14%) | 5/7 (71.43%) |
| Mississippi | 353/648 (54.48%) | 1/27 (3.70%) | 21/27 (77.78%) |
| Ohio | 244/816 (29.90%) | 5/34 (14.71%) | 13/34 (38.24%) |
| LamaH-CE | 38/720 (5.28%) | 0/30 (0.00%) | 0/30 (0.00%) |

This directly resolves P1-09 without any new evaluation.

The Australian uncertainty results are also available in B014 `tier1c_eval_results_summary.json`:

- Bootstrap usable/unresolved counts are **1,000/0**.
- Spatial deletions include **41 effective cells of 42**.
- Structural-minus-constant-fraction JLL 90% interval is **[+0.07175, +0.16773]**.
- Structural-minus-size-only JLL 90% interval is **[+0.09174, +0.16168]**.

### 3.3 Mathematical proofs

**Proposition 1 — PASS, subject to P2-12.**

The Courant–Fischer argument, spectral separation, Davis–Kahan bound and energy-projection inequality are correct under the symmetric inter-layer Laplacian and constant-kernel assumptions in SI:33.

In particular,

\[
\lambda_N(\mathcal L_\omega)\le 2,\qquad
\lambda_{N+1}(\mathcal L_\omega)\ge\omega\lambda_2(L^c),
\]

and

\[
\|P_\omega-P_{\mathcal S}\|_2
\le\frac{2}{\omega\lambda_2(L^c)-2}.
\]

The sufficient coupling threshold in SI:55 follows correctly. State the symmetric constant-kernel assumption explicitly in M:11 as well.

**Covariance-mismatch decomposition — algebra PASS, operational interpretation WARN.**

With \(\Delta=B_A-B_M\), the cross term vanishes because \(B_MM_{SS}=M_{HS}\). Therefore,

\[
R_M(B_A)-R_M(B_M)
=\operatorname{tr}(Q_H\Delta M_{SS}\Delta^\top)
=\|Q_H^{1/2}\Delta M_{SS}^{1/2}\|_F^2.
\]

SI:67 should explicitly assign invertibility to \(M_{SS}\). M:71 also reuses \(M\), previously defined as the observation mask, for the second-moment matrix. Use distinct symbols.

For pooled physical RMSE, the corresponding pattern-weighted expression requires the observation denominator and square root, for example

\[
\widehat{\mathrm{RMSE}}(b)
=
\sqrt{\frac{\sum_m n_mR_{M,m}(B_A)}
{\sum_m n_m|H_m|}},
\]

when \(n_m\) counts ticks sharing the same live input and observed-target pattern.

## 4. Exact BibTeX stack-error diagnosis

**The triggering missing field is `editor`. The underlying defect is in `sn-nature.bst`.**

All seven conference records lack `editor`.

| Key | `references.bib` line |
|---|---:|
| `bian2017` | 302 |
| `esnaola2012` | 334 |
| `marisca2022` | 344 |
| `cini2022` | 354 |
| `angelopoulos2024` | 362 |
| `angelopoulos2023pid` | 380 |
| `roy2007` | 434 |

At `sn-nature.bst:1459`, the proceedings formatter invokes

```bibtex
{ format.in.ed.booktitle "booktitle" output.check
```

The function at lines 1050–1062 begins by inspecting the pending output string. Its editor branch contains

```bibtex
editor "editor" format.names.ed duplicate$ empty$ 'pop$
```

When `editor` is absent, the branch discards the empty editor value and fails to push a formatted booktitle. The subsequent `output.check` consumes the pending title, leaving no preceding output string for `output.nonnull`. The resulting stack underflow is reported at the entry-dispatch line 1716.

**Minimal correction for Neon**

At line 1459, replace the call with

```bibtex
{ format.booktitle "booktitle" output.check
```

`format.booktitle` at lines 1045–1049 already reads the actual field, applies `bibinfo.check` and emphasizes the result. Editors are separately handled at line 1454.

This fixes the identified stack imbalance while preserving the actual conference titles. Do not invent editor names to suppress the warnings. Missing DOI, page, volume and publisher fields are unrelated to this seven-entry pattern.

**Verification status:** Static diagnosis completed. `BIB_RC=0` remains unverified because running BibTeX would write auxiliary files, contrary to the read-only instruction.

## 5. Complete 43-entry citation audit

All 43 works exist. I checked the supplied DOI metadata against Crossref or DataCite and examined publisher, proceedings and institutional records for attribution and entries without DOIs.

`FIX` includes a valid publication cited for an unsupported claim. `REMOVE` refers to the current citation use.

| Key | Verdict | Metadata and attribution |
|---|---|---|
| [kobayashi2026](https://www.nature.com/articles/s41467-026-77463-7) | **FIX** | Real, Nature Communications 17, 10976 (2026). Published surname Koric. I:3,5 incorrectly use this neural-operator study for placement bias and graph-neural imputation. Cite specifically for operator-based virtual sensing. |
| [krabbenhoft2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9534037/) | **FIX** | Metadata correct. Supports small-river underrepresentation and gauge bias at D:5. I:3 extends it to rural feeders and traffic corridors without supporting evidence. |
| [treutlein2026](https://www.nature.com/articles/s41597-026-08152-9) | **FIX** | Scientific Data 13, 1283 (2026) confirmed. Insert **Frederik Gielnik** after Oliver Neumann. The separately cited 2025 [Zenodo dataset](https://doi.org/10.5281/zenodo.17831177) has a different author list. |
| [donascimento2024](https://www.nature.com/articles/s41597-024-03706-1) | **REMOVE** | Real EStreams article. R:66 attaches it to LamaH-CE, which is a separate dataset. Retain only if EStreams itself is discussed. Published byline uses Julia Rudlang. |
| [klingler2021](https://doi.org/10.5194/essd-13-4529-2021) | KEEP | LamaH-CE dataset and catchment hierarchy support R:18,66 and M:63. |
| [menne2024](https://doi.org/10.25921/jp3d-3v19) | KEEP | NOAA DataCite record confirms Version 1, 2024. The product designation and manuscript's specific 1.1.0 release are compatible. |
| [chen2001](https://journals.sagepub.com/doi/abs/10.3141/1748-12) | **FIX** | PeMS attribution correct. Published byline uses Karl Petty, without the supplied middle initial. |
| [birchfield2017](https://doi.org/10.1109/TPWRS.2016.2616385) | KEEP | **2017**, 32(4), 3258–3265 confirmed. Appropriate synthetic-grid reference. [TAMU case documentation](https://electricgrids.engr.tamu.edu/electric-grid-test-cases/activsg10k/). |
| [meinecke2020](https://doi.org/10.3390/en13123290) | KEEP | SimBench benchmark attribution correct. |
| [liu2013](https://doi.org/10.1073/pnas.1215508110) | KEEP | Supports structural observability and sensor identification. |
| [yang2012](https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.109.258701) | **FIX** | Studies an observability percolation transition. I:5 should distinguish it from algebraic structural observability and driver-set theory. |
| [shuman2013](https://doi.org/10.1109/MSP.2012.2235192) | KEEP | Appropriate general GSP foundation. |
| [ortega2018](https://doi.org/10.1109/JPROC.2018.2820126) | KEEP | Appropriate GSP overview and sampling background. |
| [chen2015](https://doi.org/10.1109/TSP.2015.2469645) | KEEP | Directly establishes graph sampling and bandlimited recovery results. |
| [anis2016](https://doi.org/10.1109/TSP.2016.2546233) | KEEP | Supports bandlimited sampling-set selection. |
| [marques2016](https://doi.org/10.1109/TSP.2015.2507546) | KEEP | 2016 issue year, 64(7), 1832–1843. Supports aggregation-based graph sampling. |
| [grassi2018](https://ieeexplore.ieee.org/document/8115204/) | **FIX** | **2018** issue year correct. I:5 should attribute time–vertex analysis and representations specifically. The paper does not supply the broad sampling theorem implied there. |
| [xiao2023](https://www.hajim.rochester.edu/ece/sites/gmateos/pubs/sampling/SAMPLING_TSP.pdf) | **FIX** | Add **Gonzalo Mateos and Xianbin Wang** after Stefano Tomasin. Directed sampling is supported. D:9's hydrological causal interpretation needs separate attribution. |
| [zhang2024](https://arxiv.org/abs/2306.01553) | **FIX** | Metadata correct. Low-pass detection and detection sample complexity differ from reconstruction sampling theorems. Narrow I:5. |
| [chung2005](https://doi.org/10.1007/s00026-005-0237-z) | **FIX** | R:90 and M:63 correctly cite the directed Laplacian. D:9 should attribute the causal-identification limitation to the study design. |
| [mucha2010](https://doi.org/10.1126/science.1184819) | **REMOVE** | Multislice modularity and community structure. R:5 uses it for a particular energy-based compression ratio that it does not establish. |
| [de_domenico2013](https://doi.org/10.1103/PhysRevX.3.041022) | **FIX** | Supports multilayer formulation. Separate that attribution from the specific \(1-r^\ast/(NL)\) definition in R:5. |
| [boccaletti2014](https://doi.org/10.1016/j.physrep.2014.07.001) | **FIX** | Supports multilayer structure and coupling. The manuscript-specific compression convention requires its own derivation or direct source. |
| [kivela2014](https://doi.org/10.1093/comnet/cnu016) | **FIX** | General multilayer-network framework is supported. Same attribution issue at R:5. |
| [krause2008](https://www.jmlr.org/papers/v9/krause08a.html) | KEEP | Gaussian-process mutual-information sensor placement. |
| [joshi2009](https://doi.org/10.1109/TSP.2008.2007095) | KEEP | **2009**, 57(2), 451–462 confirmed. Convex sensor selection is appropriately cited. |
| [alexanderian2014](https://doi.org/10.1137/130933381) | **FIX** | Supports Bayesian A-optimal trace minimization. M:41 attributes the study's specific greedy Schur-update implementation too broadly to a regularized sparsification method. |
| [nemhauser1978](https://doi.org/10.1007/BF01588971) | KEEP | Correct foundation for submodular maximization guarantees. |
| [bian2017](https://proceedings.mlr.press/v70/bian17a.html) | KEEP | Correct ICML metadata. Directly relevant to non-submodular greedy A-optimality. |
| [ledoit2004](https://doi.org/10.1016/S0047-259X(03)00096-4) | KEEP | **2004**, 88(2), 365–411 confirmed. Spherical shrinkage supported. The particular M25 numerical failure requires local evidence. |
| [genes2019](https://doi.org/10.1109/TSG.2018.2848935) | **FIX** | Supports missing-data recovery and covariance mismatch. Attribute the exact weighted decomposition to SI:62–73 and the operational envelope to this study. |
| [esnaola2012](https://doi.org/10.1109/ISIT.2012.6284652) | **FIX** | Gaussian mismatched-MMSE distortion is relevant background. I:5's generalization about retrospective placement practice is unsupported by this work. |
| [marisca2022](https://doi.org/10.52202/068431-2324) | **FIX** | Sparse spatiotemporal reconstruction attribution correct. Add verified proceedings DOI `10.52202/068431-2324`. |
| [cini2022](https://openreview.net/pdf?id=kOu3-S3wJ7) | KEEP | ICLR 2022 confirmed. The unusual `G_ap_s` title spelling is authentic. |
| [angelopoulos2024](https://proceedings.iclr.cc/paper_files/paper/2024/hash/f3549ef9b5ff520a7e41ff3cc306ab2b-Abstract-Conference.html) | **FIX** | Supports conformal risk control under specified assumptions. I:5 and D:11 overextend the result to retrospective sensor-study prevalence and arbitrary-drift FF guarantees. |
| [gibbs2024](https://www.jmlr.org/papers/v25/22-1218.html) | **FIX** | Online conformal adaptation and regret under distribution shift. Does not prove the claimed necessity of a particular operating policy. |
| [angelopoulos2023pid](https://doi.org/10.52202/075280-1000) | **FIX** | Add verified DOI `10.52202/075280-1000`. Cite PID control as a potential adaptive approach at D:11. |
| [barber2023](https://doi.org/10.1214/23-AOS2276) | **FIX** | Supports weighted conformal coverage under nonexchangeability. The specific impossibility claim about the frozen 30-day FF criterion exceeds this result. |
| [maslov2002](https://doi.org/10.1126/science.1065103) | **FIX** | Supports degree-preserving randomization. Identify component preservation, weight preservation and the 25-seed design as study-specific additions. |
| [gneiting2007](https://doi.org/10.1198/016214506000001437) | **FIX** | Strict propriety is supported. The event/conditional decomposition in D:7 follows from the probability chain rule. |
| [brier1950](https://journals.ametsoc.org/doi/10.1175/1520-0493%281950%29078%3C0001%3AVOFEIT%3E2.0.CO%3B2) | KEEP | Correct foundational probability-score citation. M:59 explicitly defines the binary convention. |
| [roy2007](https://eurasip.org/Proceedings/Eusipco/Eusipco2007/Papers/a5p-h05.pdf) | KEEP | Effective rank via spectral entropy is appropriate for the positive-semidefinite Gram matrix. |
| [candes2006](https://doi.org/10.1109/TIT.2005.862083) | KEEP | Correct sparse-recovery foundation for incomplete Fourier observations. |

**Citation conclusion.** The publication years singled out for scrutiny are correct. The material problems concern missing authors and attribution scope. Neither the DOI registration year nor an earlier online date justifies changing the published issue years.

## 6. Audit limits and disposition

This was a strictly read-only audit. No manuscript, script, evidence, bibliography or style file was modified. No remote jobs, new experiments, manuscript compilation or BibTeX invocation were performed.

The compact ledgers support numerical reconciliation, including the published bootstrap interval endpoints. They do not contain every original forecast probability vector, bootstrap realization or raw observation needed for independent end-to-end statistical regeneration.

**The three frozen hydrology failures stand.** The verified L2 improvements, Australian directional contrasts and CONUS physical reconstruction advantage also stand. The required work is confined to scientific reporting, mathematical specification, citation attribution and the BibTeX formatting defect. No rescoring is indicated.
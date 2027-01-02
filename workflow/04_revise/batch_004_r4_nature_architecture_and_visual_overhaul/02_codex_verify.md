# Round 4 — Independent read-only audit

**Overall verdict: FAIL.** The principal experimental results and mandatory custody disclosures survive verification. Several manuscript claims contradict the committed ledgers, and the bibliography and geographic figures require correction before submission.

Audited the working manuscript against committed diagnostic records and scientific code at `5d82fe94`. Repository HEAD is `9bc8330f`. No files were modified, generators executed, or experiments rerun.

## 1. Findings requiring correction

| ID | Severity | Location and finding |
|---|---|---|
| N01 | P1 | `02_results.tex:59` — Retrospective EPA scores are incorrect. Batch 009 gives **0.2210 JLL and 0.0849 Brier**, versus six null ranges **1.3152–1.8595** and **0.4398–0.6099**. The manuscript reports 0.2212, 0.0256 and incompatible reference ranges. All 36 targets were censored. |
| N02 | P1 | `02_results.tex:59` — CONUS physical service is not the only local shortfall. WebTRIS standardized JLL is **1.4611 versus 1.3399** for matched-regularization size-only hazard. The aggregate 12/12 result remains correct. |
| N03 | P1 | `main.tex` abstract, Introduction and Discussion — **28.9%** is the full 5–70% budget-interval improvement on LamaH-CE. Restricting integration to 5–20% gives **43.3% Ohio, 49.3% LamaH-CE and −0.96% FeederBW** versus MI. The sparse-budget headline misstates the estimand and feeder result. |
| N04 | P1 | `02_results.tex:26` — Four successful river **entries** comprise Ohio, Mississippi and two LamaH-CE QC masks. Hub'Eau has no routing graph. The claim of four distinct routed basins is incorrect. |
| N05 | P1 | `main.tex` abstract — Pooled safety did not mask failures across the four US/French river panels. Their pooled failure rates were already **38.24–77.78%**. The masking result applies to Australia and LamaH-CE. |
| N06 | P1 | `02_results.tex:111` — The 11-day Option B remainder ends at **17/28**, not 18/34. Batch 017 and Table S4 agree on 1/27 Mississippi, 5/34 Ohio, 4/7 France and 17/28 CONUS. |
| N07 | P1 | `02_results.tex:115`, Discussion — The asserted verified retention range **\(q\ge0.60–0.80\)** for pollution and rivers has no corresponding service-, anchor- and 30-day-qualified estimate. The claimed proof of economic maximization is unsupported. |
| N08 | P1 | `02_results.tex:43`, Methods — The topology-constrained decoder permits unrestricted fallback when no retained site lies within two hops (`transformer_d4.py:62–64`). This occurred for **20/88 LamaH targets at \(b=175\)**. The hard-neighbourhood interpretation and claimed mechanism need qualification. |
| N09 | P1 | `02_results.tex:69` — G4's aggregate numbers are correct, but only wind selected distinct positive redundancy. Pressure and temperature had zero contrast. The generalized fault-buffering conclusion exceeds the tested comparison. |
| C01 | P1 | Results, Discussion, Methods §4.6 and S8 — The cited sources do not establish the claimed agency-calibrated unit costs and carbon coefficients. The EPA report's published equipment and operating ranges differ materially. |
| R01 | P1 | Fig. 1c–e and `generate_fig1_framework.py:147–183` — Geographic inputs are not the evaluated station rosters. EPA has **460 versus 375**, EEA **669 versus 725**, WebTRIS **18,157 versus 6,080**, and PeMS includes D7. Australia is a bounding rectangle rather than 348 plotted stations. USGS, Hub'Eau and LamaH are labelled without plotted gauge coordinates. |
| R02 | P1 | The 14 map inputs, `economics_table.py` and S8 are untracked. A clean checkout does not contain the reconstructed reproduction package. |
| N10 | P2 | `02_results.tex:23` — Air-quality \(d_{\rm eff}/N\) reaches **0.2952** in western US, giving 0.08–0.30. Maximum bandwidth fraction is **47/55 = 0.8545**, rounding to 0.85. |
| N11 | P2 | `02_results.tex:83` — Mississippi has **35 passing / 36 usable / 37 scheduled** deletions. The prose calls 35/36 usable. Table S2 is correct. |
| N12 | P2 | `03_discussion.tex:11` — The 89.3–95.9% high-SD baseline SSE shares come from the earlier L2 development decomposition at 350 installations. Identify that source separately from the frozen temporal evaluation. |
| C02 | P2 | `references.bib:63,74` — `birchfield2017` and `meinecke2020` are uncited and absent from `main.bbl`. Cite them at the respective synthetic-grid descriptions. |

## 2. Numeric ground truth confirmed

| Evidence | Independently verified result |
|---|---|
| Batch 008 topology | **16/19**, rank 1/26, \(p=0.03846\). Traffic +1.1–17.0 pp, successful air +1.9–8.1 pp, river entries +17.4–26.1 pp. |
| Exceptions | EPA CA +0.90 pp, \(p=0.2308\). FeederBW +0.81/+1.57 pp, \(p=0.1923/0.1154\). |
| Synthetic grids and feeders | SimBench 99.909–99.953%. TAMU load 18.12→0.21 MW, 98.87%. FeederBW P 12.75→5.01 kW, 60.70%. |
| Traffic | PeMS 135.8→28.6, 78.92%. WebTRIS 344.1→19.8, 94.24%. |
| Rivers and air | River reductions 64.70–89.10%, including 52.5→5.9 and 465.7→71.4. Air 21.39–53.29%, including 7.17→5.37 and 7.95→3.72. |
| Placement | 1,491 gauges, 1,436 directed edges. Physical 12/12 and 34/36 wins, standardized 11/12 and 28/36. Integrated gains 21.8/28.9%, sparse contributions 63.5/57.5%. Feeder 4.96 kW, export 7.39 versus 7.90, recall 88.3%, precision 88.6%, FPR 1.38%. |
| D4 | 756 unique factorial fits, 672 new and 84 exact GPU repeats. All 84 CPU stopping epochs agree, maximum RMSE difference 0.00025728. All 84 variant–panel–budget mean RMSEs reconcile. Signed readout wins 5/12, full softmax 1/12, D3 wins all six air/feeder cells. |
| Primary L2 | 180 targets, 82 hits. JLL 0.763021 versus 1.934364 and 2.476905, **60.55% reduction**. Brier 0.086402 versus 0.324669. All 144 comparisons and both domain-level 12/12 wins confirmed. |
| Australia | Anomalies 6/6, raw 5/6. Macro JLL 2.4861 versus 2.3896/2.3754. Independently joined all **18/18** strict-pressure predictions through the installation-order crosswalk, hits 10–15 versus lower bounds 62–219. |
| Australian engineering | G1 +0.000241, G2 +0.311% standardized and −0.206% physical, G4 +0.000859 and −0.000873. All four tests failed. |
| Australian reliability | Pooled 0.00–2.78%, repeated 9.98–11.03%, 263/2,484 overall. Wind 11/216 minimum by 25 January 2023. Availability and partial-block ranges reconcile. |
| Hydrological Level 1 | 60/72 scorable, 14 physical hits, 30 standardized no-hits. JLL 2.1174 versus 1.4594/2.9787. Brier 0.3374 versus 0.3723/0.6741. French six-target attribution 66.85%/92.45% confirmed. |
| Hydrological M2 | Physical 0.2744 below all six controls. Standardized 386.63 versus 305.45, 26.58% deterioration. All 18 HUC-2 deletion gaps positive, +50.2219 to +87.2226. CONUS rank 17/26. |
| Hydrological G3 | LamaH-CE 0/30→38/720. Four US/French panels 29.90–57.14% repeated and 38.24–77.78% pooled. All 35 panel-policy rows reconcile. Both comparative gains remain undefined. |

**Abstract length:** 147 whitespace-delimited words after expanding the nonbreaking space, or 149 with em-dash boundaries separated. Both satisfy the limit.

**Scientific guardrails:** Level 1, M2 and G3 remain explicitly failed in the abstract and Table 1. The custody deviations, censoring, nested-basin dependence, post hoc French attribution, noncausal interpretation, comparator infeasibility and deferred traffic holdouts are preserved. Full guardrail compliance is withheld for N05 and N09.

## 3. Economics and carbon

All 12 S8 scenarios and the shared Figure 5c calculation agree with `DEFAULT_UNIT_COSTS`. The six sensitivity intervals match the module docstring exactly.

| At \(q=0.40\), per 1,000 planned | Annual O&M | Capital | Annualized CO₂ |
|---|---:|---:|---:|
| Traffic loops | $180,000 | $2.10M | 1.50 t |
| Grid PMUs | $300,000 | $6.00M | 3.00 t |
| PM₂.₅ monitors | $1,200,000 | $15.00M | 6.00 t |

The ten-year annualization is correct. Figure 5c and S8 explicitly condition savings on service and repeated 30-day reliability. No unconditional global savings total appears. The remaining problems concern empirical qualification and source attribution.

## 4. Three-layer citation audit

- **Key resolution:** 88 citation occurrences, **54 distinct cited keys**, 56 BibTeX records, 54 bibliography items and 54 rendered references. Every cited key resolves in first-citation order.
- **Integrity:** Zero duplicate keys, titles or DOIs, zero `[VERIFY]` placeholders. The 54 rendered bibliography titles and years agree with their source entries.
- **External metadata and attribution:** The five new journal articles have matching bibliographic metadata and DOIs. [Gao](https://doi.org/10.1038/nature16948), [De Domenico](https://doi.org/10.1038/ncomms7864), [Zhang](https://doi.org/10.1038/s41467-025-56034-2) and [Zhai](https://doi.org/10.1038/s41467-025-63019-8) support their respective resilience, reducibility, flow-coarsening and sparse-inference contexts.
- [Williams](https://doi.org/10.1038/nature10682) supports general ICT environmental impacts. It does not substantiate the manuscript's sensor-specific emission factors.
- [FHWA-HRT-06-139](https://www.fhwa.dot.gov/publications/research/operations/its/06139/) is correctly identified, October 2006, Volume II. Its documentation credits Klein, Mills and Gibson.
- [EPA OIG 2003-P-00016](https://www.epa.gov/sites/default/files/2015-12/documents/pmreport20030930.pdf) is correctly identified, dated 30 September 2003. Its cost comparison reports $11,000–85,000 equipment and $8,000–53,000 annual operation across instruments, differing from S8. No specific PMU pricing reference is supplied.

## 5. Custody, reproducibility and anonymity

| Check | Result |
|---|---|
| Mandatory Methods disclosure | **677/677 UTF-8 bytes**, exactly once |
| Mandatory supplementary disclosure | **750/750 UTF-8 bytes**, exactly once |
| Script and map hygiene | All 12 Python files and 14 map inputs inspected. Relative repository paths, zero hardcoded local paths, usernames, `cartopy` or `h5py` dependencies, or raw scheduler IDs found. |
| Temporary debris | Zero `.aux`, `.log`, `.blg`, `.out`, `.toc`, `__pycache__` or `.pyc` artifacts found. |
| Single-file parity | Zero remaining `\input{`. Exact recursive expansion with the existing BEGIN/END comments matches all 97,243 characters. |
| PDF identity | `main.pdf` and `main_final.pdf` byte-identical, **34 pages** each. Supplement **13 pages**. Anonymous PDF author metadata. |
| Scientific source integrity | Requested `git diff 5d82fe94de7c81acf116ad42f5f8cefedb46af5f -- sensingcompress scripts configs docs tests manuscript submission_sn` exited 0 with **0 stdout bytes**. |

**Audit boundary:** This was a read-only source, artifact and ledger audit. External publication verification covered the seven designated additions. No clean rebuild or numerical experiment was executed.

NUMERIC_AUDIT_VERDICT: FAIL
CITATION_AUDIT_VERDICT: FAIL
REPRO_AND_ANONYMITY_VERDICT: FAIL
P0_COUNT: 0
P1_COUNT: 12
P2_COUNT: 4
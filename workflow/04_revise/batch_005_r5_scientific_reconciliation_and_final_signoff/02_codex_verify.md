# Round 5 — Independent scientific verification audit

**Overall verdict: FAIL.** All three prior P1 findings are closed. The principal experimental results, citation integrity, custody disclosures, anonymity and scientific-code immutability survive verification. Four P2 reporting issues remain, including one independently confirmed numerical rounding error.

**Audited HEAD** `a93ecce12c77f16b8e4e1d49cca2b5241ae417cd`

**Scientific baseline** `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`

The audit was read-only. I inspected committed Git objects, historical revisions, archived JSON ledgers, scientific implementations, manuscript sources and rendered PDFs. No repository files were modified.

## 1. Findings requiring correction

### P2-01 — Australian G3 relative reduction is 47.3%, not 47.4%

Location — `paper/sections/02_results.tex:111`, `main_singlefile.tex:204`, rendered main p. 14.

I independently reconstructed the equal-field false-feasible rates from Batch 014.

| Field | Option B | Historical replay |
|---|---:|---:|
| Pressure | 143/1,296 | 177/1,296 |
| Temperature | 97/972 | 249/972 |
| Wind | 23/216 | 45/216 |
| Equal-field mean | 10.55384088% | 20.03600823% |

The relative reduction is

\[
100\left(1-\frac{0.10553840877914951}
{0.20036008230452676}\right)
=47.32563115\%.
\]

**Correct one-decimal reporting is 47.3%.** The manuscript's 47.4% results from calculating with the already-rounded 10.55% and 20.04%.

The historical Round 14 review also reports 47.3%. The pooled result \(263/2,484=10.59\%\) is correct.

Source: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage2_eval/tier1c_eval_results_summary.json" purpose="source"}

### P2-02 — Australian engineering pass criteria are incompletely specified

Location — `04_methods.tex:78`, rendered main p. 24.

The reported outcomes are correct. The Methods description omits distinctions needed to reproduce the registered decision rules.

- **G1** requires positive held-out retention gains in at least two fields, alongside mean gain ≥0.02. Selecting fusion during inner validation is necessary but does not guarantee positive held-out gain.
- **G2** additionally requires improvement in at least two fields and no field worsening by more than 5%.
- **G4** additionally requires normal-condition deterioration ≤0.01 and no outage-family mean deterioration exceeding 0.01.

These conditions are explicit in `phase2d_e1_harness.py:674–684, 721–730, 1045–1053` and the registered Australian specification.

None changes the observed failure verdicts.

Source: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/sensingcompress/v2/phase2d_e1_harness.py" purpose="source"}

### P2-03 — Reverse-export RMSE uses an undisclosed change of aggregation

Location — `02_results.tex:30`, rendered main p. 6.

The FeederBW reverse-export values reproduce as arithmetic means across six budgets.

| Aggregation | Physical A-optimal | MI |
|---|---:|---:|
| Arithmetic mean | 7.3874 | 7.8961 |
| Trapezoidal interval-weighted mean | 6.9500 | 7.4206 |

The printed **7.39 versus 7.90 kW** is numerically correct. The preceding comparisons explicitly use trapezoidal interval weighting, so the export clause should identify its equal-budget averaging convention.

The 6/6 export wins on rotation 0 remain correct.

Source: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/feederbw_L0/phase2b_results.json" purpose="source"}

### P2-04 — The 28 analysis panels are described as 28 physical networks

Location — `main.tex:24` and `03_discussion.tex:3`.

The abstract and opening Discussion sentence use “28 networks” and “28 physical networks.” Table S1 establishes 28 **analysis panels**, including two LamaH-CE quality masks, two FeederBW channels and three meteorological fields sharing the same 348 stations.

Use “28 analysis panels” consistently. The existing Introduction and Table S1 already provide the appropriate terminology.

## 2. Prior Round 4 P1 closures

| Finding | Verdict | Independent verification |
|---|---|---|
| N03 | **CLOSED** | Sparse-budget gain shares restricted to Ohio and LamaH-CE. FeederBW overall improvement and sparse-budget deterioration correctly distinguished. |
| N04 | **CLOSED** | Introduction explicitly separates routed USGS/LamaH-CE networks from unrouted French Hub'Eau. |
| R01 | **CLOSED** | Figure headers, geographic inputs, rendered maps and caption agree. Australian geography shows bounding extent only. |

### N03 — Placement reconstruction

Recomputed from Batch 004 rotation-level RMSE records using trapezoidal integration over achieved budgets.

| Panel | 5–70% improvement | 5–20% improvement | Sparse share of overall gain |
|---|---:|---:|---:|
| Ohio | 21.8073% | 43.3397% | 63.4603% |
| LamaH-CE | 28.9270% | 49.2720% | 57.4760% |
| FeederBW P | 0.3605% | −0.9560% | Negative |

FeederBW independently reproduced:

- Overall — **4.956731 versus 4.974663 kW**, winning 4/6 budgets.
- Sparse — **5.453677 versus 5.402034 kW**.
- Reverse export — 6/6 wins on rotation 0.

The river placement results also reproduce at 12/12 rotation-averaged budgets and 34/36 individual rotation–budget cells. Standardized placement reproduces at 11/12 and 28/36, respectively.

### R01 — Rendered Figure 1

**Pagination correction:** Figure 1 appears on **page 5** of the committed Round 5 PDF. Page 4 was its Round 4 location.

The rendered geographic headers correctly distinguish:

| Panel | Plotted | Unplotted or extent-only |
|---|---|---|
| North America | PeMS, EPA, TAMU | USGS rivers |
| Europe | WebTRIS, EEA, SimBench | Rivers and FeederBW |
| Australia | Geographic bounding rectangle | Individual station locations |

The caption correctly describes repository geographic footprints and distinguishes them from post-eligibility station rosters.

Source: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/scripts/generate_fig1_framework.py" purpose="source"}

## 3. Round 5 numerical and methodological verification

### 3.1 Development physical alignment — PASS

The Methods description agrees with `phase2c_controls.py:727–764, 825–872, 1463–1465`, `phase2a.py:60–63` and the spectral implementation.

Verified causal gap filling, training-derived standardization, fixed training \(K_{\mathrm{optw}}\), fractional boundary-eigenspace allocation, weighted rewiring, component and degree preservation, 10 proposals per eligible edge, 25 controls and the \(10^{-12}\) adverse tie convention.

| Statistic | Recomputed result |
|---|---:|
| Development entries | 20 |
| Graph-equipped entries | 19 |
| Positive retention gains | 19/19 |
| Rank 1/26 | 16/19 |
| Minimum empirical probability | 0.03846154 |
| FeederBW S | Rank 3, +1.56651 pp |
| FeederBW P | Rank 5, +0.81252 pp |
| EPA California | Rank 6, +0.90251 pp |
| SimBench L0 | Rank 1, +0.09239 pp |

The distinction from frozen hydrological \(Q_1\) is correct. The latter uses spatial residuals, positive eigenmodes and a separate matched-rewiring procedure.

Sources: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/l0_l1_20panel_compact_summary.json" purpose="source"} :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/sensingcompress/v2/phase2c_controls.py" purpose="source"}

### 3.2 Cross-domain spectrum and Texas decomposition — PASS

| Claim | Archived result | Verdict |
|---|---|---|
| TAMU voltage effective rank | 73.022857 | PASS |
| TAMU voltage bandwidth | 1,761/2,000 = 0.8805 | PASS |
| TAMU voltage physical RMSE reduction | 75.1100% | PASS |
| TAMU load effective rank | 9.170809 | PASS |
| TAMU load raw → standardized → adaptive | 982 → 154 → 119 | PASS |
| TAMU load physical-only bandwidth | 1,008 | PASS |
| FeederBW bandwidth fraction | 0.7900–0.8150 | PASS |
| Air-quality bandwidth fraction | 0.7123–0.8545 | PASS |

The Texas voltage fraction exceeds every lower-scale air-quality entry. The revised within-domain heterogeneity interpretation is supported.

The distinction between the equal-weight standardized bandwidth and the physical-only bandwidth is also correct.

### 3.3 D4 reconstruction — PASS

I reconstructed all 12 panel–budget comparisons from the per-fit provenance and rotation-level linear baseline records.

- **756** unique GPU fit configurations.
- **672** new fits and **84** exact GPU repeats.
- All 84 repeats matched RMSE and stopping epoch exactly.
- All 84 corresponding CPU checks matched stopping epochs.
- Maximum CPU–GPU absolute RMSE difference was **0.000257282**.

| Panel | Two-hop penalty vs better linear | Two-hop penalty vs unrestricted softmax |
|---|---:|---:|
| LamaH-CE | +48.2–94.9% | +45.75–92.04% |
| PeMS | +17.2–26.1% | +6.59–18.75% |
| EPA California | +1.6–4.0% | +0.19–1.79% |
| FeederBW P | +21.4–45.4% | +9.83–31.12% |

All eight reported ranges reproduce.

**LamaH-CE fallback counts**

| Budget | Rotation 0 | Rotation 1 | Rotation 2 | Combined |
|---:|---:|---:|---:|---:|
| 88 | 41 | 37 | 44 | 122/264 |
| 175 | 20 | 21 | 18 | 59/264 |
| 437 | 6 | 6 | 4 | 16/264 |

The signed-readout model wins 5/12 cells. D3 beats every neural variant in all six EPA and FeederBW cells. The rendered Figure 2d correctly discloses its four-variant subset and +25% colour saturation.

Sources: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c2_option_a_d4_per_fit_provenance.json" purpose="source"} :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c2_auxiliary_metadata_export.json" purpose="source"}

### 3.4 Australia and hydrology — PASS except P2-01 and P2-02

**Australian observations**

| Quantity | Verified count |
|---|---:|
| Source reports | 9,119,229 |
| Temperature observed cells | 2,802,368 |
| Pressure observed cells | 2,801,900 |
| Wind observed cells | 2,788,439 |
| Total observed field cells | **8,392,707** |

The distinction between reports and field cells is correct.

**Australian engineering outcomes**

- G1 selected fusion only for temperature. Mean gain **+0.0002413684**.
- G2 standardized improvement **+0.311%**, physical improvement **−0.206%**.
- G4 selected redundancy 0.20 for wind in all three rotations and zero for pressure and temperature. Mixed gain **+0.0008586313**, normal penalty **−0.0008729698**.
- All four engineering failure outcomes remain supported.

The strict-pressure 18/18 crossings, wind 0/36 hits and 99.97% wind Brier attribution also reproduce.

**CONUS directed reconstruction**

| Quantity | Verified result |
|---|---:|
| Downstream standardized NRMSE | 386.629164 |
| Common-mode standardized NRMSE | 305.445999 |
| Absolute difference | +81.183164 |
| Relative deterioration | +26.578565% |
| Positive HUC-2 deletion differences | 18/18 |
| Minimum, deleting HUC-12 | +50.221851 |
| Maximum, deleting HUC-03 | +87.222579 |

The manuscript correctly separates the full-sample comparison from deletion sensitivity.

The six physical-control comparisons reproduce, including 993/1,000 favourable bootstrap draws against symmetrization and 1,000/1,000 against each remaining control.

**Operational reliability**

| Panel | Pooled failure rate | Repeated 30-day failure rate |
|---|---:|---:|
| Australian pressure | 2.78% | 11.03% |
| Australian temperature | 0.00% | 9.98% |
| Australian wind | 0.00% | 10.65% |
| LamaH-CE | 0.00% | 5.28% |
| Ohio | 38.24% | 29.90% |
| CONUS | 75.00% | 51.79% |
| Mississippi | 77.78% | 54.48% |
| France | 71.43% | 57.14% |

Both directions of the timescale shift are accurately described. The previous overgeneralization is closed.

Source: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/results/stage2_eval/tier2b_evaluation_summary.json" purpose="source"}

### 3.5 Forecasts, supplementary tables and economics — PASS

Additional independent checks confirmed:

- Primary L2 JLL **0.763021 versus 1.934364**, a 60.6% reduction.
- All **144/144** primary slice–comparator–metric comparisons favour the structural model.
- Retrospective EPA JLL **0.221045** and Brier **0.084890**.
- Australian equal-field JLL **2.486139 versus 2.389583**.
- Hydrological equal-parent JLL **2.117375 versus 1.459394**.
- Six French standardized no-hits account for **66.85%** of French event loss and **92.45%** of French net JLL excess.
- Table S3 and Figure 4a explicitly disclose opposite subtraction conventions. The plotted confidence intervals correctly reverse their endpoints.
- Table S7B's **“Matches warm-up?”** header agrees with the implementation.
- All 12 Table S8 scenarios reproduce from the executable `DEFAULT_UNIT_COSTS`, the assumed retained fraction and the ten-year annualization formula.

The economics module's older introductory prose contains different illustrative central values. Round 5 correctly uses the executable defaults and identifies its scenarios as assumption-based.

Source: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/sensingcompress/economics.py" purpose="source"}

## 4. Citation and bibliography integrity — PASS

| Check | Result |
|---|---:|
| Citation commands | 47 |
| Individual citation-key occurrences | 89 |
| Unique cited keys | 56 |
| Unique BibTeX entries | 56 |
| Unique compiled bibliography entries | 56 |
| Rendered numbered references | 56 |
| PDF citation destinations | 56 |
| Missing keys | 0 |
| Uncited entries | 0 |
| Duplicate keys | 0 |
| Broken internal PDF destinations | 0 |

Citation order matches first occurrence. Bibliography titles and years correspond to the rendered entries, allowing for mathematical and typographical conversion.

**The requested 56/56 internal reconciliation passes.**

Sources: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/main_singlefile.tex" purpose="source"} :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/references.bib" purpose="source"} :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/main.bbl" purpose="source"}

## 5. Custody, reproducibility, anonymity and immutability — PASS

| Check | Verified result |
|---|---|
| Mandatory Methods disclosure | 677/677 UTF-8 bytes, exactly once |
| Mandatory supplementary disclosure | 750/750 UTF-8 bytes, exactly once |
| Abstract | **143 words** |
| Recursive TeX expansion | Exact byte equality, 105,036 bytes |
| Remaining `\input{}` directives | 0 |
| Three current main PDFs | Byte-identical, 1,373,896 bytes each |
| Main manuscript | 36 pages |
| Supplement | 13 pages |
| PDF author metadata | Empty in both |
| Anonymous presentation | Confirmed |
| Temporary LaTeX build debris | 0 |
| Python scripts inspected | 12 |
| Hardcoded absolute paths | 0 |
| Hand-typed empirical data arrays | 0 |
| In-memory regenerated tables | 9/9 exact matches |
| Regenerated figure/table metrics log | Exact match |

Figure 1 contains deterministic schematic geometry and illustrative curves. These are distinguishable from empirical observations. Geographic coordinates are sourced from committed map assets.

The custody disclosures preserve both acquisition failures, the repeated USGS requests and the single offline scoring attempt.

Sources: :codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/web_attachments/Round17_TierW_Ruling.md" purpose="source"}

:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/main.pdf" purpose="source"}

:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/supplement.pdf" purpose="source"}

### Git immutability

Both requested comparisons were executed against the complete seven-path scope.

| Comparison | Exit code | Stdout bytes | Stderr bytes |
|---|---:|---:|---:|
| Scientific baseline → committed HEAD | 0 | 0 | 0 |
| Scientific baseline → working tree | 0 | 0 | 0 |

No intervening commits modified the protected scientific paths. Existing workflow-state changes are outside those paths.

## 6. Final assessment

**All three prior P1 defects are closed. No P0 or P1 finding remains.** The four P2 corrections concern numerical precision, completeness of engineering criteria, aggregation terminology and the unit of analysis.

The scientific conclusions survive these corrections. No additional experiment or scientific-code modification is indicated.

**Verification boundary.** This audit independently recomputed reported statistics from committed archives and inspected the implementations and rendered documents. It did not rerun the original simulations, repeat external acquisitions, rebuild LaTeX on disk or independently authenticate every publication against external bibliographic databases.

```text
NUMERIC_AUDIT_VERDICT: FAIL
CITATION_AUDIT_VERDICT: PASS
REPRO_AND_ANONYMITY_VERDICT: PASS
P0_COUNT: 0
P1_COUNT: 0
P2_COUNT: 4
```
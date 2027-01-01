# Read-only scientific audit

**Overall verdict: FAIL.** The principal scientific results reproduce, including all three negative hydrological verdicts. I identified numerical discrepancies in the Australian results, two exceptions to the stated sampling design, an incorrect CPU reproducibility claim, and a bibliography year error. The supplementary custody disclosure also fails the required byte-for-byte comparison.

No files were modified. No scientific experiments were rerun.

## 1. Confirmed findings

Paths below are relative to the repository root. Ledger filenames refer to their respective archived `workflow/03_diagnosis/batch_*/results/` directories.

### P0 — Mandatory disclosure compliance

**P0-01 — Supplementary custody quotation differs from the required text.**

| Comparison | Required | Manuscript | Result |
|---|---:|---:|---|
| `Round17_TierW_Ruling.md:39` vs `paper/sections/04_methods.tex:116` | 677 bytes | 677 bytes | PASS |
| `Round17_TierW_Ruling.md:43` vs `paper/supplement.tex:108` | 750 bytes | 748 bytes | FAIL |

The second quotation contains two differences.

| Required source text | Actual LaTeX source |
|---|---|
| `Hub’Eau` | `Hub'Eau` |
| `−999` | `$-999$` |

The scientific meaning is preserved. The explicitly requested byte-level condition fails.

### P1 — Material factual and reproducibility discrepancies

**P1-01 — Australian pooled pressure and temperature failures are incorrectly attributed.**

Locations: `paper/sections/02_results.tex:64,104` and `paper/sections/03_discussion.tex:11`.

| Field | Manuscript | Archived result |
|---|---:|---:|
| Pressure | 0/36 (0.00%) | **1/36 (2.78%)** |
| Temperature | 1/27 (3.70%) | **0/27 (0.00%)** |
| Wind | 0/6 (0.00%) | 0/6 (0.00%) |

Raw evidence: batch 014, `stage2_eval/tier1c_eval_results_summary.json:776–787,1063–1074,1350–1361`.

The actual pooled range is **0.00%–2.78%**, whereas Results and Discussion report 0.00%–3.70%. Supplementary Table S5, line 54, is correct. The abstract's wind result remains correct.

**P1-02 — Exact CPU reproduction of the 84 neural fits is false.**

Location: `paper/sections/02_results.tex:34`.

Independent matching by panel, budget, variant and seed produced:

| Comparison | Exact RMSE matches | Exact stopping-epoch matches |
|---|---:|---:|
| Earlier GPU fits | 84/84 | 84/84 |
| Earlier CPU fits | **0/84** | 84/84 |

The largest absolute CPU discrepancy was **0.0002572816644015319**.

For LamaH-CE, topology-constrained attention, budget 437, seed 20261222:

- GPU RMSE: `7.943581593730069`
- CPU RMSE: `7.943324312065667`

Raw evidence: batch 007, `canary/grouped_d4_canary_lamah.json:1882,3509`, and batch 009, `stage3c2_option_a_d4_per_fit_provenance.json:7371–7375`.

The 756 total fits, 672 novel fits and 84 repeat fits are correct. This discrepancy does not change the reported decoder rankings.

**P1-03 — FeederBW violates the universal 10% held-site formula.**

Location: `paper/sections/04_methods.tex:42`.

For \(N=200\), the stated formula gives 20 held sites in each rotation. The four-channel FeederBW placement and neural experiments used:

| Rotation | Held sites | Candidate sites |
|---|---:|---:|
| 0 | 28 | 172 |
| 1 | 18 | 182 |
| 2 | 18 | 182 |

Raw evidence: batch 009, `stage3c2_option_a_d4_compact_summary.json:59–70`, and batch 005, `feederbw_4ch/placement_orders.json:237,4286,8335`.

The earlier batch-004 FeederBW placement experiment did use 20 held sites per rotation. The discrepancy concerns the universal applicability of the Methods formula.

**P1-04 — SimBench L2 candidate capacity is inconsistent with the stated formula.**

Location: `paper/sections/04_methods.tex:42–47`.

The archived roster records 10,458 eligible sites, 10,456 supported sites and 1,046 held sites per rotation. The stated supported-set subtraction gives:

\[
10,456-1,046=9,410.
\]

The archived operational audit records **9,411** candidates.

Raw evidence: batch 008, `stage3b_roster_summary.json:219–222,402–416`, and batch 009, `stage3c_q3_and_tamu_audit.json:2085`.

The reported eligibility and supported-site counts themselves are correct. The candidate-count discrepancy remains unresolved within the permitted JSON evidence.

**P1-05 — Incorrect publication year for `paredesahumada2025`.**

Location: `paper/references.bib:488–495`, specifically line 492.

The bibliography gives 2025. The published article is dated **10 March 2026**, *Measurement*, volume 264, article 120123. The DOI is correct.

Both the [publisher record](https://www.sciencedirect.com/science/article/abs/pii/S0263224125034827) and the [authors’ institutional publication record](https://sans.ac.upc.edu/node/286) establish 2026.

### P2 — Precision and citation discrepancies

**P2-01 — Two Australian event-loss differences were calculated from rounded operands.**

Locations: `paper/sections/02_results.tex:62` and `paper/sections/03_discussion.tex:7`.

| Field | Independently calculated | Correct four-decimal value | Reported |
|---|---:|---:|---:|
| Pressure | +0.633240847607 | **+0.6332** | +0.6333 |
| Temperature | +0.521135006259 | **+0.5211** | +0.5212 |
| Wind | −0.790914573673 | −0.7909 | −0.7909 |

These calculations use the 108 frozen predictions from batch 013, `tier1a_freeze_diagnostics_compact.json:865` onward, and the observed event classes in batch 014.

The aggregate decomposition remains correct.

**P2-02 — Incomplete canonical author initials for `daviskahan1970`.**

Location: `paper/references.bib:435`.

The entry gives `Kahan, W.`. Crossref and [Berkeley's faculty publication record](https://www2.eecs.berkeley.edu/Pubs/Faculty/kahan.html) identify the author as **W. M. Kahan**. The DOI, title, year, venue, pagination and mathematical attribution are correct.

**P2-03 — Citation scope for `marisca2022`.**

Location: `paper/sections/01_introduction.tex:5`.

The citation is grouped under inductive spatiotemporal graph neural kriging. The [published Marisca et al. paper](https://proceedings.neurips.cc/paper_files/paper/2022/file/cf70320e93c08b39b1b29a348097a376-Paper-Conference.pdf) evaluates sparse-observation imputation using point and block missingness. Its reported experiments do not establish inductive reconstruction at previously unseen stations.

The accompanying `wu2021` and `cini2022` references provide relevant evidence for unseen-location reconstruction.

## 2. Numerical verification

### Abstract — PASS

`paper/main.tex:24` contains **135 words** treating the LaTeX nonbreaking space as a word separator. Counting hyphen-separated components individually gives 142. Both counts satisfy the 150-word limit.

Every abstract number agrees with the archived evidence, including the 28-panel inventory, five domains, three continents, site range, five development networks, 60.6% reduction, Australian station count, continental gauge count, physical NRMSE, wind failures and four-panel hydrological failure range.

### Development and L2 scale-out — PASS

| Quantity | Independent result |
|---|---:|
| Structural JLL | 0.763020725135 |
| Event loss | 0.249696535504 |
| Positive hits | 82/180 |
| Hit-only conditional mean | 1.126809196753 |
| Conditional contribution | 0.513324189632 |
| Parent-macro conditional mean | 1.157315801382 |
| Constant-fraction JLL | 1.934363532274 |
| Size-only hazard JLL | 2.476904523848 |
| Structural Brier | 0.086401987880 |
| Constant-fraction Brier | 0.324668826955 |
| Relative JLL reduction | 60.5544298% |
| Retrospective EPA JLL | 0.221044558576 |

All 12 primary slices beat all six nulls on both metrics. All 144 individual comparisons agree with Table S7.

The six Option B calibration rows also agree.

| L2 panel | Blocks | Horizon matched | FF | FA |
|---|---:|---|---:|---:|
| EEA | 6 | No | 0/0 | 0/0 |
| WebTRIS | 6 | Yes | 0/33 | 0/33 |
| CONUS | 6 | No | 0/15 | 9/24 |
| TAMU | 6 | Yes | 0/3 | 0/3 |
| SimBench | 6 | Yes | 0/36 | 0/36 |
| EPA retrospective | 6 | No | 0/0 | 9/9 |

The five primary panels total **0/87 FF and 9/96 FA**.

The earlier representation, physical placement, standardized placement, reverse-export, decoder-ranking and CONUS variance-concentration results also agree at reported precision, subject to P1-02–04.

### Blind Australia — WARN

The acquisition and forecast ledgers confirm:

- 348 stations, 8,768 ticks, 1,096 days and **9,119,229 records**.
- Four of four held-out anomaly contrasts and both training-rank contrasts, with five of six raw contrasts.
- JLL of 2.486138930215 against 2.389582683676 and 2.375398613573.
- Event penalty +0.121153760064 and conditional contribution −0.024597513525, giving **+0.096556246539** net excess.
- Nine physical wind targets accounting for 99.9726466% of wind Brier loss.
- All 18 strict pressure crossings at 10–15 stations, against lower forecast bounds of 62–219.

| Engineering metric | Verified value |
|---|---:|
| G1 fusion gain | +0.000241368416 |
| G1 native gaps, pressure/temperature/wind | 0.288804 / 0.154769 / 0.258888 |
| G2 standardized gain | +0.310823% |
| G2 physical gain | −0.205765% |
| G3 equal-field FF | 10.553841% |
| G3 pooled FF | 263/2,484 = 10.587762% |
| Success coverage | 86.117308% |
| Declaration rate | 63.888889% |
| G4 mixed gain | +0.000858631341 |

Wind's 23/216 complete-block failures and 11/78 failures through 25 January 2023 are correct. The resulting lower bound is 5.092593%.

The post hoc passing-alternative partitions are correct at 123/143, 81/97 and 20/23.

The remaining discrepancies are P1-01 and P2-01.

### Frozen hydrology — PASS

The primary JLLs reproduce as **2.117375358598, 1.459394166507 and 2.978718131870**. The primary analysis contains 60/72 scorable targets, 14 physical hits and 30/30 standardized no-hits.

The French six-target diagnostic independently reproduces:

| Quantity | Raw value |
|---|---:|
| Structural event loss | 45.313133745311 |
| Constant-fraction event loss | 10.394563410259 |
| Net excess | 34.918570335052 |
| Share of French JLL excess | 92.453955% |
| Share of French event loss | 66.846283% |

**M2:** All six physical comparator values, relative gains, bootstrap counts and all 12 CONUS confidence intervals in Table S3 agree.

The standardized losses are 386.629163849339 downstream, 305.445999397313 common mode, and 380.803131182549 reversed. Both reported harm percentages are correct.

All 18 HUC-2 deletions preserve a positive gap, ranging from 50.221851305717 to 87.222578954082. Independently recalculated topology ranks are 17/26 for CONUS and 1/26 for each regional panel.

**G3:** All 35 policy rows reproduce.

| Panel | Option B FF | Passing alternative | No passing budget |
|---|---:|---:|---:|
| CONUS | 348/672 | 231 | 117 |
| France | 96/168 | 37 | 59 |
| Mississippi | 353/648 | 183 | 170 |
| Ohio | 244/816 | 193 | 51 |
| LamaH-CE | 38/720 | 29 | 9 |

The four-panel range, LamaH-CE maximum-envelope absolute pass, French 36/36 identical **effective** actions, and both undefined comparator gains are correct.

All three primary hydrological failures are supported.

## 3. Mathematical consistency

The following derivations are mathematically correct under their stated assumptions:

- Strong-coupling spectral separation and the \(1-1/L\) compressibility floor.
- Davis–Kahan projection bound and sufficient coupling threshold.
- Isotropic expected-energy ratio \(k/N\).
- First-hit probability identity and its upper and lower bounds.
- Covariance-mismatched linear-risk decomposition.
- Event-loss and conditional-budget decomposition.
- Post hoc failure-partition identities.

The two empirical sampling-design inconsistencies are recorded separately in P1-03 and P1-04.

## 4. Bibliography and citation audit

**All 49 references exist.**

| Check | Result |
|---|---:|
| Bibliography entries | 49 |
| Unique bibliography keys | 49 |
| Citation-key occurrences | 78 |
| Unique cited keys | 49 |
| Undefined keys | **0** |
| Uncited entries | **0** |
| Duplicate bibliography keys | **0** |

The metadata comparison covered DOI registration records and publication records for entries without DOIs. Citation context was checked against the associated manuscript claims.

### Newly added and updated references

| Key | Finding |
|---|---|
| `daviskahan1970` | Minor author-initial discrepancy. [SIAM](https://epubs.siam.org/doi/10.1137/0707001) |
| `soleribalta2013` | Correct. [Article](https://doi.org/10.1103/PhysRevE.88.032807) |
| `manohar2018` | Correct. [Authors and QR methodology](https://arxiv.org/abs/1701.07569) |
| `chamon2018` | Correct. [Article](https://doi.org/10.1109/TSP.2017.2755586) |
| `wu2021` | Correct. [AAAI](https://doi.org/10.1609/aaai.v35i5.16575) |
| `paredesahumada2025` | **Incorrect publication year. 2026.** [Publisher](https://www.sciencedirect.com/science/article/abs/pii/S0263224125034827) |
| `pearse2020` | Correct. [PLOS ONE](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0238422) |
| `nrc2004` | Correct. [National Academies](https://www.nationalacademies.org/publications/10967) |
| `menne2024` | **2023 is supported** by [NOAA's recommended dataset citation](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc%3AC01688/html). |

For `menne2024`, the DataCite registration reports 2024, while NOAA explicitly recommends 2023. I accept the manuscript's 2023 citation.

The remaining entries have no identified material bibliographic discrepancy beyond the `marisca2022` citation-scope issue.

## 5. Regeneration, anonymity and immutability

### Regeneration

All requested scripts were inspected. Regeneration used in-memory output interception with Python bytecode generation disabled.

| Artifact | Result |
|---|---|
| Table 1 | Exact match |
| Supplementary Tables S1–S7 | 7/7 exact matches |
| Figure PDFs | 5/5 byte-identical |
| Figure PNGs | 5/5 byte-identical |
| Figure 1 SVG | Identical after CRLF/LF normalization |

Across the 11 scripts, I found **zero hardcoded absolute local paths and zero hand-typed empirical result arrays**. Schematic coordinates, plotting positions, axis ticks and declared operating thresholds were distinguished from empirical arrays.

### Blind anonymity

The scan covered all 14 LaTeX files, the bibliography and all 11 Python scripts.

- No identifying manuscript author names, personal emails, usernames or local machine paths found.
- No raw `t51243`–`t51247` identifiers found.
- No specified internal process tags found in manuscript prose.
- The `Round17` occurrences in four scripts are relative references to the required archived JSON.
- `paper/main.tex:21` contains only the anonymous correspondence placeholder.

### Scientific-code immutability

Baseline commit: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`

Current HEAD: `419ce27419300e8ee271a2e873b1e02ad248ad73`

| Git comparison | Exit code | Diff bytes |
|---|---:|---:|
| `sensingcompress scripts configs docs tests` | 0 | **0** |
| `manuscript submission_sn` | 0 | **0** |

No untracked, non-ignored files were found in those protected directories. The legacy trees contain 80 and 42 tracked files respectively. The new `paper/` directory remains untracked.

## Audit limitations

This audit verifies consistency against the specified archived JSONs. It does not independently recreate provider observations, model training, individual bootstrap draws or scientific scoring runs. Some implementation parameters, including detailed neural optimizer settings, hazard regularization and calibration construction, cannot be independently established from the compact JSONs alone.

The numerical and reproducibility failures above are supported by direct comparisons. They do not overturn the three negative hydrological conclusions or the Australian wind reliability finding.

```text
NUMERIC_AUDIT_VERDICT: FAIL
CITATION_AUDIT_VERDICT: FAIL
REPRO_AND_ANONYMITY_VERDICT: FAIL
P0_COUNT: 1
P1_COUNT: 5
P2_COUNT: 3
```
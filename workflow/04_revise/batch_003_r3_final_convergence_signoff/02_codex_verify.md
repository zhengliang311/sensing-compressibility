# Round 3 read-only verification audit

**Overall verdict: FAIL.** All nine original Round 2 findings have been corrected. However, independent verification identified six additional P1 discrepancies and three P2 precision issues preventing full acceptance.

The corrected empirical results reproduce. The bibliography passes. Scientific code remains unchanged.

**No files were modified, no experiments were rerun, and no server data were downloaded.**

## 1. Round 2 finding closure

| Finding | Verification | Verdict |
|---|---|---|
| P0-01 | Both mandatory custody quotations match exactly | PASS |
| P1-01 | Australian pooled failure attribution and range corrected | PASS |
| P1-02 | GPU and CPU reproducibility accurately distinguished | PASS |
| P1-03 | FeederBW grouped rotations correctly reported | PASS |
| P1-04 | SimBench supported candidate capacity reconciled | PASS |
| P1-05 | Paredes-Ahumada publication year corrected to 2026 | PASS |
| P2-01 | Australian event-loss differences computed from unrounded probabilities | PASS |
| P2-02 | Kahan's initials corrected to W. M. | PASS |
| P2-03 | Marisca citation correctly scoped to graph imputation | PASS |

**Original findings closed: 9/9.**

## 2. Additional findings requiring correction

### P1-01 — Incorrect graph-layer construction description

[04_methods.tex:27](paper/sections/04_methods.tex#L27) attributes the 64-neighbour absolute-correlation screening procedure to the linear correlation graph.

The implementation constructs the Pearson graph directly from the full correlation matrix, retaining the eight highest positive neighbours before maximum-weight symmetrization. The absolute-correlation screen augmented with physical edges applies to the mutual-information and lagged-association layers.

Both dense and sparse implementations confirm this distinction.

Evidence: [representation.py:146–159](sensingcompress/v2/representation.py#L146), [representation.py:246–264](sensingcompress/v2/representation.py#L246).

### P1-02 — Universal spatial stratification remains incorrect

[04_methods.tex:42](paper/sections/04_methods.tex#L42) correctly reports the FeederBW and SimBench exceptions, but still describes every network's held-out rotations as spatially stratified.

Three primary L2 panels used seeded sampling from previously unused targets.

| Panel | Eligible | Novel targets | Held per rotation |
|---|---:|---:|---:|
| EEA Europe | 725 | 357 | 73 |
| WebTRIS | 6,080 | 2,975 | 608 |
| USGS CONUS | 7,780 | 5,272 | 778 |

Their selection procedure shuffles eligible groups without geographic stratification.

Evidence: [build_stage3b_roster_and_crosswalk.py:165–175](scripts/v2/build_stage3b_roster_and_crosswalk.py#L165), [exposure_ledger.py:489–535](sensingcompress/v2/exposure_ledger.py#L489), batch 008 `stage3b_roster_summary.json:313–365`.

### P1-03 — D3 missing-lag preprocessing is incorrectly described

[04_methods.tex:57](paper/sections/04_methods.tex#L57) states that missing lagged inputs are zero-filled.

The implementation constructs historical features using the most recent available observation, initialized from the training history. The zero placeholder applies to missing instantaneous inputs before conditional completion.

The reported lag set \(\{1,2,4\}\) is correct.

Evidence: [decoders.py:122–132](sensingcompress/v2/decoders.py#L122), [decoders.py:219–231](sensingcompress/v2/decoders.py#L219).

### P1-04 — D4 graph bias uses the physical graph

[04_methods.tex:57](paper/sections/04_methods.tex#L57) describes a multilayer adjacency bias.

The actual seven-variant experimental runner constructs its Laplacian from `first.W_phys`. The neural implementation extracts the nonnegative negative-Laplacian entries and scales retained-site adjacency by twice the reciprocal row maximum.

The signed-readout coefficient, centring operation and unit-row-sum property are correct.

Evidence: [run_phase2c_prescale_diagnostics.py:364–399](scripts/v2/run_phase2c_prescale_diagnostics.py#L364), [transformer_d4.py:42–78](sensingcompress/v2/transformer_d4.py#L42).

### P1-05 — Supported-site denominators remain inconsistent

[04_methods.tex:5–15](paper/sections/04_methods.tex#L5) defines \(N\) as the eligible-site count and uses it throughout the variance-concentration formula. The implementation computes concentration over supported sites.

[04_methods.tex:61](paper/sections/04_methods.tex#L61) also defines standardized RMSE over every held site with observations. The implementation additionally requires positive training target variance.

SimBench L2 makes this distinction material because its eligible and supported populations differ.

The standardized scoring set should be

\[
H_r^{\mathrm{std}}(W)
=\{i\in H_r:n_i(W)>0,\ \sigma_i^2>0,\ i\in\mathcal V_{\mathrm{sup}}\}.
\]

Evidence: [phase2c_controls.py:22–37](sensingcompress/v2/phase2c_controls.py#L22), [phase2c_controls.py:1343–1359](sensingcompress/v2/phase2c_controls.py#L1343), [phase2a.py:168–186](sensingcompress/v2/phase2a.py#L168).

### P1-06 — Folder-wide blind anonymity fails

The requested manuscript sources, bibliography, generators and current submission PDFs pass the identity scan.

The broader `paper/` directory contains identifying information.

| File | Finding |
|---|---|
| `paper/main.log:12` | Local Windows username and installation path |
| `paper/supplement.log:9` | Local Windows username and installation path |
| Seven additional compilation logs | Local username and paths |
| `paper/paper_source_and_bib.txt:827–831` | Raw job identifiers `t51243`–`t51247` |
| `paper/DISTRIBUTION_PROFILE.md:43` | Raw job identifier |
| `paper/PAPER_ACCEPTANCE_CONTRACT.md:10` | Raw job identifier |

The anonymous correspondence placeholder in `main.tex:21` is acceptable.

The submission package should exclude these compilation logs, historical exports and internal planning documents.

### P2 precision findings

| ID | Location | Finding |
|---|---|---|
| P2-01 | [04_methods.tex:27](paper/sections/04_methods.tex#L27) | The 95% bandwidth implementation expands through the complete boundary eigenvalue tie block. The manuscript describes only the first cumulative-energy crossing. See [representation.py:531–546](sensingcompress/v2/representation.py#L531). |
| P2-02 | [supplement.tex:86](paper/supplement.tex#L86) | Sampling without replacement applies to training **rows**. Identical mask patterns can recur among those rows. The main Methods formulation is correct. |
| P2-03 | [04_methods.tex:106](paper/sections/04_methods.tex#L106) | Australian comparator feasibility checks FF and FA jointly for both policies before calculating gains. Minimum counts and boundary coverage enter the primary policy's separate pass criterion. Hydrology incorporates those requirements into comparator feasibility. See [phase2d_e1_harness.py:839–852](sensingcompress/v2/phase2d_e1_harness.py#L839) and [943–948](sensingcompress/v2/phase2d_e1_harness.py#L943). |

These precision issues do not change the archived Australian or hydrological verdicts.

## 3. Byte-exact custody disclosures — PASS

Direct comparison used the UTF-8 quotation payload after removing the Markdown blockquote prefix and line terminator. No content normalization was applied.

| Required source | Current destination | Required bytes | Actual bytes | Result |
|---|---|---:|---:|---|
| `Round17_TierW_Ruling.md:39` | [04_methods.tex:115](paper/sections/04_methods.tex#L115) | 677 | 677 | Exact |
| `Round17_TierW_Ruling.md:43` | [supplement.tex:111](paper/supplement.tex#L111) | 750 | 750 | Exact |

Both `Hub’Eau` and `−999` retain their required Unicode characters.

**Total differing bytes: 0.**

## 4. Numerical verification

### Australia — PASS

Independent calculation from the 108 frozen batch-013 predictions and batch-014 observed outcomes gives:

| Field | Pooled failures | Failure rate | Event-loss difference |
|---|---:|---:|---:|
| Pressure | 1/36 | 2.78% | +0.633240847607 |
| Temperature | 0/27 | 0.00% | +0.521135006259 |
| Wind | 0/6 | 0.00% | −0.790914573673 |
| Equal-field mean | | | **+0.121153760064** |

All four displayed event-loss values round correctly.

The pooled Australian range is **0.00%–2.78%**. Mississippi's separate remainder result remains **1/27 = 3.70%**.

Verified against [Results](paper/sections/02_results.tex#L62), [Discussion](paper/sections/03_discussion.tex#L7), [Table S5](paper/tables/si_table_s5_australia.tex#L54) and [Table S4](paper/tables/si_table_s4_g3_hydrology.tex#L58).

### Neural reproducibility — PASS

Independent matching by panel, budget, variant and seed reproduced the following results.

| Comparison | Exact RMSE matches | Matching stopping epochs | Maximum absolute RMSE difference |
|---|---:|---:|---:|
| Earlier GPU | 84/84 | 84/84 | 0.0 |
| Earlier CPU | 0/84 | 84/84 | 0.0002572816644015319 |

The reported CPU bound of \(2.6\times10^{-4}\) is correct.

The archived decomposition of **756 total fits, 672 novel fits and 84 repeats** is correct.

### FeederBW and SimBench — PASS

All four FeederBW placement channels independently confirm held counts of **28, 18 and 18**, consistent with the neural experiment's rotation records.

SimBench L2 has 10,458 eligible sites, 10,456 supported sites and 1,046 eligible held targets in rotation 0. Its archived capacity satisfies

\[
10,456-(1,046-1)=9,411.
\]

The updated candidate-capacity explanation is consistent with the roster and operational ledger.

### L2 calibration and Table S7B — PASS

I evaluated the pinned `calendar_plan` implementation using each panel's archived training dates and sampling frequency.

| Panel | Replay width | Validation | Equal width | FF | FA |
|---|---:|---:|:---:|---:|---:|
| EEA | 2,504–2,505 hours | 365 d | No | 0/0 | 0/0 |
| WebTRIS | 3 d | 21 d | Yes | 0/33 | 0/33 |
| USGS CONUS | 104–105 d | 365 d | No | 0/15 | 9/24 |
| TAMU | 13 d | 92 d | Yes | 0/3 | 0/3 |
| SimBench | 13 d | 92 d | Yes | 0/36 | 0/36 |
| EPA retrospective | 2,504–2,505 hours | 365 d | No | 0/0 | 9/9 |
| **Five primary panels** | | | | **0/87** | **9/96** |

The approximate day ranges in [Table S7B](paper/tables/si_table_s7_l2_slices_and_crosswalk.tex#L35) are consistent with the computed widths. The width indicator compares calibration blocks with the warm-up interval. Retrospective EPA is correctly excluded.

### Other requested Methods checks

| Description | Result |
|---|---|
| Bounded causal carry-forward and observed-mean fallback | PASS |
| Completed-prefix centring and observed training standard deviation | PASS |
| Minimum observations, coverage and chronological support | PASS at reported precision |
| Log-normal references use \(N_{\mathrm{sup}}\) | PASS |
| Structural and size-only hazards use \(C\) | PASS |
| Fold standardization, ridge coefficient and log-scale bounds | PASS |
| Six candidate layer blends and sequential covariance selection | PASS |
| Uncentred recent-to-cumulative RMS activity ratio | PASS |
| Main Methods 25-row mask sampling, seed and fallback | PASS |
| Median activity split and regime-specific maximum | PASS |
| External 210-day calibration schedule | PASS |
| Historical ceiling and canonical capacity budget grids | PASS |

## 5. Three-layer bibliography audit — PASS

The audit covered source resolution, external publication metadata and manuscript citation context.

| Check | Result |
|---|---:|
| Bibliography entries | 49 |
| Unique keys | 49 |
| Citation occurrences | 78 |
| Unique cited keys | 49 |
| Rendered bibliography entries | 49 |
| Undefined keys | **0** |
| Uncited entries | **0** |
| Duplicate keys | **0** |

Publication metadata was checked using DOI registration records and publication records for the remaining references.

- `paredesahumada2025` correctly reports **2026**, volume 264, article 120123. [Institutional publication record](https://sans.ac.upc.edu/node/286)
- `daviskahan1970` correctly identifies **Kahan, W. M.** [Berkeley faculty publication record](https://www2.eecs.berkeley.edu/Pubs/Faculty/kahan.html)
- `menne2024` correctly reports **2023** and specifies the Australian fixed-land-station subset for 2018–2024. [NOAA recommended citation](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc%3AC01688/html)
- `marisca2022` is correctly attributed to spatiotemporal graph imputation. [NeurIPS publication](https://proceedings.neurips.cc/paper_files/paper/2022/hash/cf70320e93c08b39b1b29a348097a376-Abstract-Conference.html)

No remaining material bibliography discrepancy was identified.

## 6. Regeneration and scientific immutability

### Regeneration — PASS

All 11 Python scripts were inspected. Both generator entry points completed using in-memory output interception with filesystem writes disabled.

| Artifact | Result |
|---|---|
| Table 1 | Byte-identical |
| Tables S1–S7 | 7/7 byte-identical |
| Figure PDFs | 5/5 byte-identical |
| Figure PNGs | 5/5 byte-identical |
| Figure 1 SVG | Identical after CRLF/LF normalization |
| Figure/table metrics | Byte-identical |
| Generator return code | 0 |
| NaNs in generated outputs | 0 |
| Hardcoded absolute local paths | 0 |
| Hand-typed empirical arrays | 0 |

Plotting coordinates, tick positions, schematic graphics and prescribed thresholds were correctly distinguished from empirical results.

### Scientific-code immutability — PASS

- Baseline commit `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`
- Current HEAD `419ce27419300e8ee271a2e873b1e02ad248ad73`

The combined Git comparison across `sensingcompress`, `scripts`, `configs`, `docs`, `tests`, `manuscript` and `submission_sn` returned:

| Check | Result |
|---|---:|
| Git exit code | 0 |
| Binary diff bytes | **0** |
| Untracked non-ignored protected files | **0** |

The new `paper/` directory remains untracked.

## Audit limitations

This audit verifies archived scientific evidence, implementation fidelity, bibliography records and reproducible manuscript artifacts. It does not independently retrain models, reacquire provider observations or recreate the original scientific experiments. Regeneration was performed in memory to preserve the read-only requirement.

The outstanding findings concern methodological descriptions and folder-wide anonymity. I found no evidence that they reverse the corrected Australian results or the three negative hydrological conclusions.

## Structured closing verdict

Counts below represent outstanding Round 3 findings. All nine original Round 2 findings are closed.

```text
NUMERIC_AUDIT_VERDICT: FAIL
CITATION_AUDIT_VERDICT: PASS
REPRO_AND_ANONYMITY_VERDICT: FAIL
P0_COUNT: 0
P1_COUNT: 6
P2_COUNT: 3
```


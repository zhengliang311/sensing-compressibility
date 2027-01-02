# Round 5 — Final Delta Verification

**Overall verdict: PASS for committed HEAD.** All eight prior findings are closed. The inline float placement is correct, and no scientific, numerical, citation or anonymity regressions were identified.

- **Audited HEAD:** `02251676923edc6e08d724956d97216b473bef74`
- **Confirmed parent:** `a93ecce12c77f16b8e4e1d49cca2b5241ae417cd`
- **Scientific baseline:** `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`
- **Audit mode:** Strictly read-only. No repository files modified.

## 1. Prior Codex findings

| Finding | Verification | Verdict |
|---|---|---|
| P2-01 / P2-E | §2.6 and rendered p. 14 report **47.3%**. Zero remaining 47.4% occurrences. | **CLOSED** |
| P2-02 / P1-B | §4.3, rendered pp. 26–27, contains all requested G1, G2 and G4 acceptance conditions. | **CLOSED** |
| P2-03 | §2.2, rendered p. 6, explicitly identifies the equal-budget arithmetic mean of **7.39 versus 7.90 kW**. | **CLOSED** |
| P2-04 / P1-A | Abstract and Discussion opening both use **28 analysis panels**. Abstract contains 145 words. Introduction and Table S1 agree. | **CLOSED** |

### Independent numerical reconstruction

The committed Australian evaluation results reproduce the following counts.

| Field | Option B | Historical replay |
|---|---:|---:|
| Pressure | 143/1,296 | 177/1,296 |
| Temperature | 97/972 | 249/972 |
| Wind | 23/216 | 45/216 |
| Equal-field mean | 10.55384088% | 20.03600823% |

\[
100\left(1-\frac{0.10553840877914951}
{0.20036008230452676}\right)
=47.32563115\%.
\]

The corrected **47.3%** is exact to one decimal place.

The FeederBW rotation-0 reverse-export results independently reproduce arithmetic means of **7.387435 versus 7.896120 kW**, with physical A-optimal placement winning all six budgets.

### Acceptance-rule reconciliation

| Test | Verified implementation and manuscript conditions |
|---|---|
| G1 | Strictly positive held-out gains in ≥2 fields and mean gain ≥0.02 across all three fields. |
| G2 | Both services against their strongest comparator, ≥5% mean reduction, ≥2 improved fields and ≤5% degradation in every field. |
| G4 | Distinct positive redundancy in every field and rotation, mean outage-family gain ≥0.02, normal penalty ≤0.01 and minimum family gain ≥−0.01. |

All three observed failure verdicts remain correct.

Implementation evidence covers the registered specification and harness lines 657–684, 698–743 and 1004–1072.

:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/configs/phase2d_e1_australia_spec.json" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/sensingcompress/v2/phase2d_e1_harness.py" purpose="source"}

## 2. Additional editorial fixes

| Finding | Direct verification | Verdict |
|---|---|---|
| P1-C | Introduction p. 3 reports lower CONUS physical error alongside 26.58% higher standardized error relative to common mode. Causal attribution removed. | **CLOSED** |
| P2-D | §2.1 p. 5 reports standardized RMSE ranging from 0.31 to 0.42 at maximum tested coverage. Unsupported error-floor language removed. | **CLOSED** |
| P2-F | Table 1 caption uses the requested scientific wording. Table S8 uses neutral assumed central values. Zero `\rho` occurrences across all three specified S8 files. | **CLOSED** |
| P2-G | Stage 4 curve minimum and endpoint are approximately 20.50, above the 18.5 axis. Threshold recrossing is preserved. Rendered Fig. 1a visually confirmed. | **CLOSED** |

All 12 economic scenario rows independently reproduce from `DEFAULT_UNIT_COSTS`, including capital, annual O&M and annualized lifecycle carbon.

:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/sensingcompress/economics.py" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/scripts/economics_table.py" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/scripts/generate_fig1_framework.py" purpose="source"}

## 3. Rendered float placement

All six float pages were visually inspected.

| Float | Required page | Actual page |
|---|---:|---:|
| Figure 1 | 4 | 4 |
| Figure 2 | 7 | 7 |
| Figure 3 | 9 | 9 |
| Figure 4 | 13 | 13 |
| Figure 5 | 15 | 15 |
| Table 1 | 17 | 17 |

Discussion begins on **page 18**. The `\FloatBarrier` correctly contains all six floats within Results. Zero floats appear after Discussion begins.

:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/main.pdf" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/supplement.pdf" purpose="source"}

## 4. Final integrity invariants

| Invariant | Independently verified result | Verdict |
|---|---|---|
| Unique citation keys | 56/56 | PASS |
| Bibliography and BBL entries | 56/56, exact key-set agreement | PASS |
| PDF citation destinations | 56/56, zero broken internal links | PASS |
| Mandatory Methods quotation | 677/677 UTF-8 bytes, exactly once | PASS |
| Mandatory supplementary quotation | 750/750 UTF-8 bytes, exactly once | PASS |
| Recursive single-file expansion | Byte-identical, zero remaining `\input{}` | PASS |
| Main PDF, Round 5 and final copies | Byte-identical, 1,374,415 bytes each | PASS |
| Main manuscript | 36 pages | PASS |
| Supplement | 13 pages | PASS |
| PDF author metadata | Empty in both documents | PASS |
| Committed temporary build debris | 0 files | PASS |
| Protected scientific paths, HEAD | 0 bytes | PASS |
| Protected scientific paths, working tree | 0 bytes | PASS |

Both custody quotations also match their rendered text after accounting for PDF line wrapping and page boundaries.

:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/main_singlefile.tex" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/references.bib" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/paper/main.bbl" purpose="source"}
:codex-file-citation{path="D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/web_attachments/Round17_TierW_Ruling.md" purpose="source"}

## 5. Audit boundary

The committed submission bundle contains zero temporary build artifacts. The local working directory contains eight ignored `.pyc` files under `paper/scripts/__pycache__/`. These are uncommitted Python caches and have no effect on the submission bundle. Literal working-directory cleanliness therefore remains an exception, separate from the committed-HEAD verdict.

No experimental reruns or LaTeX rebuilds were performed. Verification used committed Git objects, archived numerical results, implementation sources and existing rendered PDFs.

**All eight requested corrections are closed. No new P0, P1 or P2 manuscript findings.**

NUMERIC_AUDIT_VERDICT: PASS
CITATION_AUDIT_VERDICT: PASS
REPRO_AND_ANONYMITY_VERDICT: PASS
P0_COUNT: 0
P1_COUNT: 0
P2_COUNT: 0
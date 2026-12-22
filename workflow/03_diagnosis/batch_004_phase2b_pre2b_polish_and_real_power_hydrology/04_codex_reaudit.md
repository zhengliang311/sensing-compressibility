# Tier-L Re-Audit — Round 4 / Phase 2B Fix Cycle 1

**Audited delta:** `2c2b5d51..62ba3eb8`  
**Verdict:** **PASS_NO_P0**

The Fix Cycle 1 implementation resolves the original P0 defect. Historical exposure is preserved and disclosed, and the updated acquisition code excludes locked observations from sample statistics.

All requested digest checks passed. All 386 primary numerical result cells reconcile. **Complete documentary reconciliation remains outstanding** because several attribution claims exceed the retained evidence.

## 1. Itemized closure table

For compact citations, `Summary` denotes `phase2b_summary.md`, `Audit` denotes `02_codex_audit.md`, and `US`, `EU`, and `FB` denote the respective result directories. Code citations refer to the new side of the audited delta.

| Finding | Status | Verification and evidence |
|---|---|---|
| **P0-01** | **CLOSED** | Exclusive UTC filtering precedes timestamp statistics, cadence inference and power fractions. Development and footer counts are separate. Both materialization metadata branches are accurate. Historical exposure and Tier-W referral are explicit. `acquire_phase2b_feederbw.py:29,182–195,212–260,275,299–301,315–316,353`; `materialize_phase2b_canaries.py:561,588,602–613`; `Summary:3,13–19`. |
| **P1-01** | **CLOSED** | Deterministic quality priority, within-tier median, conservative quality mask and conflict counters implemented. Reversal test verifies identical values, masks and counts. `materialize_phase2b_canaries.py:198–233`; `test_v2_phase2b_canaries.py:118–149`. Historical classification discrepancy discussed below. |
| **P1-02** | **CLOSED** | Five-layer rewiring and the limitation of physical-edge attribution are disclosed. Matched physical-only rewiring is reserved for Phase 2C. `Summary:60–69`; `Audit:189–214`. |
| **P1-03** | **CLOSED** | Measured apparent power is distinguished from absolute active power. The matched rectification experiment is deferred. `Summary:70`; `FB/raw_provenance_audit.json:161–166,183–188`. |
| **P1-04** | **CLOSED** | Rotation-zero diagnostics, three-layout Q3 evaluation, distinct validation counts and both 5/6 oracle-selection outcomes are correctly identified. `Summary:117,121–126,153,181`; `FB/phase2b_results.json:648,1038,1428,5572–5579,12731–12738`. |
| **P1-05** | **CLOSED** | Both headline sensor-efficiency comparisons explicitly report their 1/3 individual-rotation success rates. `Summary:116`; `Audit:265–283`. |
| **P1-06** | **CLOSED** | Historical replay is explicitly conditional on the fixed training-period weather graph. `Summary:155`; `Audit:285–295`. |
| **P1-07** | **OPEN** | All specifically requested metadata quantities reconcile, including graph counts, missing distances, area ranges and absent transformer IDs. Two broader attribution claims remain unsupported. `Summary:33,49–52,68,126,141,147`; `US/meta_provenance_summary.json:4–27`; `EU/meta_provenance_summary.json:4–27`; `FB/meta_provenance_summary.json:4–21,51–68`. |
| **P1-08** | **DEFERRED_TO_TIER_W_OR_2C** | Calendar terminology and quality-flag counts are corrected. Interpolation-mask restoration remains unverified and quality sensitivity is deferred. `Summary:12`; `EU/raw_provenance_audit.json:1`; `Audit:323–342`. |
| **P1-09** | **CLOSED** | Direct pre-aggregation timestamp bounds and locked-value/timestamp mutation invariance are implemented. `test_v2_phase2b_canaries.py:556,577–580,595–597`; `test_v2_phase2b_acquirers.py:250–271,305–307,318–322`. |
| **P2-01** | **CLOSED** | All seven previously identified numerical and rounding corrections reconcile. `Summary:70,102–103,112,134,141,149,181`; `Audit:356–378`. |
| **P2-02** | **CLOSED** | Panel-specific forecast improvement ratios and the normalized error definition are correct. `Summary:155,181`; `FB/phase2b_results.json:1834–1882,9002–9050`. |
| **P2-03** | **CLOSED** | Full versus restricted achieved-width intervals, operation-time sums and process peak RSS are correctly distinguished. `Summary:47–52,81,117`; `FB/phase2b_results.json:12983–13116`. |

## 2. Verification counts

### 2.1 Offline synthetic pytest

The final read-only execution used Windows Python 3.13.12, pytest 9.0.3, memory-backed temporary fixtures, disabled cache and bytecode generation, and blocked filesystem writes and network access.

| Verification | Result |
|---|---:|
| Collected | 139 |
| Passed | **117** |
| Failed | **0** |
| Errors | **0** |
| PyArrow-dependent skips | 5 |
| Real-data tests deselected | 17 |
| Exit code | **0** |
| Execution time | 7.09 s |

PyArrow was unavailable in the active interpreter. The five skips occurred at `test_v2_phase2b_acquirers.py:252,275` and `test_v2_phase2b_canaries.py:211,546`.

The duplicate-resolution and UTC-normalization tests passed. The Parquet-dependent regressions were verified by code inspection only. I cannot independently certify the reported 122-pass PyArrow-enabled execution.

### 2.2 Historical receipt preservation

| Verification | Result |
|---|---:|
| Original artifacts present | **48/48** |
| Original aggregate size | **2,408,435 bytes** |
| Original JSON files | 45 |
| Original JSON scalar values | 120,295 |
| Non-finite numeric values | **0/93,317** |
| New UTF-8 metadata extracts | **3/3** |
| Total artifacts | 51 |
| Restart receipts reporting zero drift | **3/3** |

The original size and scalar counts match `Audit:24–34,479`. The Git delta contains four code/test files and no historical result modifications.

#### Independently recomputed SHA-256 digests

| Digest category | US | EU | FB | Total |
|---|---:|---:|---:|---:|
| Five sealed forecast artifacts | 5 | 5 | 5 | 15 |
| Configuration | 1 | 1 | 1 | 3 |
| Forecast receipt | 1 | 1 | 1 | 3 |
| Stage B scores | 1 | 1 | 1 | 3 |
| Stage B receipt against `.sha256` | 1 | 1 | 1 | 3 |
| Manifest | 1 | 1 | 1 | 3 |
| **Matched** | **10/10** | **10/10** | **10/10** | **30/30** |

**Digest mismatches: 0.**

Evidence includes `US/sealed_forecast_receipt.json:5–13`, `EU/sealed_forecast_receipt.json:5–13`, `FB/sealed_forecast_receipt.json:6–14`, and each `stage_b_scores_receipt.json:2–5` and `stage_b_scores_receipt.sha256:1`.

The historical FeederBW provenance receipt still contains:

- Five measurement shards and 15 distinct sampled Parquet members.
- **15,702,490** sampled rows.
- **15/15** members extending through `2025-03-31T21:59:00`.
- The original all-row fraction denominator.

Evidence: `FB/raw_provenance_audit.json:149–156,203–217,1145–1159`.

**No historical erasure was detected.** The available digest chain covers 30 artifacts. The aggregate historical evidence supports preservation of the remaining files, although independent byte-for-byte certification of all 48 would require an earlier digest for each file.

### 2.3 Metadata provenance

All three extracts parse as strict UTF-8 JSON.

| Panel | Manifest match | Verified metadata |
|---|---|---|
| USGS | **PASS** | 609 contracted edges, zero missing distances, 2.49–525,767.59 km² |
| LamaH-CE | **PASS** | 827 contracted edges, zero missing distances, 3.972–131,247.215 km² |
| FeederBW P | **PASS** | 2,112 proxy nonzeros, standardized training-weather Gaussian `k=8` graph |
| FeederBW S | **PASS** | 2,112 proxy nonzeros, same graph description |

**Metadata digest-field agreement: 4/4.**

Evidence: `US/meta_provenance_summary.json:4–24`, `EU/meta_provenance_summary.json:4–24`, `FB/meta_provenance_summary.json:4–14,51–61`, and corresponding `manifest_phase2b.json:3` for US/EU and `:3,6` for FB.

The hydrology total of **1,436 contracted directed edges** is supported. Numeric drainage areas are available for 614/617 US and 852/874 EU eligible sites.

The remote NPZ files were outside the permitted scope. These checks establish agreement between the extracted digest fields and retained manifests.

### 2.4 Summary numerical reconciliation

| Quantitative content | Reconciled |
|---|---:|
| Q1 representation and retention | 46/46 |
| Q4A physical RMSE | 140/140 |
| Q4B standardized means | 20/20 |
| Signed-flow diagnostics | 50/50 |
| Q3 forecasting and decisions | 120/120 |
| Budget, regime and feasibility annotations | 10/10 |
| **Primary numerical result cells** | **386/386** |
| Standardized winner annotations | **4/4** |
| Resource measurements | **22/22** |
| Previous P2-01 corrections | **7/7** |

The corrected effective-rank increase is 67.50769%, the reverse-flow improvement at 20 sensors is 10.04756%, and the apparent-power regret ratio is 52.65586×. Their displayed rounding is correct.

The panel-specific forecast improvement factors also reconcile.

| Panel | Graph / mismatched | Graph / LW |
|---|---:|---:|
| FeederBW P | 5.70089× | 7.96595× |
| FeederBW S | 3.15393× | 3.39107× |

## 3. Remaining documentation findings

### 3.1 USGS historical duplicate accounting

`Summary:45` reports 4,068 identical and 34 conflicting observations among 4,118 duplicates.

Those categories account for **4,102**, leaving **16 unexplained** if they share the stated denominator.

`US/raw_provenance_audit.json:1` confirms 3,388 training and 730 validation duplicate rows, together with 1,182,489 valid site-days. It does not establish the three-gauge breakdown, the identical/conflicting classification, or equivalence between duplicate rows and duplicate site-days.

The deterministic implementation is correct. The historical classification needs clarification.

### 3.2 LamaH eligible-component attribution

`Summary:68` associates 874 eligible gauges with 48 basins.

`EU/raw_provenance_audit.json:1` establishes 48 components for the raw 882-gauge network. `EU/meta_provenance_summary.json:18–26` establishes the eligible network's 874 sites and 827 contracted edges without reporting its component count.

The defensible wording is **48 raw network components**.

### 3.3 Reverse-flow source attribution

`Summary:126,141` describes negative active power as PV export.

`FB/phase2b_results.json:5834–5836` establishes reverse export through the sign of active power. The metadata also includes batteries and combined heat and power (`FB/raw_provenance_audit.json:70–72,131–146`).

The supported description is **reverse active-power export (`P < 0`)**. The retained measurements do not identify its exclusive generation source.

### 3.4 Q3 predictor denominator

The reported **0/360 false-feasible decisions is correct**. The five model-based predictors include `mask_averaged_mismatched_risk`, which is omitted from the displayed table. The table instead displays `scale_baseline`, which incurs six false-feasible decisions across the two power panels.

Explicitly identify the fifth pooled predictor to make the denominator reproducible.

Evidence: `Summary:169–181`; `FB/phase2b_results.json:1884–1909,2230–5471,9398–12639`.

## 4. Final assessment

**Remaining P0 findings: 0.**

Section 0 candidly records the historical exposure, explains the corrected code, and accurately distinguishes provenance exposure from scientific aggregation. The prior audit supports exclusion from model fitting and validation scoring (`Audit:161–165,434–439`).

**FeederBW November 2024–March 2025 blind-confirmation eligibility remains DEFERRED_TO_TIER_W_OR_2C.** The referral at `Summary:19` is explicit. This re-audit does not restore historical blindness or grant confirmation eligibility.

The numerical results and implementation corrections pass the focused re-audit. The remaining documentation findings warrant a small editorial correction before claiming complete factual reconciliation.

No files were modified. No network, SSH, SCP, scheduler or real-data computation was used.

AUDIT_VERDICT: PASS_NO_P0
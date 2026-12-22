# Tier-L Forensic Audit — Round 4 / Phase 2B

**Audited commit:** `2c2b5d5120bde9e9010e1ea77eb4f4c44007581d`  
**Round 3 baseline:** `7f393d9ced723721506155301c78021702508f23`  
**Audit scope:** 13 changed files, 3,794 insertions, 94 deletions, and all 48 pulled result artifacts.

## 1. Executive Summary & Verification Counts

**Verdict — FAIL_HAS_P0.**

The three previous P1 implementation defects are genuinely resolved. The forecast and score receipts reconcile, the placement orders are valid, and the scientific outputs reconstruct successfully after accounting for floating-point summation differences.

However, **the FeederBW acquisition audit computed statistics over locked future observations**. This directly contradicts the declared zero-access guarantee. I found no evidence that these statistics entered model fitting, placement selection, or validation scoring.

### 1.1 Verification results

| Verification | Result |
|---|---:|
| Synthetic pytest passed | **115** |
| Synthetic pytest failed | **0** |
| PyArrow-dependent tests skipped | 3 |
| Real-data tests deselected | 17 |
| Pytest exit code | **0** |
| Pulled files | 48 |
| Pulled JSON files | 45 |
| Requested SHA-256 checks | **27/27** |
| Additional manifest SHA-256 checks | **3/3** |
| Total digest mismatches | **0** |
| Stage C scalar fields reconstructed | **27,514** |
| Stage C exact differences under local Python 3.13 | 40 |
| Differences with sequential floating-point summation | **0** |
| Non-finite numeric scalars | **0/93,317** |
| All JSON scalar values examined | 120,295 |
| Restart receipts reporting zero drift | **3/3** |
| Sentinel rotations verified | **12/12** |
| Placement orders verified | **60/60** |
| Placement prefixes verified | **360/360** |
| Invalid, duplicate or held sensor indices | **0** |
| Capacity violations | **0** |
| Common-target CV fold records verified | **56/56** |
| Q3 forecast curves reconciled | **72/72** |
| Q3 threshold decisions reconciled | **864/864** |
| Q3 layout decisions reconciled | **144/144** |
| Signed-flow regime pairs reconciled | **30/30** |

The audit remained offline and read-only. Synthetic temporary-file fixtures ran in memory with filesystem writes blocked. No real-data computation, remote connection, scheduler invocation, or repository modification occurred.

### 1.2 Synthetic test suite

The final run completed in **11.14 seconds** under Windows Python 3.13.12.

The three skips were exclusively due to missing PyArrow.

| Test location | Skipped coverage |
|---|---|
| `tests/test_v2_phase2b_acquirers.py:244` | FeederBW Parquet acquisition audit |
| `tests/test_v2_phase2b_canaries.py:175` | Hourly coverage and signed/apparent materialization |
| `tests/test_v2_phase2b_canaries.py:509` | String UTC timestamps and straddling row groups |

The reported historical `132 passed, 3 skipped` is arithmetically consistent with the 115 synthetic passes plus 17 deliberately excluded real-data tests. The historical execution itself cannot be independently confirmed from these receipts.

### 1.3 Receipt and Stage C reconstruction

| Panel | Reconstructed fields | Native exact differences | Sequential-sum differences |
|---|---:|---:|---:|
| USGS HUC-05 | 7,607 | 12 | 0 |
| LamaH-CE | 8,601 | 14 | 0 |
| FeederBW P | 6,013 | 7 | 0 |
| FeederBW S | 5,293 | 7 | 0 |
| **Total** | **27,514** | **40** | **0** |

Every native difference was exactly one floating-point ULP, confined to 27 aggregated SSE values and 13 derived pooled RMSE values. The maximum relative difference was approximately \(2.22\times10^{-16}\).

Replacing the local floating-point summation behavior with sequential addition in the in-memory reconstruction reproduced every field exactly.

**No scientific reconstruction discrepancy remains.**

Relevant implementation: `sensingcompress/v2/phase2a.py:382–405`, `scripts/v2/run_phase2b_canaries.py:100–120`.

### 1.4 Placement integrity

| Panel | N | Sentinels per rotation | Maximum budget | Overlap | Capacity violations |
|---|---:|---:|---:|---:|---:|
| USGS | 617 | 62 | 432 | 0 | 0 |
| LamaH-CE | 874 | 88 | 612 | 0 | 0 |
| FeederBW P | 200 | 20 | 140 | 0 | 0 |
| FeederBW S | 200 | 20 | 140 | 0 | 0 |

All **19,860 stored sensor indices** and 570 sentinel assignments were checked. Each panel has unique site IDs, mutually disjoint sentinel draws, and valid installation orders excluding the corresponding sentinels.

The two FeederBW panels have identical site IDs and sentinel assignments.

### 1.5 `phase2b_summary.md` reconciliation

The seven tables contain 542 body positions, of which 510 are populated.

| Quantitative content | Verified | Examined |
|---|---:|---:|
| Q1 representation and retention | 46 | 46 |
| Q4A physical RMSE | 140 | 140 |
| Q4B standardized RMSE means | 20 | 20 |
| Signed-flow diagnostics | 49 | 50 |
| Q3 forecasting and decisions | 120 | 120 |
| Budget lists, regime counts and feasibility notes | 10 | 10 |
| **Primary numerical result cells** | **385** | **386** |
| Q4B budget-winner annotations | 3 | 4 |
| Quantitative polish before/after cells | 6 | 6 |
| Panel calendars, counts, timing and restart cells | 16 | 16 |
| **Total directly testable quantitative cells** | **410** | **412** |

The signed-flow discrepancy concerns a displayed range. If the notation denotes the first and last budget values exclusively, that cell also reconciles, giving **411/412**.

Eight additional mixed source/topology cells contain claims that cannot be completely established from the pulled artifacts. Accordingly, **100% factual reconciliation is not achieved**.

All 22 reported resource measurements reconcile numerically with the materialization receipts, sums of recorded fit/score operations, and recorded peak RSS values.

## 2. Detailed Findings

For compact citations below, `Summary` denotes `phase2b_summary.md`. `US`, `EU`, and `FB` denote the respective `results/usgs_huc05_L0_q/`, `results/lamah_ce_L0_q/`, and `results/feederbw_L0/` directories inside this batch.

## P0 — Scientific Integrity / Leakage / Ledger Blockers

### P0-01 — FeederBW provenance auditing accessed and aggregated locked future power observations

**Confirmed.**

The declared protocol requires locked observations to remain physically unread.

- `02_codex_phase2b_canaries_prompt.md:14–16,99`
- `Summary:6,36`

The acquisition auditor processes every batch of each sampled member and computes negative-power, zero-power, and missing-power counts before applying any calendar restriction.

- `scripts/v2/acquire_phase2b_feederbw.py:194–210`
- `scripts/v2/acquire_phase2b_feederbw.py:227–240`
- `scripts/v2/acquire_phase2b_feederbw.py:247–255,275–280`

The pulled provenance receipt establishes actual exposure.

| Evidence | Verified value |
|---|---:|
| Measurement ZIP shards | 5 |
| Sampled Parquet members | 15 |
| Total rows included in sample statistics | 15,702,490 |
| Members extending beyond the locked cutoff | **15/15** |
| Latest timestamp in every sampled member | `2025-03-31T21:59:00` |
| Locked cutoff | `2024-11-01T00:00:00` |

Evidence: `FB/raw_provenance_audit.json:149,203–217,1145–1159`.

The earlier acquisition specification explicitly requested these full-sample statistics (`01_codex_phase2b_acquirers_prompt.md:77–82`). That requirement conflicts with the subsequent sealing guarantee.

There is a second exposure in the materializer. With straddling groups enabled, Arrow decodes measurement batches before the timestamp mask discards locked rows.

- `scripts/v2/materialize_phase2b_canaries.py:410–425`

The code nevertheless writes metadata claiming that no locked observations were decoded.

- `scripts/v2/materialize_phase2b_canaries.py:585–590`

**Scientific consequence.** The claim of completely untouched FeederBW future observations is false. The model materialization path correctly excludes locked rows before scientific aggregation, and I found no evidence of locked observations influencing fitted parameters or scores.

**Required correction.** Preserve and disclose the historical exposure, restrict future provenance statistics to the permitted development calendar, correct the materialization metadata, and explicitly resolve the eligibility of the exposed holdout for subsequent blind confirmation.

Recomputing the audit cannot retroactively restore the original blindness guarantee.

## P1 — Moderate / Should Fix or Document

### P1-01 — USGS duplicate site-day observations have order-dependent resolution

The raw provenance receipt contains actual duplicates.

| Window | Duplicate rows |
|---|---:|
| Training | 3,388 |
| Validation | 730 |

Evidence: `US/raw_provenance_audit.json:1`.

The materializer assigns each successive valid discharge and its corresponding quality classification to the same array cell. The last valid record wins.

- `scripts/v2/materialize_phase2b_canaries.py:194–214`
- `scripts/v2/acquire_phase2b_usgs_l0.py:335–360,367–385`

The receipts cannot establish whether duplicate values or qualifiers disagree.

**Correction.** Establish whether the duplicates are identical. If conflicting observations exist, apply and document a deterministic scientific resolution rule.

### P1-02 — The topology ablation does not isolate physical-edge advantage

`Summary:50–51` interprets the physical-versus-rewired difference as evidence of genuine physical connectivity and the absence of useful FeederBW topology.

The implemented `degree_rewired` control rewires **all five layers**, then combines them using the learned weights. The `physical_only` control uses one layer.

- `sensingcompress/v2/representation.py:106–119`
- `sensingcompress/v2/representation.py:127–148`
- `sensingcompress/v2/representation.py:242–251`

The reported differences are numerically correct.

| Panel | Physical minus rewired retention |
|---|---:|
| USGS | +0.120030 |
| LamaH-CE | +0.274099 |
| FeederBW P | −0.003982 |
| FeederBW S | +0.004451 |

These comparisons change both topology and layer composition. A single rewiring realization also cannot establish statistical equivalence.

Additionally, USGS's raw network required 12 cycle-breaking link removals. Its 709 gauges represent the largest raw component, whereas the evaluated cohort contains 617 gauges.

Evidence: `US/raw_provenance_audit.json:1`, `scripts/v2/acquire_phase2b_usgs_l0.py:271–305`, `Summary:50`.

**Correction.** Describe the existing comparison accurately and reserve physical-edge attribution for a matched physical-only rewiring control.

### P1-03 — The apparent-power comparison cannot establish a causal rectification mechanism

The effective-rank difference between P and S is genuine. The causal interpretation in `Summary:52,99` exceeds the available experiment.

FeederBW supplies separate measured channels for active, reactive and apparent power.

- `FB/raw_provenance_audit.json:161–166,183–188`
- `scripts/v2/materialize_phase2b_canaries.py:341–357,435–452`

The implementation independently reads active and apparent power, excluding negative apparent-power measurements. It does not construct \(S=|P|\).

Reactive-power variation and other measurement differences therefore remain possible explanations.

The claim that rectification destroys a particular solar-irradiance mode requires a matched absolute-active-power comparison or equivalent supporting evidence.

### P1-04 — Q3 and domain diagnostics are incorrectly generalized across rotations

`Summary:106` describes 58,960 cells and 6,402 reverse-flow cells as applicable per rotation.

The actual observed validation counts differ.

| FeederBW rotation | Observed cells |
|---|---:|
| 0 | 58,960 |
| 1 | 58,906 |
| 2 | 57,882 |

Evidence: `FB/phase2b_results.json:648,1038,1428`.

The signed and hydrological domain diagnostics evaluate rotation zero. Q3 also uses rotation zero and only three layouts.

- `sensingcompress/v2/phase2b.py:229–239`
- `sensingcompress/v2/phase2a.py:17,348–361`

The Q4 comparisons average three rotations across five layouts.

Consequently, the claimed exact crossover prediction in `Summary:99,159` is overstated. The correct LW and mismatched-predictor result is **5/6 oracle selections on each panel**.

The missed decisions are identifiable.

| Panel | Budget | Selected | Oracle |
|---|---:|---|---|
| FeederBW P | 140 | P2_phys | random |
| FeederBW S | 100 | P2_phys | MI |

Evidence: `FB/phase2b_results.json:5572–5579,12731–12738`.

The Q3 result remains strong within its actual evaluation scope.

### P1-05 — Hydrology sensor-efficiency claims conceal substantial rotation sensitivity

Both headline cross-budget comparisons in `Summary:98` reconcile exactly at the reported three-rotation mean. Each comparison wins in only **one of three individual rotations**.

| Panel and comparison | Rotation 0 | Rotation 1 | Rotation 2 |
|---|---:|---:|---:|
| USGS P2_phys, 31 sensors | 85.413 | 77.848 | 54.017 |
| USGS MI, 432 sensors | 91.078 | 75.581 | 52.239 |
| LamaH P2_phys, 88 sensors | 5.473 | 7.645 | 4.865 |
| LamaH MI, 612 sensors | 5.024 | 8.949 | 4.714 |

Evidence:

- `US/phase2b_results.json:1239,1382,1629,1772,2019,2162`
- `EU/phase2b_results.json:1616,1746,2006,2136,2396,2526`

The same-budget findings remain verified. P2_phys wins **12/12** physical RMSE budgets, and P2_std wins **11/12** standardized budgets across the two hydrology panels.

**Correction.** Retain those positive findings and identify the 14-fold and seven-fold comparisons as rotation-averaged results with heterogeneous individual outcomes.

### P1-06 — FeederBW historical cross-validation conditions on the full training graph

The weather proxy is constructed from the outer training period and reused unchanged at earlier inner-CV and historical calibration origins.

- `scripts/v2/materialize_phase2b_canaries.py:455–472,574–582`
- `sensingcompress/v2/phase2a.py:59–67,85–95,190–205`
- `FB/forecast_arrays.json:193–194,381–382,748–749`

This satisfies the outer train-versus-validation boundary. Earlier historical forecasts can nevertheless depend on a graph constructed using weather observations later than their respective forecast origins.

**Correction.** Describe historical replay as conditional on the fixed training-period graph. Strict historical-origin reconstruction would require origin-specific proxy construction.

### P1-07 — Provenance and experimental attribution exceed the retained evidence

Several assertions cannot be independently established from the pulled JSONs.

| Claim | Evidence limitation |
|---|---|
| 609 and 827 contracted hydrology edges | Contracted graph metadata remains in unpulled `meta.npz` |
| 1,436 total contracted edges | Depends on the preceding unverified counts |
| 2,112 FeederBW proxy edges | Graph matrix and materialized edge count absent |
| Zero missing hydrology distances | Materialized distance diagnostics absent |
| Actual weather proxy versus asset fallback | Selected graph description absent |
| Real transformer-bank leakage of zero | Both power panels report no group IDs |
| Sentinel drainage-area extrema | Reported extrema describe the raw source populations |

Relevant citations:

- `Summary:19,30–33,50,127`
- `scripts/v2/materialize_phase2b_canaries.py:64–69,143–160,476–497,583–594,647–649`
- `FB/phase2b_results.json:5806–5812,12974–12980`
- `US/raw_provenance_audit.json:1`
- `EU/raw_provenance_audit.json:1`

The raw area extrema describe 711 USGS and 859 LamaH positive-area records. The specific-discharge diagnostics contain 62 and 87 qualifying sentinel sites, respectively.

The grouped-sentinel implementation is verified synthetically. Its real FeederBW result is `max_shared_groups=null`.

### P1-08 — LamaH cutoff terminology and interpolation-mask coverage require clarification

The LamaH materializer stops after the validation endpoint, with at most a subsequent date prefix inspected when the endpoint itself is missing.

The separate provenance auditor consumes remaining archive lines to determine the final date, without parsing subsequent discharge values.

- `scripts/v2/materialize_phase2b_canaries.py:247–272`
- `scripts/v2/audit_phase2b_lamah_ce.py:99–120`
- `EU/raw_provenance_audit.json:1`
- `Summary:6,31`

The actual archive maximum is 2017-12-31, while development coverage correctly ends on 2015-12-31.

The roadmap also requests restoration of interpolated-gap masks. The materializer restores negative sentinels but only extracts the daily discharge field. The source audit records `qceq` and `qcol` quality fields.

- `workflow/ROADMAP.md:88`
- `scripts/v2/materialize_phase2b_canaries.py:249–269`
- `EU/raw_provenance_audit.json:1`

The available evidence does not establish completion of the interpolation-mask requirement.

### P1-09 — The straddling-row-group regression does not independently establish pre-aggregation isolation

The test inserts extreme locked values and checks that the final validation maximum remains below 100.

- `tests/test_v2_phase2b_canaries.py:518–553`

The subsequent hourly aggregation already reindexes to development dates (`scripts/v2/materialize_phase2b_canaries.py:449–452`). That final-output assertion could still pass if the early cutoff mask were accidentally removed.

The existing implementation does filter correctly. The regression should additionally observe the timestamps entering aggregation or directly assert the returned `_parquet_window()` bounds.

## P2 — Minor / Polish

### P2-01 — Numerical and rounding corrections

| Summary location | Reported | Verified correction |
|---|---|---|
| `Summary:52` | Effective-rank increase 67.4% | **67.5%** |
| `Summary:94` | Standardized tie at P budget 60 | P2_std **0.466484** versus MI **0.466504** |
| `Summary:84–85` | Two apparent winners at S budget 140 | random **4.141255** versus P2_phys **4.141282** |
| `Summary:114` | Legacy sign range 0.8176–0.9007 | **0.8132–0.9007** if reporting extrema |
| `Summary:121` | 10.1% reverse-flow improvement at 20 | **10.0%** from 10.04756% |
| `Summary:129` | Flagged/clean error ratio 3.22× | **3.23×** |
| `Summary:159` | 54× lower S layout regret | **52.66×** |

Underlying evidence:

- `FB/phase2b_results.json:616,7784`
- `FB/phase2b_results.json:767,923,1157,1313,1547,1703`
- `FB/phase2b_results.json:13083,13287`
- `FB/phase2b_results.json:6511,6539,6651`
- `FB/phase2b_results.json:5865,6201`
- `US/phase2b_results.json:7531–7639`
- `FB/phase2b_results.json:12640–12739,12856–12910`

The value 0.8176 is the first-budget legacy sign accuracy. It remains correct if explicitly labeled as an endpoint.

### P2-02 — Forecast error improvement is panel-specific

`Summary:159` generalizes a 5.7–8.0-fold improvement across both power panels.

| Panel | Graph / mismatched error | Graph / LW error |
|---|---:|---:|
| FeederBW P | 5.701× | 7.966× |
| FeederBW S | 3.154× | 3.391× |

Evidence: `FB/phase2b_results.json:1834–1882,9002–9050`.

The reported `wNRMSE` is calculated as width-weighted absolute RMSE prediction error divided by training RMS. Define that quantity explicitly to avoid confusion with a root-mean-square aggregation of forecast errors.

Implementation: `sensingcompress/v2/phase2a.py:295–302`.

### P2-03 — Achieved-width and timing labels need precision

The S comparison of 4.3483 versus 4.3874 kVA integrates the entire 10–140 sensor interval. Restricting integration through 100 sensors yields 4.4152 versus 4.4765 kVA.

Evidence: `Summary:99`, `FB/phase2b_results.json:12983–13116`, `sensingcompress/v2/phase2a.py:382–405`.

The fit and score timings are sums of recorded operations. Peak memory is a process high-water measurement. The summary labels these as stage wall times.

Evidence: `Summary:28–33`, `sensingcompress/v2/phase2a.py:22–27`, `sensingcompress/v2/receipts.py:100–105`, `scripts/v2/run_phase2b_canaries.py:26–39,54–57,64–75,94–96`.

## 3. Verified Implementation Findings

### Previous P1 closures

| Issue | Status | Substantive verification |
|---|---|---|
| P1-01 | **Resolved** | Exact fold-specific support, common-target losses and finite-mask intersection |
| P1-02 | **Resolved** | Physical target variance separated from numerical scaling fallback |
| P1-03 | **Resolved** | Temporal support and bounded carry-forward active in all four final fits |

The regression assertions are substantive.

- **P1-01:** `tests/test_v2_phase2b_polish.py:19–89` independently checks unsupported weights, common cells, signed losses and analytical MSE values.
- **P1-02:** `tests/test_v2_phase2b_polish.py:92–125` reproduces the previous differing first picks and verifies identical corrected orders.
- **P1-03:** `tests/test_v2_phase2b_polish.py:128–161` verifies the 94.1 → 1.832 → 0 counterexample and gap continuation across windows.
- **Grouping:** `tests/test_v2_phase2b_polish.py:164–183` verifies group disjointness and invariance to input permutation.
- **Signed predictions:** `tests/test_v2_phase2b_polish.py:212–251` compares analytical signed and clipped SSE.
- **Directed routing:** `tests/test_v2_phase2b_polish.py:254–263` checks spectral properties and sensitivity to reversing edge direction.

The live execution paths are confirmed at `sensingcompress/v2/phase2a.py:34–50,59–82,102–114` and `sensingcompress/v2/placement.py:161–201,219–256`.

All 56 recorded CV folds use the designated common targets. Using unretained loss alone would change both hydrology placement selections, demonstrating that the common-target implementation materially affects the actual results.

### Cutoff, topology and prediction checks

| Check | Result |
|---|---|
| USGS development cutoff | **Pass**, with the explicitly documented acquisition override |
| LamaH discharge-value cutoff | **Pass** |
| FeederBW materialization metadata cutoff | **Pass** |
| FeederBW weather cutoff before profile statistics | **Pass** |
| FeederBW measurement cutoff before cadence and hourly aggregation | **Pass** |
| FeederBW global zero-access guarantee | **Fail** |
| Stage A training-only fit | **Pass** |
| Stage B frozen statistics and transforms | **Pass** |
| Directed DAG contraction and transitive reduction | **Pass** |
| Inverse EPSG:3035 coordinate conversion | **Pass** |
| A-basin area preservation and B-basin routing | **Pass** |
| Signed active-power prediction | **Pass** |
| Nonnegative apparent-power prediction | **Pass** |

The inverse LAEA implementation reproduced Vienna and Munich coordinates within approximately \(4\times10^{-9}\) degrees.

The signed-flow diagnostics correctly partition negative and nonnegative observations, including zero. All 30 regime pairs reconstruct their corresponding rotation-zero SSE and cell counts. All 60 signed diagnostic rows preserve negative predictions, reaching a minimum of −69.52154 kW.

An independent synthetic calculation also distinguished signed and clipped prediction SSE, yielding 20 and 4 respectively.

Relevant code:

- `scripts/v2/materialize_phase2b_canaries.py:76–160,184–191,220–242,289–328,410–472,500–519,574–600`
- `scripts/v2/run_phase2b_canaries.py:23–57,61–97`
- `sensingcompress/v2/data_loading.py:172–193`
- `sensingcompress/v2/phase2a.py:138–157,341–378`
- `sensingcompress/v2/phase2b.py:60–87,117–143,160–191,209–239`
- `sensingcompress/v2/transformer_d4.py:125–138`

All three real execution configurations specify `skip_d4=true`. Therefore, the signed D4 result is synthetic implementation verification.

### Scientific results that remain supported

The following results survived independent reconciliation.

- Both hydrology panels reproduce the reported seven-way retention ordering.
- P2_phys wins all 12 hydrology physical-RMSE budget comparisons.
- P2_std wins 11 of 12 hydrology standardized-RMSE comparisons.
- P2_phys wins all six reverse-export RMSE and MAE comparisons on the evaluated FeederBW sentinel rotation.
- Each of the five model-based FeederBW predictors records **0/72 false-feasible decisions**, giving **0/360** pooled. Each correctly abstains on all 33 genuinely infeasible calls.
- LW and mismatched forecasting achieve 5/6 oracle selections on each power panel.
- All reported hydrology regime, specific-discharge, transformation and regulation-stratum point estimates reconcile.

The FeederBW false-abstention counts should accompany the zero false-feasibility result. They are nine per non-replay model and three for historical replay.

## 4. Limitations and Final Assessment

The 48 pulled files occupy 2,408,435 bytes, approximately 2.297 MiB. They provide strong evidence of internal numerical consistency.

The local artifacts cannot independently establish the remote job identities, execution environment, historical pytest output, UK portal access conditions, external publication details, absence of NOAA access, raw-file MD5 calculations, checkpoint contents, or actual cold-process replay. The three restart receipts each report zero changed scientific fields.

**Phase 2B's numerical computations and previous P1 corrections are substantially verified. Its global locked-window integrity declaration is contradicted by direct acquisition-code and provenance evidence.** That confirmed blocker prevents a P0-clean verdict.

AUDIT_VERDICT: FAIL_HAS_P0